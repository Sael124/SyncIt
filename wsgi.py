"""WSGI entrypoint, e.g. ``gunicorn wsgi:app`` or Apache ``WSGIScriptAlias``."""

from app import create_app

app = create_app()
application = app
