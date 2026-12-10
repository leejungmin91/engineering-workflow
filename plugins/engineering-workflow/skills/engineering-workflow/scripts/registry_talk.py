import hashlib
import re
from pathlib import Path

import registry_scan

READER = "talk-2026-12-10"
EARLIER = ("52680a5b8ce94bd7e1a1b0da60f64da414bc0275ea58053c8aa0c65e9d3286f1",)
DATE = re.compile(r"\d{4}-\d{2}-\d{2}$")
SAFE = re.compile(r"[\w.-]{1,80}")


def talk_facts(content, app, listed=True):
    fields, body = registry_scan.frontmatter(content)
    key = f"{app}/{fields['id']}"
    date = str(fields.get("date") or fields["id"])[:10]
    return ([registry_scan.node("talk", key, name=fields.get("title") or fields["id"],
                                text=body[:registry_scan.BODY_LIMIT], date=date if DATE.match(date) else None)],
            [registry_scan.link(f"talk:{key}", "IN", f"app:{app}")] if listed else [])


def read(path, name, listed):
    entry = {"kind": "talk"}
    try:
        raw = path.read_bytes()
        entry["hash"], *entry["accept"] = [hashlib.sha256(raw + f"\n{name}\n{reader}".encode("utf-8")).hexdigest()
                                           for reader in ((READER, *EARLIER) if listed else (READER + " loose",))]
        entry["nodes"], entry["links"] = talk_facts(raw.decode("utf-8"), name, listed)
        for node in entry["nodes"]:
            node["path"] = str(path)
    except Exception as error:
        entry.update({"nodes": [], "links": [], "error": f"{type(error).__name__}: {error}"})
        entry.setdefault("hash", "unreadable")
    return entry


def files(config):
    folder = config.get("talk")
    if not folder:
        return {}
    base = Path(folder).expanduser()
    found, taken = {}, set()
    for item in config.get("apps", []):
        name = item.get("name")
        if not isinstance(name, str):
            continue
        taken.add(name)
        place = base / name
        for path in sorted(place.glob("*.md")) if place.is_dir() else []:
            found[str(path)] = read(path, name, True)
    if not taken:
        return found
    try:
        others = sorted(place for place in base.iterdir() if place.is_dir() and not place.name.startswith(".")
                        and place.name not in taken and SAFE.fullmatch(place.name))
    except OSError:
        others = []
    for place in others:
        for path in sorted(place.glob("*.md")):
            found[str(path)] = read(path, place.name, False)
    return found
