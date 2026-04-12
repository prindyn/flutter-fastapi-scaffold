# Observability Setup

This directory contains configuration for the observability stack.

## Architecture

```
Backend (FastAPI)
    ├── structlog (JSON) → Grafana Cloud Loki
    ├── OpenTelemetry → Grafana Cloud Tempo (traces) + Mimir (metrics)
    └── Sentry SDK → Sentry Cloud (errors)
```

## Setup Options

### Option 1: Sentry Only (Simplest)

1. Create free account at [sentry.io](https://sentry.io)
2. Create a new Python project
3. Set `SENTRY_DSN` in `backend/.env`
4. Create a new Flutter project
5. Set `FLUTTER_SENTRY_DSN` as GitHub secret

### Option 2: Grafana Cloud (Free Tier)

1. Create free account at [grafana.com](https://grafana.com)
2. Get Loki endpoint and credentials
3. Set environment variables:
   ```
   GRAFANA_CLOUD_LOKI_URL=https://logs-prod-xxx.grafana.net
   GRAFANA_CLOUD_LOKI_USER=123456
   GRAFANA_CLOUD_LOKI_API_KEY=glc_xxx
   ```

### Option 3: Full Stack (Grafana + Sentry)

Use both for comprehensive observability:
- Sentry: Error tracking, release tracking, session replay
- Grafana: Metrics, logs, traces, dashboards, alerting

## Dashboard

Import `provisioning/dashboards/{{PROJECT_NAME}}.json` into Grafana for a pre-built dashboard.

## Alerting

Example alert rules are in `provisioning/alerting/`:
- `slo.yaml`: Error rate and latency alerts
- `security.yaml`: Authentication anomaly detection

## Health Checks

The `/health` endpoint is used for:
- Render deployment health checks
- Grafana synthetic monitoring
- Load balancer health probes

Response:
```json
{"status": "ok", "version": "0.1.0"}
```
