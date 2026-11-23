#!/usr/bin/env python3
"""Создание исследовательского репозитория по шаблону stand/template.

  python new_repo.py ~/research --topic "LLM для сортировки оповещений СЗИ"
  python new_repo.py ~/research2 --preset sec2      # состояние на начало раздела 2:
                                                     # гипотеза (метка hypothesis-v1), данные, шаблоны, агенты

Каталог data/raw/ делается доступным только для чтения (техническая мера в дополнение к регламенту).
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

STAND = Path(os.environ.get("STAND", Path(__file__).resolve().parents[2]))
DEFAULT_TOPIC = "Применение языковых моделей для сортировки оповещений средств защиты информации"


def run(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True)


def subst(path: Path, topic: str):
    for f in path.rglob("*"):
        if f.is_file() and f.suffix in (".md", ".txt", ".jsonc"):
            t = f.read_text(encoding="utf-8")
            if "{{" in t:
                f.write_text(t.replace("{{TOPIC}}", topic).replace("{{DATE}}", dt.date.today().isoformat()),
                             encoding="utf-8")


def make_readonly(d: Path):
    for f in d.rglob("*"):
        if f.is_file():
            f.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    d.chmod(stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("--topic", default=DEFAULT_TOPIC)
    ap.add_argument("--preset", choices=["sec1", "sec2"], default="sec1")
    a = ap.parse_args()
    target = Path(a.target).expanduser()
    if target.exists():
        sys.exit(f"{target} уже существует")
    shutil.copytree(STAND / "template", target)
    if a.preset == "sec2":
        shutil.copy(STAND / "sec02/data/alerts.jsonl", target / "data/raw/alerts.jsonl")
        shutil.copy(STAND / "sec02/preset/hypothesis.md", target / "docs/hypothesis.md")
        for t in ("plan.md", "spec.md"):
            shutil.copy(STAND / "sec02/templates" / t, target / "docs" / t)
        (target / ".opencode/agents").mkdir(parents=True)
        for ag in (STAND / "sec02/agents").glob("*.md"):
            shutil.copy(ag, target / ".opencode/agents" / ag.name)
    subst(target, a.topic)
    # Конфигурация OpenCode в репозиторий не записывается: она глобальная (make opencode-key-config →
    # ~/.config/opencode/opencode.jsonc) и содержит ключ, поэтому в Git попасть не должна.
    run(target, "git", "init", "-q", "-b", "main")
    if subprocess.run(["git", "config", "user.email"], cwd=target, capture_output=True).returncode:
        run(target, "git", "config", "user.email", "researcher@example.org")
        run(target, "git", "config", "user.name", "Исследователь")
    run(target, "git", "add", "-A")
    run(target, "git", "commit", "-qm", "Исследовательский репозиторий по шаблону" +
        (" (состояние на начало раздела 2)" if a.preset == "sec2" else ""))
    if a.preset == "sec2":
        run(target, "git", "tag", "hypothesis-v1")
    make_readonly(target / "data/raw")
    print(f"Создан {target} (preset {a.preset}); data/raw/ – только чтение")
    print("Конфигурация OpenCode – глобальная (~/.config/opencode/opencode.jsonc); если ее нет: make opencode-key-config")
    print("Дальше: cd", target, "&& opencode")


if __name__ == "__main__":
    main()
