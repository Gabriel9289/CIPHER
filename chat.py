
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from pydantic import BaseModel
from typing import Optional
import asyncio

from database import get_db
from models import User, Conversation, Message
from auth import get_current_user, serialize_user
from websocket import manager
from redis_client import is_online

router = APIRouter(tags=["Chat"])


# --- Serializers ||||||||||||||---------

def serialize_message(msg: Message, current_user_id: int) -> dict:
    return {
        "id":          msg.id,
        "body":        msg.body,
        "is_read":     msg.is_read,
        "from_me":     msg.sender_id == current_user_id,
        "created_at":  msg.created_at.isoformat(),
        "sender": {
            "id":           msg.sender.id,
            "username":     msg.sender.username,
            "display_name": msg.sender.display_name,
            "avatar_url":   msg.sender.avatar_url,
        }
    }

def serialize_conversation(conv: Conversation, current_user: User, db: Session) -> dict:
    # The "other" person in the conversation
    other = conv.user_b if conv.user_a_id == current_user.id else conv.user_a

    # Last message
    last_msg = conv.messages[-1] if conv.messages else None

    # Unread count — messages sent by other that current user hasn't read
    unread = db.query(Message).filter(
        Message.conversation_id == conv.id,
        Message.sender_id       == other.id,
        Message.is_read         == False
    ).count()

    return {
        "id":         conv.id,
        "other_user": {
            **serialize_user(other, show_online=True),
        },
        "last_message": {
            "body":       last_msg.body,
            "from_me":    last_msg.sender_id == current_user.id,
            "created_at": last_msg.created_at.isoformat(),
        } if last_msg else None,
        "unread_count": unread,
    }


# --- Get or create conversation ------------------

def get_or_create_conversation(
    current_user: User, other: User, db: Session
) -> Conversation:
    # Always store with smaller id as user_a to keep UniqueConstraint consistent
    a_id = min(current_user.id, other.id)
    b_id = max(current_user.id, other.id)

    conv = db.query(Conversation).filter(
        Conversation.user_a_id == a_id,
        Conversation.user_b_id == b_id
    ).first()

    if not conv:
        conv = Conversation(user_a_id=a_id, user_b_id=b_id)
        db.add(conv)
        db.commit()
        db.refresh(conv)

    return conv


# --- Schemas ||||||||||||||-------------

class SendMessage(BaseModel):
    body: str


# --- Routes ||||||||||||||--------------

@router.get("/conversations")
def get_conversations(
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    convs = db.query(Conversation).filter(
        or_(
            Conversation.user_a_id == current_user.id,
            Conversation.user_b_id == current_user.id
        )
    ).all()

    # Sort by last message time — newest first
    convs.sort(
        key=lambda c: c.messages[-1].created_at if c.messages else c.created_at,
        reverse=True
    )

    return [serialize_conversation(c, current_user, db) for c in convs]


@router.post("/conversations/{username}", status_code=201)
def start_conversation(
    username:     str,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    other = db.query(User).filter(User.username == username).first()
    if not other:
        raise HTTPException(status_code=404, detail="User not found")
    if other.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot chat with yourself")

    conv = get_or_create_conversation(current_user, other, db)
    return serialize_conversation(conv, current_user, db)


@router.get("/conversations/{conversation_id}/messages")
def get_messages(
    conversation_id: int,
    skip:            int     = 0,
    limit:           int     = 50,
    current_user:    User    = Depends(get_current_user),
    db:              Session = Depends(get_db)
):
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Make sure current user is part of this conversation
    if current_user.id not in [conv.user_a_id, conv.user_b_id]:
        raise HTTPException(status_code=403, detail="Not your conversation")

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    # Mark unread messages as read
    db.query(Message).filter(
        Message.conversation_id == conversation_id,
        Message.sender_id       != current_user.id,
        Message.is_read         == False
    ).update({"is_read": True})
    db.commit()

    return [serialize_message(m, current_user.id) for m in messages]


@router.post("/conversations/{conversation_id}/messages", status_code=201)
def send_message(
    conversation_id: int,
    data:            SendMessage,
    current_user:    User    = Depends(get_current_user),
    db:              Session = Depends(get_db)
):
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if current_user.id not in [conv.user_a_id, conv.user_b_id]:
        raise HTTPException(status_code=403, detail="Not your conversation")

    other_id = conv.user_b_id if conv.user_a_id == current_user.id \
               else conv.user_a_id

    if not data.body.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    msg = Message(
        conversation_id = conversation_id,
        sender_id       = current_user.id,
        receiver_id     = other_id,
        body            = data.body.strip(),
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    serialized = serialize_message(msg, current_user.id)

    # Push to WebSocket room — other person gets it instantly
    room = f"dm_{conversation_id}"
    asyncio.run(manager.send_to_room(room, {
        "type":    "new_message",
        "message": serialized,
    }, exclude=current_user.id))

    return serialized


@router.post("/conversations/{conversation_id}/read")
def mark_read(
    conversation_id: int,
    current_user:    User    = Depends(get_current_user),
    db:              Session = Depends(get_db)
):
    db.query(Message).filter(
        Message.conversation_id == conversation_id,
        Message.sender_id       != current_user.id,
        Message.is_read         == False
    ).update({"is_read": True})
    db.commit()

    # Notify sender that messages were read
    conv = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()
    if conv:
        sender_id = conv.user_b_id \
                    if conv.user_a_id == current_user.id \
                    else conv.user_a_id
        asyncio.run(manager.send_to_user(sender_id, {
            "type":            "messages_read",
            "conversation_id": conversation_id,
            "read_by":         current_user.username,
        }))

    return {"message": "Marked as read"}