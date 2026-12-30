#!/bin/bash

# start.sh - Entrypoint for Memora services
# Uses the first argument, or RAILWAY_SERVICE_ROLE env var, defaulting to 'web'
# Deployments must opt in to development mode: it accepts requests without a login.
export APP_ENV="${APP_ENV:-production}"

ROLE=${1:-${RAILWAY_SERVICE_ROLE:-web}}

if [ "$ROLE" = "worker" ]; then
    if [ "${USE_CELERY_WORKER:-false}" != "true" ]; then
        echo "USE_CELERY_WORKER is not true: the web service runs background jobs itself."
        exit 0
    fi
    echo "Starting Celery worker in the foreground..."
    exec celery -A backend.workers.celery_app worker --loglevel=info --pool=solo -Q celery,indexing,consolidation,maintenance
elif [ "$ROLE" = "web" ]; then
    echo "Initializing Database Schema..."
    python -m backend.scripts.init_schema
    
    echo "Starting FastAPI web server..."
    # The access log would record the login token in the event stream URL.
    # Requests are still logged, without query strings, by the app itself.
    exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log
else
    echo "Error: Must specify 'web' or 'worker' argument/role."
    echo "Usage: ./start.sh [web|worker]"
    exit 1
fi
