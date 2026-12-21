# file: backend/app/config.py
# descr: load flask flash secret key, and flask_login secret key

import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base Flask configuration."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or ""
    ERP_SSO_SECRET = os.environ.get("ERP_SSO_SECRET") or ""
    SESSION_COOKIE_NAME = "erp_session"
    SESSION_COOKIE_PATH = "/erp"
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    STRIPE_CONNECT_WEBHOOK_SECRET = os.environ.get("STRIPE_CONNECT_WEBHOOK_SECRET") or ""
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET") or ""
    STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY") or ""
    STRIPE_SUCCESS_URL = os.environ.get("STRIPE_SUCCESS_URL") or ""
    STRIPE_CANCEL_URL = os.environ.get("STRIPE_CANCEL_URL") or ""
    PLATFORM_FEE_PERCENT  = os.environ.get("PLATFORM_FEE_PERCENT") or ""
    TRUSTED_HOSTS = [
        host.strip() for host in os.environ.get("ALLOWED_HOSTS", "localhost").split(",")
    ]

    @staticmethod
    def init_app(app):
        pass


class ProductionConfig(Config):
    """Production configuration."""

    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or ""


config = {
    "default": Config,
    "production": ProductionConfig,
}
