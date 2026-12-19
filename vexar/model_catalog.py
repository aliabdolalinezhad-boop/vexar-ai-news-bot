"""Built-in model catalog for VEXAR AI NEWS BOT.

Everything is fetched directly from Hugging Face (the model host), so users do
not type any links. Each language has its own translator models, and the
writer model is a modern multilingual LLM. Sizes are ``small``, ``medium`` and
``large``.
"""
from __future__ import annotations

from typing import Any

SIZES = ("small", "medium", "large")

# Local AI writer models (rewrite and improve the news text).
LLM_MODELS: dict[str, dict[str, Any]] = {
    "small": {
        "repo": "Qwen/Qwen3.5-0.8B",
        "name": "Qwen3.5 0.8B",
        "kind": "causal",
        "download_gb": 1.8,
        "ram_gb": 4,
        "vram_gb": 3,
        "cpu_ok": True,
    },
    "medium": {
        "repo": "Qwen/Qwen3.5-2B",
        "name": "Qwen3.5 2B",
        "kind": "causal",
        "download_gb": 4.6,
        "ram_gb": 8,
        "vram_gb": 6,
        "cpu_ok": True,
    },
    "large": {
        "repo": "Qwen/Qwen3.5-4B",
        "name": "Qwen3.5 4B",
        "kind": "causal",
        "download_gb": 9.4,
        "ram_gb": 14,
        "vram_gb": 10,
        "cpu_ok": True,
    },
}

# Translation models: English -> target language.
# en needs no translator (news are already English).
TRANSLATORS: dict[str, dict[str, dict[str, Any]]] = {
    "fa": {
        "small": {
            "repo": "persiannlp/mt5-small-parsinlu-translation_en_fa",
            "name": "ParsinLU mT5-small (EN→FA)",
            "kind": "mt5",
            "download_gb": 1.2,
            "ram_gb": 3,
            "vram_gb": 2,
            "cpu_ok": True,
        },
        "medium": {
            "repo": "facebook/nllb-200-distilled-600M",
            "name": "NLLB-200 600M (EN→FA)",
            "kind": "nllb",
            "src_code": "eng_Latn",
            "target_code": "pes_Arab",
            "download_gb": 2.5,
            "ram_gb": 5,
            "vram_gb": 3,
            "cpu_ok": True,
        },
        "large": {
            "repo": "tencent/Hy-MT3-1.8B",
            "name": "Hy-MT3 1.8B (EN→FA)",
            "kind": "causal",
            "target_name": "Persian",
            "target_code": "fa",
            "trust_remote_code": True,
            "download_gb": 3.6,
            "ram_gb": 8,
            "vram_gb": 6,
            "cpu_ok": False,
        },
    },
    "ru": {
        "small": {
            "repo": "Helsinki-NLP/opus-mt-en-ru",
            "name": "OPUS-MT EN→RU",
            "kind": "seq2seq",
            "download_gb": 0.3,
            "ram_gb": 2,
            "vram_gb": 1,
            "cpu_ok": True,
        },
        "medium": {
            "repo": "facebook/nllb-200-distilled-600M",
            "name": "NLLB-200 600M (EN→RU)",
            "kind": "nllb",
            "src_code": "eng_Latn",
            "target_code": "rus_Cyrl",
            "download_gb": 2.5,
            "ram_gb": 5,
            "vram_gb": 3,
            "cpu_ok": True,
        },
        "large": {
            "repo": "tencent/Hy-MT3-1.8B",
            "name": "Hy-MT3 1.8B (EN→RU)",
            "kind": "causal",
            "target_name": "Russian",
            "target_code": "ru",
            "trust_remote_code": True,
            "download_gb": 3.6,
            "ram_gb": 8,
            "vram_gb": 6,
            "cpu_ok": False,
        },
    },
}

LANGUAGE_NAMES = {"en": "English", "fa": "Persian", "ru": "Russian"}

