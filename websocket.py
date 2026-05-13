
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from jose import JWTError, jwt
from dotenv import load_dotenv
from collections import defaultdict
from database import SessionLocal
from models import User
from redis_client import set_online, set_offline
import os, json

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM  = os.getenv("ALGORITHM", "HS256")

router = APIRouter(tags=["WebSocket"])


# --- Connection Manager ||||||||||||||--

class ConnectionManager:
    def __init__(self):
        # { room_key: { user_id: WebSocket } }
        self.rooms: dict[str, dict[int, WebSocket]] = defaultdict(dict)
        # { user_id: set of room_keys } — track which rooms a user is in
        self.user_rooms: dict[int, set[str]] = defaultdict(set)

    async def connect(self, room: str, user_id: int, ws: WebSocket):
        await ws.accept()
        self.rooms[room][user_id]   = ws
        self.user_rooms[user_id].add(room)
        set_online(user_id)

    def disconnect(self, room: str, user_id: int):
        self.rooms[room].pop(user_id, None)
        self.user_rooms[user_id].discard(room)

        # If user has no more active rooms — mark offline
        if not self.user_rooms[user_id]:
            set_offline(user_id)
            del self.user_rooms[user_id]

        # Clean up empty rooms
        if not self.rooms[room]:
            del self.rooms[room]

    async def send_to_room(self, room: str, message: dict, exclude: int = None):
        """Send a message to everyone in a room except the excluded user."""
        disconnected = []
        for uid, ws in self.rooms.get(room, {}).items():
            if uid == exclude:
                continue
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                disconnected.append(uid)
        for uid in disconnected:
            self.disconnect(room, uid)

    async def send_to_user(self, user_id: int, message: dict):
        """Send to a specific user across all their rooms."""
        for room in self.user_rooms.get(user_id, set()):
            ws = self.rooms.get(room, {}).get(user_id)
            if ws:
                try:
                    await ws.send_text(json.dumps(message))
                except Exception:
                    pass

    def is_in_room(self, room: str, user_id: int) -> bool:
        return user_id in self.rooms.get(room, {})


# Global manager
manager = ConnectionManager()


# --- Token decoder ||||||||||||||-------

def decode_token(token: str, db: Session) -> User | None:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            return None
        return db.query(User).filter(User.id == int(user_id)).first()
    except JWTError:
        return None


# --- DM WebSocket ||||||||||||||--------
# Room key: "dm_{conversation_id}"

@router.websocket("/ws/dm/{conversation_id}")
async def dm_socket(ws: WebSocket, conversation_id: int, token: str):
    db   = SessionLocal()
    user = decode_token(token, db)

    if not user:
        await ws.close(code=4001)
        db.close()
        return

    room = f"dm_{conversation_id}"
    await manager.connect(room, user.id, ws)

    try:
        await ws.send_text(json.dumps({
            "type":    "connected",
            "room":    room,
            "message": f"Connected to conversation {conversation_id}"
        }))

        while True:
            data = await ws.receive_text()
            try:
                msg = json.loads(data)
                # Heartbeat — refresh online presence
                if msg.get("type") == "ping":
                    set_online(user.id)
                    await ws.send_text(json.dumps({"type": "pong"}))
            except Exception:
                pass

    except WebSocketDisconnect:
        manager.disconnect(room, user.id)
        db.close()


# --- Group WebSocket ||||||||||||||-----
# Room key: "group_{group_id}"

@router.websocket("/ws/group/{group_id}")
async def group_socket(ws: WebSocket, group_id: int, token: str):
    db   = SessionLocal()
    user = decode_token(token, db)

    if not user:
        await ws.close(code=4001)
        db.close()
        return

    room = f"group_{group_id}"
    await manager.connect(room, user.id, ws)

    try:
        await ws.send_text(json.dumps({
            "type":    "connected",
            "room":    room,
            "message": f"Connected to group {group_id}"
        }))

        while True:
            data = await ws.receive_text()
            try:
                msg = json.loads(data)
                if msg.get("type") == "ping":
                    set_online(user.id)
                    await ws.send_text(json.dumps({"type": "pong"}))
            except Exception:
                pass

    except WebSocketDisconnect:
        manager.disconnect(room, user.id)
        db.close()