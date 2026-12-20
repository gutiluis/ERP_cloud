import logging
import time

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, update

from app import create_app
from app.extensions import db
from app.models.fulfillment import Fulfillment, FulfillmentStatus
from app.models.orders import Order, OrderStatus


POLL_INTERVAL = 5
RETRY_DELAY = 60
STALE_PROCESSING_TIMEOUT = 300

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def claim_fulfillment():
    now = utcnow()
    stale_cutoff = now - timedelta(seconds=STALE_PROCESSING_TIMEOUT)

    eligible = or_(
        Fulfillment.status == FulfillmentStatus.PENDING,
        and_(
            Fulfillment.status == FulfillmentStatus.FAILED,
            Fulfillment.next_retry_at.is_not(None),
            Fulfillment.next_retry_at <= now,
        ),
        and_(
            Fulfillment.status == FulfillmentStatus.PROCESSING,
            Fulfillment.updated <= stale_cutoff,
        ),
    )

    candidate = (
        db.session.query(Fulfillment.id)
        .join(Order, Fulfillment.order_id == Order.id)
        .filter(
            Order.status == OrderStatus.PAID,
            eligible,
        )
        .order_by(Fulfillment.created.asc())
        .first()
    )

    if candidate is None:
        return None

    fulfillment_id = candidate[0]

    result = db.session.execute(
        update(Fulfillment)
        .where(
            Fulfillment.id == fulfillment_id,
            eligible,
        )
        .values(
            status=FulfillmentStatus.PROCESSING,
            attempt_count=Fulfillment.attempt_count + 1,
            last_error=None,
            next_retry_at=None,
            updated=now,
        )
    )

    db.session.commit()

    if result.rowcount != 1:
        return None

    return fulfillment_id


def process_fulfillment(fulfillment_id):
    fulfillment = db.session.get(Fulfillment, fulfillment_id)

    if fulfillment is None:
        logger.error("Fulfillment %s was not found.", fulfillment_id)
        return

    fulfillment.status = FulfillmenStatus.ON_HOLD
    fulfillment.last_error = "Vendor fulfillment integration is not configured."
    fulfillment.next_retry_at = None

    db.session.commit()
    logger.warning(
        "Vendor fulfillment %s is on hold until integration is configured.",
        fulfillment_id,
    )

def run_worker():
    app = create_app("production")

    with app.app_context():
        logger.info("Fulfillment worker started.")

        while True:
            try:
                fulfillment_id = claim_fulfillment()

                if fulfillment_id is None:
                    time.sleep(POLL_INTERVAL)
                    continue

                logger.info(
                    "Processing fulfillment %s.",
                    fulfillment_id,
                )

                process_fulfillment(fulfillment_id)

            except Exception:
                db.session.rollback()
                logger.exception("Fulfillment worker encountered an error.")
                time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    run_worker()
