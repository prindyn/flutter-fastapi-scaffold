# GitHub Repository Secrets & Variables

This document lists all secrets and variables for the CI/CD pipelines.

## Repository Variables

Set these in GitHub Settings > Secrets and variables > Actions > Variables.

| Variable | Description | Values |
|----------|-------------|--------|
| `BACKEND_PROVIDER` | Backend deployment platform | `render`, `fly`, `railway` |
| `WEB_HOSTING` | Web app hosting platform | `firebase`, `vercel`, `netlify`, `cloudflare`, `s3` |
| `AUTH_PROVIDER` | Authentication provider | `supabase`, `firebase`, `auth0`, `clerk`, `cognito` |

---

## Backend Deployment Secrets

### Render.com

| Secret | Description |
|--------|-------------|
| `RENDER_API_KEY` | Render API key |
| `RENDER_STAGING_SERVICE_ID` | Staging service ID (`srv_xxx`) |
| `RENDER_PRODUCTION_SERVICE_ID` | Production service ID |
| `STAGING_URL` | Staging backend URL |
| `PRODUCTION_URL` | Production backend URL |

### Fly.io

| Secret | Description |
|--------|-------------|
| `FLY_API_TOKEN` | Fly.io API token |

| Variable | Description |
|----------|-------------|
| `FLY_STAGING_APP` | Staging app name |
| `FLY_PRODUCTION_APP` | Production app name |

### Railway

| Secret | Description |
|--------|-------------|
| `RAILWAY_TOKEN` | Railway API token |
| `RAILWAY_URL` | Deployed app URL |

| Variable | Description |
|----------|-------------|
| `RAILWAY_SERVICE_NAME` | Service name |

---

## iOS App Deployment

| Secret | Description | How to Get |
|--------|-------------|-----------|
| `DISTRIBUTION_CERTIFICATE_BASE64` | Apple Distribution certificate (.p12) | Keychain > Export > base64 |
| `DISTRIBUTION_CERTIFICATE_PASSWORD` | Password for .p12 file | Set when exporting |
| `APP_STORE_CONNECT_API_KEY_BASE64` | App Store Connect API key (.p8) | ASC > Keys > base64 |
| `APP_STORE_KEY_ID` | API Key ID | App Store Connect |
| `APP_STORE_ISSUER_ID` | Issuer ID | App Store Connect |
| `FLUTTER_SENTRY_DSN` | Sentry DSN for Flutter | Sentry dashboard |

---

## Web Deployment Secrets

### Firebase Hosting

| Secret | Description |
|--------|-------------|
| `FIREBASE_SERVICE_ACCOUNT` | Service account JSON (base64) |
| `FIREBASE_PROJECT_ID` | Firebase project ID |

### Vercel

| Secret | Description |
|--------|-------------|
| `VERCEL_TOKEN` | Vercel API token |
| `VERCEL_TEAM_ID` | Team ID (optional) |

### Netlify

| Secret | Description |
|--------|-------------|
| `NETLIFY_AUTH_TOKEN` | Netlify personal access token |
| `NETLIFY_SITE_ID` | Site ID |

### Cloudflare Pages

| Secret | Description |
|--------|-------------|
| `CLOUDFLARE_API_TOKEN` | Cloudflare API token |
| `CLOUDFLARE_ACCOUNT_ID` | Account ID |

| Variable | Description |
|----------|-------------|
| `CLOUDFLARE_PROJECT_NAME` | Pages project name |

### AWS S3 + CloudFront

| Secret | Description |
|--------|-------------|
| `AWS_ACCESS_KEY_ID` | AWS access key |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key |
| `AWS_S3_BUCKET` | S3 bucket name |
| `AWS_CLOUDFRONT_DISTRIBUTION_ID` | CloudFront distribution ID |

| Variable | Description |
|----------|-------------|
| `AWS_REGION` | AWS region |

---

