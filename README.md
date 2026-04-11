# Flutter + FastAPI Scaffold

A production-ready scaffold for Flutter + Python/FastAPI applications with comprehensive CI/CD, authentication, and observability support.

## Features

- **Multi-platform Flutter**: iOS, Android, and Web deployment
- **Multiple Backend Providers**: Render, Fly.io, Railway
- **Multiple Auth Providers**: Supabase, Firebase, Auth0, Clerk, Cognito
- **Multiple Web Hosting**: Firebase, Vercel, Netlify, Cloudflare, S3
- **Observability**: Sentry, Grafana Cloud, Datadog
- **CI/CD**: Automated testing, deployment, and notifications
- **Pre-commit Hooks**: Linting, tests, and signing guards

## Quick Start

### 1. Configure Your Project

Edit `scaffold.config.yaml`:

```yaml
project:
  name: "my-app"
  display_name: "My App"
  bundle_id: "com.example.myapp"

deployment:
  backend:
    provider: "render"        # render | fly | railway
  flutter:
    ios:
      enabled: true
    android:
      enabled: true
    web:
      enabled: true
      hosting: "vercel"       # firebase | vercel | netlify | cloudflare | s3

auth:
  provider: "supabase"        # supabase | firebase | auth0 | clerk | cognito

apple:
  team_id: "XXXXXXXXXX"
```

### 2. Run Setup

```bash
./setup.sh
```

### 3. Configure Environment

```bash
vim backend/.env
vim flutter/.env
```

### 4. Start Development

```bash
./scripts/dev.sh              # Backend
cd flutter && flutter run     # Mobile app
cd flutter && flutter run -d chrome  # Web app
```

## Project Structure

```
.
├── .github/workflows/
│   ├── pr-check.yml              # Lint + test on PRs
│   ├── deploy-backend.yml        # Render deployment
│   ├── deploy-backend-fly.yml    # Fly.io deployment
│   ├── deploy-backend-railway.yml # Railway deployment
│   ├── deploy-ios.yml            # TestFlight deployment
│   ├── deploy-web.yml            # Web deployment (multi-host)
│   └── dependency-audit.yml      # Security scans
├── backend/
│   ├── app/
│   │   ├── api/v1/               # API routes
│   │   ├── services/auth/        # Auth providers
│   │   ├── observability/        # Logging, tracing, metrics
│   │   └── config.py             # Settings
│   ├── fly.toml                  # Fly.io config
│   └── Dockerfile
├── flutter/
│   ├── lib/
│   │   ├── config/               # App configuration
│   │   ├── services/auth/        # Auth services
│   │   ├── providers/            # State management
│   │   └── screens/              # UI screens
│   ├── firebase.json             # Firebase Hosting config
│   ├── vercel.json               # Vercel config
│   └── netlify.toml              # Netlify config
├── scripts/
├── docs/
│   ├── SECRETS.md                # CI/CD secrets guide
│   └── QUICKSTART.md
└── scaffold.config.yaml
```

## Authentication Providers

### Supabase (Default)

```yaml
auth:
  provider: "supabase"
  supabase:
    project_url: "https://xxx.supabase.co"
```

Backend validates JWTs using `SUPABASE_JWT_SECRET`.

### Firebase

```yaml
auth:
  provider: "firebase"
```

Requires:
- `google-services.json` (Android)
- `GoogleService-Info.plist` (iOS)
- Uncomment `firebase_auth` in `pubspec.yaml`

### Auth0

```yaml
auth:
  provider: "auth0"
  auth0:
    domain: "your-tenant.auth0.com"
    client_id: "xxx"
```

Requires:
- Uncomment `auth0_flutter` in `pubspec.yaml`

### Clerk

```yaml
auth:
  provider: "clerk"
```

### AWS Cognito

```yaml
auth:
  provider: "cognito"
  cognito:
    user_pool_id: "us-east-1_xxx"
    client_id: "xxx"
```

## Deployment

### Backend

