# stripe connect vendor
from sqlalchemy import Boolean, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db
from app.models.mixin import TimeStampModel


class Vendor(TimeStampModel):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(
        db.Integer, primary_key=True, autoincrement=True
    )

    name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    email: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )

    stripe_account_id: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )

    stripe_details_submitted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0")
    )

    stripe_charges_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0")
    )
    stripe_payouts_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("0")
    )
