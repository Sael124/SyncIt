#!/bin/bash
# Azure App Service (Linux) startup — used if configured as custom startup command.
exec gunicorn --bind=0.0.0.0:${PORT:-8000} --timeout 600 wsgi:application
