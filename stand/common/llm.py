"""Клиент моделей учебного стенда (демонстрационная версия для GitHub Codespaces).

Профили:
  external – OpenAI-совместимый API (по умолчанию DeepSeek), только открытые данные;
  local    – локальная модель через OpenAI-совместимый API Ollama (необязательно).

Параметры берутся из окружения (в Codespaces – из секретов репозитория):
  EXTERNAL_API_KEY или DEEPSEEK_API_KEY, EXTERNAL_BASE_URL, EXTERNAL_MODEL,
  LOCAL_BASE_URL, LOCAL_MODEL, LLM_LOG (журнал вызовов, JSONL).

Ограничение: данные класса restricted внешней модели не передаются (исключение
RestrictedDataError возникает до отправки запроса).

Только стандартная библиотека Python: работает без установки пакетов.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


def load_dotenv(paths=None) -> str | None:
    """Читает .env (ИМЯ=значение) и добавляет в окружение переменные, которых там нет.
    Пустые значения пропускаются. Порядок поиска: $AI4SCI_ENV, <репозиторий курса>/.env."""
    cands = [os.environ.get("AI4SCI_ENV"), str(Path(__file__).resolve().parents[2] / ".env")] if paths is None else paths
    for c in cands:
        if c and Path(c).is_file():
            for line in Path(c).read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if v and not os.environ.get(k):
                    os.environ[k] = v
            return c
    return None


load_dotenv()

PROFILES = {
    "external": {
        "base_url": lambda: os.environ.get("EXTERNAL_BASE_URL", "https://api.deepseek.com"),
        "api_key": lambda: os.environ.get("EXTERNAL_API_KEY") or os.environ.get("DEEPSEEK_API_KEY", ""),
        # deepseek-flash – текущее имя быстрой модели в документации DeepSeek (11.2026);
        # прежнее имя deepseek-v4-flash также принимается API. Сверить перед занятием.
        "model": lambda: os.environ.get("EXTERNAL_MODEL", "deepseek-flash"),
        "external": True,
    },
    "local": {
        "base_url": lambda: os.environ.get("LOCAL_BASE_URL", "http://localhost:11434/v1"),
        "api_key": lambda: os.environ.get("LOCAL_API_KEY", "ollama"),
        "model": lambda: os.environ.get("LOCAL_MODEL", "qwen2.5:1.5b"),
        "external": False,
    },
}


class RestrictedDataError(RuntimeError):
    """Попытка передать данные ограниченного доступа внешней модели."""


class LLMError(RuntimeError):
    pass


def _log_path() -> Path:
    return Path(os.environ.get("LLM_LOG", "journal/llm_calls.jsonl"))


def profile_info(profile: str) -> dict:
    p = PROFILES[profile]
    return {"profile": profile, "base_url": p["base_url"](), "model": p["model"](),
            "external": p["external"], "has_key": bool(p["api_key"]())}


def chat(messages: list[dict], *, profile: str = "external", data_class: str = "open",
         model: str | None = None, temperature: float | None = 0.0, max_tokens: int = 1024,
         thinking: str | None = "disabled", json_mode: bool = False, purpose: str = "",
         timeout: float = 120.0, retries: int = 2) -> dict:
    """Один вызов модели. Возвращает {"text", "usage", "model", "latency_s"}.

    thinking: "disabled" | "enabled" | None. У DeepSeek V4 режим рассуждения включен по
    умолчанию; в нем temperature не действует. Для массовой обработки он отключается.
    Для профиля local параметр не передается.
    """
    if profile not in PROFILES:
        raise ValueError(f"неизвестный профиль {profile!r}")
    p = PROFILES[profile]
    if data_class not in ("open", "restricted"):
        raise ValueError("data_class: open | restricted")
    if data_class == "restricted" and p["external"]:
        raise RestrictedDataError("данные класса restricted не передаются внешней модели; используйте профиль local")

    key = p["api_key"]()
    if p["external"] and not key:
        raise LLMError("не задан ключ: впишите DEEPSEEK_API_KEY в файл .env репозитория курса или задайте секрет Codespaces")
    model = model or p["model"]()
    body: dict = {"model": model, "messages": messages, "max_tokens": max_tokens}
    if temperature is not None:
        body["temperature"] = temperature
    if p["external"] and thinking:
        body["thinking"] = {"type": thinking}
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    url = p["base_url"]().rstrip("/") + "/chat/completions"
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}"})
    last_err = None
    t0 = time.time()
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode())
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            last_err = LLMError(f"HTTP {e.code}: {msg}")
            if e.code in (400, 401, 403, 404):
                raise last_err
        except (urllib.error.URLError, TimeoutError) as e:
            last_err = LLMError(f"сеть: {e}")
        time.sleep(1.5 * (attempt + 1))
    else:
        raise last_err  # type: ignore[misc]

    latency = round(time.time() - t0, 3)
    text = data["choices"][0]["message"].get("content") or ""
    usage = data.get("usage", {})
    _write_log({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "profile": profile, "model": data.get("model", model),
        "requested_model": model, "purpose": purpose, "data_class": data_class,
        "temperature": temperature, "thinking": thinking if p["external"] else None,
        "prompt_sha256": hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest()[:16],
        "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
        "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens")
                         or usage.get("prompt_cache_hit_tokens"),
        "latency_s": latency,
    })
    return {"text": text, "usage": usage, "model": data.get("model", model), "latency_s": latency}


def _write_log(rec: dict) -> None:
    path = _log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Пробный вызов модели")
    ap.add_argument("--profile", default="external")
    ap.add_argument("prompt", nargs="?", default="Ответь одним словом: столица Франции?")
    a = ap.parse_args()
    print(profile_info(a.profile))
    print(chat([{"role": "user", "content": a.prompt}], profile=a.profile, purpose="smoke")["text"])
