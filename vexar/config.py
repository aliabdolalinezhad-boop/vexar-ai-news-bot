from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# تنظیمات
# In a packaged exe (PyInstaller), BASE_DIR is the folder next to the exe so
# data, models and logs stay writable. RESOURCE_DIR is the bundled read-only
# folder that holds the dashboard UI and model manifests.
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    RESOURCE_DIR = BASE_DIR
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
CHANNEL_ID = os.getenv("CHANNEL_ID", "@vexarcorp").strip()
AUTO_INTERVAL_MINUTES = int(os.getenv("AUTO_INTERVAL_MINUTES", "30"))
DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "sent_articles.db")))
MODEL_DIR = Path(os.getenv("MODEL_DIR", str(BASE_DIR / "models")))
MODEL_MT5_EN_FA = Path(os.getenv("MODEL_MT5_EN_FA", str(MODEL_DIR / "mt5-en-fa")))
MODEL_OPUS_EN_FA = Path(os.getenv("MODEL_OPUS_EN_FA", str(MODEL_DIR / "opus-mt-en-fa")))
MODEL_LOCAL_LLM = Path(
    os.getenv("MODEL_LOCAL_LLM", str(MODEL_DIR / "qwen2.5-1.5b-instruct"))
)
LOCAL_LLM_ENABLED = os.getenv("LOCAL_LLM_ENABLED", "1") == "1"
ALLOW_REPOST = os.getenv("ALLOW_REPOST", "0") == "1"

# Active settings from the dashboard (overwritten by settings_store.apply_to_config).
ACTIVE_LANGUAGE = "fa"
MODELS_MODE = "local"
ACTIVE_LLM_PATH = MODEL_LOCAL_LLM
ACTIVE_TRANSLATE_PATH: Path | None = None

# Online model mode (OpenAI-compatible API). Used when models mode is "online".
# Values from the dashboard are applied by settings_store.apply_to_config().
# These ENV_* values are the fallback when nothing is saved in the dashboard.
ENV_ONLINE_API_URL = os.getenv("ONLINE_API_URL", "").strip()
ENV_ONLINE_API_KEY = os.getenv("ONLINE_API_KEY", "").strip()
ENV_ONLINE_MODEL = os.getenv("ONLINE_MODEL", "").strip()
ONLINE_API_URL = ENV_ONLINE_API_URL
ONLINE_API_KEY = ENV_ONLINE_API_KEY
ONLINE_MODEL = ENV_ONLINE_MODEL

RSS_FEEDS = {
    "IGN": "https://www.ign.com/articles?format=rss",
    "GameSpot": "https://www.gamespot.com/feeds/news/",
    "PCGamer": "https://www.pcgamer.com/rss/",
    "Variety": "https://variety.com/feed/",
    "HollywoodReporter": "https://www.hollywoodreporter.com/feed/",
}

CATEGORIES = {
    "gaming": ["IGN", "GameSpot", "PCGamer"],
    "playstation": ["IGN", "GameSpot"],
    "pc": ["PCGamer", "GameSpot"],
    "hollywood": ["Variety", "HollywoodReporter"],
    "all": list(RSS_FEEDS),
}

PROJECT_VERSION = "Vexar Final 1.0"
APP_NAME = "VEXAR AI NEWS BOT"
ROTATION_FILE = BASE_DIR / "rotation.idx"
ROTATION_ORDER = ["gaming", "playstation", "pc", "hollywood"]
CATEGORY_TAGS = {
    "gaming": ["#گیمینگ", "#بازی"],
    "playstation": ["#PlayStation", "#پلی_استیشن"],
    "pc": ["#PCGaming", "#بازی_کامپیوتری"],
    "hollywood": ["#هالیوود", "#سینما"],
    "all": ["#اخبار_بازی"],
}

HEADERS = {
    "User-Agent": "VexarNewsBot/3.0 (+https://t.me/vexarcorp)",
    "Accept-Language": "en-US,en;q=0.9",
}

# چند اصطلاح پرتکرار در خبرهای بازی و سرگرمی
TERM_FIXES = {
    "طراح پروژه": "کارگردان خلاق",
    "طراح خلاق": "کارگردان خلاق",
    "مدیر خلاقیت": "کارگردان خلاق",
    "سرنوشت ۲": "Destiny 2",
    "سرنوشت 2": "Destiny 2",
    "ماراتن": "Marathon",
    "پلی استیشن": "پلی‌استیشن",
    "بازی سازی": "بازی‌سازی",
    "استودیو بازی سازی": "استودیوی بازی‌سازی",
    "فیلم ویدئویی": "فیلم اقتباسی از بازی ویدیویی",
}
