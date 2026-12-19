import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, and_, update

from app import create_app
from app.extensions import db
from app.models.orders import Order, OrderStatus
from app.services.printful.service import submit_printful_order



POLL_INTERVAL = 5
RETRY_DELAY = 60
STALE_PROCESSING_TIMEOUT = 300

logger = logging.getLogger(__name__)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def claim_order():
    now = utcnow()
    retry_cutoff = now - timedelta(seconds=RETRY_DELAY)
    stale_cutoff = now - timedelta(seconds=STALE_PROCESSING_TIMEOUT)

    eligible = or_(
        Order.fulfillment_status == "pending",
        and_(
            Order.fulfillment_status == "failed",
            Order.updated <= retry_cutoff,
        ),
        and_(
            Order.fulfillment_status == "processing",
            Order.updated <= stale_cutoff,
        ),
    )

    candidate = (
        db.session.query(Order.id)
        .filter(
            Order.status == OrderStatus.PAID,
            eligible,
        )
        .order_by(Order.created.asc())
        .first()
    )

    if candidate is None:
        return None

    result = db.session.execute(
        update(Order)
        .where(
            Order.id == candidate[0],
            Order.status == OrderStatus.PAID,
            eligible,
        )
        .values(
            fulfillment_status="processing",
            fulfillment_attempts=Order.fulfillment_attempts + 1,
            fulfillment_error=None,
            updated=now,
        )
    )

    db.session.commit()

    if result.rowcount != 1:
        return None

    db.session.expire_all()
    return candidate[0]


def process_order(order_id):
    order = db.session.get(Order, order_id)

    if order is None:
        return

    try:
        result = submit_printful_order(order)

        if result is None:
            order.fulfillment_status = "not_required"
        else:
            order.fulfillment_status = "submitted"
            order.printful_order_id = str(result.get("id", ""))

        order.fulfillment_error = None
        db.session.commit()

        logger.info("Fulfillment completed for order %s", order_id)

    except Exception as exc:
        db.session.rollback()

        order = db.session.get(Order, order_id)
        if order is None:
            return

        order.fulfillment_status = "failed"
        order.fulfillment_error = str(exc)[:1000]
        db.session.commit()

        logger.exception("Fulfillment failed for order %s", order_id)


def run_worker():
    app = create_app("production")

    with app.app_context():
        logger.info("Printful fulfillment worker started.")

        while True:
            try:
                order_id = claim_order()

                if order_id is not None:
                    process_order(order_id)
                else:
                    time.sleep(POLL_INTERVAL)

            except Exception:
                db.session.rollback()
                logger.exception("Fulfillment worker iteration failed.")
                time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_worker()
