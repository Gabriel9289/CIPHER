
from sqlalchemy import (
    Column, Integer, String, Text, Boolean,
    ForeignKey, DateTime, UniqueConstraint
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base


# --- User ||||||||||||||----------------

class User(Base):
    __tablename__ = "users"

    id              = Column(Integer, primary_key=True, index=True)
    username        = Column(String(50),  unique=True, nullable=False, index=True)
    email           = Column(String(255), unique=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    display_name    = Column(String(100), nullable=True)
    bio             = Column(Text,        nullable=True)
    avatar_url      = Column(String(500), nullable=True)
    phone           = Column(String(20),  nullable=True)
    is_active       = Column(Boolean, default=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())

    # Direct message relationships
    sent_messages = relationship(
        "Message", foreign_keys="Message.sender_id",
        back_populates="sender", cascade="all, delete-orphan"
    )
    recv_messages = relationship(
        "Message", foreign_keys="Message.receiver_id",
        back_populates="receiver"
    )

    # Group relationships
    group_memberships = relationship(
        "GroupMember", back_populates="user",
        cascade="all, delete-orphan"
    )
    group_messages = relationship(
        "GroupMessage", back_populates="sender",
        cascade="all, delete-orphan"
    )

    # Contacts
    contacts = relationship(
        "Contact", foreign_keys="Contact.owner_id",
        back_populates="owner", cascade="all, delete-orphan"
    )


# --- Conversation ||||||||||||||--------
# Represents a unique 1-on-1 chat between two users.
# We enforce uniqueness so there's only ever one conversation per pair.

class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("user_a_id", "user_b_id", name="unique_conversation"),
    )

    id         = Column(Integer, primary_key=True, index=True)
    user_a_id  = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    user_b_id  = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user_a   = relationship("User", foreign_keys=[user_a_id])
    user_b   = relationship("User", foreign_keys=[user_b_id])
    messages = relationship(
        "Message", back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at"
    )


# --- Message ||||||||||||||-------------

class Message(Base):
    __tablename__ = "messages"

    id              = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    sender_id       = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    receiver_id     = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body            = Column(Text, nullable=False)
    is_read         = Column(Boolean, default=False)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())

    conversation = relationship("Conversation", back_populates="messages")
    sender       = relationship("User", foreign_keys=[sender_id], back_populates="sent_messages")
    receiver     = relationship("User", foreign_keys=[receiver_id], back_populates="recv_messages")


# --- GroupChat ||||||||||||||-----------

class GroupChat(Base):
    __tablename__ = "group_chats"

    id          = Column(Integer, primary_key=True, index=True)
    name        = Column(String(100), nullable=False)
    description = Column(Text,        nullable=True)
    avatar_url  = Column(String(500), nullable=True)
    created_by  = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())

    members  = relationship("GroupMember",  back_populates="group", cascade="all, delete-orphan")
    messages = relationship("GroupMessage", back_populates="group", cascade="all, delete-orphan",
                            order_by="GroupMessage.created_at")


# --- GroupMember ||||||||||||||---------

class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="unique_group_member"),
    )

    id         = Column(Integer, primary_key=True, index=True)
    group_id   = Column(Integer, ForeignKey("group_chats.id", ondelete="CASCADE"), nullable=False)
    user_id    = Column(Integer, ForeignKey("users.id",       ondelete="CASCADE"), nullable=False)
    is_admin   = Column(Boolean, default=False)
    joined_at  = Column(DateTime(timezone=True), server_default=func.now())

    group = relationship("GroupChat", back_populates="members")
    user  = relationship("User",      back_populates="group_memberships")


# --- GroupMessage ||||||||||||||--------

class GroupMessage(Base):
    __tablename__ = "group_messages"

    id         = Column(Integer, primary_key=True, index=True)
    group_id   = Column(Integer, ForeignKey("group_chats.id", ondelete="CASCADE"), nullable=False)
    sender_id  = Column(Integer, ForeignKey("users.id",       ondelete="CASCADE"), nullable=False)
    body       = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    group  = relationship("GroupChat", back_populates="messages")
    sender = relationship("User",      back_populates="group_messages")


# --- Contact ||||||||||||||-------------
# A user's saved contacts — like a phonebook inside the app.

class Contact(Base):
    __tablename__ = "contacts"
    __table_args__ = (
        UniqueConstraint("owner_id", "contact_id", name="unique_contact"),
    )

    id         = Column(Integer, primary_key=True, index=True)
    owner_id   = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    contact_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    nickname   = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    owner   = relationship("User", foreign_keys=[owner_id], back_populates="contacts")
    contact = relationship("User", foreign_keys=[contact_id])