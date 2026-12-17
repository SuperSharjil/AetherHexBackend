import os
import sys
from pathlib import Path

# Allow importing the application package when pytest is run from anywhere.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Provide defaults so the app can be imported without a local .env file.
os.environ.setdefault("ENV", "test")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg2://test:test@localhost:5432/aether_hex_test",
)
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
