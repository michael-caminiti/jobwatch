import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from dateutil import parser as dateparser

UserAgent = {"User-Agent": "JobWatch/1.0 (+local use)"}

def _norm(job_id, title, company, location, url, published_at=None, source=None):
    return {
        "job_id": str(job_id),
        "title": title.strip() if title else None,
        "company": company,
        "location": (location or "").strip(),
        "url": url,
        "published_at": _parse_dt(published_at),
        "source": source,
    }

def _parse_dt(val):
    if not val:
        return None
    if isinstance(val, datetime):
        return val.isoformat()
    try:
        return dateparser.parse(val).isoformat()
    except Exception:
        return None

def scrape_greenhouse(company_conf):
    org = company_conf["org"]
    company = company_conf.get("name", org)
    url = f"https://boards-api.greenhouse.io/v1/boards/{org}/jobs"
    r = requests.get(url, headers=UserAgent, timeout=30)
    r.raise_for_status()
    out = []
    for j in r.json().get("jobs", []):
        job_id = j.get("id")
        title = j.get("title")
        gh_url = j.get("absolute_url")
        loc = (j.get("location") or {}).get("name")
        created = j.get("updated_at") or j.get("created_at")
        out.append(_norm(job_id, title, company, loc, gh_url, created, "greenhouse"))
    return out

def scrape_lever(company_conf):
    org = company_conf["org"]
    company = company_conf.get("name", org)
    url = f"https://api.lever.co/v0/postings/{org}?mode=json"
    r = requests.get(url, headers=UserAgent, timeout=30)
    r.raise_for_status()
    out = []
    for j in r.json():
        job_id = j.get("id") or j.get("lever_id") or j.get("hostedUrl")
        title = j.get("text")
        lever_url = j.get("hostedUrl")
        loc = (j.get("categories") or {}).get("location")
        created = j.get("createdAt")
        out.append(_norm(job_id, title, company, loc, lever_url, created, "lever"))
    return out

def scrape_ashby(company_conf):
    org = company_conf["org"]
    company = company_conf.get("name", org)
    url = f"https://jobs.ashbyhq.com/api/non-user-graphql"
    q = {
        "operationName": "JobBoardWithSections",
        "variables": {"organizationSlug": org},
        "query": """
          query JobBoardWithSections($organizationSlug: String!) {
            jobBoard: jobBoardWithSections(organizationSlug: $organizationSlug) {
              sections { title jobs { id title slug locations { name } updatedAt } }
              organization { name }
            }
          }
        """
    }
    r = requests.post(url, json=q, headers=UserAgent, timeout=30)
    r.raise_for_status()
    data = r.json()["data"]["jobBoard"]
    out = []
    for section in data.get("sections", []):
        for j in section.get("jobs", []):
            job_id = j.get("id")
            title = j.get("title")
            slug = j.get("slug")
            ashby_url = f"https://jobs.ashbyhq.com/{org}/{slug}"
            locs = j.get("locations") or []
            loc = ", ".join([x.get("name") for x in locs if x.get("name")])
            updated = j.get("updatedAt")
            out.append(_norm(job_id, title, company, loc, ashby_url, updated, "ashby"))
    return out

def scrape_generic(company_conf):
    url = company_conf["url"]
    company = company_conf.get("name", url)
    item_sel = company_conf["item_selector"]
    title_sel = company_conf.get("title_selector")
    loc_sel = company_conf.get("location_selector")
    link_sel = company_conf.get("link_selector", "a")

    r = requests.get(url, headers=UserAgent, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    items = soup.select(item_sel)
    out = []
    for i in items:
        title_el = i.select_one(title_sel) if title_sel else None
        link_el = i.select_one(link_sel)
        loc_el = i.select_one(loc_sel) if loc_sel else None
        title = title_el.get_text(strip=True) if title_el else (link_el.get_text(strip=True) if link_el else None)
        link = link_el["href"] if link_el and link_el.has_attr("href") else url
        if link and link.startswith("/"):
            from urllib.parse import urljoin
            link = urljoin(url, link)
        loc = loc_el.get_text(strip=True) if loc_el else ""
        job_id = f"{company}:{title}:{link}"
        out.append(_norm(job_id, title, company, loc, link, None, "generic"))
    return out

SCRAPERS = {
    "greenhouse": scrape_greenhouse,
    "lever": scrape_lever,
    "ashby": scrape_ashby,
    "generic": scrape_generic,
}

def filter_jobs(jobs, include_filters, exclude_filters):
    def _match_any(rx_list, text):
        return any(re.search(rx, text, re.I) for rx in rx_list)
    if include_filters:
        jobs = [j for j in jobs if _match_any(include_filters, f"{j['title']} {j['location']} {j['company']}")]
    if exclude_filters:
        jobs = [j for j in jobs if not _match_any(exclude_filters, f"{j['title']} {j['location']} {j['company']}")]
    return jobs
