from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

try:
    import torch
except ImportError:
    torch = None

try:
    from transformers import AutoModelForCausalLM, AutoModelForSeq2SeqLM, AutoTokenizer
    from transformers import T5ForConditionalGeneration, T5TokenizerFast
except ImportError:
    AutoModelForCausalLM = None
    AutoModelForSeq2SeqLM = None
    AutoTokenizer = None
    T5ForConditionalGeneration = None
    T5TokenizerFast = None

try:
    from transformers import AutoModelForMultimodalLM
except Exception:  # older transformers
    AutoModelForMultimodalLM = None

from . import config, model_catalog
from .logging_setup import logger

# مدل‌ها در زمان راه‌اندازی ربات بارگذاری می‌شوند
DEVICE = "cuda" if torch is not None and torch.cuda.is_available() else "cpu"
mt5_tokenizer = None
mt5_model = None
opus_tokenizer = None
opus_model = None
local_llm_tokenizer = None
local_llm_model = None
local_llm_name = ""
translator_tokenizer = None
translator_model = None
translator_kind = ""
translator_spec: dict = {}
translator_language = ""


def active_language() -> str:
    return model_catalog.normalize_language(getattr(config, "ACTIVE_LANGUAGE", "fa"))


def _resolve_paths() -> tuple[object, object]:
    language = active_language()
    models = {}
    try:
        from . import settings_store

        models = settings_store.load_settings().get("models") or {}
    except Exception:
        models = {}
    paths = model_catalog.target_paths(
        language,
        str(models.get("llm_size") or "medium"),
        str(models.get("translate_size") or "small"),
    )
    llm_path = config.BASE_DIR / paths["llm"]
    tr_path = config.BASE_DIR / paths["translate"] if "translate" in paths else None
    return llm_path, tr_path


def _load_causal(folder: str):
    cls = AutoModelForCausalLM or AutoModelForMultimodalLM
    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    kwargs = {"local_files_only": True, "trust_remote_code": True}
    if torch is not None and DEVICE == "cuda":
        kwargs["dtype"] = torch.bfloat16
        kwargs["device_map"] = "auto"
    else:
        kwargs["dtype"] = torch.float32 if torch is not None else None
    model = cls.from_pretrained(folder, **kwargs)
    if DEVICE != "cuda":
        model = model.to(DEVICE)
    model.eval()
    return tokenizer, model


def load_local_models() -> None:
    global mt5_tokenizer, mt5_model, opus_tokenizer, opus_model
    global local_llm_tokenizer, local_llm_model, local_llm_name
    global translator_tokenizer, translator_model, translator_kind, translator_spec, translator_language

    if torch is None or AutoTokenizer is None:
        logger.error("وابستگی‌های مدل‌های محلی نصب نیستند؛ requirements.txt را نصب کنید.")
        return

    # Legacy model folders (kept so old installs and tests keep working).
    if config.MODEL_MT5_EN_FA.is_dir():
        try:
            logger.info("در حال بارگذاری مدل MT5 از %s", config.MODEL_MT5_EN_FA)
            mt5_tokenizer = T5TokenizerFast.from_pretrained(
                str(config.MODEL_MT5_EN_FA), local_files_only=True
            )
            mt5_model = T5ForConditionalGeneration.from_pretrained(
                str(config.MODEL_MT5_EN_FA), local_files_only=True
            ).to(DEVICE)
            mt5_model.eval()
            logger.info("مدل MT5 آماده است")
        except Exception as exc:
            logger.exception("بارگذاری MT5 ناموفق بود: %s", exc)

    if config.MODEL_OPUS_EN_FA.is_dir():
        try:
            logger.info("در حال بارگذاری مدل OPUS از %s", config.MODEL_OPUS_EN_FA)
            opus_tokenizer = AutoTokenizer.from_pretrained(
                str(config.MODEL_OPUS_EN_FA), local_files_only=True
            )
            opus_model = AutoModelForSeq2SeqLM.from_pretrained(
                str(config.MODEL_OPUS_EN_FA), local_files_only=True
            ).to(DEVICE)
            opus_model.eval()
            logger.info("مدل OPUS آماده است")
        except Exception as exc:
            logger.exception("بارگذاری OPUS ناموفق بود: %s", exc)

    language = active_language()
    _settings = {}
    try:
        from . import settings_store

        _settings = settings_store.load_settings()
    except Exception:
        pass
    sizes = _settings.get("models") or {}
    llm_path, tr_path = _resolve_paths()

    translator_spec = {}
    if language != "en" and tr_path is not None and tr_path.is_dir() and any(tr_path.iterdir()):
        spec = model_catalog.translator_spec(language, str(sizes.get("translate_size") or "small")) or {}
        try:
            logger.info("در حال بارگذاری مترجم %s از %s", spec.get("name"), tr_path)
            translator_language = language
            translator_kind = spec.get("kind", "seq2seq")
            translator_spec = spec
            if translator_kind == "causal":
                if AutoModelForCausalLM is None:
                    raise RuntimeError("transformers does not support AutoModelForCausalLM.")
                translator_tokenizer, translator_model = _load_causal_with_trust(str(tr_path))
            else:
                tok_kwargs = {"local_files_only": True}
                if translator_kind == "nllb" and spec.get("src_code"):
                    tok_kwargs["src_lang"] = spec["src_code"]
                translator_tokenizer = AutoTokenizer.from_pretrained(str(tr_path), **tok_kwargs)
                translator_model = AutoModelForSeq2SeqLM.from_pretrained(
                    str(tr_path), local_files_only=True
                ).to(DEVICE)
                translator_model.eval()
            logger.info("مترجم آماده است: %s", spec.get("name"))
        except Exception as exc:
            logger.exception("بارگذاری مترجم ناموفق بود: %s", exc)
            translator_model = None
            translator_tokenizer = None
            translator_kind = ""
    else:
        logger.info("مترجم محلی فعال نیست (زبان: %s)", language)

    if config.LOCAL_LLM_ENABLED and llm_path is not None and llm_path.is_dir() and any(llm_path.iterdir()):
        try:
            logger.info("در حال بارگذاری مدل زبانی از %s", llm_path)
            local_llm_tokenizer, local_llm_model = _load_causal(str(llm_path))
            llm_spec = model_catalog.llm_spec(str(sizes.get("llm_size") or "medium"))
            local_llm_name = llm_spec.get("name", "Qwen3.5")
            logger.info("مدل زبانی محلی آماده است: %s", local_llm_name)
        except Exception as exc:
            logger.exception("بارگذاری مدل زبانی ناموفق بود: %s", exc)
            local_llm_model = None
            local_llm_tokenizer = None
    else:
        logger.info("مدل زبانی محلی پیدا نشد یا غیرفعال است")


