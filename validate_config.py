# validate_config.py
import re, sys, yaml

BAD = []
with open("config.yaml", "r", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)

for i, c in enumerate(cfg.get("companies", []), 1):
    t = (c.get("type") or "").lower()
    org = c.get("org")
    if t in ("greenhouse", "lever", "ashby"):
        ok = bool(org) and re.fullmatch(r"[a-z0-9-]+", org or "")
        if not ok:
            BAD.append((c.get("name","?"), t, org))
if BAD:
    print("Found suspicious ATS org slugs:")
    for name, t, org in BAD:
        print(f"  - {name} [{t}] -> org='{org}'  (will fallback to generic)")
    sys.exit(1)
else:
    print("All ATS org slugs look good.")