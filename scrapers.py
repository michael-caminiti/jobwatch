# scrapers.py
import re
import time
from typing import List, Dict, Any, Optional
import requests
from bs4 import BeautifulSoup

UA = {"User-Agent": "JobWatch/1.0 (+local)"}
TIMEOUT = 10


# -------------------- helpers --------------------
def _valid_org(org: Optional[str]) -> Optional[str]:
    if not org:
        return None
    org = org.strip().lower()
    if re.fullmatch(r"[a-z0-9-]+", org):
        return org
    return None


def _http_get_json(url: str, tries: int = 2) -> Optional[Any]:
    for i in range(tries):
        try:
            resp = requests.get(url, headers=UA, timeout=TIMEOUT)
            if resp.status_code == 429 and i + 1 < tries:
                time.sleep(1.2)
                continue
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.SSLError:
            return None
        except requests.RequestException:
            if i + 1 == tries:
                return None
            time.sleep(0.7)
    return None


def _http_get_html(url: str, tries: int = 2) -> Optional[str]:
    for i in range(tries):
        try:
            resp = requests.get(url, headers=UA, timeout=TIMEOUT)
            if resp.status_code == 429 and i + 1 < tries:
                time.sleep(1.2)
                continue
            resp.raise_for_status()
            return resp.text
        except requests.exceptions.SSLError:
            return None
        except requests.RequestException:
            if i + 1 == tries:
                return None
            time.sleep(0.7)
    return None


