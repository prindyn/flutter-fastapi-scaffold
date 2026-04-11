#!/bin/bash
set -e

# Test runner script
# Usage:
#   ./scripts/test.sh           # Run all tests
#   ./scripts/test.sh backend   # Backend tests only
#   ./scripts/test.sh flutter   # Flutter tests only
#   ./scripts/test.sh coverage  # Run with coverage

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

run_backend_tests() {
    echo "Running backend tests..."
    cd "$PROJECT_ROOT/backend"

    if [ -d "venv" ]; then
        source venv/bin/activate
    fi

    if [ "$1" = "coverage" ]; then
        pytest --cov=app --cov-report=html --cov-report=term
        echo "Coverage report: backend/htmlcov/index.html"
    else
        pytest -x -q
    fi
}

run_flutter_tests() {
    echo "Running Flutter tests..."
    cd "$PROJECT_ROOT/flutter"
    flutter test
}

case "${1:-all}" in
    all)
        run_backend_tests
        run_flutter_tests
        ;;

    backend)
        run_backend_tests "${2:-}"
        ;;

    flutter)
        run_flutter_tests
        ;;

    coverage)
        run_backend_tests coverage
        ;;

    *)
        echo "Usage: $0 {all|backend|flutter|coverage}"
        exit 1
        ;;
esac

echo ""
echo "All tests passed!"
