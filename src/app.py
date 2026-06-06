from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
load_dotenv()

from flask import Flask, redirect, url_for
from flask_login import LoginManager
from flask_talisman import Talisman
from sqlalchemy import select

from database import init_db, get_session
from blueprints.auth import auth_bp
from blueprints.manage import manage_bp
from blueprints.driver import driver_bp

# ---------------------------------------------------------------------------
# Logging — writes to app.log and console simultaneously
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app() -> Flask:
    app = Flask(__name__)

    # ── Secret key ────────────────────────────────────────────────────────
    # Must be set in .env as SECRET_KEY=<long random string>
    # Generate one with: python -c "import secrets; print(secrets.token_hex(32))"
    secret = os.environ.get("SECRET_KEY")
    if not secret:
        log.warning("SECRET_KEY not set in .env — using a temporary random key. "
                    "Sessions will not persist across restarts.")
        secret = secrets.token_hex(32)
    app.secret_key = secret

    # ── Flask-Login ───────────────────────────────────────────────────────
    login_manager = LoginManager()
    login_manager.login_view = "auth.login"       # redirect here when not logged in
    login_manager.login_message = "Please sign in to continue."
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        from models.user import User
        session = get_session()
        user = session.get(User, int(user_id))
        session.close()
        return user

    # ── Security headers (Talisman) ───────────────────────────────────────
    # force_https=False because nginx handles HTTPS termination
    # CSP is permissive to allow Leaflet CDN, Google Fonts, OpenStreetMap
    Talisman(
        app,
        force_https=False,
        strict_transport_security=False,  # nginx handles HSTS
        content_security_policy={
            "default-src": "'self'",
            "script-src":  "'self' 'unsafe-inline' unpkg.com",
            "style-src":   "'self' 'unsafe-inline' unpkg.com fonts.googleapis.com",
            "font-src":    "'self' fonts.gstatic.com",
            "img-src":     "'self' data: *.tile.openstreetmap.org",
            "connect-src": "'self'",
        },
        #content_security_policy_nonce_in=["script-src"],
    )

    # ── Template filters ──────────────────────────────────────────────────
    local_tz = ZoneInfo("Europe/London")

    @app.template_filter("localtime")
    def localtime_filter(value: datetime | None) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(local_tz).strftime("%H:%M")

    # ── Blueprints ────────────────────────────────────────────────────────
    app.register_blueprint(auth_bp)
    app.register_blueprint(manage_bp)
    app.register_blueprint(driver_bp)

    # ── Root redirect ─────────────────────────────────────────────────────
    @app.route("/")
    def root():
        return redirect(url_for("manage.index"))

    # ── DB init ───────────────────────────────────────────────────────────
    with app.app_context():
        init_db()
        _ensure_default_user()

    log.info("RouteRunner started")
    return app


def _ensure_default_user() -> None:
    """
    Create a default admin user on first run if no users exist.
    Credentials are read from .env:
        DEFAULT_USERNAME=admin
        DEFAULT_PASSWORD=changeme
    Change the password immediately after first login.
    """
    from models.user import User

    session = get_session()
    existing = session.execute(select(User)).first()
    if existing:
        session.close()
        return

    username = os.environ.get("DEFAULT_USERNAME", "admin")
    password = os.environ.get("DEFAULT_PASSWORD", "changeme")

    user = User(username=username)
    user.set_password(password)
    session.add(user)
    session.commit()
    session.close()

    log.warning(
        f"Created default user '{username}' — "
        "change this password immediately via the admin CLI."
    )


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
