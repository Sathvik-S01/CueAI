import hashlib
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import NullPool


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def home():
    local = Path(os.environ.get("LOCALAPPDATA",Path.home()/".local"/"share"))
    path = Path(os.environ.get("CUEAI_HOME",local/"CueAI")).resolve()
    path.mkdir(exist_ok=True, parents=True)
    return path


def engine_for(name):
    engine = create_engine("sqlite:///" + str(home() / name),poolclass=NullPool,connect_args={"timeout":15})
    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    return engine


class Directory(DeclarativeBase):
    pass


class Account(Directory):
    __tablename__ = "accounts"
    username: Mapped[str] = mapped_column(String(80),primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(180))
    role: Mapped[str] = mapped_column(String(20))
    group_name: Mapped[str] = mapped_column(String(80))
    failed: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime|None] = mapped_column(DateTime)


class Ticket(Directory):
    __tablename__ = "sessions"
    digest: Mapped[str] = mapped_column(String(64),primary_key=True)
    username: Mapped[str] = mapped_column(String(80))
    demo: Mapped[bool] = mapped_column(Boolean)
    expires: Mapped[datetime] = mapped_column(DateTime,index=True)


class Settings(DeclarativeBase):
    pass


class Preferences(Settings):
    __tablename__ = "preferences"
    username: Mapped[str] = mapped_column(String(80),primary_key=True)
    threshold_hours: Mapped[float] = mapped_column(Float,default=4)
    reminders: Mapped[bool] = mapped_column(Boolean,default=True)
    shift_start: Mapped[datetime|None] = mapped_column(DateTime)
    previous_shift: Mapped[datetime|None] = mapped_column(DateTime)


class ImportBatch(Settings):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(Integer,primary_key=True)
    digest: Mapped[str] = mapped_column(String(64),unique=True)
    reviewer: Mapped[str] = mapped_column(String(80))
    records: Mapped[str] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(default=False)
    created: Mapped[datetime] = mapped_column(default=now)
    completed: Mapped[datetime|None] = mapped_column(DateTime)
    case_count: Mapped[int] = mapped_column(default=0)
    added: Mapped[int] = mapped_column(default=0)


def pw_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384,r=8,p=1)
    return salt + ":" + digest.hex()
