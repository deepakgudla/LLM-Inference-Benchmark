"""Application factory."""

from flask import Flask

from qwen_benchmarks.exporter.config import Settings
from qwen_benchmarks.exporter.routes import bp


def create_app(settings: Settings | None = None) -> Flask:
    app = Flask(__name__)
    app.config["SETTINGS"] = settings or Settings.from_env()
    app.register_blueprint(bp)
    return app