def _normalize_title(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def _mk_job(company: str, title: str, url: str, location: str = "") -> Dict[str, str]:
    return {
        "company": company,
        "title": _normalize_title(title),
        "url": url.strip(),
        "location": location.strip(),
    }


# -------------------- ATS scrapers --------------------
def fetch_greenhouse(company: str, org: Optional[str]) -> List[Dict[str, str]]:
    slug = _valid_org(org)
    if not slug:
        raise ValueError(f"Invalid Greenhouse org: {org}")
    api = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
    data = _http_get_json(api)
    if not data or "jobs" not in data:
        return []
    out = []
    for j in data.get("jobs", []):
        title = j.get("title", "")
        url = j.get("absolute_url") or j.get("url") or f"https://boards.greenhouse.io/{slug}"
        loc = ""
        if isinstance(j.get("location"), dict):
            loc = j["location"].get("name", "")
        out.append(_mk_job(company, title, url, loc))
    return out


def fetch_lever(company: str, org: Optional[str]) -> List[Dict[str, str]]:
    slug = _valid_org(org)
    if not slug:
        raise ValueError(f"Invalid Lever org: {org}")
    api = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    data = _http_get_json(api)
    if not isinstance(data, list):
        return []
    out = []
    for j in data:
        title = j.get("text") or j.get("title") or ""
        url = (
            j.get("hostedUrl")
            or j.get("applyUrl")
            or j.get("hosted_url")
            or f"https://jobs.lever.co/{slug}"
        )
        location = ""
        cats = j.get("categories") or {}
        if isinstance(cats, dict):
            location = cats.get("location", "") or cats.get("commitment", "")
        out.append(_mk_job(company, title, url, location))
    return out


def fetch_ashby(company: str, org: Optional[str]) -> List[Dict[str, str]]:
    slug = _valid_org(org)
    if not slug:
        raise ValueError(f"Invalid Ashby org: {org}")
    api = f"https://jobs.ashbyhq.com/api/org/{slug}/job-postings"
    data = _http_get_json(api)
    out = []
    if not data:
        return out
    postings = data.get("data") if isinstance(data, dict) else data
    if not isinstance(postings, list):
        return out
    for p in postings:
        title = p.get("title") or p.get("jobTitle") or ""
        hosted = p.get("hostedUrl") or p.get("jobUrl") or f"https://jobs.ashbyhq.com/{slug}"
        loc = ""
        if isinstance(p.get("location"), dict):
            loc = p["location"].get("name", "")
        elif isinstance(p.get("location"), str):
            loc = p["location"]
        out.append(_mk_job(company, title, hosted, loc))
    return out


# -------------------- generic with embedded ATS detection --------------------
_EMBED_PATTERNS = {
    "greenhouse": re.compile(r'boards\.greenhouse\.io/(?:embed/job_board\?for=|)([a-z0-9-]+)', re.I),
    "lever": re.compile(r'jobs\.lever\.co/([a-z0-9-]+)', re.I),
    "ashby": re.compile(r'jobs\.ashbyhq\.com/([A-Za-z0-9-]+)', re.I),
}

_BLOCK_KW = (
    "blog", "webinar", "webinars", "event", "events", "news", "press",
    "resource", "resources", "case-study", "case studies", "customer",
    "customers", "community", "learn", "docs", "documentation",
    "ebook", "whitepaper", "academy", "podcast", "video", "newsletter",
    "partners", "pricing", "contact", "about"
)

_ALLOW_URL_KW = (
    "job", "jobs", "careers", "career", "opening", "openings",
    "position", "positions", "opportunity", "opportunities",
    "work-with-us", "join", "join-us", "role", "roles"
)

_ALLOW_TEXT_KW = (
    "engineer", "qa", "quality", "test", "automation", "developer", "sdet",
    "software", "manager", "analyst", "lead", "senior", "intern",
    "product", "support", "release", "devops", "site reliability", "sre"
)


def _looks_like_job(href: str, text: str) -> bool:
    h = (href or "").lower()
    t = (text or "").lower()
    if not href or href.startswith("#") or h.startswith("javascript:"):
        return False
    if any(b in h for b in _BLOCK_KW) or any(b in t for b in _BLOCK_KW):
        return False
    if any(k in h for k in _ALLOW_URL_KW):
        return True
    if any(k in t for k in _ALLOW_TEXT_KW):
        return not any(b in t for b in _BLOCK_KW)
    return False


def _absolutize(base: str, href: str) -> str:
    if href.startswith("/"):
        m = re.match(r"^(https?://[^/]+)", base)
        if m:
            return m.group(1) + href
    return href


def fetch_generic(company: str, url: str, item_selector: str = "a",
                  title_selector: str = "", location_selector: str = "", link_selector: str = "a") -> List[Dict[str, str]]:
    html = _http_get_html(url)
    if not html:
        return []

    # 1) detect embedded ATS and delegate
    for ats, pat in _EMBED_PATTERNS.items():
        m = pat.search(html)
        if m:
            slug = m.group(1)
            if ats == "greenhouse":
                try:
                    return fetch_greenhouse(company, slug)
                except Exception:
                    pass
            elif ats == "lever":
                try:
                    return fetch_lever(company, slug)
                except Exception:
                    pass
            elif ats == "ashby":
                try:
                    return fetch_ashby(company, slug)
                except Exception:
                    pass
            # if delegate fails, fall through to HTML parsing

    # 2) no embedded ATS detected, parse page with tight heuristics
    soup = BeautifulSoup(html, "html.parser")
    nodes = soup.select(item_selector) if item_selector else soup.find_all("a")

    out = []
    seen = set()

    for n in nodes:
        a = n if n.name == "a" else (n.select_one(link_selector) if link_selector else n.find("a"))
        if not a:
            continue
        href = (a.get("href") or "").strip()
        text = _normalize_title(a.get_text(" ", strip=True))

        if not _looks_like_job(href, text):
            continue

        href = _absolutize(url, href)
        key = (text, href)
        if key in seen:
            continue
        seen.add(key)

        location = ""
        if location_selector:
            loc_node = n.select_one(location_selector)
            if loc_node:
                location = _normalize_title(loc_node.get_text(" ", strip=True))
        else:
            parent = n if n.name in ("li", "tr", "article", "div", "section") else n.find_parent(["li", "tr", "article", "div", "section"])
            if parent:
                pt = _normalize_title(parent.get_text(" ", strip=True))
                mloc = re.search(r"(remote|hybrid|on[ -]site|united states|us|canada|europe|uk|france|germany|portland|maine)", pt, re.I)
                if mloc:
                    location = mloc.group(1)

        out.append(_mk_job(company, text, href, location))

    return out


# -------------------- dispatcher --------------------
def fetch_jobs(entry: Dict[str, Any]) -> List[Dict[str, str]]:
    c = entry.get("name", "").strip()
    t = (entry.get("type") or "").strip().lower()

    if t == "greenhouse":
        try:
            return fetch_greenhouse(c, entry.get("org"))
        except ValueError:
            if entry.get("url"):
                return fetch_generic(c, entry["url"],
                                     entry.get("item_selector") or "a",
                                     entry.get("title_selector") or "",
                                     entry.get("location_selector") or "",
                                     entry.get("link_selector") or "a")
            return []
    if t == "lever":
        try:
            return fetch_lever(c, entry.get("org"))
        except ValueError:
            if entry.get("url"):
                return fetch_generic(c, entry["url"],
                                     entry.get("item_selector") or "a",
                                     entry.get("title_selector") or "",
                                     entry.get("location_selector") or "",
                                     entry.get("link_selector") or "a")
            return []
    if t == "ashby":
        try:
            jobs = fetch_ashby(c, entry.get("org"))
            if jobs:
                return jobs
        except ValueError:
            pass
        if entry.get("url"):
            return fetch_generic(c, entry["url"],
                                 entry.get("item_selector") or "a",
                                 entry.get("title_selector") or "",
                                 entry.get("location_selector") or "",
                                 entry.get("link_selector") or "a")
        return []

    # generic or unknown
    if entry.get("url"):
        return fetch_generic(c, entry["url"],
                             entry.get("item_selector") or "a",
                             entry.get("title_selector") or "",
                             entry.get("location_selector") or "",
                             entry.get("link_selector") or "a")
    return []


