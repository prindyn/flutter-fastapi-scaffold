"""
OpenTelemetry tracing configuration.

Exports traces to Grafana Cloud Tempo via OTLP/HTTP.
"""

import os


def configure_tracing():
    """Configure OpenTelemetry tracing if endpoint is set."""
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if not endpoint:
        return

    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource, SERVICE_NAME

    resource = Resource(attributes={
        SERVICE_NAME: "{{PROJECT_NAME}}",
        "deployment.environment": os.getenv("ENV", "development"),
    })

    provider = TracerProvider(resource=resource)

    headers = os.getenv("OTEL_EXPORTER_OTLP_HEADERS", "")
    headers_dict = {}
    if headers:
        for header in headers.split(","):
            if "=" in header:
                key, value = header.split("=", 1)
                headers_dict[key.strip()] = value.strip()

    exporter = OTLPSpanExporter(
        endpoint=f"{endpoint}/v1/traces",
        headers=headers_dict,
    )

    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)


def instrument_fastapi(app):
    """Instrument FastAPI app with OpenTelemetry."""
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return

    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app)
