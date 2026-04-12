"""
OpenTelemetry metrics configuration.

Exports metrics to Grafana Cloud Mimir via OTLP/HTTP.
"""

import os
from typing import Optional

# Module-level meter (initialized lazily)
_meter = None


def get_meter():
    """Get or create the OpenTelemetry meter."""
    global _meter

    if _meter is not None:
        return _meter

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        # Return a no-op meter
        from opentelemetry import metrics
        return metrics.get_meter("{{PROJECT_NAME}}")

    from opentelemetry import metrics
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.sdk.resources import Resource, SERVICE_NAME

    resource = Resource(attributes={
        SERVICE_NAME: "{{PROJECT_NAME}}",
        "deployment.environment": os.getenv("ENV", "development"),
    })

    headers = os.getenv("OTEL_EXPORTER_OTLP_HEADERS", "")
    headers_dict = {}
    if headers:
        for header in headers.split(","):
            if "=" in header:
                key, value = header.split("=", 1)
                headers_dict[key.strip()] = value.strip()

    exporter = OTLPMetricExporter(
        endpoint=f"{endpoint}/v1/metrics",
        headers=headers_dict,
    )

    reader = PeriodicExportingMetricReader(exporter, export_interval_millis=60000)
    provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(provider)

    _meter = metrics.get_meter("{{PROJECT_NAME}}")
    return _meter


# Common metrics (create lazily when needed)
def create_request_counter():
    """Create HTTP request counter."""
    meter = get_meter()
    return meter.create_counter(
        "http_requests_total",
        description="Total HTTP requests",
        unit="1",
    )


def create_request_duration_histogram():
    """Create HTTP request duration histogram."""
    meter = get_meter()
    return meter.create_histogram(
        "http_request_duration_seconds",
        description="HTTP request duration in seconds",
        unit="s",
    )
