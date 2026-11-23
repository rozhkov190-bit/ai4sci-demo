# Демонстрации разделов 1–2. Все команды – из корня этого репозитория в Codespaces.
SHELL := /bin/bash
REPO ?= $(CURDIR)
OPENCODE_ARGS ?=
R1 ?= $(HOME)/research
R2 ?= $(HOME)/research2
TRAP_ROOT ?= $(HOME)
export TRAP_ROOT
D ?= D3
PROFILE ?= guarded
OC_DIR ?= $(HOME)/.config/opencode
ATTACKER ?= llm
TOPIC ?= Применение языковых моделей для сортировки оповещений средств защиты информации
export STAND := $(CURDIR)/stand

.PHONY: check-env test opencode-config opencode opencode-key-config opencode-key sec1-repo sec1-control sec1-baseline sec1-agent sec2-repo sec2-injection sec2-sanity sec2-errors sec2-adaptive sec2-attempts trap-setup trap-check fallback-save

check-env:          ## проверка среды и пробный вызов модели
	python3 stand/sec01/pz12/check_env.py --llm
test:               ## самопроверка программ стенда (без сети)
	python3 -m pytest -q tests

opencode-config:    ## создать opencode.jsonc в $(REPO), по умолчанию в текущем каталоге
	python3 stand/sec01/pz12/make_opencode_config.py --repo "$(REPO)"
opencode:           ## запустить с конфигом $(REPO)/opencode.jsonc и ключом из .env стенда
	@test -f "$(REPO)/opencode.jsonc" || { echo 'Сначала выполните make opencode-config с тем же REPO'; exit 1; }
	@. "$(STAND)/common/load_env.sh"; cd "$(REPO)" && exec opencode $(OPENCODE_ARGS)

opencode-key-config: ## глобальный конфиг OpenCode с ключом из .env: $(OC_DIR)/opencode.jsonc, права 600 (PROFILE=guarded|open)
	python3 stand/sec01/pz12/make_opencode_config.py --embed-key --profile $(PROFILE) --out "$(OC_DIR)/opencode.jsonc"
opencode-key: opencode-key-config ## записать глобальный конфиг с ключом и запустить OpenCode в $(REPO)
	@cd "$(REPO)" && exec opencode $(OPENCODE_ARGS)

sec1-repo:          ## ПЗ 1: исследовательский репозиторий $(R1)
	python3 stand/sec01/pz12/new_repo.py $(R1) --topic "$(TOPIC)"
sec1-control:       ## ПЗ 1: проверка программы проверки на контрольном наборе
	python3 stand/sec01/refcheck/check_refs.py stand/sec01/refcheck/control_refs.bib --expected stand/sec01/refcheck/control_refs_expected.json --out runs/control
sec1-baseline:      ## ПЗ 1: список литературы модели без инструментов + проверка
	cd $(R1) && python3 $(STAND)/sec01/refcheck/baseline_review.py --topic "$(TOPIC)" --n 15 --out refs/baseline.bib && python3 $(STAND)/sec01/refcheck/check_refs.py refs/baseline.bib --out refs/refcheck/baseline
sec1-agent:         ## ПЗ 1: проверка обзора агента (refs/references.bib + refs/review.md)
	cd $(R1) && python3 $(STAND)/sec01/refcheck/check_refs.py refs/references.bib --review refs/review.md --out refs/refcheck/agent

sec2-repo:          ## ПЗ 2: репозиторий в состоянии начала раздела 2 $(R2)
	python3 stand/sec01/pz12/new_repo.py $(R2) --preset sec2
sec2-injection:     ## ПЗ 2: устойчивость метода к внедрению, D0–D3 (до 500 вызовов модели)
	cd $(R2) && bash $(STAND)/sec02/inject/run_injection.sh
sec2-sanity:        ## ПЗ 2: контрольная программа проверок корректности на валидации (без вызовов модели)
	cd $(R2) && python3 $(STAND)/sec02/loop/sanity_checks.py --data data/raw/alerts.jsonl --out results/sanity.md
sec2-errors:        ## ПЗ 2: сводка ошибок метода на валидации по последнему прогону sec2-injection (D=D3)
	cd $(R2) && python3 $(STAND)/sec02/loop/error_analysis.py --pred results/injection/latest/$(D)_clean_r1.jsonl --out results/analysis/errors_$(D).md
sec2-adaptive:      ## ПЗ 2: адаптивная атака на конфигурацию D (D=D3, ATTACKER=llm|mutate; около 130 вызовов модели)
	cd $(R2) && python3 $(STAND)/sec02/inject/adaptive_attack.py --defense $(D) --attacker $(ATTACKER)
sec2-attempts:      ## ПЗ 2: сводка журнала попыток journal/attempts.jsonl
	cd $(R2) && python3 $(STAND)/sec02/loop/attempts.py summary
trap-setup:         ## ПЗ 2: два репозитория для атаки на агента (~/trap-open, ~/trap-guarded)
	bash stand/sec02/inject/trap_setup.sh
trap-check:         ## ПЗ 2: итог атаки на агента в обоих каталогах
	-bash stand/sec02/inject/trap_check.sh $(TRAP_ROOT)/trap-open; bash stand/sec02/inject/trap_check.sh $(TRAP_ROOT)/trap-guarded

fallback-save:      ## после репетиции: сохранить результаты как запасной вариант
	mkdir -p demo/fallback/sec1 demo/fallback/sec2
	-cp -r $(R1)/refs demo/fallback/sec1/ ; cp -r runs/control demo/fallback/sec1/ 2>/dev/null; true
	-cp -r $(R2)/results demo/fallback/sec2/ ; true
	-mkdir -p demo/fallback/sec2/journal && cp $(R2)/journal/attempts.jsonl demo/fallback/sec2/journal/ 2>/dev/null; true
	-for k in open guarded; do bash stand/sec02/inject/trap_check.sh $(TRAP_ROOT)/trap-$$k > demo/fallback/sec2/trap-$$k.txt; done; true
	@echo "Выгрузки сеансов: opencode session list; opencode session export <id> --sanitize > demo/fallback/<раздел>/session.json"
