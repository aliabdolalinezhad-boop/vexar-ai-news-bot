"""Credits for VEXAR AI NEWS BOT and the open-source parts it uses."""
from __future__ import annotations

APP_AUTHOR = "vegzam"
APP_EMAIL = "aliabdolalinezhad@gmail.com"
APP_GITHUB = "https://github.com/vegzam"

# Third-party parts that ship with or support the app.
THIRD_PARTY = [
    {"name": "Python", "role": "Runtime", "license": "PSF License"},
    {"name": "PyTorch", "role": "Local AI models", "license": "BSD-3-Clause"},
    {"name": "Hugging Face Transformers", "role": "Local AI models", "license": "Apache-2.0"},
    {"name": "sentencepiece", "role": "Translation tokenizer", "license": "Apache-2.0"},
    {"name": "python-telegram-bot", "role": "Telegram publishing", "license": "LGPL-3.0"},
    {"name": "pywebview + Microsoft Edge WebView2", "role": "Desktop window", "license": "BSD-3-Clause"},
    {"name": "Inno Setup", "role": "Windows installer", "license": "Inno Setup License"},
    {"name": "Hugging Face Hub", "role": "Model downloads", "license": "Apache-2.0"},
]


def credits_payload() -> dict:
    return {
        "author": APP_AUTHOR,
        "email": APP_EMAIL,
        "github": APP_GITHUB,
        "third_party": list(THIRD_PARTY),
    }