# Online mode: free or low-cost AI providers with an OpenAI-compatible API.
# The model list of each provider is only a hint. Users can load the live list
# from the provider or type any model name.
ONLINE_PROVIDERS: dict[str, dict[str, Any]] = {
    "openrouter": {
        "label": "OpenRouter (free models)",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "nvidia/nemotron-3.5-lightning:free",
        "models": [
            "nvidia/nemotron-3.5-lightning:free",
            "recursive/flint-v1.1:free",
            "liquid/lfm-3-1.7b:free",
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        ],
        "key_url": "https://openrouter.ai/keys",
        "free_only": True,
    },
    "groq": {
        "label": "Groq (free tier)",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "openai/gpt-oss-120b",
        "models": [
            "openai/gpt-oss-120b",
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
        ],
        "key_url": "https://console.groq.com/keys",
        "free_only": False,
    },
    "gemini": {
        "label": "Google Gemini (free tier)",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-3.5-flash-lite",
        "models": [
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash",
            "gemini-2.5-flash-lite",
        ],
        "key_url": "https://aistudio.google.com/apikey",
        "free_only": False,
    },
    "custom": {
        "label": "Custom OpenAI-compatible API",
        "base_url": "",
        "default_model": "",
        "models": [],
        "key_url": "",
        "free_only": False,
    },
}

DEFAULT_ONLINE_PROVIDER = "openrouter"


def online_provider(name: str) -> dict[str, Any]:
    key = str(name or "").strip().lower()
    if key not in ONLINE_PROVIDERS:
        key = DEFAULT_ONLINE_PROVIDER
    return dict(ONLINE_PROVIDERS[key])


def online_providers_payload() -> dict[str, dict[str, Any]]:
    return {key: dict(value) for key, value in ONLINE_PROVIDERS.items()}


def normalize_language(language: str) -> str:
    language = str(language or "").strip().lower()
    if language in ("en", "fa", "ru"):
        return language
    return "fa"


def llm_spec(size: str) -> dict[str, Any]:
    return dict(LLM_MODELS.get(size) or LLM_MODELS["medium"])


def translator_spec(language: str, size: str) -> dict[str, Any] | None:
    language = normalize_language(language)
    if language == "en":
        return None
    models = TRANSLATORS.get(language) or TRANSLATORS["fa"]
    return dict(models.get(size) or models["small"])


def target_specs(language: str, llm_size: str, translate_size: str) -> dict[str, dict[str, Any]]:
    """Return active model targets: llm always, translate only when needed."""
    language = normalize_language(language)
    targets = {"llm": llm_spec(llm_size)}
    tr = translator_spec(language, translate_size)
    if tr is not None:
        targets["translate"] = tr
    return targets


def target_paths(language: str, llm_size: str, translate_size: str) -> dict[str, str]:
    """Relative model folders (inside models/) for each target."""
    language = normalize_language(language)
    llm = llm_spec(llm_size)
    paths = {"llm": f"models/{language}/llm-{llm_size}-{llm['repo'].split('/')[-1].lower()}"}
    tr = translator_spec(language, translate_size)
    if tr is not None:
        paths["translate"] = (
            f"models/{language}/translate-{translate_size}-{tr['repo'].split('/')[-1].lower()}"
        )
    return paths


def catalog_payload(settings: dict[str, Any]) -> dict[str, Any]:
    language = normalize_language(settings.get("language"))
    selected = settings.get("models", {})
    return {
        "language": language,
        "language_name": LANGUAGE_NAMES.get(language, language),
        "mode": selected.get("mode", "local"),
        "llm_size": selected.get("llm_size", "medium"),
        "translate_size": selected.get("translate_size", "small"),
        "sizes": list(SIZES),
        "llm": LLM_MODELS,
        "translators": TRANSLATORS.get(language, {}) if language != "en" else {},
        "needs_translator": language != "en",
    }
