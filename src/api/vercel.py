"""Vercel entrypoint; the public API is mounted at /api."""

from src.api.main import app_factory

app = app_factory(root_path="/api")
