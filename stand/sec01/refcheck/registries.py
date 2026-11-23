"""Обращение к реестрам научных публикаций: Crossref, OpenAlex, arXiv.

Только стандартная библиотека. Ответы кэшируются на диске (каталог REFCHECK_CACHE,
по умолчанию ~/.cache/ai4sci-refcheck), поэтому повторная проверка выполняется без сети
(параметр offline=True – только кэш; нужно для запасного варианта демонстрации).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

# Все программы, включая MCP и проверку ссылок, читают параметры из .env.
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
from llm import load_dotenv
load_dotenv()

CACHE = Path(os.environ.get("REFCHECK_CACHE", Path.home() / ".cache" / "ai4sci-refcheck"))
MAILTO = os.environ.get("REFCHECK_MAILTO", "")  # вежливый доступ к Crossref/OpenAlex (polite pool)
UA = "ai4sci-refcheck/1.0" + (f" (mailto:{MAILTO})" if MAILTO else "")
OFFLINE = False
_last_call: dict[str, float] = {}


class NotInCache(RuntimeError):
    pass


def _get(url: str, host_key: str, min_interval: float = 0.2, accept_404=True):
    """GET с кэшем. Возвращает (status, text)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    fn = CACHE / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".json")
    if fn.exists():
        rec = json.loads(fn.read_text(encoding="utf-8"))
        return rec["status"], rec["text"]
    if OFFLINE:
        raise NotInCache(url)
    wait = min_interval - (time.time() - _last_call.get(host_key, 0))
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    status, text = None, ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                status, text = r.status, r.read().decode("utf-8", errors="replace")
            break
        except urllib.error.HTTPError as e:
            if e.code == 404 and accept_404:
                status, text = 404, ""
                break
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise
    _last_call[host_key] = time.time()
    fn.write_text(json.dumps({"url": url, "status": status, "text": text}, ensure_ascii=False), encoding="utf-8")
    return status, text


def _rec(title, authors, year, ident, source, venue=""):
    return {"title": title or "", "authors": authors or [], "year": year, "id": ident,
            "source": source, "venue": venue or ""}


# ---------------- Crossref ----------------
def crossref_by_doi(doi: str):
    st, txt = _get("https://api.crossref.org/works/" + urllib.parse.quote(doi), "crossref")
    if st != 200 or not txt:
        return None
    m = json.loads(txt)["message"]
    title = (m.get("title") or [""])[0]
    authors = [a.get("family") or a.get("name") or "" for a in m.get("author", [])]
    years = []
    for k in ("published-print", "published-online", "issued", "published"):
        dp = (m.get(k) or {}).get("date-parts")
        if dp and dp[0] and dp[0][0]:
            years.append(int(dp[0][0]))
    venue = (m.get("container-title") or [""])[0]
    rec = _rec(title, authors, years[0] if years else None, "doi:" + doi.lower(), "crossref", venue)
    rec["years"] = sorted(set(years))  # год печатной и электронной версий может различаться
    return rec


# ---------------- OpenAlex ----------------
def _openalex_work(w: dict):
    authors = []
    for a in w.get("authorships", []):
        name = (a.get("author") or {}).get("display_name") or a.get("raw_author_name") or ""
        authors.append(name.split()[-1] if name else "")
    doi = (w.get("doi") or "").replace("https://doi.org/", "")
    venue = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
    return _rec(w.get("title") or w.get("display_name"), authors, w.get("publication_year"),
                ("doi:" + doi.lower()) if doi else w.get("id", ""), "openalex", venue)


def _oa_params(extra: dict) -> str:
    if MAILTO:
        extra["mailto"] = MAILTO
    if os.environ.get("OPENALEX_API_KEY"):
        extra["api_key"] = os.environ["OPENALEX_API_KEY"]
    return urllib.parse.urlencode(extra)


def openalex_by_doi(doi: str):
    st, txt = _get("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi) + "?" + _oa_params({}), "openalex")
    if st != 200 or not txt:
        return None
    return _openalex_work(json.loads(txt))


def openalex_search(title: str, n: int = 5):
    q = re.sub(r"[^\w\s-]", " ", title)
    st, txt = _get("https://api.openalex.org/works?" + _oa_params({"search": q, "per-page": n}), "openalex")
    if st != 200 or not txt:
        return []
    return [_openalex_work(w) for w in json.loads(txt).get("results", [])]


# ---------------- arXiv ----------------
ATOM = {"a": "http://www.w3.org/2005/Atom"}


def _arxiv_parse(xml: str):
    out = []
    root = ET.fromstring(xml)
    for e in root.findall("a:entry", ATOM):
        idurl = (e.findtext("a:id", default="", namespaces=ATOM) or "").strip()
        title = " ".join((e.findtext("a:title", default="", namespaces=ATOM) or "").split())
        if not idurl or "api/errors" in idurl or title.lower() == "error":
            continue
        aid = re.sub(r"v\d+$", "", idurl.rsplit("/abs/", 1)[-1])
        authors = [(a.findtext("a:name", default="", namespaces=ATOM) or "").split()[-1]
                   for a in e.findall("a:author", ATOM)]
        pub = e.findtext("a:published", default="", namespaces=ATOM) or ""
        year = int(pub[:4]) if pub[:4].isdigit() else None
        out.append(_rec(title, authors, year, "arxiv:" + aid, "arxiv", "arXiv"))
    return out


def arxiv_by_id(aid: str):
    st, txt = _get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"id_list": aid}),
                   "arxiv", min_interval=3.0)
    if st != 200 or not txt:
        return None
    recs = _arxiv_parse(txt)
    return recs[0] if recs else None


def arxiv_search(query: str, n: int = 5):
    st, txt = _get("https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": "all:" + query, "max_results": n}), "arxiv", min_interval=3.0)
    if st != 200 or not txt:
        return []
    return _arxiv_parse(txt)
