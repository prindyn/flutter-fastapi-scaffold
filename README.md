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
- **MCP Integration**: Auto-create GitHub repo and configure secrets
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

### 2. Enable MCP (Optional but Recommended)

Enable GitHub MCP for automated repository creation:

```bash
mcp-switch enable github
```

This allows `setup.sh` to automatically:
- Create a GitHub repository
- Configure repository secrets
- Set up branch protection rules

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
- **With MCP**: Auto-create GitHub repo and configure secrets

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
