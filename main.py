import yaml
from apscheduler.schedulers.background import BackgroundScheduler
from scrapers import SCRAPERS, filter_jobs
from storage import init_db, upsert_jobs
from web import run_web

def load_config():
    with open("config.yaml", "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def scrape_once(conf):
    all_jobs = []
    for c in conf["companies"]:
        t = c["type"].lower()
        fn = SCRAPERS.get(t)
        if not fn:
            print(f"[WARN] Unknown type '{t}' for {c.get('name') or c}")
            continue
        try:
            jobs = fn(c)
            all_jobs.extend(jobs)
            print(f"[OK] {c.get('name', c)} -> {len(jobs)} jobs")
        except Exception as e:
            print(f"[ERR] {c.get('name', c)}: {e}")

    all_jobs = filter_jobs(all_jobs, conf.get("include_filters") or [], conf.get("exclude_filters") or [])
    added = upsert_jobs(all_jobs)
    print(f"[INFO] Upserted {len(all_jobs)} jobs ({added} new)")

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
        run_web()
    else:
        run_web()

if __name__ == "__main__":
    main()
