from flask import Flask, request, render_template_string
from storage import list_jobs

app = Flask(__name__)

PAGE = """
<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <title>JobWatch</title>
    <style>
      body { font-family: system-ui, -apple-system, Segoe UI, Arial; margin: 20px; }
      .toolbar { display:flex; gap:12px; align-items:center; }
      input[type=text]{ padding:8px; width: 360px; }
      table { border-collapse: collapse; width: 100%; margin-top: 16px; }
      th, td { padding: 8px; border-bottom: 1px solid #ddd; text-align: left; }
      .muted { color: #666; font-size: 0.9em; }
      .pill { padding:2px 6px; border:1px solid #ccc; border-radius: 12px; font-size: 0.8em; }
      a { text-decoration: none; }
    </style>
  </head>
  <body>
    <h1>JobWatch</h1>
    <div class="toolbar">
      <form method="get">
        <input type="text" name="q" value="{{ q or '' }}" placeholder="Filter by title/company/location">
        <select name="order">
          <option value="first_seen DESC" {% if order=='first_seen DESC' %}selected{% endif %}>Newest seen first</option>
          <option value="published_at DESC" {% if order=='published_at DESC' %}selected{% endif %}>Newest published first</option>
          <option value="company ASC, title ASC" {% if order=='company ASC, title ASC' %}selected{% endif %}>Company, Title</option>
        </select>
        <button type="submit">Apply</button>
      </form>
      <span class="muted">Rows: {{ jobs|length }}</span>
    </div>
    <table>
      <thead>
        <tr>
          <th>Title</th><th>Company</th><th>Location</th><th>Published</th><th>Source</th><th>First Seen</th>
        </tr>
      </thead>
      <tbody>
        {% for j in jobs %}
        <tr>
          <td><a href="{{ j['url'] }}" target="_blank" rel="noopener">{{ j['title'] or '(no title)' }}</a></td>
          <td>{{ j['company'] }}</td>
          <td>{{ j['location'] }}</td>
          <td class="muted">{{ j['published_at'] or '' }}</td>
          <td><span class="pill">{{ j['source'] }}</span></td>
          <td class="muted">{{ j['first_seen'] }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </body>
</html>
"""

@app.get("/")
def index():
    q = request.args.get("q", "").strip()
    order = request.args.get("order", "first_seen DESC")
    jobs = list_jobs(order=order)
    if q:
        ql = q.lower()
        jobs = [j for j in jobs if ql in f"{j['title']} {j['company']} {j['location']}".lower()]
    return render_template_string(PAGE, jobs=jobs, q=q, order=order)

def run_web(host="127.0.0.1", port=5001):
    app.run(host=host, port=port)
