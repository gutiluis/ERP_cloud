from app import db
from app.models.orders import Order, OrderStatus
from app.models.invoice import Invoice, InvoiceItem, InvoiceStatus
from uuid import uuid4
from app.models.payments import Payment
from app.models.fulfillment import(
    Fulfillment,
    FulfillmentItem,
    FulfillmentStatus,
)


def create_fulfillment_jobs(order):
    existing = db.session.execute(
        db.select(Fulfillment.id)
        .where(Fulfillment.order_id == order.id)
        .limit(1)
    ).scalar_one_or_none()

    if existing is not None:
        return

    order_items = [
        item
        for item in order.items
        if item.product_variant is not None and item.product_variant.is_external
    ]
    if not order_items:
        return
    fulfillment = Fulfillment(
        order_id=order.id,
        provider="vendor",
        idempotency_key=f"erp-vendor-{uuid4().hex}",
        status=FulfillmentStatus.PENDING,
    )
    db.session.add(fulfillment)
    db.session.flush()
    for order_item in order_items:
        fulfillment.items.append(
            FulfillmentItem(
                order_item_id=order_item.id,
                quantity=order_item.quantity,
            )
        )


def finalize_paid_order(
    order_id: int,
    stripe_session_id: str,
    payment_intent: str,
    currency: str,
) -> Order:
    """
    Finalize a Stripe-paid order exactly once.

    Creates the invoice and payment record, marks the order paid,
    and preserves its existing fulfillment status.
    """

    if not payment_intent:
        raise ValueError("Stripe payment intent is required")
    if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
        raise ValueError("A valid three-letter Stripe currency is required")
    currency = currency.lower().upper()

    try:
        order = db.session.execute(
            db.select(Order)
            .where(Order.id == order_id)
            .with_for_update()
        ).scalar_one_or_none()

        if order is None:
            raise ValueError(f"Order {order_id} not found")

        if order.stripe_session_id != stripe_session_id:
            raise ValueError("Stripe session does not match order")

        if (
            order.stripe_payment_intent_id
            and order.stripe_payment_intent_id != payment_intent
        ):
            raise ValueError("Payment intent does not match order")

        invoice = db.session.execute(
            db.select(Invoice).where(Invoice.order_id == order.id)
        ).scalar_one_or_none()

        if invoice is None:
            invoice = Invoice(
                invoice_id=f"INV-{order.id}",
                order_id=order.id,
                customer_id=order.customer_id,
                status=InvoiceStatus.PAID,
                total_amount=order.total_amount,
                currency=currency.upper(),
            )
            db.session.add(invoice)
            db.session.flush()

            for order_item in order.items:
                invoice.items.append(
                    InvoiceItem(
                        product_id=order_item.product_id,
                        quantity=order_item.quantity,
                        unit_price=order_item.unit_price,
                    )
                )

        else:
            invoice.status = InvoiceStatus.PAID

        # payment lookup and creaction to protect both unique paymen identifiers and reject conflicting paymentintent instead of letting the db fail unexpectedly
        payment = db.session.execute(
            db.select(Payment).where(
                Payment.payment_reference == payment_intent
            )
        ).scalar_one_or_none()

        if payment is None:
            existing_order_payment = db.session.execute(
                db.select(Payment).where(
                    Payment.public_payment_id == f"PAY-{order.id}"
                )
            ).scalar_one_or_none()
            if existing_order_payment is not None:
                raise ValueError(
                    "Order already has a payment with a different reference"
                )

            payment = Payment(
                public_payment_id=f"PAY-{order.id}",
                invoice_id=invoice.id,
                payment_amount=order.total_amount,
                payment_reference=payment_intent,
                payment_method="card",
            )
            db.session.add(payment)
        elif payment.invoice_id != invoice.id:
            raise ValueError("Payment is associated with another invoice")

        order.stripe_payment_intent_id = payment_intent
        order.status = OrderStatus.PAID

        # Preserve fulfillment_status:
        # pending for supplier fulfillment, not_required otherwise.
        order.fulfillment_error = None
        create_fulfillment_jobs(order)

        db.session.commit()
        return order

    except Exception:
        db.session.rollback()
        raise
