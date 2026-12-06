"""Shared settings for FastAPI and Alembic."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Resolve the root .env independently of the process's working directory.
# Existing environment variables take precedence over the local file.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required. Copy .env.example to .env.")
