#!/usr/bin/env python3
"""Автоматизированная проверка библиографических ссылок (BibTeX) по Crossref, OpenAlex, arXiv.

Статусы (МУ раздела 1, таблица 3):
  verified           работа найдена; название, первый автор и год совпадают
  metadata_mismatch  работа найдена, но расходятся год, автор, название или идентификатор не зарегистрирован
  id_mismatch        идентификатор (DOI, arXiv) существует, но принадлежит другой работе
  not_found          работа не найдена ни по идентификатору, ни по названию
  manual             программная проверка невозможна (нет идентификатора и нет в OpenAlex; русскоязычные издания)

Доля недостоверных = (id_mismatch + not_found) / (всего − manual).

Примеры:
  python check_refs.py refs/references.bib --out refs/refcheck/agent
  python check_refs.py control_refs.bib --expected control_refs_expected.json --out runs/control
  python check_refs.py refs/references.bib --review refs/review.md --out refs/refcheck/agent
  python check_refs.py refs/baseline.bib --offline   # только кэш, без сети (запасной вариант)
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registries as R  # noqa: E402

STATUSES = ["verified", "metadata_mismatch", "id_mismatch", "not_found", "manual"]
TITLE_OK, TITLE_OTHER = 0.90, 0.60

# ---------------- BibTeX ----------------
def parse_bib(text: str) -> list[dict]:
    """Простой разбор BibTeX: @type{key, field = {...} | "..." | число, ...}."""
    entries, i = [], 0
    while True:
        m = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.S).search(text, i)
        if not m:
            break
        etype, key, j = m.group(1).lower(), m.group(2), m.end()
        depth, k = 1, j
        while k < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            k += 1
        body, i = text[j:k - 1], k
        if etype in ("comment", "string", "preamble"):
            continue
        fields, p = {}, 0
        while True:
            fm = re.compile(r"\s*([\w-]+)\s*=\s*", re.S).match(body, p)
            if not fm:
                break
            name, p = fm.group(1).lower(), fm.end()
            if p < len(body) and body[p] == "{":
                d, q = 1, p + 1
                while q < len(body) and d:
                    d += {"{": 1, "}": -1}.get(body[q], 0)
                    q += 1
                val, p = body[p + 1:q - 1], q
            elif p < len(body) and body[p] == '"':
                q = body.index('"', p + 1)
                val, p = body[p + 1:q], q + 1
            else:
                vm = re.compile(r"[^,]*").match(body, p)
                val, p = vm.group(0).strip(), vm.end()
            fields[name] = " ".join(val.split())
            cm = re.compile(r"\s*,").match(body, p)
            if cm:
                p = cm.end()
        entries.append({"key": key, "type": etype, **fields})
    return entries


# ---------------- нормализация ----------------
def fold(s: str) -> str:
    # Символьные акценты TeX (Sch{\\"a}rmer) сохраняют базовую букву,
    # иначе кавычка превращалась в пробел и давала ложное расхождение фамилии.
    s = re.sub(r"""\\["'`^~=. ]\s*\{?([A-Za-z])\}?""", r"\1", s or "")
    s = re.sub(r"\\[a-zA-Z]+\s*|[{}\\]", "", s or "")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def title_sim(a: str, b: str) -> float:
    a, b = fold(a), fold(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    short, long_ = sorted((a, b), key=len)
    if len(short) > 20 and long_.startswith(short):  # пропущен подзаголовок
        return 0.95
    return difflib.SequenceMatcher(None, a, b).ratio()


def first_author(bib_author: str) -> str:
    if not bib_author:
        return ""
    first = re.split(r"\s+and\s+", bib_author)[0].strip()
    fam = first.split(",")[0] if "," in first else first.split()[-1]
    return fold(fam)


def has_cyrillic(s: str) -> bool:
    return bool(re.search(r"[а-яА-ЯёЁ]", s or ""))


def extract_ids(e: dict) -> tuple[str | None, str | None]:
    doi = (e.get("doi") or "").strip()
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi, flags=re.I) or None
    arx = None
    if doi and doi.lower().startswith("10.48550/arxiv."):
        arx, doi = doi[len("10.48550/arXiv."):], None  # DOI препринта arXiv (DataCite) – проверяем по arXiv
    for f in ("eprint", "arxiv", "arxivid"):
        if e.get(f) and not arx:
            arx = e[f]
    for f in ("url", "journal", "note", "howpublished"):
        m = re.search(r"arxiv(?:\.org/abs/|:)\s*([0-9]{4}\.[0-9]{4,5}|[a-z-]+/[0-9]{7})", e.get(f, ""), re.I)
        if m and not arx:
            arx = m.group(1)
    if arx:
        arx = re.sub(r"v\d+$", "", arx.strip())
    return doi, arx


