import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import current_app


logger = logging.getLogger(__name__)

PRINTFUL_API_URL = "https://api.printful.com"


class PrintfulError(Exception):
    pass

# internal or private function. not public underscore. naming convention
def _printful_request(method, path, payload=None):
    token = current_app.config.get("PRINTFUL_API_TOKEN")

    if not token:
        raise PrintfulError("PRINTFUL_API_TOKEN is not configured.")

    body = None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(
        f"{PRINTFUL_API_URL}{path}",
        data=body,
        headers=headers,
        method=method,
    )

    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        response_body = exc.read().decode("utf-8", errors="replace")
        if exc.code == 404:
            return None
        raise PrintfulError(
            f"Printful API returned HTTP {exc.code}: {response_body}"
        ) from exc
    except (URLError, TimeoutError) as exc:
        raise PrintfulError(f"Printful connection failed: {exc}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PrintfulError("Printful returned an invalid response.") from exc

    if not isinstance(result, dict) or result.get("code") not in (200, 201):
        raise PrintfulError(f"Unexpected Printful response: {result}")

    return result.get("result")


def build_printful_order_payload(order):
    """Build an order payload using only Printful-managed variants."""

    customer = order.customer
    if customer is None:
        raise PrintfulError(f"Order {order.id} has no customer.")

    printful_items = []

    for item in order.items:
        variant = item.product_variant

        if variant is None or not variant.is_external:
            continue

        if (variant.external_source or "").strip().lower() != "printful":
            continue

        if not variant.external_product_id:
            raise PrintfulError(
                f"Order item {item.id} has no Printful Sync Variant ID."
            )

        try:
            sync_variant_id = int(variant.external_product_id)
        except (TypeError, ValueError) as exc:
            raise PrintfulError(
                f"Invalid Printful Sync Variant ID on order item {item.id}."
            ) from exc

        if item.quantity <= 0:
            raise PrintfulError(
                f"Invalid quantity on order item {item.id}."
            )

        printful_items.append({
            "sync_variant_id": sync_variant_id,
            "quantity": item.quantity,
        })

    if not printful_items:
        return None

    if not order.shipping_address_1:
        raise PrintfulError("Order is missing its shipping address.")

    if not order.shipping_city:
        raise PrintfulError("Order is missing its shipping city.")

    if not order.shipping_country:
        raise PrintfulError("Order is missing its shipping country.")

    if not order.shipping_zip_code:
        raise PrintfulError("Order is missing its shipping ZIP/postal code.")

    recipient = {
        "name": customer.customer_name,
        "address1": order.shipping_address_1,
        "city": order.shipping_city,
        "country_code": order.shipping_country.upper(),
        "zip": order.shipping_zip_code,
    }

    if order.shipping_address_2:
        recipient["address2"] = order.shipping_address_2

    if order.shipping_state:
        recipient["state_code"] = order.shipping_state

    if customer.customer_email:
        recipient["email"] = customer.customer_email

    if customer.customer_phone:
        recipient["phone"] = customer.customer_phone

    return {
        "external_id": f"erp-order-{order.id}",
        "recipient": recipient,
        "items": printful_items,
    }


def get_existing_printful_order(order_id):
    external_id = f"erp-order-{order_id}"
    return _printful_request(
        "GET",
        f"/orders/@{external_id}",
    )


def submit_printful_order(order):
    """
    Submit a paid ERP order to Printful.

    Checks the deterministic external ID first to avoid ordinary
    duplicate submissions when retrying.
    """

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
