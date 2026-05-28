from __future__ import annotations

from dotenv import load_dotenv
load_dotenv()
from zoneinfo import ZoneInfo
from flask import Flask
from datetime import datetime,timezone
from database import init_db
from blueprints.manage import manage_bp
from blueprints.driver import driver_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = "change-me-before-production"  # TODO: load from env

    @app.template_filter('localtime')
    def localtime_filter(value):
        if value is None:
            return None
        local_tz = ZoneInfo("Europe/London")
        if value.tzinfo is not None:
            return value.astimezone(local_tz).strftime('%H:%M')
        return value.replace(tzinfo=timezone.utc).astimezone(local_tz).strftime('%H:%M')

    app.register_blueprint(manage_bp)
    app.register_blueprint(driver_bp)

    with app.app_context():
        init_db()

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=5000, debug=False,
                     ssl_context=("cert.pem", "key.pem"))