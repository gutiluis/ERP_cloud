import json
import logging

from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import current_app


logger = logging.getLogger(__name__)

PRINTFUL_API_URL = "https://api.printful.com"


class PrintfulError(Exception):
    pass


def _printful_request(method, path, payload=None, allow_not_found=False):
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

        if exc.code == 404 and allow_not_found:
            return None

        raise PrintfulError(
            f"Printful API returned HTTP {exc.code}: {response_body}"
        ) from exc

    except (URLError, TimeoutError) as exc:
        raise PrintfulError(
            f"Printful connection failed: {exc}"
        ) from exc

    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PrintfulError(
            "Printful returned an invalid response."
        ) from exc

    if not isinstance(result, dict) or result.get("code") not in (200, 201):
        raise PrintfulError(f"Unexpected Printful response: {result}")

    return result.get("result")


def get_existing_printful_order(order_id):
    external_id = f"erp-order-{order_id}"

    return _printful_request(
        "GET",
        f"/orders/@{external_id}",
        allow_not_found=True,
    )

def get_sync_variant_catalog_id(sync_variant_id):
    result = _printful_request(
        "GET",
        f"/sync/variant/{sync_variant_id}",
    )

    sync_variant = (result or {}).get("sync_variant")
    if not sync_variant:
        raise PrintfulError(
            f"Printful Sync Variant {sync_variant_id} was not found."
        )

    try:
        variant_id = int(sync_variant["variant_id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PrintfulError(
            "Printful Sync Variant has no valid catalog variant ID."
        ) from exc

    if variant_id <= 0:
        raise PrintfulError("Invalid Printful catalog variant ID.")

    return variant_id


def get_shipping_rates(recipient, items):
    return _printful_request(
        "POST",
        "/shipping/rates",
        {
            "recipient": recipient,
            "items": items,
        },
    )
