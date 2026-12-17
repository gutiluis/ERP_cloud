import logging

from .client import _printful_request, get_existing_printful_order
from .order_builder import build_printful_order_payload


logger = logging.getLogger(__name__)


def submit_printful_order(order):
    payload = build_printful_order_payload(order)

    if payload is None:
        return None

    existing = get_existing_printful_order(order.id)

    if existing is not None:
        logger.info(
            "Printful order already exists for ERP order %s.",
            order.id,
        )
        return existing

    return _printful_request(
        "POST",
        "/orders?confirm=1",
        payload,
    )
