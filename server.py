"""ConnectX Web 2.0 - authenticated multi-client TCP chat demo.

HTTP/REST API: 127.0.0.1:8000
Core TCP chat server: 127.0.0.1:5001
Uses only Python standard-library modules.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import sqlite3
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DB_PATH = BASE_DIR / "connectx.db"
HOST = "127.0.0.1"
HTTP_PORT = 8000
TCP_PORT = 5001
PBKDF2_ITERATIONS = 310_000
MAX_BODY = 16_384

# Browser authentication sessions are held in memory. User accounts persist in SQLite.
auth_sessions = {}  # token -> {username, created_at}
auth_lock = threading.RLock()

# TCP chat state is owned by the TCP server.
chat_sessions = {}  # username -> {messages: [], joined_at: float}
chat_lock = threading.RLock()


def db_connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    with db_connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)


def hash_password(password, salt_hex=None):
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                 PBKDF2_ITERATIONS)
    return digest.hex(), salt.hex()


def verify_password(password, stored_hash, salt_hex):
    calculated, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(calculated, stored_hash)


def tcp_request(payload):
    """Send one JSON-line request to the core TCP socket server."""
    wire = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
    with socket.create_connection((HOST, TCP_PORT), timeout=4) as sock:
        sock.settimeout(4)
        sock.sendall(wire)
        file_obj = sock.makefile("rb")
        line = file_obj.readline()
        if not line:
            raise RuntimeError("TCP server returned an empty response")
        return json.loads(line.decode("utf-8"))


def tcp_client_handler(conn, addr):
    try:
        conn.settimeout(5)
        stream = conn.makefile("rwb")
        line = stream.readline(16_385)
        if not line:
            return
        request = json.loads(line.decode("utf-8"))
        action = request.get("action")
        username = request.get("username")
        response = {"ok": False, "error": "Invalid request"}

        if action == "join" and isinstance(username, str):
            with chat_lock:
                if username not in chat_sessions:
                    chat_sessions[username] = {"messages": [], "joined_at": time.time()}
                response = {"ok": True, "online": len(chat_sessions)}

        elif action == "send" and isinstance(username, str):
            message = request.get("message", "")
            if not isinstance(message, str) or not message.strip() or len(message) > 1000:
                response = {"ok": False, "error": "Message must be 1 to 1000 characters."}
            else:
                event = {"type": "message", "username": username,
                         "message": message.strip(), "timestamp": time.time()}
                with chat_lock:
                    if username not in chat_sessions:
                        response = {"ok": False, "error": "Chat session is not active."}
                    else:
                        for session in chat_sessions.values():
                            session["messages"].append(event)
                        response = {"ok": True}

        elif action == "poll" and isinstance(username, str):
            with chat_lock:
                if username not in chat_sessions:
                    response = {"ok": False, "error": "Chat session is not active."}
                else:
                    session = chat_sessions[username]
                    messages = session["messages"][:100]
                    del session["messages"][:len(messages)]
                    members = sorted(chat_sessions.keys(), key=str.lower)
                    response = {"ok": True, "messages": messages, "members": members}

        elif action == "leave" and isinstance(username, str):
            with chat_lock:
                chat_sessions.pop(username, None)
                response = {"ok": True, "online": len(chat_sessions)}

        elif action == "stats":
            with chat_lock:
                response = {"ok": True, "online": len(chat_sessions),
                            "members": sorted(chat_sessions.keys(), key=str.lower)}

        stream.write((json.dumps(response) + "\n").encode("utf-8"))
        stream.flush()
    except (ValueError, json.JSONDecodeError, OSError, RuntimeError):
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def run_tcp_server():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, TCP_PORT))
        server.listen(50)
        print(f"[TCP] Core socket server listening on {HOST}:{TCP_PORT}")
        while True:
            conn, addr = server.accept()
            threading.Thread(target=tcp_client_handler, args=(conn, addr), daemon=True).start()


class ConnectXHandler(BaseHTTPRequestHandler):
    server_version = "ConnectX/2.0"

    def log_message(self, fmt, *args):
        print("[HTTP] " + (fmt % args))

    def send_json(self, status, data, extra_headers=None):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Invalid request length")
        if length < 0 or length > MAX_BODY:
            raise ValueError("Request is too large")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def current_user(self):
        cookie = self.headers.get("Cookie", "")
        token = None
        for part in cookie.split(";"):
            key, sep, value = part.strip().partition("=")
            if sep and key == "connectx_session":
                token = value
                break
        if not token:
            return None
        with auth_lock:
            session = auth_sessions.get(token)
            return (token, session["username"]) if session else None

    def do_GET(self):
        path = unquote(self.path.split("?", 1)[0])
        if path == "/api/health":
            try:
                stats = tcp_request({"action": "stats"})
                self.send_json(200, {"ok": True, "http": "online", "tcp": stats.get("ok", False),
                                     "online": stats.get("online", 0)})
            except OSError:
                self.send_json(503, {"ok": False, "error": "TCP server unavailable"})
            return
        if path == "/api/me":
            current = self.current_user()
            if not current:
                self.send_json(401, {"ok": False, "authenticated": False})
            else:
                self.send_json(200, {"ok": True, "authenticated": True, "username": current[1]})
            return
        if path in ("/", "/index.html"):
            path = "/index.html"
        safe_path = (STATIC_DIR / path.lstrip("/")).resolve()
        if not safe_path.is_relative_to(STATIC_DIR.resolve()) or not safe_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content = safe_path.read_bytes()
        content_type = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                        ".js": "application/javascript; charset=utf-8"}.get(safe_path.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            data = self.read_json()
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.send_json(400, {"ok": False, "error": str(exc) or "Invalid JSON"})
            return

        if path == "/api/register":
            username = data.get("username", "")
            password = data.get("password", "")
            if not isinstance(username, str) or not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
                self.send_json(400, {"ok": False, "error": "Username must be 3-20 characters (letters, numbers, underscore)."})
                return
            if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
                self.send_json(400, {"ok": False, "error": "Password must be at least 8 characters."})
                return
            password_hash, salt = hash_password(password)
            try:
                with db_connect() as conn:
                    conn.execute("INSERT INTO users (username, password_hash, salt) VALUES (?, ?, ?)",
                                 (username, password_hash, salt))
                self.send_json(201, {"ok": True, "message": "Account created. Please log in."})
            except sqlite3.IntegrityError:
                self.send_json(409, {"ok": False, "error": "That username is already taken."})
            return

        if path == "/api/login":
            username = data.get("username", "")
            password = data.get("password", "")
            if not isinstance(username, str) or not isinstance(password, str):
                self.send_json(400, {"ok": False, "error": "Enter a valid username and password."})
                return
            with db_connect() as conn:
                row = conn.execute("SELECT username, password_hash, salt FROM users WHERE username = ? COLLATE NOCASE",
                                   (username,)).fetchone()
            if not row or not verify_password(password, row["password_hash"], row["salt"]):
                self.send_json(401, {"ok": False, "error": "Incorrect username or password."})
                return
            actual_username = row["username"]
            try:
                result = tcp_request({"action": "join", "username": actual_username})
                if not result.get("ok"):
                    raise RuntimeError("Could not join chat")
            except OSError:
                self.send_json(503, {"ok": False, "error": "Chat server is unavailable. Restart the server."})
                return
            token = secrets.token_urlsafe(32)
            with auth_lock:
                auth_sessions[token] = {"username": actual_username, "created_at": time.time()}
            cookie = f"connectx_session={token}; Path=/; HttpOnly; SameSite=Strict"
            self.send_json(200, {"ok": True, "username": actual_username}, {"Set-Cookie": cookie})
            return

        if path == "/api/logout":
            current = self.current_user()
            if current:
                token, username = current
                with auth_lock:
                    auth_sessions.pop(token, None)
                try:
                    tcp_request({"action": "leave", "username": username})
                except OSError:
                    pass
            self.send_json(200, {"ok": True, "message": "Logged out."},
                           {"Set-Cookie": "connectx_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"})
            return

        current = self.current_user()
        if not current:
            self.send_json(401, {"ok": False, "error": "Please log in first."})
            return
        username = current[1]
        actions = {"/api/send": "send", "/api/poll": "poll"}
        if path not in actions:
            self.send_json(404, {"ok": False, "error": "Endpoint not found."})
            return
        payload = {"action": actions[path], "username": username}
        if path == "/api/send":
            payload["message"] = data.get("message", "")
        try:
            result = tcp_request(payload)
            self.send_json(200 if result.get("ok") else 400, result)
        except (OSError, RuntimeError, json.JSONDecodeError):
            self.send_json(503, {"ok": False, "error": "Could not reach the TCP chat server."})


def main():
    init_database()
    tcp_thread = threading.Thread(target=run_tcp_server, daemon=True)
    tcp_thread.start()
    time.sleep(0.2)
    httpd = ThreadingHTTPServer((HOST, HTTP_PORT), ConnectXHandler)
    print("=" * 58)
    print("                 ConnectX Web 2.0")
    print("       Authenticated Multi-Client TCP Chat")
    print("=" * 58)
    print(f"[HTTP] Web app + REST API: http://{HOST}:{HTTP_PORT}")
    print(f"[TCP]  Core socket server: {HOST}:{TCP_PORT}")
    print(f"[DB]   SQLite database: {DB_PATH.name}")
    print("Open the URL in multiple browser tabs to test multiple users.")
    print("Press Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[HTTP] Shutting down ConnectX...")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
