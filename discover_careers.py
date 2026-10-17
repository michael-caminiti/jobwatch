# discover_careers.py
import asyncio
import aiohttp
import argparse
import re
import sys
import yaml
from pathlib import Path
from urllib.parse import urlparse, urljoin

# Defaults (can be overridden by CLI flags)
DEFAULT_CONCURRENCY = 50
DEFAULT_TIMEOUT_SECS = 6
USER_AGENT = "JobWatch-Discovery/1.1 (+local use)"

# Fewer, higher-signal probes to keep it snappy
CANDIDATE_PATHS = ["", "/careers", "/jobs", "/join-us"]

ATS_PATTERNS = [
    ("greenhouse",
     re.compile(r"https?://boards\.greenhouse\.io/([^/?#]+)"),
     lambda m: m.group(1)),
    ("lever",
     re.compile(r"https?://jobs\.lever\.co/([^/?#]+)"),
     lambda m: m.group(1)),
    ("ashby",
     re.compile(r"https?://jobs\.ashbyhq\.com/([^/?#]+)"),
     lambda m: m.group(1)),
    ("workable",
     re.compile(r"https?://([a-z0-9-]+)\.workable\.com/[^ \t\"']*"),
     lambda m: m.group(1)),
    ("smartrecruiters",
     re.compile(r"https?://careers\.smartrecruiters\.com/([^/?#]+)"),
     lambda m: m.group(1)),
    ("bamboohr",
     re.compile(r"https?://([a-z0-9-]+)\.bamboohr\.com/jobs/?"),
     lambda m: m.group(1)),
    # Treat Workday-like boards as generic with a direct URL:
    ("workday",
     re.compile(r"https?://(?:.+\.)?(?:myworkdayjobs\.com|wd\d?\.myworkdayjobs\.com|oraclecloud\.com)/[^ \t\"']+"),
     lambda m: None),
    ("greenhouse-embed",
     re.compile(r"https?://boards\.greenhouse\.io/embed/job_board\?for=([^&\"']+)"),
     lambda m: m.group(1)),
]

HTML_MARKERS = {
    "greenhouse": ["greenhouse", "ghs-init"],
    "lever": ["lever", "apply.lever.co"],
    "ashby": ["ashby", "Ashby"],
    "workday": ["myworkdayjobs", "workday"],
    "workable": ["workable"],
    "smartrecruiters": ["smartrecruiters"],
    "bamboohr": ["bamboohr"],
}

def parse_companies_txt(path="companies.txt", limit=None):
    items = []
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            name, url = [p.strip() for p in line.split(",", 1)]
            if url and not url.startswith("http"):
                url = "https://" + url
            items.append({"name": name, "base_url": url})
            if limit and len(items) >= limit:
                break
    return items

def load_overrides():
    p = Path("overrides.yaml")
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or []
        return {e.get("name", "").strip().lower(): e for e in data if isinstance(e, dict)}
    return {}

def normalize_base(base_url: str | None, name: str):
    if not base_url:
        domain_guess = re.sub(r"[^a-z0-9]", "", name.lower())
        base_url = f"https://{domain_guess}.com"
    parsed = urlparse(base_url)
    scheme = parsed.scheme or "https"
    host = parsed.netloc.replace("www.", "")
    return host, f"{scheme}://{host}"

def detect_ats_from_html(html: str):
    hits = []
    for ats_type, pattern, extract in ATS_PATTERNS:
        for m in pattern.finditer(html):
            slug = extract(m)
            hits.append((ats_type.replace("-embed", "greenhouse"), m.group(0), slug))
    return hits

def has_html_marker(html: str, ats_type: str):
    tokens = HTML_MARKERS.get(ats_type, [])
    h = html.lower()
    return any(tok.lower() in h for tok in tokens)

async def fetch(session: aiohttp.ClientSession, url: str, verbose=False) -> tuple[int | None, str]:
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=DEFAULT_TIMEOUT_SECS+4, sock_connect=4, sock_read=4), allow_redirects=True) as resp:
            text = await resp.text(errors="ignore")
            return resp.status, text
    except Exception as e:
        if verbose:
            print(f"  [fetch err] {url} -> {e}")
        return None, ""

async def head_ok(session: aiohttp.ClientSession, url: str) -> bool:
    try:
        async with session.head(url, timeout=aiohttp.ClientTimeout(total=DEFAULT_TIMEOUT_SECS), allow_redirects=True) as resp:
            return (resp.status or 500) < 400
    except Exception:
        return False

