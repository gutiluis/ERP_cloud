"""
# file: /app/routes/stripe.py

# descr: make a new invoice from the stripe payment and do not make the routes/invoice.py route
# listen for events from stripe on webhook endpoint so integration can automatically trigger reactions
# event object with json payload
# webhook events help respond to asynchronous events, such as when a customer's bank confirms a payment, a customer disputes a charge, or a recurring payment succeeds

# check SSL for debugging
# cloudflare offers free ssl certificates. if tls has ssl which is old
#
# idempotency guarantees that no more than one object is created
"""

import stripe
from app import db
from app.models.cart import Cart
from app.models.orders import Order, OrderItem, OrderStatus
from app.models.vendor import Vendor
from app.services.payments.finalization import finalize_paid_order
from flask import Blueprint, abort, current_app, request

stripe_bp = Blueprint("stripe", __name__, url_prefix="/api/admin")


@stripe_bp.route("/checkout", methods=["POST"])
# @login_required # remove for testing
def checkout():
    """
    cart is created/managed by react frontend
    order is created by flask backend. the order is made by the function and needs to be constructed before the webhook
    load cart before checkout with order
    Stripe checkout session creation for webhook. webhook needs order and other models
    """
    data = request.get_json()
    # checkout contract expects cart_id which is seen in the frontend against cart_token
    # buyer frontend has cart_token in the api
    cart_id = data["cart_id"]
    # the cart is a buyer session
    cart = Cart.query.get(cart_id)  # load from cart model

    if not cart:
        return {"error": "Cart not found"}, 404

    if not cart.items:
        return {"error": "Cart is empty"}, 400

    existing_order = Order.query.filter_by(cart_id=cart.id, status="pending").first()
    if existing_order:
        return {"error": "Checkout already started for this cart"}, 409

    try:
        # cart and order products come from the customers model
        order = Order(
            customer_id=cart.customer_id,
            status="pending",
            total_amount=cart.total_amount,
        )
        db.session.add(order)
        db.session.flush()  # gets order.id before commit
        # add order items
        for item in cart.items:
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=item.product_id,
                    quantity=item.quantity,
                    unit_price=item.price,
                )
            )

        # CI environment redirection after payment

        session = stripe.checkout.Session.create(
            mode="payment",
            line_items=[
                {
                    "price_data": {
                        "currency": "mxn",
                        "product_data": {
                            "name": item.product.name,
                        },
                        "unit_amount": int(item.price * 100),
                    },
                    "quantity": item.quantity,
                }
                for item in cart.items
            ],
            metadata={"order_id": str(order.id)},
            success_url=current_app.config["STRIPE_SUCCESS_URL"],
            cancel_url=current_app.config["STRIPE_CANCEL_URL"],
        )
        order.stripe_session_id = session.id
        db.session.commit()

        return {"checkout_url": session.url}
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Checkout Failed")
        return {"error": "Checkout Failed. Please Try Again Later."}, 500


# Stripe-Should-Retry # header for idempotency
# change to https after
# create webhook endpoint handler to receive event data post requests
@stripe_bp.route("/webhook", methods=["POST"])
def webhook():
    payload = request.data
    sig_header = request.headers.get("Stripe-Signature")
    try:
        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            current_app.config["STRIPE_CONNECT_WEBHOOK_SECRET"],
        )
    except ValueError:
        abort(400)
    except stripe.error.SignatureVerificationError:
        abort(400)
    if event["type"] != "checkout.session.completed":
        return {"ignored": True}, 200

    session = event["data"]["object"].to_dict()
    if session.get("payment_status") != "paid":
        return {"ignored": True, "reason": "payment_not_paid"}, 200
    stripe_session_id = session.get("id")
    payment_intent = session.get("payment_intent")
    order_id = session.get("metadata", {}).get("order_id")
    currency = session.get("currency")

    if not stripe_session_id:
        return {"error": "missing_session_id"}, 400

    if not payment_intent:
        return {"error": "missing_payment_intent"}, 400

    if not order_id:
        return {"error": "missing_order_id"}, 400

    if not currency:
        return {"error": "missing_currency"}, 400

    order = db.session.query(Order).filter_by(
        stripe_session_id=stripe_session_id
    ).first()

    if not order:
        return {"error": "order_not_found"}, 404
    connected_account_id = event.get("account")
    if not connected_account_id:
        return {"error": "missing_connected_account"}, 400
    if connected_account_id != order.stripe_account_id:
        return {"error": "connected_account_mismatch"}, 400
    if str(order.id) != str(order_id):
        return {"error": "order_id_mismatch"}, 400

    try:
        finalize_paid_order(
            order_id=order.id,
            stripe_session_id=stripe_session_id,
            payment_intent=payment_intent,
            currency=currency,
        )
        return {"success": True}, 200

    except Exception:
        current_app.logger.exception("Stripe webhook finalization failed")
        return {"error": "internal_server_error"}, 500
