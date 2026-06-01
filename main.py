import os

from dotenv import load_dotenv

load_dotenv()

from app import create_app
from app_core.db import MongoConnectionManager, resolve_database_name
from app_core.email_delivery import smtp_status_message

_DEFAULT_PORT = 8001
_flask_app = None


def get_app():
    """Return the Flask app, creating it on first use (safe to import without MONGO_URI)."""
    global _flask_app
    if _flask_app is None:
        _flask_app = create_app()
    return _flask_app


class _AppModuleProxy:
    """Defer ``create_app()`` until first use (imports/tests must not require MONGO_URI)."""

    def __getattr__(self, name):
        return getattr(get_app(), name)

    def __call__(self, environ, start_response):
        """WSGI entry (Gunicorn/uWSGI call ``application(environ, start_response)`` directly)."""
        return get_app()(environ, start_response)


app = _AppModuleProxy()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", _DEFAULT_PORT))
    # 0.0.0.0 listens on all interfaces; use 127.0.0.1 in the browser on this machine.
    host = os.environ.get("SYNCIT_HOST", "0.0.0.0")
    base = f"http://127.0.0.1:{port}"
    print("Starting SyncIt — keep this terminal open while you test in the browser.")
    print(f"  Listen:  {host}:{port}   (in the browser use 127.0.0.1 with that same port number)")
    print(f"  Home:    {base}/")
    print(f"  Log in:  {base}/login")
    print(f"  Admin dashboard (lecturers too): {base}/dashboard/admin")
    print(f"  Sign up: {base}/join   (same form: {base}/register)")
    print(f"  DB check: {base}/api/health/db")
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        _probe = MongoConnectionManager()
        if _probe.check_connection():
            print(f"  [OK] MongoDB Atlas reachable — database «{resolve_database_name()}».")
        else:
            print("  [WARN] MongoDB Atlas not reachable — login, registration, and quizzes will fail.")
            print("         Set MONGO_URI in .env to your Atlas mongodb+srv://... URI and allow your IP in Atlas Network Access.")
        smtp_line = smtp_status_message()
        if smtp_line.startswith("SMTP ready"):
            print(f"  [OK] {smtp_line}")
        else:
            print(f"  [WARN] {smtp_line}")
        _probe.close()
    print("ERR_CONNECTION_REFUSED means nothing is listening: either this process is not running,")
    print("or the URL port does not match PORT (default 8001 unless you set PORT=8010, etc.).")
    try:
        get_app().run(debug=True, host=host, port=port)
    except OSError as exc:
        print(f"Could not listen on {host}:{port} ({exc}). Try another port, e.g. PORT=8010 python3 main.py")
        raise