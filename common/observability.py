# common/observability.py
import os
import sys
import logging
from pythonjsonlogger import jsonlogger
from prometheus_client import (
    Counter,
    Histogram,
    start_http_server,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor
import os

SERVICE_NAME = os.environ.get("SERVICE_NAME", "unknown-service")
OTLP_ENDPOINT = os.environ.get(
    "OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318/v1/traces"
)
PROM_PORT = int(os.environ.get("PROM_PORT", "9000"))


def setup_logging():
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    fmt = "%(asctime)s %(levelname)s %(name)s %(message)s"
    formatter = jsonlogger.JsonFormatter(fmt)
    handler.setFormatter(formatter)
    logger.handlers = [handler]


def init_tracing():
    try:
        resource = Resource.create({"service.name": SERVICE_NAME})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=OTLP_ENDPOINT, insecure=True)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        return trace.get_tracer(__name__)
    except Exception:
        # If OTLP exporter not available, continue without crashing
        return trace.get_tracer(__name__)


# Prometheus metrics
REQUEST_COUNT = Counter(
    "req_count", "Request count", ["service", "method", "endpoint", "http_status"]
)
REQUEST_LATENCY = Histogram(
    "req_latency_seconds", "Request latency", ["service", "endpoint"]
)


def instrument_fastapi(app):
    try:
        FastAPIInstrumentor.instrument_app(app)
        RequestsInstrumentor().instrument()
    except Exception:
        pass
    # Start a prometheus metrics server on PROM_PORT (best-effort)
    try:
        start_http_server(PROM_PORT)
    except Exception:
        pass


def prometheus_metrics_response():
    return generate_latest(), CONTENT_TYPE_LATEST
