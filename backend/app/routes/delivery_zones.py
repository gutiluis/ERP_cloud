
from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import select

from app import db
from app.models import Customer
from app.models.customers import CustomerDeliveryZone, CustomerStatus

delivery_bp = Blueprint(
    "delivery_zones",
    __name__,
    url_prefix="/api/admin/delivery-zones",
)


@delivery_bp.route("/")
@login_required
def index():
    zones = db.session.execute(
        select(CustomerDeliveryZone).order_by(
            CustomerDeliveryZone.customer_id,
            CustomerDeliveryZone.country_code,
            CustomerDeliveryZone.zip_code,
        )
    ).scalars().all()

    return render_template("delivery_zones/index.html", zones=zones)


@delivery_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        customer_id = request.form.get("customer_id", type=int)
        country_code = request.form.get("country_code", "").strip().upper()
        zip_code = request.form.get("zip_code", "").strip()

        customer = db.session.get(Customer, customer_id)

        if (
            customer is None
            or customer.customer_status != CustomerStatus.ACTIVE
            or len(country_code) != 2
            or not country_code.isalpha()
            or not zip_code
        ):
            abort(400, description="Invalid delivery zone data")

        zone = CustomerDeliveryZone(
            customer_id=customer.id,
            country_code=country_code,
            zip_code=zip_code,
        )

        db.session.add(zone)
        db.session.commit()

        return redirect(url_for("delivery_zones.index"))

    customers = db.session.execute(
        select(Customer)
        .where(Customer.customer_status == CustomerStatus.ACTIVE)
        .order_by(Customer.customer_name)
    ).scalars().all()

    return render_template(
        "delivery_zones/form.html",
        customers=customers,
    )