def _load_causal_with_trust(folder: str):
    cls = AutoModelForCausalLM
    tokenizer = AutoTokenizer.from_pretrained(
        folder, local_files_only=True, trust_remote_code=True
    )
    kwargs = {"local_files_only": True, "trust_remote_code": True}
    if torch is not None and DEVICE == "cuda":
        kwargs["dtype"] = torch.bfloat16
        kwargs["device_map"] = "auto"
    else:
        kwargs["dtype"] = torch.float32 if torch is not None else None
    model = cls.from_pretrained(folder, **kwargs)
    if DEVICE != "cuda":
        model = model.to(DEVICE)
    model.eval()
    return tokenizer, model


def translate_mt5(text: str) -> str:
    inputs = mt5_tokenizer(text, return_tensors="pt", truncation=True, max_length=512).to(DEVICE)
    with torch.inference_mode():
        outputs = mt5_model.generate(
            **inputs, max_length=400, num_beams=5, no_repeat_ngram_size=2
        )
    return mt5_tokenizer.decode(outputs[0], skip_special_tokens=True)


def translate_opus(text: str) -> str:
    inputs = opus_tokenizer(text, return_tensors="pt", truncation=True, max_length=512).to(DEVICE)
    with torch.inference_mode():
        outputs = opus_model.generate(**inputs, max_length=400, num_beams=4)
    return opus_tokenizer.decode(outputs[0], skip_special_tokens=True)


def translate_active(text: str, language: str) -> str:
    """Translate English text to the active language with the loaded translator."""
    if translator_model is None or translator_tokenizer is None:
        return ""
    kind = translator_kind or "seq2seq"
    if kind == "causal":
        result = run_causal(
            translator_model,
            translator_tokenizer,
            [
                {
                    "role": "user",
                    "content": (
                        "Translate the following text into "
                        f"{translator_spec.get('target_name', language)}. "
                        "Note that you should only output the translated result "
                        f"without any additional explanation:\n\n{text}"
                    ),
                }
            ],
            max_new_tokens=512,
        )
        return result
    if kind == "nllb":
        inputs = translator_tokenizer(text, return_tensors="pt", truncation=True, max_length=512).to(DEVICE)
        forced = None
        try:
            forced = translator_tokenizer.convert_tokens_to_ids(translator_spec.get("target_code", "eng_Latn"))
            if forced == translator_tokenizer.unk_token_id:
                forced = None
        except Exception:
            forced = None
        with torch.inference_mode():
            kwargs = {"max_length": 400, "num_beams": 4}
            if forced is not None:
                kwargs["forced_bos_token_id"] = forced
            outputs = translator_model.generate(**inputs, **kwargs)
        return translator_tokenizer.decode(outputs[0], skip_special_tokens=True)
    # seq2seq / mt5
    inputs = translator_tokenizer(text, return_tensors="pt", truncation=True, max_length=512).to(DEVICE)
    with torch.inference_mode():
        outputs = translator_model.generate(**inputs, max_length=400, num_beams=4)
    return translator_tokenizer.decode(outputs[0], skip_special_tokens=True)


