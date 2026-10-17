import yaml
from apscheduler.schedulers.background import BackgroundScheduler
from storage import init_db, upsert_jobs
from scrapers import fetch_jobs  # updated import
from datetime import datetime

def load_config():
    with open("config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def filter_jobs(jobs, include_filters=None, exclude_filters=None):
    """Simple case-insensitive substring match over title/company/location."""
    include_filters = include_filters or []
    exclude_filters = exclude_filters or []
    def matches_any(needles, hay):
        h = hay.lower()
        return any(n.lower() in h for n in needles)
    out = []
    for j in jobs:
        hay = f"{j.get('title','')} {j.get('company','')} {j.get('location','')}"
        if include_filters and not matches_any(include_filters, hay):
            continue
        if exclude_filters and matches_any(exclude_filters, hay):
            continue
        out.append(j)
    return out

def scrape_once(conf):
    companies = conf.get("companies", [])
    include_filters = conf.get("include_filters") or []
    exclude_filters = conf.get("exclude_filters") or []

    all_jobs = []
    for c in companies:
        name = c.get("name") or c.get("org") or c.get("url") or "Unknown"
        try:
            jobs = fetch_jobs(c)
            print(f"[OK] {name} -> {len(jobs)} jobs")
            # normalize fields expected by storage
            now = datetime.utcnow().isoformat()
            norm = []
            for j in jobs:
                norm.append({
                    "job_id": f"{name}:{j.get('title','')[:80]}:{j.get('url','')}",
                    "title": j.get("title"),
                    "company": j.get("company") or name,
                    "location": j.get("location") or "",
                    "url": j.get("url") or "",
                    "published_at": None,
                    "source": c.get("type") or "generic",
                    "first_seen": now,
                    "last_seen": now,
                })
            all_jobs.extend(norm)
        except Exception as e:
            print(f"[ERR] {name}: {e}")

    filtered = filter_jobs(all_jobs, include_filters, exclude_filters)
    added = upsert_jobs(filtered)
    print(f"[INFO] Upserted {len(filtered)} jobs ({added} new)")

def main():
    init_db()
    conf = load_config()
    scrape_once(conf)

    poll_minutes = int(conf.get("poll_minutes") or 0)
    if poll_minutes > 0:
        sched = BackgroundScheduler(daemon=True)
        sched.add_job(lambda: scrape_once(conf), "interval", minutes=poll_minutes, id="jobwatch-scrape")
        sched.start()
        print(f"[SCHED] Polling every {poll_minutes} minutes.")
        from web import run_web
        run_web()
    else:
        from web import run_web
        run_web()

if __name__ == "__main__":
    main()