async def discover_one(session: aiohttp.ClientSession, name: str, base_url: str, verbose=False):
    pages = [urljoin(base_url, p) for p in CANDIDATE_PATHS]
    best_html = ""
    found_link = None
    found_type = None
    found_org = None

    for page in pages:
        status, html = await fetch(session, page, verbose=verbose)
        if not status or status >= 400 or not html:
            continue

        hits = detect_ats_from_html(html)
        if hits:
            found_type, found_link, found_org = hits[0]
            if verbose:
                print(f"  [+] link: {found_link}")
            # optional sanity via marker
            _ = has_html_marker(html, found_type)
            best_html = html
            break

        if not best_html:
            best_html = html

    if found_type:
        entry = {"name": name, "type": found_type}
        if found_type in ("greenhouse", "lever", "ashby"):
            if found_org:
                entry["org"] = found_org
            else:
                # try to recover slug from link
                for ats_type, pattern, extract in ATS_PATTERNS:
                    if ats_type.startswith(found_type):
                        m = pattern.search(found_link or "")
                        if m:
                            entry["org"] = extract(m)
                            break
        elif found_type in ("workable", "bamboohr", "smartrecruiters"):
            if found_org:
                entry["org"] = found_org
        else:
            # workday/other -> generic with direct URL
            entry = {
                "name": name, "type": "generic", "url": found_link,
                "item_selector": "a", "title_selector": "", "location_selector": "", "link_selector": "a"
            }
        return entry

    if best_html:
        # try to pick a working careers URL
        for page in pages[1:]:
            if await head_ok(session, page):
                return {
                    "name": name, "type": "generic", "url": page,
                    "item_selector": "a", "title_selector": "", "location_selector": "", "link_selector": "a"
                }
        return {
            "name": name, "type": "generic", "url": base_url,
            "item_selector": "a", "title_selector": "", "location_selector": "", "link_selector": "a"
        }

    return {"name": name, "type": "unknown", "url": base_url}

async def bound_worker(sema: asyncio.Semaphore, session, name, base, idx, total, verbose, per_task_timeout):
    async with sema:
        try:
            return await asyncio.wait_for(discover_one(session, name, base, verbose=verbose), timeout=per_task_timeout)
        except asyncio.TimeoutError:
            return {"name": name, "type": "unknown", "url": base}
        except Exception:
            return {"name": name, "type": "unknown", "url": base}

async def run_discovery(items, overrides, concurrency, verbose):
    tasks = []
    normalized = []
    for it in items:
        nm = it["name"].strip()
        ov = overrides.get(nm.lower())
        if ov:
            normalized.append(("__OVERRIDE__", ov))
            continue
        domain, base = normalize_base(it.get("base_url"), nm)
        normalized.append((nm, base))

    connector = aiohttp.TCPConnector(limit=concurrency, ssl=False)
    headers = {"User-Agent": USER_AGENT}
    per_task_timeout = DEFAULT_TIMEOUT_SECS * 3

    out = []
    sema = asyncio.Semaphore(concurrency)
    async with aiohttp.ClientSession(connector=connector, headers=headers) as session:
        jobs = []
        total = sum(1 for n, _ in normalized if n != "__OVERRIDE__")
        idx = 0
        for n, spec in normalized:
            if n == "__OVERRIDE__":
                out.append(spec)
            else:
                idx += 1
                jobs.append(bound_worker(sema, session, n, spec, idx, total, verbose, per_task_timeout))

        done = 0
        for coro in asyncio.as_completed(jobs):
            res = await coro
            out.append(res)
            done += 1
            print(f"[{done}/{total}] {res.get('name','?')}: {res.get('type','?')}", flush=True)

    return sorted(out, key=lambda x: x.get("name", "").lower())

def summarize(entries):
    from collections import Counter
    c = Counter(e["type"] for e in entries)
    print("\nSummary by type:")
    for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {k:15s} {v}")
    print()

def build_config(entries):
    return {
        "poll_minutes": 240,
        "include_filters": ["QA", "Quality", "Automation"],
        "exclude_filters": ["Senior Director", "VP"],
        "companies": entries,
    }

def main():
    ap = argparse.ArgumentParser(description="Discover careers portals and build config.generated.yaml")
    ap.add_argument("--limit", type=int, default=None, help="Only process first N companies (for testing)")
    ap.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY, help="Concurrent requests")
    ap.add_argument("--verbose", action="store_true", help="Verbose per-request logs")
    args = ap.parse_args()

    companies = parse_companies_txt("companies.txt", limit=args.limit)
    overrides = load_overrides()
    print(f"Loaded {len(companies)} companies; overrides: {len(overrides)}")
    if args.limit:
        print(f"(Sampling first {args.limit})")

    # Windows event loop note: Python 3.11+ is fine; older needed selector policy.
    entries = asyncio.run(run_discovery(companies, overrides, args.concurrency, args.verbose))
    summarize(entries)

    out_path = Path("config.generated.yaml")
    with open(out_path, "w", encoding="utf-8") as f:
        yaml.dump(build_config(entries), f, sort_keys=False, allow_unicode=True)
    print(f"✅ Wrote {out_path.resolve()}")

if __name__ == "__main__":
    if sys.version_info < (3, 10):
        print("Please run with Python 3.10+")
        sys.exit(1)
    main()

