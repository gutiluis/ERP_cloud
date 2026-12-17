from .client import PrintfulError


class PrintfulOrderBuilder:

    def __init__(self, order):
        self.order = order

    def build(self):
        order = self.order
        customer = order.customer

        if customer is None:
            raise PrintfulError(
                f"Order {order.id} has no customer."
            )

        external_items = [
            item for item in order.items
            if item.product_variant is not None
            and item.product_variant.is_external
        ]

        printful_source_items = [
            item for item in external_items
            if (item.product_variant.external_source or "").strip().lower()
            == "printful"
        ]

        if not printful_source_items:
            return None

        for item in external_items:
            source_name = (
                item.product_variant.external_source or ""
            ).strip().lower()

            if source_name != "printful":
                raise PrintfulError(
                    f"Order {order.id} contains an unsupported "
                    f"external provider: {source_name or 'unspecified'}."
                )

        printful_items = []

        for item in printful_source_items:
            variant = item.product_variant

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

            if sync_variant_id <= 0:
                raise PrintfulError(
                    f"Invalid Printful Sync Variant ID on order item {item.id}."
                )

            if item.quantity <= 0:
                raise PrintfulError(
                    f"Invalid quantity on order item {item.id}."
                )

            printful_items.append({
                "sync_variant_id": sync_variant_id,
                "quantity": item.quantity,
            })

        if not order.shipping_address_1:
            raise PrintfulError("Order is missing its shipping address.")

        if not order.shipping_city:
            raise PrintfulError("Order is missing its shipping city.")

        if not order.shipping_country:
            raise PrintfulError("Order is missing its shipping country.")

        if not order.shipping_zip_code:
            raise PrintfulError(
                "Order is missing its shipping ZIP/postal code."
            )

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


def build_printful_order_payload(order):
    """Build an order payload using only Printful-managed variants."""
    return PrintfulOrderBuilder(order).build()
