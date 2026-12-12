# file: /backend/services/delivery.py
# descr: check if customer delivers to zip code. CustomerDeliveryZone model


from sqlalchemy import select

from app import db
from app.models import CustomerDeliveryZone


def customer_delivers_to_zip(
    customer_id: int,
    country_code: str,
    zip_code: str,
) -> bool:
    """Return whether a customer delivers to the given ZIP code."""
    statement = select(CustomerDeliveryZone.id).where(
        CustomerDeliveryZone.customer_id == customer_id,
	CustomerDeliveryZone.country_code == country_code,
        CustomerDeliveryZone.zip_code == zip_code,
    )

    return db.session.execute(statement).scalar_one_or_none() is not None
