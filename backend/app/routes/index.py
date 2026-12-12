from flask import Blueprint, current_app, send_from_directory

index_bp = Blueprint("index", __name__)


@index_bp.route("/")
@index_bp.route("/cart")
@index_bp.route("/checkout/success")
@index_bp.route("/checkout/cancel")
def index():
    "Expose static files. does not process jinja2 expressions nor variable replacing"
    return send_from_directory(current_app.static_folder, "index.html")