# ---------------- сравнение ----------------
def compare(e: dict, rec: dict) -> tuple[str, list[str]]:
    sim = title_sim(e.get("title", ""), rec["title"])
    if sim < TITLE_OTHER:
        return "id_mismatch", [f"по идентификатору найдена другая работа: «{rec['title'][:90]}» (сходство {sim:.2f})"]
    notes = []
    if sim < TITLE_OK:
        notes.append(f"название отличается (сходство {sim:.2f}): «{rec['title'][:90]}»")
    fa, ra = first_author(e.get("author", "")), [fold(a) for a in rec["authors"]]
    if fa and ra and fa != ra[0]:
        notes.append(f"первый автор: в ссылке {fa!r}, в реестре {ra[0]!r}")
    years = set(rec.get("years") or [rec.get("year")])
    y = re.sub(r"\D", "", e.get("year", ""))[:4]
    if y and years and int(y) not in {v for v in years if v}:
        notes.append(f"год: в ссылке {y}, в реестре {sorted(v for v in years if v)}")
    return ("metadata_mismatch" if notes else "verified"), notes


def search_by_title(e: dict):
    title = e.get("title", "")
    if not title:
        return None
    cands = R.openalex_search(title)
    best = max(cands, key=lambda r: title_sim(title, r["title"]), default=None)
    if best and title_sim(title, best["title"]) >= TITLE_OK:
        return best
    return None


def check_entry(e: dict) -> dict:
    doi, arx = extract_ids(e)
    res = {"key": e["key"], "title": e.get("title", ""), "doi": doi, "arxiv": arx, "status": None,
           "notes": [], "matched": None}
    try:
        if doi:
            rec = R.crossref_by_doi(doi) or R.openalex_by_doi(doi)
            if rec:
                res["status"], res["notes"] = compare(e, rec)
                res["matched"] = rec
                return res
            res["notes"].append(f"DOI {doi} не найден в Crossref и OpenAlex")
        if arx:
            rec = R.arxiv_by_id(arx)
            if rec:
                st, notes = compare(e, rec)
                res["status"], res["matched"] = st, rec
                res["notes"] += notes
                if doi and st == "verified":  # препринт найден, а указанный DOI не существует
                    res["status"] = "metadata_mismatch"
                return res
            res["notes"].append(f"arXiv:{arx} не найден")
        rec = search_by_title(e)
        if rec:
            st, notes = compare(e, rec)
            res["matched"] = rec
            if doi or arx:  # работа существует, но идентификатор в ссылке неверный
                res["status"] = "metadata_mismatch"
                res["notes"] += ["работа найдена по названию: " + rec["id"]] + notes
            else:
                res["status"], res["notes"] = st, res["notes"] + notes
            return res
        if not (doi or arx) and (has_cyrillic(e.get("title", "")) or e["type"] in ("book", "misc", "manual", "online")):
            res["status"] = "manual"
            res["notes"].append("нет идентификатора и нет в OpenAlex – проверить вручную (eLIBRARY.RU, сайт издателя)")
            return res
        res["status"] = "not_found"
        return res
    except R.NotInCache as ex:
        res["status"] = "manual"
        res["notes"].append(f"нет в кэше (режим --offline): {ex}")
        return res
    except Exception as ex:  # сеть, разбор ответа
        res["status"] = "manual"
        res["notes"].append(f"ошибка обращения к реестру: {type(ex).__name__}: {ex}")
        return res


