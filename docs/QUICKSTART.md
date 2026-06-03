# Quick Start Guide

Get your app running in under 10 minutes.

## Prerequisites

- Python 3.12+
- Flutter 3.24+
- Docker (optional, for local backend)
- GitHub account (for CI/CD)

## Step 1: Clone and Configure (2 min)

```bash
# Clone the scaffold
git clone <your-repo> my-app
cd my-app

# Edit configuration
vim scaffold.config.yaml
```

Update these values:
```yaml
project:
  name: "my-app"                    # lowercase, hyphens
  display_name: "My App"            # Human readable
  bundle_id: "com.example.myapp"    # iOS bundle ID
```

## Step 2: Run Setup (2 min)

```bash
./setup.sh
# Choose option 1 (Everything)
```

This creates environment files, installs dependencies, and configures git.

## Step 3: Configure Environment (2 min)

```bash
# Backend - set your database URL
vim backend/.env

# Flutter - set API URL
vim flutter/.env
```

Minimum required:
```env
# backend/.env
DATABASE_URL=sqlite:///./app.db
SECRET_KEY=your-random-secret-key

# flutter/.env
API_BASE_URL=http://localhost:8000
```

## Step 4: Start Development (1 min)

Terminal 1 - Backend:
```bash
./scripts/run-dev
```

Terminal 2 - Flutter:
```bash
cd flutter
flutter run
```

## Step 5: Verify It Works

1. Open http://localhost:8000/docs - API documentation
2. Open http://localhost:8000/health - Health check
3. Flutter app should load and connect to backend

## Next Steps

### Add CI/CD (requires GitHub)

1. Push to GitHub
2. Add secrets (see docs/SECRETS.md)
3. Create first PR to test CI

### Deploy Backend (Render.com)

1. Create Render account
2. Create new Web Service from GitHub
3. Set environment variables
4. Add `RENDER_API_KEY` to GitHub secrets

### Deploy iOS (TestFlight)

1. Create App Store Connect app
2. Export signing certificate
3. Add secrets to GitHub
4. Push to main branch

## Common Issues

### "Cannot connect to backend"

Check that the backend is running:
```bash
curl http://localhost:8000/health
```

### "Flutter packages not found"

Run:
```bash
cd flutter
flutter pub get
```

### "Pre-commit hooks failing"

Run manually to see errors:
```bash
cd backend && pytest
cd flutter && flutter analyze
```

## Architecture Overview

```
┌─────────────────┐         ┌─────────────────┐
│   Flutter App   │ ◄─────► │  FastAPI Backend│
│   (iOS/Android) │  HTTP   │   (Python)      │
└─────────────────┘         └─────────────────┘
                                    │
                            ┌───────┴───────┐
                            │   Database    │
                            │  (PostgreSQL) │
                            └───────────────┘
```

## File Structure Reference

```
backend/
├── app/
│   ├── api/v1/endpoints/   # Add your endpoints here
│   ├── services/           # Business logic
│   └── models/             # Database models
└── tests/                  # Backend tests

flutter/
├── lib/
│   ├── screens/            # UI screens
│   ├── providers/          # State management
│   └── services/           # API client
└── test/                   # Flutter tests
```