## Authentication Secrets

### Supabase

| Secret | Description |
|--------|-------------|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase anonymous key |
| `SUPABASE_JWT_SECRET` | JWT secret (for backend) |

### Firebase Auth

| Secret | Description |
|--------|-------------|
| `FIREBASE_PROJECT_ID` | Firebase project ID |
| `FIREBASE_SERVICE_ACCOUNT` | Service account JSON |

### Auth0

| Secret | Description |
|--------|-------------|
| `AUTH0_DOMAIN` | Auth0 domain |
| `AUTH0_CLIENT_ID` | Client ID |
| `AUTH0_AUDIENCE` | API identifier |

### Clerk

| Secret | Description |
|--------|-------------|
| `CLERK_PUBLISHABLE_KEY` | Publishable key |
| `CLERK_SECRET_KEY` | Secret key |

### AWS Cognito

| Secret | Description |
|--------|-------------|
| `COGNITO_USER_POOL_ID` | User pool ID |
| `COGNITO_CLIENT_ID` | App client ID |
| `COGNITO_REGION` | AWS region |

---

## Observability Secrets

### Sentry

| Secret | Description |
|--------|-------------|
| `SENTRY_DSN` | Backend Sentry DSN |
| `FLUTTER_SENTRY_DSN` | Flutter Sentry DSN |

### Grafana Cloud

| Secret | Description |
|--------|-------------|
| `GRAFANA_CLOUD_LOKI_URL` | Loki push endpoint |
| `GRAFANA_CLOUD_LOKI_USER` | Loki instance ID |
| `GRAFANA_CLOUD_LOKI_API_KEY` | Loki API key |
| `GRAFANA_URL` | Grafana instance URL |
| `GRAFANA_SA_TOKEN` | Service account token |

### Datadog

| Secret | Description |
|--------|-------------|
| `DD_API_KEY` | Datadog API key |
| `DD_APP_KEY` | Datadog application key |

---

## Notifications

| Secret | Description |
|--------|-------------|
| `DISCORD_WEBHOOK_URL` | Discord webhook URL |
| `SLACK_WEBHOOK_URL` | Slack webhook URL |

---

## Auto-merge

| Secret | Description |
|--------|-------------|
| `PAT_AUTO_MERGE` | GitHub PAT with write access |

---

## Setting Up Secrets

### Using GitHub CLI

```bash
# Set a secret
gh secret set SECRET_NAME --body "secret-value"

# Set from file (base64 encoded)
base64 -i certificate.p12 | gh secret set DISTRIBUTION_CERTIFICATE_BASE64

# Set a variable
gh variable set VARIABLE_NAME --body "value"
```

### Using GitHub Web UI

1. Repository > Settings > Secrets and variables > Actions
2. Click "New repository secret" or "New repository variable"
3. Enter name and value

---

## Quick Setup Checklist

### Minimum for Backend (Render)
- [ ] `RENDER_API_KEY`
- [ ] `RENDER_STAGING_SERVICE_ID`
- [ ] `RENDER_PRODUCTION_SERVICE_ID`
- [ ] `STAGING_URL`
- [ ] `PRODUCTION_URL`

### Minimum for iOS
- [ ] `DISTRIBUTION_CERTIFICATE_BASE64`
- [ ] `DISTRIBUTION_CERTIFICATE_PASSWORD`
- [ ] `APP_STORE_CONNECT_API_KEY_BASE64`
- [ ] `APP_STORE_KEY_ID`
- [ ] `APP_STORE_ISSUER_ID`

### Minimum for Auth (Supabase)
- [ ] `SUPABASE_URL`
- [ ] `SUPABASE_ANON_KEY`

### Optional but Recommended
- [ ] `DISCORD_WEBHOOK_URL` (notifications)
- [ ] `SENTRY_DSN` (error tracking)
- [ ] `FLUTTER_SENTRY_DSN` (error tracking)
