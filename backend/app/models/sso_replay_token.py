from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.mixin import TimeStampModel


class SSOReplayToken(TimeStampModel):
    __tablename__ = "sso_replay_tokens"
    # unique id from the signed sso token. when erp accepts a token it inserts that id
    jti: Mapped[str] = mapped_column(String(64), primary_key=True)

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    consumed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
