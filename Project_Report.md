# ConnectX Web 2.0: Authenticated Multi-Client TCP Socket Chat Application

## 1. Introduction

ConnectX Web 2.0 is a web-based multi-client chat application developed to demonstrate practical networking concepts through Python TCP Socket Programming. Unlike the initial display-name-only prototype, this version includes user registration and password-based login. Authenticated users can join a shared chat room and exchange messages through a central TCP server.

## 2. Objectives

- Implement a Client-Server communication model.
- Create a TCP socket server using Python.
- Support multiple connected chat clients.
- Add account registration and username/password authentication.
- Store account records in SQLite and protect passwords with salted password hashing.
- Integrate a browser frontend with a Python backend through REST API endpoints.
- Demonstrate message transmission, broadcasting, ports, and polling.

## 3. Technologies Used

- Frontend: HTML5, CSS3, JavaScript
- Backend: Python standard library
- Networking: IPv4 loopback, TCP sockets, HTTP, REST API
- Database: SQLite
- Password security: PBKDF2-HMAC-SHA256 with random salt

## 4. System Architecture

The application has three logical parts:

1. **Browser frontend:** `index.html`, `style.css`, and `app.js` provide registration, login, and chat UI.
2. **HTTP server and REST API:** runs on `127.0.0.1:8000`. It serves frontend files, validates credentials, manages browser sessions, and protects chat endpoints.
3. **Core TCP socket server:** runs on `127.0.0.1:5001`. It receives chat actions from the API gateway, manages active chat sessions, and distributes messages.

The browser cannot directly use Python's raw TCP socket API. Therefore, JavaScript sends HTTP requests using `fetch()`. The Python API gateway then opens a TCP socket connection to the core chat server.

## 5. Authentication and Database

Users register with a username and password. Usernames must be 3–20 characters and may contain letters, numbers, and underscores. Passwords must contain at least 8 characters.

The application does not store plaintext passwords. It generates a unique random salt and derives a password hash using PBKDF2-HMAC-SHA256. During login, the submitted password is hashed with the stored salt and compared using a constant-time comparison. Account records are stored in `connectx.db`.

After successful login, the server creates an unpredictable session token and sends it in an HttpOnly, SameSite cookie. Chat API endpoints require a valid session. Logout invalidates the session and removes the user from the active chat room.

## 6. Socket Programming Concepts

The core TCP server uses the following socket operations:

- `socket()` creates an IPv4 TCP socket.
- `setsockopt()` enables address reuse for easier server restarts.
- `bind()` associates the server socket with `127.0.0.1:5001`.
- `listen()` marks the socket as a listening socket.
- `accept()` accepts incoming TCP connections.
- `create_connection()` is used by the HTTP API gateway to connect to the TCP server.
- `sendall()` transmits JSON-encoded bytes.
- `close()` releases a connection.

TCP provides a reliable, ordered byte stream. The operating system manages the TCP connection establishment process, including the three-way handshake.

## 7. Message Communication Flow

1. A user creates an account through the registration form.
2. The browser sends the registration data to `POST /api/register`.
3. The Python backend validates the input, hashes the password, and stores the account in SQLite.
4. The user signs in through `POST /api/login`.
5. The backend verifies the password hash, asks the TCP server to join the user, and creates an authenticated browser session.
6. When the user sends a message, JavaScript calls `POST /api/send`.
7. The API verifies the session and forwards the message to the TCP server.
8. The TCP server places the message in the queues of active chat sessions.
9. Browsers periodically call `POST /api/poll` to retrieve queued messages and the online member list.
10. On logout, the HTTP session is invalidated and the TCP chat session is removed.

## 8. API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Checks HTTP and TCP server availability |
| GET | `/api/me` | Returns the current authenticated user |
| POST | `/api/register` | Registers a new user |
| POST | `/api/login` | Authenticates a user |
| POST | `/api/logout` | Ends the current session |
| POST | `/api/send` | Sends a chat message |
| POST | `/api/poll` | Retrieves messages and online members |

## 9. Important Networking Concepts Demonstrated

- Client-Server Architecture
- IPv4 loopback address (`127.0.0.1`)
- Port numbers and service separation
- TCP transport protocol
- Socket creation, binding, listening, accepting, connecting, and sending
- HTTP request/response and REST API integration
- Multi-client connection handling using threads
- Message broadcasting and client polling

## 10. Testing Plan

1. Start the application with `python server.py`.
2. Open `http://127.0.0.1:8000`.
3. Register two distinct user accounts.
4. Sign in as the first user in one browser tab.
5. Sign in as the second user in another browser tab.
6. Confirm that both users appear in the online member list.
7. Send a message from one user and verify that it appears in the other user's chat.
8. Log out one user and verify that the active member count changes.
9. Try opening the protected chat API without logging in; it should reject the request.

## 11. Limitations

- The current version is configured for localhost demonstration.
- Chat messages are held in memory and are not persisted in the database.
- Authentication sessions are stored in memory and are cleared when the server restarts.
- The application does not implement HTTPS/TLS or end-to-end encryption.
- It does not include email verification, password reset, or advanced rate limiting.
- Browser clients use periodic HTTP polling rather than WebSockets.

## 12. Future Scope

- Support controlled Local Area Network deployment.
- Add persistent chat history and conversation rooms.
- Add profile management and password reset.
- Add TLS, stronger deployment security, and rate limiting.
- Add file sharing, group rooms, and WebSocket-based updates.

## 13. Conclusion

ConnectX Web 2.0 demonstrates how a browser-based application can use a Python REST API as a gateway to a TCP socket server. It combines account authentication, SQLite storage, multi-client message distribution, and practical networking concepts in a single educational project.
