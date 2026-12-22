"""All settings in one place, read from environment variables."""
import os
from datetime import timedelta, timezone
from urllib.parse import quote

IST = timezone(timedelta(hours=5, minutes=30))

TMS_BASE_URL = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
TMS_API_KEY = os.getenv("TMS_API_KEY", "")          # empty: the app creates its own sandbox tenant
# The address may contain [YOUR-PASSWORD], exactly as Supabase shows it. The password then comes from DB_PASSWORD.
DATABASE_URL = os.getenv("DATABASE_URL", "").replace("[YOUR-PASSWORD]", quote(os.getenv("DB_PASSWORD", "").strip(), safe=""))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# Pretend customers answer only on our own sandbox account, never on a real TMS key.
SIMULATED_SHARE = 0.0 if TMS_API_KEY else float(os.getenv("SIMULATED_SHARE", "0.6"))

EVAL_HOOKS = os.getenv("EVAL_HOOKS", "0") == "1"    # test hooks are off unless this is set
OPS_PASSCODE = os.getenv("OPS_PASSCODE", "ops-demo")

# The TMS allows 30 calls a minute per key. We stop at 28 so a clock difference
# never pushes us over, and background polling may only use 16 of them, so a
# customer who is chatting right now is never stuck behind a sync.
TMS_LIMIT_PER_MIN = int(os.getenv("TMS_LIMIT_PER_MIN", "28"))
TMS_BACKGROUND_LIMIT = int(os.getenv("TMS_BACKGROUND_LIMIT", "16"))
TMS_TESTER_LIMIT = int(os.getenv("TMS_TESTER_LIMIT", "23"))          # testers check the TMS with the same key: leave them room
TMS_TIMEOUT_S = float(os.getenv("TMS_TIMEOUT_S", "8"))
TMS_DEADLINE_S = float(os.getenv("TMS_DEADLINE_S", "100"))

CONTACTS_PER_TICK = int(os.getenv("CONTACTS_PER_TICK", "8"))
CONTACTS_PER_DAY = int(os.getenv("CONTACTS_PER_DAY", "40"))   # pilot cap: start small, raise it when the numbers are good
DEFAULT_REMINDER_MINUTES = 120
MAX_DAYS_AHEAD = 3

# A slot today can be booked only until this hour (IST). The TMS itself accepts
# "today morning" at 5 PM, which would be a visit that can never happen.
TODAY_CUTOFF = {"morning": 10, "afternoon": 14, "evening": 18}
SLOTS = ("morning", "afternoon", "evening")
