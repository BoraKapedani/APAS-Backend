from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserMFA(Base):
    __tablename__ = "UserMFA"

    user_id: Mapped[int] = mapped_column(ForeignKey("Users.id"), primary_key=True, nullable=False)
    secret_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    pending_secret_encrypted: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_used_timecode: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    recovery_code_hashes: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    challenge_jti_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
