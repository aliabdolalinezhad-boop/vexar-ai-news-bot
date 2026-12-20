from __future__ import annotations

import re

from . import config, model_catalog, models, state
from .logging_setup import logger

LANGUAGE_NAMES = {"fa": "Persian", "ru": "Russian", "en": "English"}


# ترجمه و آماده‌سازی متن

def normalize_persian_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "")
    text = text.replace(" .", ".").replace(" ,", ",")
    text = text.replace(" ?", "؟").replace(" !", "!")
    return text.strip()


def normalize_ru_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def normalize_fa_terms(text: str) -> str:
    text = normalize_persian_text(text)
    for source, target in config.TERM_FIXES.items():
        text = text.replace(source, target)
    return normalize_persian_text(text)


def has_persian_text(text: str, minimum: int = 15) -> bool:
    chars = re.findall(r"[\u0600-\u06FF]", text or "")
    latin = re.findall(r"[A-Za-z]", text or "")
    return len(chars) >= minimum and len(latin) <= max(20, len(chars) * 1.2)


def has_russian_text(text: str, minimum: int = 15) -> bool:
    chars = re.findall(r"[\u0400-\u04FF]", text or "")
    latin = re.findall(r"[A-Za-z]", text or "")
    return len(chars) >= minimum and len(latin) <= max(30, len(chars) * 1.5)


def has_english_text(text: str, minimum: int = 15) -> bool:
    latin = re.findall(r"[A-Za-z]", text or "")
    return len(latin) >= minimum


def has_language_text(text: str, language: str, minimum: int = 15) -> bool:
    language = model_catalog.normalize_language(language)
    if language == "ru":
        return has_russian_text(text, minimum)
    if language == "en":
        return has_english_text(text, minimum)
    return has_persian_text(text, minimum)


def normalize_for_language(text: str, language: str) -> str:
    if model_catalog.normalize_language(language) == "fa":
        return normalize_fa_terms(text)
    return normalize_ru_text(text)


def _translate_with_loaded(text: str, language: str) -> tuple[str, str]:
    """Return (text, engine_name)."""
    language = model_catalog.normalize_language(language)
    if language == "fa":
        if models.mt5_model is not None:
            try:
                translated = normalize_fa_terms(models.translate_mt5(text))
                if translated:
                    state.runtime_stats["translation_mt5"] += 1
                    return translated, "mt5"
            except Exception as exc:
                state.runtime_stats["errors"] += 1
                logger.warning("ترجمه با MT5 ناموفق بود: %s", exc)
        if models.opus_model is not None:
            try:
                translated = normalize_fa_terms(models.translate_opus(text))
                if translated:
                    state.runtime_stats["translation_opus"] += 1
                    return translated, "opus"
            except Exception as exc:
                state.runtime_stats["errors"] += 1
                logger.warning("ترجمه با OPUS ناموفق بود: %s", exc)
    if models.translator_model is not None:
        try:
            translated = models.translate_active(text, language)
            translated = normalize_for_language(translated, language)
            if translated:
                state.runtime_stats["translation_local"] += 1
                return translated, "local"
        except Exception as exc:
            state.runtime_stats["errors"] += 1
            logger.warning("ترجمه با مدل محلی ناموفق بود: %s", exc)
    return "", ""


def translate_text(text: str, language: str) -> str:
    if not text:
        return ""
    language = model_catalog.normalize_language(language)
    if language == "en":
        return text
    if getattr(config, "MODELS_MODE", "local") == "online" and models.online_configured():
        try:
            answer = models.online_chat(
                [
                    {
                        "role": "system",
                        "content": (
                            f"Translate the user text to {LANGUAGE_NAMES.get(language, language)}. "
                            "Return only the translation, with no explanation."
                        ),
                    },
                    {"role": "user", "content": text},
                ],
                # Reasoning models need room to think before the translation.
                max_tokens=2500,
            )
            answer = normalize_for_language(answer, language)
            if answer:
                state.runtime_stats["translation_online"] += 1
                return answer
        except Exception as exc:
            state.runtime_stats["errors"] += 1
            logger.warning("ترجمه با مدل آنلاین ناموفق بود: %s", exc)
    translated, _ = _translate_with_loaded(text, language)
    if translated:
        return translated
    state.runtime_stats["translation_unavailable"] += 1
    return ""


def translate_to_fa(text: str) -> str:
    return translate_text(text, "fa")


