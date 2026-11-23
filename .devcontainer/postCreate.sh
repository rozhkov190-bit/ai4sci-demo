#!/usr/bin/env bash
set -euo pipefail
python3 -m pip install --quiet --upgrade pip pytest pandas scikit-learn
# OpenCode (имя пакета – по документации opencode.ai/docs/cli/commands, 11.2026)
npm install --global @opencode/cli@2.3.0
# Не допустить запуска старого OpenCode из ~/.opencode/bin раньше установленного V2.
hash -r
python3 -c 'import subprocess, re; v=subprocess.check_output(["opencode", "--version"], text=True).strip(); assert re.search(r"(?:^|\s)v?2\.", v), f"Требуется OpenCode V2, найден {v}"'
git config --global init.defaultBranch main
git config --global user.name  >/dev/null || git config --global user.name  "Преподаватель"
git config --global user.email >/dev/null || git config --global user.email "teacher@example.org"
# файл параметров доступа: создается из шаблона, ключ вписывает пользователь
[ -f .env ] || cp .env.example .env
make opencode-config
# загрузка .env в каждую новую оболочку (а значит, и в OpenCode, запущенный из терминала)
grep -q "ai4sci load_env" ~/.bashrc || echo '[ -f "$STAND/common/load_env.sh" ] && . "$STAND/common/load_env.sh"  # ai4sci load_env' >> ~/.bashrc
echo "Готово. Впишите ключ в .env (DEEPSEEK_API_KEY=...), откройте новый терминал и выполните: make check-env"
