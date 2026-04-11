#!/bin/bash
set -e

# Pre-commit hook checks
# Called by .pre-commit-config.yaml

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

case "$1" in
    backend_pytest)
        cd "$PROJECT_ROOT/backend"
        if [ -d "venv" ]; then
            source venv/bin/activate
        fi
        pytest tests/ -x -q --tb=short
        ;;

    flutter_analyze)
        cd "$PROJECT_ROOT/flutter"
        flutter analyze --no-fatal-infos
        ;;

    flutter_test)
        cd "$PROJECT_ROOT/flutter"
        # Run fast subset of tests
        flutter test test/widget_test.dart test/unit/ 2>/dev/null || flutter test
        ;;

    pbxproj_signing)
        # Check for accidental development profile commits in release configs
        cd "$PROJECT_ROOT"
        if git diff --cached --name-only | grep -q "\.pbxproj$"; then
            if git diff --cached | grep -q "Development Profile.*Release"; then
                echo "ERROR: Development Profile found in Release configuration!"
                echo "This usually means Xcode overwrote your signing settings."
                echo "Please revert the pbxproj changes and try again."
                exit 1
            fi
        fi
        ;;

    *)
        echo "Unknown check: $1"
        exit 1
        ;;
esac
