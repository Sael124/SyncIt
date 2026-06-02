"""WSGI entrypoint, e.g. ``gunicorn wsgi:app`` or Apache ``WSGIScriptAlias``."""

from main import app

application = app
