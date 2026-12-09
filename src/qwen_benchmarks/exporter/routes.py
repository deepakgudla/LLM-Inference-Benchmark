"""HTTP endpoints."""

from flask import Blueprint, Response, current_app, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest

from qwen_benchmarks.exporter import recorder, validation

bp = Blueprint("exporter", __name__)


@bp.errorhandler(validation.ValidationError)
def handle_validation_error(error):
    return jsonify({"error": str(error), **error.details}), 400


@bp.post("/observe")
def observe():
    observation = validation.parse_observation(request.get_json(silent=True))
    recorder.record_observation(observation, current_app.config["SETTINGS"])
    return jsonify({"status": "recorded"}), 200


@bp.post("/failure")
def failure():
    labels, reason = validation.parse_failure(request.get_json(silent=True))
    recorder.record_failure(labels, reason)
    return jsonify({"status": "recorded"}), 200


@bp.get("/health")
def health():
    sampler_up = REGISTRY.get_sample_value("llm_gpu_sampler_up")
    return jsonify({"status": "healthy", "gpu_sampler": bool(sampler_up)}), 200


@bp.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)