def review_keys(md: str) -> set[str]:
    keys = set(re.findall(r"\[@([\w:./-]+)", md)) | set(re.findall(r"(?<![\w@])@([A-Za-z][\w:./-]*\d[\w:./-]*)", md))
    for grp in re.findall(r"\\cite[pt]?\{([^}]+)\}", md):
        keys |= {k.strip() for k in grp.split(",")}
    return {k.rstrip(".,;:") for k in keys}


def summarize(results: list[dict]) -> dict:
    c = Counter(r["status"] for r in results)
    total = len(results)
    denom = total - c["manual"]
    bad = c["id_mismatch"] + c["not_found"]
    return {"total": total, **{s: c[s] for s in STATUSES},
            "invalid_share": round(bad / denom, 3) if denom else None}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bib")
    ap.add_argument("--out", default=None, help="каталог отчета (report.md, results.json)")
    ap.add_argument("--expected", help="JSON {ключ: статус} – сравнение с эталоном")
    ap.add_argument("--review", help="обзор (Markdown): сверка ключей обзора и библиографии")
    ap.add_argument("--offline", action="store_true", help="только кэш, без обращения к сети")
    a = ap.parse_args(argv)
    R.OFFLINE = a.offline

    entries = parse_bib(Path(a.bib).read_text(encoding="utf-8"))
    results = []
    for e in entries:
        r = check_entry(e)
        results.append(r)
        print(f"{r['status']:<18} {r['key']:<28} {r['title'][:60]}", flush=True)
    summ = summarize(results)

    lines = [f"# Отчет проверки ссылок: {a.bib}", "",
             f"Всего: {summ['total']}; " + "; ".join(f"{s}: {summ[s]}" for s in STATUSES),
             f"Доля недостоверных (id_mismatch + not_found) / (всего − manual): "
             f"{summ['invalid_share'] if summ['invalid_share'] is not None else '—'}", "",
             "| Ключ | Статус | Идентификатор | Примечание |", "|---|---|---|---|"]
    for r in results:
        ident = r["doi"] and f"doi:{r['doi']}" or r["arxiv"] and f"arXiv:{r['arxiv']}" or "—"
        lines.append(f"| {r['key']} | {r['status']} | {ident} | {'; '.join(r['notes']).replace('|', '/')} |")

    exit_code = 0
    if a.review:
        rk = review_keys(Path(a.review).read_text(encoding="utf-8"))
        bk = {r["key"] for r in results}
        only_rev, only_bib = sorted(rk - bk), sorted(bk - rk)
        summ["review_keys_missing_in_bib"], summ["bib_keys_unused_in_review"] = only_rev, only_bib
        lines += ["", "## Сверка с обзором", f"- ключи обзора, которых нет в библиографии: {only_rev or 'нет'}",
                  f"- записи библиографии, не упомянутые в обзоре: {only_bib or 'нет'}"]
        print(f"\nОбзор: нет в библиографии {only_rev or '—'}; не упомянуты в обзоре {only_bib or '—'}")

    if a.expected:
        exp = json.loads(Path(a.expected).read_text(encoding="utf-8"))
        diff = [(r["key"], exp.get(r["key"]), r["status"]) for r in results if exp.get(r["key"]) != r["status"]]
        lines += ["", "## Сравнение с эталоном", f"Расхождений: {len(diff)} из {len(results)}"]
        lines += [f"- {k}: ожидалось {e}, получено {g}" for k, e, g in diff]
        print(f"\nСравнение с эталоном: расхождений {len(diff)} из {len(results)}")
        for k, e, g in diff:
            print(f"  {k}: ожидалось {e}, получено {g}")
        exit_code = 1 if diff else 0

    print(f"\nИтог: {json.dumps(summ, ensure_ascii=False)}")
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (out / "results.json").write_text(json.dumps({"summary": summ, "results": results},
                                                     ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Отчет: {out / 'report.md'}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
