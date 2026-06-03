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
- **MCP Integration**: Optional GitHub MCP for repo/secrets management via Claude Code
- **Claude Code Skills**: Pre-configured AI development workflows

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

### 2. Enable MCP (Optional)

Enable GitHub MCP if you want Claude Code to help you create the repository
and configure secrets interactively after scaffolding:

```bash
mcp-switch enable github
```

Note: `setup.sh` itself does **not** create a GitHub repo or push secrets — it
scaffolds your project locally and initializes a local git repository. Pushing
to GitHub is a manual follow-up step (see below).

### 3. Run Setup

```bash
./setup.sh
```

The setup script will:
- Process all templates with your config values
- Set up Python virtual environment and dependencies
- Install Flutter dependencies
- Configure pre-commit hooks
- Install direnv (adds `scripts/` to PATH)
- Install Claude Code skills
- Initialize a local git repository with an initial commit

### 4. Push to GitHub (Optional)

Once scaffolding completes you can create a remote and push, e.g.:

```bash
gh repo create my-app --private --source=. --push
```

Configure repository secrets and branch protection rules from the GitHub UI or
`gh` CLI as needed for your CI/CD workflows.

### 4. Start Development

After setup, scripts are available directly (via direnv):

```bash
run-dev              # Start backend services
run-dev logs         # View logs
run-test             # Run all tests
cd flutter && flutter run     # Mobile app
cd flutter && flutter run -d chrome  # Web app
```

## Project Structure

```
.
├── .claude/
│   └── skills/                   # Claude Code skills (installed)
├── .mcp/
│   ├── config.json               # Active MCP configuration
│   └── profiles/                 # MCP server profiles
│       ├── github.json
│       ├── sentry.json
│       └── ...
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
│   ├── run-dev                   # Development server
│   ├── run-test                  # Test runner
│   ├── mcp-switch                # MCP profile manager
│   └── install-skills            # Claude Code skills installer
├── docs/
│   ├── SECRETS.md                # CI/CD secrets guide
│   └── QUICKSTART.md
├── .envrc                        # direnv config (adds scripts/ to PATH)
└── scaffold.config.yaml          # Main configuration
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

## In-App Purchases (RevenueCat)

Server-authoritative subscriptions for Flutter + FastAPI: the client SDK runs
the purchase UX, RevenueCat webhooks sync entitlement state to the backend, and
the app gates premium content on the backend's verified entitlement.

Ships inert. To enable:

```yaml
# scaffold.config.yaml
features:
  in_app_purchases:
    enabled: true
    provider: "revenuecat"
```

```dotenv
# backend/.env — set IAP_PROVIDER and the dashboard webhook secret
IAP_PROVIDER=revenuecat
IAP_STORE=sqlalchemy            # memory for dev; sqlalchemy (DATABASE_URL) for prod
REVENUECAT_WEBHOOK_AUTH_HEADER=Bearer your-long-random-secret

# flutter/.env — enable + public SDK keys
IAP_ENABLED=true
REVENUECAT_APPLE_API_KEY=appl_xxx
REVENUECAT_GOOGLE_API_KEY=goog_xxx
```

Android needs `MainActivity` to extend `FlutterFragmentActivity` and
`minSdk >= 23`. Full setup, the webhook event→entitlement mapping, security
notes, and removal instructions: **[docs/integrations/revenuecat.md](docs/integrations/revenuecat.md)**.

## Security & Resilience

Ready-to-use, mostly-inert-until-configured infrastructure:

- **Backend:** security-headers + request-size-limit middleware, sanitized error
  handler (`request_id`), structlog secret/email scrubbing, `redact_pii`,
  `AsyncCircuitBreaker`, `CacheStore` (Redis + in-memory fallback), sliding-window
  rate limiter, trusted-proxy client-IP extraction, and an anonymous rate-limited
  `/api/v1/feedback` endpoint.
- **Flutter:** Sentry zone-bootstrap (`configureObservability`), secure storage,
  screenshot-blocking `SecureScreenMixin`, root/jailbreak probe, install-id, and
  bug-report link/API helpers.
- **Dev:** `python3 scripts/gates.py run|context|list` — one agent-friendly runner
  over your lint/test/analyze gates (`gates.toml`).

Details and per-piece wiring: **[docs/security-and-resilience.md](docs/security-and-resilience.md)**.

## Networking & Offline (Flutter)

- **`ApiClient`** (`core/network/`) — authenticated JSON client with 401→refresh→retry,
  typed `ApiException` (`statusCode`/`code`), and optional `X-Installation-Id`. Auth-agnostic.
- **Offline-first layer** (`core/offline/`) — local-first cache + durable sync queue that
  drains on reconnect, generic over your models via `SyncableEntity` + `EntitySyncConfig<T>`.
  Encrypted Hive storage; backend-agnostic remote ops.

Guide: **[docs/networking-and-offline.md](docs/networking-and-offline.md)**.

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

## MCP Integration

MCP (Model Context Protocol) enables Claude Code to interact with external services. This scaffold includes pre-configured profiles.

### Available Profiles

```bash
mcp-switch list                    # Show available profiles
mcp-switch enable github           # Enable GitHub integration
mcp-switch enable github sentry    # Enable multiple profiles
mcp-switch disable                 # Disable all
```

### Profiles

| Profile | Purpose |
|---------|---------|
| `github` | Create repos, manage issues, PRs |
| `sentry` | Error tracking integration |
| `notion` | Documentation sync |
| `postgres` | Database access |
| `supabase` | Supabase project management |

## Claude Code Skills

This scaffold includes recommended skills from [skills.sh](https://skills.sh) to speed up development.

### Install All Recommended Skills

```bash
install-skills
```

### Install by Category

```bash
install-skills core       # Debugging, TDD, git commits
install-skills backend    # FastAPI, API design
install-skills mobile     # Flutter, iOS, Android
install-skills deployment # Docker, Vercel, GitHub Actions
install-skills list       # Show all categories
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
run-test           # All tests
run-test backend   # Backend only
run-test flutter   # Flutter only
run-test coverage  # With coverage report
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
run-dev            # Start all services
run-dev backend    # Backend only
run-dev logs       # View logs
run-dev down       # Stop
run-dev rebuild    # Rebuild and start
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
