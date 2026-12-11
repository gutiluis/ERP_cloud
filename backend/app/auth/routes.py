# file: /app/auth/routes.py
# descr: admin login authentication once the adminuser and hash password is set

import re
from datetime import datetime, timezone
from flask import Blueprint, flash, redirect, render_template, request, url_for, abort, current_app, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
# flask_login uses a session cookie
from flask_login import login_required, login_user, logout_user
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models.admin_user import AdminUser
from app.models.sso_replay_token import SSOReplayToken

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def authenticate_user(username, password):
    admin = db.session.execute(
        db.select(AdminUser).where(AdminUser.username == username)
    ).scalar_one_or_none()

    if admin and check_password_hash(admin.password_hash, password):
        return admin

    return None


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        admin = authenticate_user(username, password)
        if not admin:
            flash("Invalid username or password", "error")
        else:
            login_user(admin)
            flash("Logged in successfully")
            return redirect(url_for("admin.index"))
    return render_template("auth/auth_login.html")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()

    return redirect(url_for("auth.login"))

@auth_bp.route("/sso/consume", methods=["POST"])
def consume_sso():
    secret = current_app.config.get("ERP_SSO_SECRET")

    if not secret:
        abort(503)

    token = request.form.get("token", "").strip()

    if not token:
        abort(400)

    serializer = URLSafeTimedSerializer(
        secret,
        salt="portfolio-erp-sso",
    )

    try:
        payload = serializer.loads(token, max_age=60)
    except (BadSignature, SignatureExpired):
        abort(400)

    if not isinstance(payload, dict):
        abort(400)

    issuer = payload.get("iss")
    audience = payload.get("aud")
    email = payload.get("sub")
    issued_at = payload.get("iat")
    expires_at = payload.get("exp")
    jti = payload.get("jti")

    if issuer != "portfolio-flask" or audience != "erp-admin":
        abort(400)

    if not isinstance(email, str) or not email.strip():
        abort(400)

    if type(issued_at) is not int or type(expires_at) is not int:
        abort(400)

    now = datetime.now(timezone.utc)
    now_timestamp = int(now.timestamp())

    if (
        expires_at <= now_timestamp
        or issued_at > now_timestamp + 5
        or expires_at <= issued_at
        or expires_at - issued_at > 60
    ):
        abort(400)

    if not isinstance(jti, str) or not re.fullmatch(r"[0-9a-f]{64}", jti):
        abort(400)

    admin = db.session.execute(
        db.select(AdminUser).where(
            func.lower(AdminUser.email) == email.strip().lower()
        )
    ).scalar_one_or_none()

    if admin is None:
        abort(403)

    replay_record = SSOReplayToken(
        jti=jti,
        expires_at=datetime.fromtimestamp(
            expires_at,
            tz=timezone.utc,
        ).replace(tzinfo=None),
        consumed_at=now.replace(tzinfo=None),
    )

    db.session.add(replay_record)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(400)

    session.clear()
    login_user(admin, fresh=True)

    return redirect(url_for("admin.index"))
