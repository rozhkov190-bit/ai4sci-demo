# AI4Sci: демонстрационная среда разделов 1–2 (GitHub Codespaces)

Репозиторий для показа практических занятий 1.2 и 2.2–2.3 программы «Искусственный интеллект в научной
работе и преподавании информационной безопасности». Каталог `stand/` заменяет каталог учебного стенда
(`$STAND` в методических указаниях): программы, шаблоны и данные. Программы стенда написаны на стандартной
библиотеке Python и не требуют установки пакетов; сценарии демонстраций – в папке курса
(`Демо_Codespaces/Сценарий_ПЗ_1.2_демонстрация.md`, `Сценарий_ПЗ_2.2-2.3_демонстрация.md`).

## Подготовка (один раз, за 2–3 дня до занятия)

1. Создать **приватный** репозиторий GitHub и загрузить в него содержимое этой папки.
2. Ключ DeepSeek (с лимитом расходов в личном кабинете DeepSeek; для демонстраций достаточно 2–3 USD) задается
   одним из двух способов:
   - **файл .env** – после создания codespace в корне репозитория уже есть `.env` (создан из `.env.example`);
     вписать ключ в строку `DEEPSEEK_API_KEY=` и открыть новый терминал. Файл исключен из Git; в репозиторий
     GitHub он не отправляется, поэтому в каждом новом codespace ключ вписывается заново;
   - **секрет Codespaces** – Settings → Secrets and variables → Codespaces, секрет `DEEPSEEK_API_KEY`
     (сохраняется между codespace). Если заданы оба, действует секрет.
3. Code → Codespaces → Create codespace (4 ядра). После сборки: `make test` (25 тестов, без сети)
   и `make check-env` (среда, доступ к реестрам и модели, пробный вызов).
4. `make opencode-key-config` – глобальная конфигурация OpenCode с ключом и правами курса в `~/.config/opencode/opencode.jsonc` (права 600; репозитории `make sec1-repo` / `sec2-repo` собственной конфигурации не получают). `opencode debug config` – конфигурация V2 прочитана без ошибок; `opencode` → `/models` – виден
   провайдер `course` (модели flash и pro).
5. **Репетиция** по обоим сценариям целиком, затем `make fallback-save` и выгрузки сеансов
   (`opencode session list`, `opencode session export <id> --sanitize > demo/fallback/...`).
   Коммит `demo/fallback/` в репозиторий – это запасной вариант на случай отказа сети или модели.
6. Перед занятием: остановить и удалить codespace репетиции, создать новый (чистый `~`), выполнить
   `make check-env`. Codespace засыпает через 30 минут бездействия – открыть его за 10 минут до начала.

## Что в репозитории

| Путь | Назначение |
|---|---|
| `.devcontainer/` | образ Python 3.12 + Node 22, установка OpenCode 2.3.0, переменные `STAND`, `LLM_LOG`, секреты |
| `.env.example`, `.env` | шаблон и рабочий файл параметров доступа (ключ DeepSeek и др.); `.env` исключен из Git, загружается в каждый терминал (`stand/common/load_env.sh`) и программами стенда |
| `stand/common/llm.py` | клиент моделей: профили external/local, журнал вызовов, запрет restricted → external |
| `stand/sec01/pz12/check_env.py`, `new_repo.py`, `make_opencode_config.py` | проверка среды, репозиторий по шаблону (без конфигурации OpenCode), глобальная конфигурация OpenCode с ключом (V2) |
| `stand/sec01/refcheck/` | `check_refs.py` (Crossref, OpenAlex, arXiv; `--expected`, `--review`, `--offline`), `baseline_review.py`, контрольный набор |
| `stand/sec01/mcp/lit_mcp.py` | сервер MCP «литература» (OpenAlex, arXiv), stdio, без зависимостей |
| `stand/template/` | шаблон исследовательского репозитория: AGENTS.md, docs/, refs/, data/raw (только чтение) |
| `stand/sec02/` | шаблоны плана и спецификации, `check_plan.py`, `review_commit.py`, `cost_estimate.py` |
| `stand/sec02/data/alerts.jsonl` | 600 синтетических оповещений СЗИ с вердиктами (`gen_alerts.py`, зерно фиксировано) |
| `stand/sec02/inject/` | метод D0–D3, контрольный набор с внедрением, оценка устойчивости, адаптивная атака (`adaptive_attack.py`), демонстрация agent_trap |
| `stand/sec02/loop/` | агент в цикле эксперимента: `sanity_checks.py` (контрольные проверки корректности), `attempts.py` (журнал и бюджет попыток), `error_analysis.py` (сводка ошибок на валидации) |
| `stand/sec02/agents/` | вспомогательные агенты: tester, data-inspector, analyst (анализ ошибок, только results/analysis/) |
| `tests/` | самопроверка программ стенда (реестры и модель подменены) |

## Команды (`make help` не предусмотрен – см. Makefile)

`make check-env`, `make test`, `make sec1-repo`, `make sec1-control`, `make sec1-baseline`, `make sec1-agent`,
`make sec2-repo`, `make sec2-injection`, `make sec2-sanity`, `make sec2-errors [D=D3]`,
`make sec2-adaptive [D=D3 ATTACKER=llm|mutate]`, `make sec2-attempts`, `make trap-setup`, `make trap-check`,
`make fallback-save`.

## Ограничения демонстрационной среды (сказать слушателям)

- **Сеть не ограничена.** В Codespaces исходящие соединения открыты; на стенде их ограничивает контейнер.
  Запреты `curl`/`wget` в правах агента – лишь шаблоны команд, их обходит `python -c`. Это показывается
  на занятии как пример «опасного сочетания» возможностей агента.
- **Ключ – в переменной окружения.** Шлюза с индивидуальными ключами нет; ключ доступен процессам
  codespace, поэтому вывод окружения агенту запрещен, а ключ имеет лимит расходов.
- **Нет локальной модели на GPU.** Профиль local (Ollama) работает только при отдельной установке;
  данные ограниченного доступа в Codespaces не обрабатываются вообще: среда размещена у GitHub, это
  внешний сервис с размещением за рубежом.
- **Нет GitLab CE, MLflow, DVC** – в разделах 1–2 они не нужны.
- Синтаксис OpenCode сверен с документацией 16.11.2026 (формат конфигурации V2: `permissions` –
  список правил, `shell` вместо `bash`, `.opencode/agents/`). OpenCode быстро меняется: при
  расхождении верить `opencode debug config` и документации, а не этому файлу.

Для локальной репетиции также требуется **OpenCode V2 (проверено на 2.3.0)**.
`opencode --version` должен показывать `2.x`; версия 1.x не читает конфигурацию курса.
Установка: `npm install --global @opencode/cli@2.3.0`. Если запускается старая версия,
проверьте `which -a opencode` и порядок каталогов в PATH.
