"""
Database models for the AccessBank Support Case system.
Uses SQLAlchemy with SQLite.
"""

from datetime import datetime
from sqlalchemy import (
    create_engine, Column, Integer, String, Text,
    DateTime, ForeignKey
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from config import DATABASE_URL

Base = declarative_base()
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Case(Base):
    """A support case created when a customer reports an issue."""
    __tablename__ = "cases"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String(20), unique=True, nullable=False, index=True)
    department = Column(String(60), nullable=False)
    status = Column(String(20), default="Open", nullable=False)
    customer_name = Column(String(100))
    phone = Column(String(30))
    card_last4 = Column(String(4))
    transaction_amount = Column(String(50))
    transaction_date = Column(String(50))
    issue_summary = Column(String(200))
    issue_description = Column(Text)
    email_message_id = Column(String(200))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    messages = relationship("Message", back_populates="case", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "case_id": self.case_id,
            "department": self.department,
            "status": self.status,
            "customer_name": self.customer_name,
            "phone": self.phone,
            "card_last4": self.card_last4,
            "transaction_amount": self.transaction_amount,
            "transaction_date": self.transaction_date,
            "issue_summary": self.issue_summary,
            "issue_description": self.issue_description,
            "email_sent": bool(self.email_message_id),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Message(Base):
    """Individual messages in a support conversation."""
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String(20), ForeignKey("cases.case_id"), nullable=False)
    role = Column(String(10), nullable=False)   # 'user' or 'assistant'
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    case = relationship("Case", back_populates="messages")


def init_db():
    """Create all tables if they don't exist."""
    Base.metadata.create_all(bind=engine)
    print("[OK] Database initialized.")


def get_db():
    """Get a database session (use as context manager)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def generate_case_id(db) -> str:
    """Generate a unique case ID like AB-2026-00042."""
    from config import CASE_ID_PREFIX, CASE_ID_YEAR
    count = db.query(Case).count() + 1
    return f"{CASE_ID_PREFIX}-{CASE_ID_YEAR}-{count:05d}"
