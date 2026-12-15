import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = os.environ.get("APP_NAME", "KenMD Employee Portal")
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "mysql+pymysql://kenmd:kenmd@127.0.0.1:3308/kenmd_ess",
)
SESSION_SECRET = os.environ.get("SESSION_SECRET", "kenmd-ess-local-dev-secret")
COMPANY_NAME = "KenMD"
COMPANY_LEGAL = "Mock Limited"
CURRENCY = "KES"
