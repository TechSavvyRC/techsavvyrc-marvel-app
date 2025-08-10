#!/usr/bin/env bash
set -euo pipefail

# Try to initialize DB via either frontend.app.init_user_db or app.init_user_db
python - <<'PY'
try:
    # Prefer frontend.app if module layout uses package
    try:
        from frontend.app import init_user_db
    except Exception:
        from app import init_user_db
except Exception as e:
    print("No init_user_db found or import failed; skipping DB init. Error:", e)
else:
    try:
        print("Initializing user DB (if needed)...")
        init_user_db()
    except Exception as ie:
        print("init_user_db() raised an exception:", ie)
PY

# Exec the requested CMD (e.g., gunicorn)
exec "$@"
