# JobWatch

A lightweight local Python app that scrapes selected company careers pages and displays all available jobs in a simple browser dashboard.  
It runs entirely on your computer — no external services required.

---

## ⚙️ Setup (Windows)

### 1. Create your project folder
```powershell
cd ~
mkdir jobwatch
cd jobwatch
```

### 2. Create a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\activate
```
You should see `(.venv)` at the beginning of your PowerShell prompt — that means it’s active.

### 3. Install dependencies
Make sure `requirements.txt` is in your folder, then run:
```powershell
pip install -r requirements.txt
```

### 4. Launch the app
```powershell
python main.py
```
Then open your browser to:
```
http://127.0.0.1:5001/
```

---

## 🧠 How It Works

- **Scrapers** — Each company in `config.yaml` has a `type` that maps to its Applicant Tracking System (ATS):
  - `greenhouse`, `lever`, `ashby`, or `generic`
  - The scraper pulls jobs from the relevant public API or HTML page.
- **Database** — All jobs are saved locally in `jobwatch.db` (SQLite).  
  Duplicates are automatically handled; existing entries are updated.
- **Scheduler** — The `poll_minutes` value in `config.yaml` determines how often to re-scrape.  
  Set it to `0` if you prefer to run manually.
- **Web UI** — Flask serves a small dashboard where you can:
  - Filter by title, company, or location  
  - Sort by “Newest Seen,” “Newest Published,” or “Company, Title”

---

## 🧩 File Structure
```bash
jobwatch/
├── .venv/              # Python virtual environment (auto-created)
├── main.py             # Entry point – runs scrapers + web server
├── scrapers.py         # Logic for fetching job listings
├── storage.py          # SQLite database handling
├── web.py              # Local Flask dashboard
├── config.yaml         # Settings and company list
├── requirements.txt    # Python dependencies
└── README.md           # Project documentation
```

---

## 🔧 Configuration

### Example: `config.yaml`
```yaml
poll_minutes: 240  # Every 4 hours

include_filters:
  - QA
  - Quality
  - Automation

exclude_filters:
  - Senior Director
  - VP

companies:
  - name: Tailscale
    type: greenhouse
    org: tailscale

  - name: Wealthbox
    type: lever
    org: wealthbox

  - name: Arine
    type: ashby
    org: arine

  - name: Example Generic
    type: generic
    url: https://example.com/careers
    item_selector: ".job"
    title_selector: ".title"
    location_selector: ".location"
    link_selector: "a"
```

| **Field** | **Description** |
|------------|----------------|
| `poll_minutes` | How often to scrape (0 disables auto-refresh) |
| `include_filters` | Only show jobs matching these words/phrases |
| `exclude_filters` | Skip jobs matching these phrases |
| `companies` | List of sites to scrape and their configuration |

Supported `type` values:

| Type | Example URL | Config Key |
|------|--------------|------------|
| Greenhouse | `https://boards.greenhouse.io/<org>` | `type: greenhouse`, `org: <org>` |
| Lever | `https://jobs.lever.co/<org>` | `type: lever`, `org: <org>` |
| Ashby | `https://jobs.ashbyhq.com/<org>` | `type: ashby`, `org: <org>` |
| Generic | Any public jobs page | `type: generic`, plus CSS selectors |

---

## 🧪 Manual Scrape
Run a one-time scrape (no scheduler):
```powershell
python main.py
```
Stop it anytime with **Ctrl + C**.

---

## 🖥️ Running Automatically (Optional)

To scrape on a schedule without keeping PowerShell open, use **Windows Task Scheduler**:

1. Open **Task Scheduler** → *Create Basic Task*
2. Name: “JobWatch Scraper”
3. Trigger: *Daily* → *Repeat every 4 hours indefinitely*
4. Action → *Start a program*
5. Program/script:
   ```
   C:\Users\<YourUser>\jobwatch\.venv\Scripts\python.exe
   ```
   Arguments:
   ```
   C:\Users\<YourUser>\jobwatch\main.py
   ```
6. Save.

It will now fetch new jobs automatically on that schedule.

---

## 🧭 New Components

### `discover_careers.py`
Automatically detects the ATS or career site for each company listed in `companies.txt` and generates a ready-to-use configuration file (`config.generated.yaml`).

Usage examples:
```powershell
python discover_careers.py --limit 25 --concurrency 50
copy config.generated.yaml config.yaml
```

### `validate_config.py`
Validates `config.yaml` to detect invalid `org` slugs or missing URLs.
```powershell
python validate_config.py
```

---

## ⚙️ Updated Internals

- **main.py** now imports `fetch_jobs` directly from `scrapers.py` instead of using the old `SCRAPERS` mapping.
- **scrapers.py** is unified: handles all ATS types and falls back gracefully to generic HTML scraping.
- Invalid ATS slugs (like `embed`) are automatically skipped or converted to generic jobs.
- HTTP retry and backoff logic is included for sites returning 403/429/5xx errors.

---

## 🧩 Architecture Overview

```text
companies.txt ─► discover_careers.py ─► config.generated.yaml
                                    │
                                    ▼
                              config.yaml
                                    │
                                    ▼
main.py ─► scrapers.py ─► storage.py (SQLite)
                                    │
                                    ▼
                                web.py (Flask UI)
```

---

## 🧰 Troubleshooting

| Symptom | Cause | Fix |
|----------|--------|-----|
| `[ERR] ... Invalid Greenhouse org: embed` | Misparsed org slug | Run `validate_config.py` or change type to `generic` |
| `404 Client Error` | Old or moved careers page | Update `url` in config |
| Empty job list | Company uses unsupported ATS | Set type to `generic` with proper selectors |
| `aiohttp` missing | Dependency not installed | Run `pip install aiohttp` |

---

## 🌐 Dashboard Access

After running `python main.py`, open:
```
http://127.0.0.1:5001/
```
The web UI allows basic sorting and filtering for all stored job entries.

---

## 🧱 Future Enhancements

- Slack or Discord notifications when new roles appear  
- Notion or Google Sheets export  
- Support for more ATS systems (Workday, Workable)  
- CLI flags like `--company tailscale` or `--keyword automation`

---

## 📜 License

MIT — free for personal or educational use.  
Please scrape responsibly and respect each company’s site limits.
