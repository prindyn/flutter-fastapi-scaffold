#!/bin/bash
set -e

# Development server management script
# Usage:
#   ./scripts/dev.sh           # Start all services
#   ./scripts/dev.sh backend   # Start backend only
#   ./scripts/dev.sh down      # Stop all services
#   ./scripts/dev.sh logs      # Tail logs
#   ./scripts/dev.sh rebuild   # Rebuild and start

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

case "${1:-start}" in
    start|up)
        echo "Starting development services..."
        docker-compose up -d
        echo ""
        echo "Services started!"
        echo "  Backend: http://localhost:8000"
        echo "  API Docs: http://localhost:8000/docs"
        echo ""
        echo "Run './scripts/dev.sh logs' to see logs"
        ;;

    backend)
        echo "Starting backend only..."
        docker-compose up -d backend
        ;;

    down|stop)
        echo "Stopping services..."
        docker-compose down
        ;;

    logs)
        docker-compose logs -f
        ;;

    rebuild)
        echo "Rebuilding and starting..."
        docker-compose down
        docker-compose build --no-cache
        docker-compose up -d
        ;;

    *)
        echo "Usage: $0 {start|backend|down|logs|rebuild}"
        exit 1
        ;;
esac
