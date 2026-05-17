import os

from app import create_app
from app_core.db import MongoConnectionManager, resolve_database_name

app = create_app()

_DEFAULT_PORT = 8001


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
    _probe = MongoConnectionManager()
    if _probe.check_connection():
        print(f"  [OK] MongoDB Atlas reachable — database «{resolve_database_name()}».")
    else:
        print("  [WARN] MongoDB Atlas not reachable — login, registration, and quizzes will fail.")
        print("         Set MONGO_URI in .env to your Atlas mongodb+srv://... URI and allow your IP in Atlas Network Access.")
    _probe.close()
    print("ERR_CONNECTION_REFUSED means nothing is listening: either this process is not running,")
    print("or the URL port does not match PORT (default 8001 unless you set PORT=8010, etc.).")
    try:
        app.run(debug=True, host=host, port=port)
    except OSError as exc:
        print(f"Could not listen on {host}:{port} ({exc}). Try another port, e.g. PORT=8010 python3 main.py")
        raise