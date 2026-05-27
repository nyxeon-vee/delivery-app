from __future__ import annotations
from dotenv import load_dotenv
load_dotenv()

from flask import Flask
from database import init_db
from blueprints.manage import manage_bp
from blueprints.driver import driver_bp

def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = "change-me-before-production"  # TODO: load from env

    # Register blueprints
    app.register_blueprint(manage_bp)
    app.register_blueprint(driver_bp)

    # Create DB tables on startup if they don't exist
    with app.app_context():
        init_db()

    return app


if __name__ == "__main__":
    create_app().run(host="192.168.1.195", port=5000, debug=False,
                    ssl_context=("cert.pem", "key.pem"))