def run_causal(model, tokenizer, messages, max_new_tokens: int = 400) -> str:
    encoded = tokenizer.apply_chat_template(
        messages,
        add_generation_prompt=True,
        tokenize=True,
        return_tensors="pt",
        return_dict=True,
    )
    input_ids = encoded["input_ids"].to(model.device)
    attention_mask = encoded["attention_mask"].to(model.device)
    with torch.inference_mode():
        outputs = model.generate(
            input_ids=input_ids,
            attention_mask=attention_mask,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            repetition_penalty=1.05,
            pad_token_id=tokenizer.eos_token_id,
        )
    return tokenizer.decode(
        outputs[0][input_ids.shape[-1]:], skip_special_tokens=True
    ).strip()


def online_configured() -> bool:
    return bool(config.ONLINE_API_URL and config.ONLINE_MODEL)


def _message_text(message: dict) -> str:
    """Return the text of an assistant message (string or list of parts)."""
    content = message.get("content")
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        content = "".join(parts)
    if isinstance(content, str):
        return content.strip()
    return ""


def online_chat(messages: list[dict[str, str]], max_tokens: int = 500) -> str:
    """Call an OpenAI-compatible online model endpoint."""
    if not online_configured():
        raise RuntimeError(
            "Online model is not configured. Pick a provider and paste an API key on the System page."
        )
    url = config.ONLINE_API_URL.rstrip("/")
    if not url.endswith("/chat/completions"):
        url = url + "/chat/completions"
    budget = max_tokens
    for attempt in range(2):
        payload = json.dumps(
            {
                "model": config.ONLINE_MODEL,
                "messages": messages,
                "max_tokens": budget,
                "temperature": 0.2,
            }
        ).encode("utf-8")
        data = _online_json(url, data=payload, api_key=config.ONLINE_API_KEY, timeout=240)
        try:
            choice = data["choices"][0]
            message = choice["message"]
        except Exception as exc:
            raise RuntimeError(f"Unexpected online response: {exc}") from exc
        text = _message_text(message if isinstance(message, dict) else {})
        if text:
            return text
        # Reasoning models may spend the whole budget on thinking. Retry once.
        finish = str(choice.get("finish_reason") or "")
        if attempt == 0 and finish == "length" and budget < 6000:
            budget = min(6000, max(budget * 2, 800))
            continue
        raise RuntimeError(
            "The online model returned no text. Pick another model or try again."
        )
    raise RuntimeError("The online model returned no text. Pick another model or try again.")


def _online_json(
    url: str, data: bytes | None = None, api_key: str = "", timeout: int = 30
) -> Any:
    """Call an OpenAI-compatible endpoint and return the parsed JSON."""
    if not url.startswith(("http://", "https://")):
        raise RuntimeError(f"Online API URL is not valid: {url or '(empty)'}")
    headers = {"User-Agent": "VexarAINewsBot/3.0"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        url, data=data, headers=headers, method="POST" if data is not None else "GET"
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = _error_body(exc)
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(6 * (attempt + 1))
                continue
            raise RuntimeError(f"Online API error {exc.code}: {detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            if attempt < 2:
                time.sleep(4 * (attempt + 1))
                continue
            raise RuntimeError(f"Online API connection failed: {exc.reason}") from exc
        except (OSError, ValueError) as exc:
            if attempt < 2:
                time.sleep(4 * (attempt + 1))
                continue
            raise RuntimeError(f"Online API connection failed: {exc}") from exc


def _error_body(exc: urllib.error.HTTPError) -> str:
    try:
        return exc.read().decode("utf-8", "replace")[:300].strip()
    except Exception:
        return ""


def online_test() -> str:
    """Send one short request to check the online settings."""
    answer = online_chat(
        [
            {"role": "system", "content": "You are a connection test. Reply with one short word only."},
            {"role": "user", "content": "Say OK."},
        ],
        max_tokens=300,
    )
    return answer[:120]


def fetch_online_models(api_url: str = "", api_key: str = "", free_only: bool = False) -> list[str]:
    """Ask an OpenAI-compatible provider for its model list."""
    base = (api_url or config.ONLINE_API_URL).rstrip("/")
    if not base:
        raise RuntimeError("Online API URL is not set.")
    data = _online_json(base + "/models", api_key=api_key or config.ONLINE_API_KEY)
    items = data.get("data") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise RuntimeError("Unexpected model list response from the provider.")
    ids = []
    for item in items or []:
        if isinstance(item, dict) and item.get("id"):
            model_id = str(item["id"])
            if free_only and not model_id.endswith(":free"):
                continue
            ids.append(model_id)
    return sorted(ids)
