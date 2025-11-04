import sqlite3
from contextlib import contextmanager
from datetime import datetime

DB_PATH = "jobwatch.db"

@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    yield c
    c.commit()
    c.close()

def init_db():
    with conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                title TEXT,
                company TEXT,
                location TEXT,
                url TEXT,
                published_at TEXT,
                source TEXT,
                first_seen TEXT,
                last_seen TEXT
            )
        """)

def upsert_jobs(jobs):
    now = datetime.utcnow().isoformat()
    new_count = 0
    with conn() as c:
        for j in jobs:
            cur = c.execute("SELECT job_id FROM jobs WHERE job_id = ?", (j["job_id"],))
            exists = cur.fetchone()
            if exists:
                c.execute("""
                    UPDATE jobs SET title=?, company=?, location=?, url=?, published_at=?, source=?, last_seen=?
                    WHERE job_id=?
                """, (j["title"], j["company"], j["location"], j["url"], j["published_at"], j["source"], now, j["job_id"]))
            else:
                c.execute("""
                    INSERT INTO jobs (job_id, title, company, location, url, published_at, source, first_seen, last_seen)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (j["job_id"], j["title"], j["company"], j["location"], j["url"], j["published_at"], j["source"], now, now))
                new_count += 1
    return new_count

def list_jobs(order="first_seen DESC", limit=None):
    sql = f"SELECT * FROM jobs ORDER BY {order}"
    if limit:
        sql += f" LIMIT {int(limit)}"
    with conn() as c:
        rows = c.execute(sql).fetchall()
        return [dict(r) for r in rows]