**Render (default)**
```yaml
deployment:
  backend:
    provider: "render"
```

**Fly.io**
```yaml
deployment:
  backend:
    provider: "fly"
```

**Railway**
```yaml
deployment:
  backend:
    provider: "railway"
```

### iOS (TestFlight)

Automatically deploys on push to main. See [SECRETS.md](docs/SECRETS.md) for required secrets.

### Web

```yaml
deployment:
  flutter:
    web:
      enabled: true
      hosting: "vercel"  # firebase | vercel | netlify | cloudflare | s3
```

Set the `WEB_HOSTING` GitHub variable to enable the correct deployment job.

## Observability

### Sentry (Error Tracking)

```yaml
observability:
  error_tracking:
    provider: "sentry"
```

Set `SENTRY_DSN` and `FLUTTER_SENTRY_DSN` secrets.

### Grafana Cloud (Logs, Metrics, Traces)

```yaml
observability:
  logging:
    provider: "grafana"
  metrics:
    provider: "grafana"
```

Set `GRAFANA_CLOUD_LOKI_*` secrets for logging.

### Datadog

```yaml
observability:
  logging:
    provider: "datadog"
  metrics:
    provider: "datadog"
```

## CI/CD Workflows

| Workflow | Trigger | Purpose |
|----------|---------|---------|
| `pr-check.yml` | Pull request | Lint + test |
| `deploy-backend.yml` | Push to main (backend/) | Render deploy |
| `deploy-backend-fly.yml` | Push to main | Fly.io deploy |
| `deploy-backend-railway.yml` | Push to main | Railway deploy |
| `deploy-ios.yml` | Push to main (flutter/) | TestFlight |
| `deploy-web.yml` | Push to main (flutter/) | Web hosting |
| `dependency-audit.yml` | Weekly | Security scan |
| `auto-merge-dependabot.yml` | Dependabot PR | Auto-merge |

## Claude Code Skills

This scaffold includes recommended skills from [skills.sh](https://skills.sh) to speed up development.

### Install All Recommended Skills

```bash
./scripts/install-skills.sh
```

### Install by Category

```bash
./scripts/install-skills.sh core       # Debugging, TDD, git commits
./scripts/install-skills.sh backend    # FastAPI, API design
./scripts/install-skills.sh mobile     # Flutter, iOS, Android
./scripts/install-skills.sh deployment # Docker, Vercel, GitHub Actions
./scripts/install-skills.sh list       # Show all categories
```

### Recommended Skills

| Category | Skills |
|----------|--------|
| Core | systematic-debugging, test-driven-development, git-commit |
| Code Review | requesting-code-review, code-review-excellence |
| Backend | fastapi-templates, api-design-principles |
| Mobile | flutter-animations, building-native-ui |
| DevOps | docker-expert, github-actions-docs, deploy-to-vercel |

Browse more at [skills.sh](https://skills.sh)

## Development

### Running Tests

```bash
./scripts/test.sh           # All tests
./scripts/test.sh backend   # Backend only
./scripts/test.sh flutter   # Flutter only
```

### Pre-commit Hooks

```bash
pre-commit install
pre-commit run --all-files
```

### Building for Web

```bash
cd flutter
flutter build web --release
```

### Local Docker

```bash
./scripts/dev.sh            # Start
./scripts/dev.sh logs       # View logs
./scripts/dev.sh down       # Stop
```

## Required Secrets

See [docs/SECRETS.md](docs/SECRETS.md) for the complete list.

### Minimum Setup

```bash
# Backend (Render)
gh secret set RENDER_API_KEY
gh secret set RENDER_STAGING_SERVICE_ID
gh secret set RENDER_PRODUCTION_SERVICE_ID

# iOS
gh secret set DISTRIBUTION_CERTIFICATE_BASE64
gh secret set APP_STORE_CONNECT_API_KEY_BASE64

# Auth (Supabase)
gh secret set SUPABASE_URL
gh secret set SUPABASE_ANON_KEY
```

## License

MIT
