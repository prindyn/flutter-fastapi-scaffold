#!/bin/bash
set -e

# Smoke test for backend deployment
# Usage: ./scripts/smoke_test.sh https://your-api.onrender.com

BASE_URL="${1:-http://localhost:8000}"

echo "Running smoke tests against: $BASE_URL"
echo ""

# Test health endpoint
echo "Testing /health..."
HEALTH_RESPONSE=$(curl -s -w "\n%{http_code}" "$BASE_URL/health")
HEALTH_BODY=$(echo "$HEALTH_RESPONSE" | head -n 1)
HEALTH_CODE=$(echo "$HEALTH_RESPONSE" | tail -n 1)

if [ "$HEALTH_CODE" != "200" ]; then
    echo "FAIL: Health check returned $HEALTH_CODE"
    exit 1
fi

if ! echo "$HEALTH_BODY" | grep -q '"status":"ok"'; then
    echo "FAIL: Health check did not return ok status"
    echo "Response: $HEALTH_BODY"
    exit 1
fi

echo "  Health check: OK"

# Test example endpoint
echo "Testing /api/v1/example/ping..."
PING_CODE=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/v1/example/ping")

if [ "$PING_CODE" != "200" ]; then
    echo "FAIL: Ping endpoint returned $PING_CODE"
    exit 1
fi

echo "  Ping endpoint: OK"

echo ""
echo "All smoke tests passed!"
