# ConnectX Web 2.0

**Authenticated Multi-Client TCP Socket Chat Application**

ConnectX is a web-based chat application built to demonstrate Client-Server Architecture, TCP Socket Programming, HTTP/REST APIs, multi-client handling, and account authentication.

## Features

- User registration and login with username and password
- Password hashing using PBKDF2-HMAC-SHA256 with a unique random salt
- SQLite account database
- HttpOnly, SameSite session cookie (sessions are held in memory)
- Protected chat endpoints: users must log in before sending or receiving messages
- Multi-client TCP chat server and message broadcasting
- Online member list and periodic message polling
- Logout and session cleanup
- Responsive dark user interface

## Requirements

- Python 3.9 or newer
- A modern web browser
- No third-party Python packages required

## Run on Windows

1. Extract the ZIP file.
2. Open the `ConnectX_Web_2` folder in VS Code.
3. Open **Terminal → New Terminal**.
4. If the terminal is not already in the project folder, run:

   ```powershell
   cd ConnectX_Web_2
   ```

5. Start the application:

   ```powershell
   python server.py
   ```

6. Open this address in your browser: `http://127.0.0.1:8000`
7. Select **Create account**, register a username and password, then sign in.
8. Open the same URL in another browser tab, create or use a second account, and sign in to test multi-client messaging.

Keep the terminal open while using the application. Press `Ctrl+C` in the terminal to stop both servers.

## Ports and architecture

- `127.0.0.1:8000`: Python HTTP server and REST API
- `127.0.0.1:5001`: Core TCP socket server
- `connectx.db`: SQLite database created automatically on first run

Browser JavaScript uses `fetch()` to call the HTTP API. The API authenticates the user and forwards chat actions to the TCP server through a Python TCP socket connection. The TCP server distributes messages to active chat sessions. The browser retrieves queued messages through periodic HTTP polling.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Check HTTP and TCP server status |
| GET | `/api/me` | Check current authenticated session |
| POST | `/api/register` | Create an account |
| POST | `/api/login` | Verify credentials and start a chat session |
| POST | `/api/logout` | End the session |
| POST | `/api/send` | Send a message (login required) |
| POST | `/api/poll` | Receive messages and online members (login required) |

## Account rules

- Username: 3–20 characters, letters, numbers, and underscore only.
- Password: at least 8 characters.
- Passwords are never stored as plain text. A random salt and PBKDF2-HMAC-SHA256 are used to derive the stored password hash.

## Important limitations

This is an educational localhost prototype, not a production messaging service. It does not include HTTPS/TLS, end-to-end encryption, persistent chat history, password reset, email verification, or a production-grade rate-limiting system. Login sessions are stored in memory and are cleared when the server restarts. The demo binds to `127.0.0.1`, so it is intended for testing on one computer. LAN deployment would require deliberate host binding, firewall configuration, and security review.