def _llm_prompt(language: str, title_en: str, body_en: str, title_t: str, body_t: str) -> tuple[str, str]:
    language = model_catalog.normalize_language(language)
    if language == "fa":
        system = "پاسخ را فقط به فارسی و به شکل یک خبر کوتاه بده."
        prompt = f"""
تو ویراستار کانال خبری فارسی Vexar هستی.

متن اصلی انگلیسی:
{title_en}
{body_en[:3500]}

ترجمه اولیه فارسی:
{title_t}
{body_t[:2500]}

قوانین:
- مفهوم را منتقل کن؛ ترجمه کلمه به کلمه ممنوع.
- هیچ اطلاعات جدیدی اضافه نکن.
- نام بازی، فیلم، شرکت و شخص را بی دلیل ترجمه نکن.
- creative director = کارگردان خلاق
- shoots down rumors = شایعات را رد می‌کند
- rumored merge = ادغام احتمالی
- videogame movie = فیلم اقتباسی از بازی ویدیویی
- تیتر کوتاه و خبری باشد.
- متن فقط دو پاراگراف کوتاه باشد.
- متن اصلی باید فارسی باشد. نام‌های انگلیسی مجاز هستند.
- هشتگ تولید نکن.

فقط این دو خط را برگردان:
TITLE: ...
BODY: ...
""".strip()
        return system, prompt
    if language == "ru":
        system = "Answer only in Russian as a short news post."
        prompt = f"""
You are the editor of the Vexar Russian news channel.

Original English text:
{title_en}
{body_en[:3500]}

First Russian translation:
{title_t}
{body_t[:2500]}

Rules:
- Keep the meaning. Do not translate word by word.
- Do not add new facts.
- Keep names of games, films, companies and people in English.
- The headline must be short and news-like.
- The body must be two short paragraphs, in Russian.
- Do not add hashtags.

Return only these two lines:
TITLE: ...
BODY: ...
""".strip()
        return system, prompt
    system = "Answer only in English as a short news post."
    prompt = f"""
You are the editor of the Vexar English news channel.

Original text:
{title_en}
{body_en[:3500]}

Rules:
- Keep the meaning. Write clear, short news copy.
- Do not add new facts.
- The headline must be short and news-like.
- The body must be two short paragraphs.
- Do not add hashtags.

Return only these two lines:
TITLE: ...
BODY: ...
""".strip()
    return system, prompt


def improve_with_llm(
    title_en: str,
    body_en: str,
    title_t: str,
    body_t: str,
    category: str,
    lang: str = "fa",
):
    lang = model_catalog.normalize_language(lang)
    local_title = normalize_for_language(title_t, lang)
    local_body = normalize_for_language(body_t, lang)
    if lang == "fa":
        tags = config.CATEGORY_TAGS.get(category, [])[:2]
    else:
        tags = []

    if getattr(config, "MODELS_MODE", "local") == "online" and models.online_configured():
        try:
            system, prompt = _llm_prompt(lang, title_en, body_en, local_title, local_body)
            # Reasoning models need a large budget for thinking before the answer.
            answer = models.online_chat(
                [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                max_tokens=5000,
            )
            parsed = _parse_llm_answer(answer, lang, local_title, local_body, tags, category)
            if parsed is not None:
                state.runtime_stats["llm_online"] += 1
                return parsed
        except Exception as exc:
            state.runtime_stats["errors"] += 1
            logger.warning("بازنویسی با مدل آنلاین ناموفق بود: %s", exc)

    if models.local_llm_model is None or models.local_llm_tokenizer is None:
        state.runtime_stats["llm_fallback"] += 1
        return local_title, local_body, tags

    system, prompt = _llm_prompt(lang, title_en, body_en, local_title, local_body)
    try:
        answer = models.run_causal(
            models.local_llm_model,
            models.local_llm_tokenizer,
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            max_new_tokens=300,
        ).replace("###", "")
        parsed = _parse_llm_answer(answer, lang, local_title, local_body, tags, category)
        if parsed is None:
            state.runtime_stats["llm_fallback"] += 1
            return local_title, local_body, tags
        return parsed
    except Exception as exc:
        state.runtime_stats["errors"] += 1
        state.runtime_stats["llm_fallback"] += 1
        logger.warning("بازنویسی با LLM ناموفق بود: %s", exc)
        return local_title, local_body, tags


def _parse_llm_answer(answer, lang, local_title, local_body, tags, category):
    title_match = re.search(r"TITLE\s*:\s*(.+?)(?=\n\s*BODY\s*:|$)", answer, re.I | re.S)
    body_match = re.search(r"BODY\s*:\s*(.+)$", answer, re.I | re.S)
    if not title_match or not body_match:
        return None
    result_title = normalize_for_language(title_match.group(1), lang)
    result_body = normalize_for_language(body_match.group(1), lang)
    if not has_language_text(result_title, lang, 8) or not has_language_text(result_body, lang, 30):
        return None
    if not tags and lang != "en":
        tags = _default_tags(category, lang)
    state.runtime_stats["llm_success"] += 1
    state.runtime_stats["rewritten"] += 1
    return result_title, result_body, tags


def _default_tags(category: str, lang: str) -> list[str]:
    if lang == "ru":
        return ["#" + category.replace(" ", "_"), "#новости"]
    return []
