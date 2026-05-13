# Cipher 🔐

A full-stack WhatsApp-inspired real-time messaging app built with FastAPI, PostgreSQL and Redis.

![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi)
![WebSockets](https://img.shields.io/badge/WebSockets-realtime-8b5cf6)
![Redis](https://img.shields.io/badge/Redis-7.0-dc2626?logo=redis)

## Features

- JWT authentication with HTTPBearer
- 1-on-1 direct messaging
- Group chats with admin roles
- Real-time messages via WebSocket rooms
- Online presence — Redis keys with TTL, heartbeat refresh
- Read receipts — ✓✓ turns blue when read
- Conversations sorted by last message
- Unread message count per conversation
- Contact list with nicknames
- User search by username
- Message history with pagination
- Add / remove group members (admin only)
- Dark / light mode toggle

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy ORM |
| Database | PostgreSQL |
| Real-time | WebSockets (FastAPI native) |
| Presence | Redis — TTL-based online status |
| Auth | JWT, bcrypt |
| Frontend | HTML5, CSS3, Vanilla JavaScript |

## Project Structure

```
cipher/
├── main.py
├── database.py
├── models.py         # 7 models
├── auth.py           # Register, login, JWT, user search
├── contacts.py       # Contact list with nicknames
├── chat.py           # Conversations, messages, read receipts
├── groups.py         # Group chats, members, messages
├── websocket.py      # ConnectionManager with rooms, presence
├── redis_client.py   # Online/offline TTL helpers
└── frontend/
    ├── index.html    # Full WhatsApp Web-style SPA
    └── login.html
```

## How WebSocket Rooms Work

Each conversation and group gets its own room key (`dm_1`, `group_5`).
Messages are pushed only to sockets in that room — nobody else receives them.
Online presence is tracked via Redis keys that expire every 35 seconds unless refreshed by a heartbeat ping.

## API Highlights

- `WS /ws/dm/{conversation_id}?token=` — DM real-time room
- `WS /ws/group/{group_id}?token=` — Group real-time room
- `POST /conversations/{username}` — Start or get existing conversation
- `POST /conversations/{id}/read` — Mark read + push receipt to sender

## Getting Started

```bash
git clone https://github.com/Gabriel9289/cipher.git
cd cipher/backend
python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# CREATE DATABASE cipher; in PostgreSQL
# Ensure Redis is running: redis-cli ping
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/app/login.html`

## Database Models

`User` · `Conversation` · `Message` · `GroupChat` · `GroupMember` · `GroupMessage` · `Contact`

## Author

**Gabriel** — Pretoria, South Africa
[GitHub](https://github.com/Gabriel9289)