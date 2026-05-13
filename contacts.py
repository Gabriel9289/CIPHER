
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from database import get_db
from models import User, Contact
from auth import get_current_user, serialize_user

router = APIRouter(prefix="/contacts", tags=["Contacts"])

class UpdateNickname(BaseModel):
    nickname: Optional[str] = None

class AddContact(BaseModel):
    username: str
    nickname: Optional[str] = None


# --- Get my contacts ||||||||||||||-----

@router.get("/")
def get_contacts(
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    contacts = (
        db.query(Contact)
        .filter(Contact.owner_id == current_user.id)
        .order_by(Contact.created_at.asc())
        .all()
    )
    return [
        {
            **serialize_user(c.contact, show_online=True),
            "nickname": c.nickname,
        }
        for c in contacts
    ]


# --- Add contact ||||||||||||||---------

@router.post("/", status_code=201)
def add_contact(
    data:         AddContact,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    target = db.query(User).filter(User.username == data.username).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if target.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot add yourself")

    existing = db.query(Contact).filter(
        Contact.owner_id   == current_user.id,
        Contact.contact_id == target.id
    ).first()

    if existing:
        raise HTTPException(status_code=400, detail="Already in contacts")

    contact = Contact(
        owner_id   = current_user.id,
        contact_id = target.id,
        nickname   = data.nickname,
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)

    return {
        **serialize_user(target, show_online=True),
        "nickname": contact.nickname,
    }


# --- Remove contact ||||||||||||||------

@router.delete("/{username}", status_code=204)
def remove_contact(
    username:     str,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    target = db.query(User).filter(User.username == username).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    contact = db.query(Contact).filter(
        Contact.owner_id   == current_user.id,
        Contact.contact_id == target.id
    ).first()

    if not contact:
        raise HTTPException(status_code=404, detail="Not in your contacts")

    db.delete(contact)
    db.commit()


# --- Update nickname ||||||||||||||-----
@router.patch("/{username}")
def update_nickname(
    username:     str,
    data:         UpdateNickname,
    current_user: User    = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    target = db.query(User).filter(User.username == username).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    contact = db.query(Contact).filter(
        Contact.owner_id   == current_user.id,
        Contact.contact_id == target.id
    ).first()

    if not contact:
        raise HTTPException(status_code=404, detail="Not in your contacts")

    if data.nickname is not None:
        contact.nickname = data.nickname

    db.commit()

    return {
        **serialize_user(target, show_online=True),
        "nickname": contact.nickname,
    }