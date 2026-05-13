
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
import asyncio

from database import get_db
from models import User, GroupChat, GroupMember, GroupMessage
from auth import get_current_user, serialize_user
from websocket import manager

router = APIRouter(prefix="/groups", tags=["Groups"])


# --- Schemas ||||||||||||||-------------

class CreateGroup(BaseModel):
    name:        str
    description: Optional[str] = None
    usernames:   Optional[List[str]]    = []

class SendGroupMessage(BaseModel):
    body: str

class AddMember(BaseModel):
    username: str


# --- Serializers ||||||||||||||---------

def serialize_group_message(msg: GroupMessage) -> dict:
    return {
        "id":         msg.id,
        "body":       msg.body,
        "created_at": msg.created_at.isoformat(),
        "sender": {
            "id":           msg.sender.id,
            "username":     msg.sender.username,
            "display_name": msg.sender.display_name,
            "avatar_url":   msg.sender.avatar_url,
        }
    }

def serialize_group(group: GroupChat, current_user_id: int) -> dict:
    last_msg = group.messages[-1] if group.messages else None
    member_ids = [m.user_id for m in group.members]
    is_admin   = any(
        m.user_id == current_user_id and m.is_admin
        for m in group.members
    )

    return {
        "id":           group.id,
        "name":         group.name,
        "description":  group.description,
        "avatar_url":   group.avatar_url,
        "member_count": len(group.members),
        "is_admin":     is_admin,
        "last_message": {
            "body":       last_msg.body,
            "sender":     last_msg.sender.username,
            "created_at": last_msg.created_at.isoformat(),
        } if last_msg else None,
    }


# --- Routes ||||||||||||||--------------

@router.post("/", status_code=201)
def create_group(
    data:         CreateGroup,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    if not data.name.strip():
        raise HTTPException(status_code=400, detail="Group name required")

    group = GroupChat(
        name        = data.name.strip(),
        description = data.description,
        created_by  = current_user.id,
    )
    db.add(group)
    db.commit()
    db.refresh(group)

    # Add creator as admin
    db.add(GroupMember(
        group_id = group.id,
        user_id  = current_user.id,
        is_admin = True
    ))

    # Add initial members
    for username in data.usernames:
        user = db.query(User).filter(User.username == username).first()
        if user and user.id != current_user.id:
            db.add(GroupMember(
                group_id = group.id,
                user_id  = user.id,
                is_admin = False
            ))

    db.commit()
    db.refresh(group)
    return serialize_group(group, current_user.id)


@router.get("/")
def my_groups(
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    memberships = db.query(GroupMember).filter(
        GroupMember.user_id == current_user.id
    ).all()

    groups = [m.group for m in memberships]
    groups.sort(
        key=lambda g: g.messages[-1].created_at if g.messages else g.created_at,
        reverse=True
    )
    return [serialize_group(g, current_user.id) for g in groups]


@router.get("/{group_id}")
def get_group(
    group_id:     int,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    group = db.query(GroupChat).filter(GroupChat.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member_ids = [m.user_id for m in group.members]
    if current_user.id not in member_ids:
        raise HTTPException(status_code=403, detail="Not a member")

    return {
        **serialize_group(group, current_user.id),
        "members": [
            {
                **serialize_user(m.user, show_online=True),
                "is_admin": m.is_admin,
            }
            for m in group.members
        ]
    }


@router.get("/{group_id}/messages")
def get_group_messages(
    group_id:     int,
    skip:         int     = 0,
    limit:        int     = 50,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    group = db.query(GroupChat).filter(GroupChat.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member_ids = [m.user_id for m in group.members]
    if current_user.id not in member_ids:
        raise HTTPException(status_code=403, detail="Not a member")

    messages = (
        db.query(GroupMessage)
        .filter(GroupMessage.group_id == group_id)
        .order_by(GroupMessage.created_at.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [serialize_group_message(m) for m in messages]


@router.post("/{group_id}/messages", status_code=201)
def send_group_message(
    group_id:     int,
    data:         SendGroupMessage,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    group = db.query(GroupChat).filter(GroupChat.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    member_ids = [m.user_id for m in group.members]
    if current_user.id not in member_ids:
        raise HTTPException(status_code=403, detail="Not a member")

    if not data.body.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    msg = GroupMessage(
        group_id  = group_id,
        sender_id = current_user.id,
        body      = data.body.strip(),
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    serialized = serialize_group_message(msg)

    # Push to everyone in the group room
    room = f"group_{group_id}"
    asyncio.run(manager.send_to_room(room, {
        "type":    "new_group_message",
        "message": serialized,
    }, exclude=current_user.id))

    return serialized


@router.post("/{group_id}/members")
def add_member(
    group_id:     int,
    data:         AddMember,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    group = db.query(GroupChat).filter(GroupChat.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    # Only admins can add members
    membership = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id  == current_user.id,
        GroupMember.is_admin == True
    ).first()
    if not membership:
        raise HTTPException(status_code=403, detail="Only admins can add members")

    target = db.query(User).filter(User.username == data.username).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    existing = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id  == target.id
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Already a member")

    db.add(GroupMember(group_id=group_id, user_id=target.id, is_admin=False))
    db.commit()

    return {"message": f"{target.username} added to group"}


@router.delete("/{group_id}/members/{username}", status_code=204)
def remove_member(
    group_id:     int,
    username:     str,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    group = db.query(GroupChat).filter(GroupChat.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    is_admin = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id  == current_user.id,
        GroupMember.is_admin == True
    ).first()

    target = db.query(User).filter(User.username == username).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    # Allow self-removal or admin removal
    if target.id != current_user.id and not is_admin:
        raise HTTPException(status_code=403, detail="Only admins can remove members")

    membership = db.query(GroupMember).filter(
        GroupMember.group_id == group_id,
        GroupMember.user_id  == target.id
    ).first()
    if not membership:
        raise HTTPException(status_code=404, detail="Not a member")

    db.delete(membership)
    db.commit()


@router.delete("/{group_id}", status_code=204)
def delete_group(
    group_id:     int,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    group = db.query(GroupChat).filter(GroupChat.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    if group.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only the creator can delete the group")

    db.delete(group)
    db.commit()