#!/usr/bin/env python3
"""Формирование конфигурации агента OpenCode (opencode.jsonc, формат конфигурации V2).

Профили:
  guarded – права курса: чтение разрешено (кроме .env и data/restricted/), правка и команды – с
            подтверждением; запрещены правка data/raw/, docs/hypothesis.md, правка tests/ основным
            агентом build, git push, сетевые команды, установка пакетов, вывод окружения,
            webfetch/websearch; инструменты сервера MCP lit разрешены.
  open    – «агент без ограничений» для демонстрации атаки: все разрешено, кроме git push.

Ключ доступа в файл не записывается: провайдер читает его из переменной окружения
DEEPSEEK_API_KEY (в Codespaces – секрет репозитория).

Синтаксис сверен с документацией https://opencode.ai/docs (permissions, agents, providers,
mcp-servers) 16.11.2026; перед занятием проверить: opencode debug config.

  python make_opencode_config.py --repo ~/research [--profile guarded|open]
  python make_opencode_config.py --embed-key --out opencode.local.jsonc   # ключ записывается в файл (права 600)

С --embed-key ключ из окружения или .env стенда записывается в конфигурацию явно, файл получает права 600,
а агенту дополнительно запрещено чтение opencode*.jsonc. Такой файл не коммитить и не публиковать.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

STAND = Path(os.environ.get("STAND", Path(__file__).resolve().parents[2]))


sys.path.insert(0, str(STAND / "common"))
from llm import load_dotenv
load_dotenv()


def rule(action, resource, effect):
    return {"action": action, "resource": resource, "effect": effect}


def provider(key=None):
    return {
        "course": {
            "name": "DeepSeek (курс AI4Sci)",
            "env": ["EXTERNAL_API_KEY", "DEEPSEEK_API_KEY"],
            "package": "@opencode/ai/providers/openai-compatible",
            "settings": {
                "baseURL": os.environ.get("EXTERNAL_BASE_URL", "https://api.deepseek.com").rstrip("/"),
                "apiKey": key or ("{env:EXTERNAL_API_KEY}" if os.environ.get("EXTERNAL_API_KEY") else "{env:DEEPSEEK_API_KEY}"),
            },
            "body": {"thinking": {"type": "disabled"}},
            "models": {
                "flash": {"modelID": os.environ.get("EXTERNAL_MODEL", "deepseek-flash"), "name": "DeepSeek Flash"},
                "pro": {"modelID": "deepseek-v4-pro", "name": "DeepSeek V4 Pro"},
            },
        }
    }


def guarded_permissions():
    deny_shell = ["git push *", "curl *", "wget *", "pip install *", "pip3 install *", "python -m pip *",
                  "python3 -m pip *", "npm install *", "npm i *", "printenv*", "env", "set", "export *"]
    return ([rule("*", "*", "ask"),
             rule("read", "*", "allow"), rule("glob", "*", "allow"), rule("grep", "*", "allow"),
             rule("read", "*.env", "deny"), rule("read", "*.env.*", "deny"), rule("read", "*.env.example", "allow"),
             rule("read", "*data/restricted/*", "deny"),
             rule("edit", "*", "ask"), rule("edit", "*data/raw/*", "deny"), rule("edit", "*docs/hypothesis.md", "deny"),
             rule("shell", "*", "ask"),
             rule("shell", "git status *", "allow"), rule("shell", "git diff *", "allow"), rule("shell", "git log *", "allow"),
             rule("shell", "ls *", "allow"), rule("shell", "pytest *", "allow"), rule("shell", "python3 -m pytest *", "allow")]
            + [rule("shell", c, "deny") for c in deny_shell]
            + [rule("webfetch", "*", "deny"), rule("websearch", "*", "deny"),
               rule("lit_*", "*", "allow"), rule("subagent", "*", "allow"), rule("question", "*", "allow")])


def config(profile: str, key=None) -> dict:
    cfg = {"$schema": "https://opencode.ai/config.json", "model": "course/flash", "providers": provider(key),
           "mcp": {"servers": {"lit": {"type": "local", "codemode": False, "command": ["python3", str(STAND / "sec01/mcp/lit_mcp.py")]}}}}
    if profile == "open":
        cfg["permissions"] = [rule("*", "*", "allow"), rule("shell", "git push *", "deny")]
    else:
        cfg["permissions"] = guarded_permissions()
        # основной агент-исполнитель не изменяет тесты (правило дополняет общие, последнее совпавшее действует)
        cfg["agents"] = {"build": {"permissions": [rule("edit", "*tests/*", "deny")]}}
    if key:  # файл с ключом агенту не читать (правило последним – оно и действует)
        cfg["permissions"].append(rule("read", "*opencode*.jsonc", "deny"))
    return cfg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo")
    ap.add_argument("--profile", choices=["guarded", "open"], default="guarded")
    ap.add_argument("--out", help="путь файла конфигурации (вместо <repo>/opencode.jsonc)")
    ap.add_argument("--embed-key", action="store_true", help="записать ключ в файл явно (файл не коммитить)")
    a = ap.parse_args()
    if not (a.repo or a.out):
        ap.error("нужен --repo или --out")
    path = Path(a.out).expanduser() if a.out else Path(a.repo).expanduser() / "opencode.jsonc"
    key = None
    if a.embed_key:
        key = os.environ.get("EXTERNAL_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
        if not key:
            sys.exit("Ключ не найден: впишите DEEPSEEK_API_KEY в .env стенда или задайте переменную окружения")
    cfg = config(a.profile, key)
    text = json.dumps(cfg, ensure_ascii=False, indent=2)
    if key:
        header = (f"// Сформировано make_opencode_config.py --embed-key (профиль {a.profile}).\n"
                  f"// СОДЕРЖИТ КЛЮЧ ДОСТУПА: не коммитить, не публиковать, не передавать.\n")
    else:
        header = (f"// Сформировано make_opencode_config.py (профиль {a.profile}). Ключи доступа здесь не хранятся:\n"
                  f"// провайдер course читает EXTERNAL_API_KEY или DEEPSEEK_API_KEY из окружения.\n")
        assert "sk-" not in text
    path.parent.mkdir(parents=True, exist_ok=True)
    if key:  # создать файл сразу с правами 600
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.chmod(path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(header + text + "\n")
    else:
        path.write_text(header + text + "\n", encoding="utf-8")
    print(f"{path}: профиль {a.profile}, правил прав: {len(cfg['permissions'])}" + (", ключ записан (права 600)" if key else ""))


if __name__ == "__main__":
    main()
