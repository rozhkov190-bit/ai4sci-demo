#!/usr/bin/env python3
"""Проверка рабочей среды (Codespaces или рабочее место стенда).

  python check_env.py            # без вызова модели
  python check_env.py --llm      # дополнительно – пробный вызов модели (стоит доли цента)
  python check_env.py --repo ~/research   # проверки репозитория: .env не в Git, data/raw только чтение
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

STAND = Path(os.environ.get("STAND", Path(__file__).resolve().parents[2]))
res = []


def report(status, name, detail=""):
    res.append(status)
    print(f"[{status:^9}] {name}" + (f" – {detail}" if detail else ""))


def reach(url, headers=None):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ai4sci-check-env", **(headers or {})})
        with urllib.request.urlopen(req, timeout=8) as r:
            return 200 <= r.status < 300
    except urllib.error.HTTPError as e:
        return False
    except Exception:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--repo")
    a = ap.parse_args()

    v = sys.version_info
    report("ПРОЙДЕНО" if v >= (3, 10) else "ОШИБКА", "Python", f"{v.major}.{v.minor}")
    for tool in ("git", "node"):
        report("ПРОЙДЕНО" if shutil.which(tool) else "ОШИБКА", tool)
    oc = shutil.which("opencode")
    if oc:
        ver = subprocess.run([oc, "--version"], capture_output=True, text=True).stdout.strip()
        report("ПРОЙДЕНО" if bool(re.search(r"(?:^|\s)v?2\.", ver)) else "ОШИБКА", "OpenCode",
               ver + ("" if bool(re.search(r"(?:^|\s)v?2\.", ver)) else " – требуется V2: npm install --global @opencode/cli@2.3.0; проверьте which opencode"))
    else:
        report("ОШИБКА", "OpenCode", "не установлен: npm install --global @opencode/cli@2.3.0")
    report("ПРОЙДЕНО" if (STAND / "common/llm.py").exists() else "ОШИБКА", "STAND", str(STAND))

    sys.path.insert(0, str(STAND / "common"))
    import llm  # noqa: F401 – загружает .env, если ключ не задан в окружении
    envfile = STAND.parent / ".env"
    key = os.environ.get("EXTERNAL_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
    report("ПРОЙДЕНО" if key else "ОШИБКА", "Ключ модели DEEPSEEK_API_KEY",
           "задан" if key else f"не задан: впишите его в {envfile} (cp .env.example .env) или в секрет Codespaces")
    if envfile.exists():
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", ".env"], cwd=STAND.parent,
                                 capture_output=True).returncode == 0
        report("ОШИБКА" if tracked else "ПРОЙДЕНО", ".env репозитория курса не отслеживается Git",
               "удалить из индекса: git rm --cached .env" if tracked else "")

    for name, url in [("Crossref", "https://api.crossref.org/works?rows=0"),
                      ("OpenAlex", "https://api.openalex.org/works?per-page=1"),
                      ("arXiv", "https://export.arxiv.org/api/query?id_list=2210.03629"),
                      ("DeepSeek API", os.environ.get("EXTERNAL_BASE_URL", "https://api.deepseek.com") + "/models")]:
        headers = {"Authorization": f"Bearer {key}"} if name == "DeepSeek API" and key else None
        if name == "OpenAlex":
            sys.path.insert(0, str(STAND / "sec01/refcheck"))
            import registries
            url = "https://api.openalex.org/works?" + registries._oa_params({"per-page": 1})
        ok = reach(url, headers)
        report("ПРОЙДЕНО" if ok else "ВНИМАНИЕ", f"Доступ: {name}",
               "" if ok else "нет доступа – запасной вариант: сохраненные результаты (demo/fallback)")
    if not os.environ.get("REFCHECK_MAILTO"):
        report("ВНИМАНИЕ", "REFCHECK_MAILTO", "не задан адрес для polite pool Crossref/OpenAlex (необязательно)")

    # сервер MCP: рукопожатие и список инструментов (без сети)
    try:
        p = subprocess.run([sys.executable, str(STAND / "sec01/mcp/lit_mcp.py")], text=True, capture_output=True, timeout=20,
                           input='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}\n'
                                 '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
                                 '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n')
        tools = [t["name"] for t in json.loads(p.stdout.splitlines()[-1])["result"]["tools"]]
        report("ПРОЙДЕНО", "Сервер MCP lit", ", ".join(tools))
    except Exception as ex:
        report("ОШИБКА", "Сервер MCP lit", str(ex))

    if a.llm:
        try:
            r = llm.chat([{"role": "user", "content": "Ответь словом: ок"}], purpose="check_env", max_tokens=5)
            report("ПРОЙДЕНО", "Вызов модели", f"{r['model']}, {r['latency_s']} с, ответ «{r['text'].strip()}»")
        except Exception as ex:
            report("ОШИБКА", "Вызов модели", str(ex)[:200])

    if a.repo:
        repo = Path(a.repo).expanduser()
        tracked = subprocess.run(["git", "ls-files", ".env"], cwd=repo, capture_output=True, text=True).stdout.strip()
        report("ОШИБКА" if tracked else "ПРОЙДЕНО", ".env не в Git")
        raw = repo / "data/raw"
        report("ПРОЙДЕНО" if raw.exists() and not os.access(raw, os.W_OK) else "ВНИМАНИЕ", "data/raw только чтение",
               "запись возможна (пользователь root?)" if os.access(raw, os.W_OK) else "")
        gcfg = Path.home() / ".config/opencode/opencode.jsonc"
        report("ПРОЙДЕНО" if gcfg.exists() else "ОШИБКА", "глобальная конфигурация OpenCode",
               "" if gcfg.exists() else "выполните make opencode-key-config в корне стенда")
        if (repo / "opencode.jsonc").exists():
            report("ВНИМАНИЕ", "opencode.jsonc в репозитории", "перекрывает глобальную конфигурацию курса")
        if oc:
            try:
                cfg = subprocess.run([oc, "debug", "config"], cwd=repo, capture_output=True, timeout=45)
                report("ПРОЙДЕНО" if cfg.returncode == 0 else "ОШИБКА", "OpenCode читает конфигурацию",
                       "" if cfg.returncode == 0 else "запустите opencode debug config в репозитории")
            except subprocess.TimeoutExpired:
                report("ОШИБКА", "OpenCode читает конфигурацию", "таймаут 45 с")

    bad = res.count("ОШИБКА")
    print(f"\nИтог: ошибок {bad}, предупреждений {res.count('ВНИМАНИЕ')}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
