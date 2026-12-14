import argparse
import html
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import talk_save

try:
    import fcntl
except ImportError:
    fcntl = None

BYTES_PER_TOKEN = 4
WRITE, READ, OUTPUT = 1.25, 0.1, 5
HARNESS = ("registry", "notices", "board", "plugin-skills")
OTHER = ("other-hooks", "other-skills", "skill-list", "instructions")
SOURCES = HARNESS + OTHER
USAGE = (("input", "input_tokens"), ("write", "cache_creation_input_tokens"), ("read", "cache_read_input_tokens"),
         ("output", "output_tokens"))
HOOK_TEXT = (("Registry candidates", "registry"), ("Notices other sessions", "notices"), ("HARNESS CHECK", "notices"),
             ("Progress board", "board"))
PLUGIN_SKILL = "plugin:engineering-workflow:"
SKILL_START = "Base directory for this skill:"
PLUGIN_PATH = re.compile(r"/engineering-workflow/engineering-workflow/[^/\s]+/skills/")
SYSTEM = ("<task-notification", "<bash-", "<local-command", "<command-", "<system-reminder", "[Request interrupted",
          "This session is being continued", "Caveat:", "Stop hook feedback")
MAX_LINE = 5_000_000
MAX_PROMPT = 200_000
IDS = 40
BUDGET = 15
FILE = "tokens.json"
PAGE = "tokens.html"
DAYS = 21


def home():
    custom = os.environ.get("HARNESS_TOKEN_COST")
    return Path(custom).expanduser() if custom else Path.home() / ".cache/engineering-workflow/token-cost"


def boards():
    custom = os.environ.get("HARNESS_BOARD_HOME")
    return Path(custom).expanduser() if custom else Path.home() / ".cache/engineering-workflow/boards"


def config_dir():
    custom = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(custom).expanduser() if custom else Path.home() / ".claude").resolve()


def tokens(text):
    return -(-len(text.encode("utf-8", "replace")) // BYTES_PER_TOKEN)


def day(stamp):
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d")
    except (ValueError, AttributeError):
        return None


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content
                        if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str))
    return ""


def hook_source(text):
    for start, name in HOOK_TEXT:
        if text.startswith(start):
            return name
    return "other-hooks"


def injected(extra):
    kind = extra.get("type")
    if kind == "hook_additional_context":
        content = extra.get("content")
        for part in content if isinstance(content, list) else [content]:
            if isinstance(part, str) and part:
                yield hook_source(part), tokens(part)
    elif kind == "invoked_skills":
        for skill in extra["skills"] if isinstance(extra.get("skills"), list) else []:
            if isinstance(skill, dict) and isinstance(skill.get("content"), str):
                mine = str(skill.get("path", "")).startswith(PLUGIN_SKILL)
                yield "plugin-skills" if mine else "other-skills", tokens(skill["content"])
    elif kind == "skill_listing" and isinstance(extra.get("content"), str):
        yield "skill-list", tokens(extra["content"])
    elif kind == "instructions":
        for item in extra["files"] if isinstance(extra.get("files"), list) else []:
            if isinstance(item, dict) and isinstance(item.get("content"), str):
                yield "instructions", tokens(item["content"])


def read_file(path, known, days, side, deadline=None):
    try:
        size = path.stat().st_size
    except OSError:
        return known
    state = known if isinstance(known, dict) else {}
    offset, live, new = state.get("offset", 0), dict(state.get("live") or {}), dict(state.get("new") or {})
    app, ids, cut = state.get("app"), list(state.get("ids") or []), False
    if offset >= size:
        return state
    fallback = re.sub(r"^-Users-[^-]+-(Documents-)?", "", path.relative_to(path.parents[3 if side else 1]).parts[0]) or "home"

    def row(when):
        return days.setdefault(f"{when}|{app or fallback}", {})

    def add(when, name, amount):
        if amount:
            cell = row(when)
            cell[name] = cell.get(name, 0) + amount

    def put_in(when, name, amount):
        add(when, "direct_" + name, amount)
        live[name] = live.get(name, 0) + amount
        new[name] = new.get(name, 0) + amount

    try:
        handle = open(path, "rb")
    except OSError:
        return state
    with handle:
        handle.seek(offset)
        for raw in handle:
            if not raw.endswith(b"\n"):
                break
            if deadline is not None and time.monotonic() > deadline:
                cut = True
                break
            offset += len(raw)
            if len(raw) > MAX_LINE:
                continue
            answer = b'"usage"' in raw and b'"assistant"' in raw
            attached = b'"attachment"' in raw
            asked = not side and len(raw) < MAX_PROMPT and b'"tool_result"' not in raw and b'"user"' in raw
            cut = b'"isCompactSummary"' in raw
            if not (answer or attached or asked or cut):
                continue
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(entry, dict):
                continue
            if app is None and isinstance(entry.get("cwd"), str) and entry["cwd"]:
                app = talk_save.app_for(entry["cwd"])
            when = day(entry.get("timestamp"))
            kind = entry.get("type")
            message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
            if entry.get("isCompactSummary") is True:
                live = dict(new)
                if when:
                    add(when, "summaries", 1)
            elif kind == "assistant" and isinstance(message.get("usage"), dict) and when:
                key = message.get("id") or entry.get("uuid")
                if key in ids:
                    continue
                ids = (ids + [key])[-IDS:]
                for name, field in USAGE:
                    value = message["usage"].get(field)
                    add(when, name, value if type(value) is int else 0)
                add(when, "calls", 1)
                if not side and not entry.get("isSidechain"):
                    for name, amount in live.items():
                        add(when, "carried_" + name, amount - new.get(name, 0))
                    new = {}
            elif kind == "attachment" and isinstance(entry.get("attachment"), dict) and when and not side:
                for name, amount in injected(entry["attachment"]):
                    put_in(when, name, amount)
            elif kind == "user" and when and not side and not entry.get("isSidechain"):
                words = text_of(message.get("content")).strip()
                if words.startswith(SKILL_START):
                    put_in(when, "plugin-skills" if PLUGIN_PATH.search(words[:400]) else "other-skills", tokens(words))
                elif words and not entry.get("isMeta") and not words.startswith(SYSTEM):
                    add(when, "prompts", 1)
    return {"offset": offset, "live": live, "new": new, "app": app, "ids": ids, **({"cut": True} if cut else {})}


def load():
    try:
        data = json.loads((home() / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"files": {}, "days": {}}
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict) or not isinstance(data.get("days"), dict):
        return {"files": {}, "days": {}}
    return data


def scan(budget=None):
    folder = home()
    folder.mkdir(parents=True, exist_ok=True)
    deadline = None if budget is None else time.monotonic() + budget
    with open(folder / ".lock", "w") as guard:
        if fcntl:
            try:
                fcntl.flock(guard, fcntl.LOCK_EX if budget is None else fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return load()
        state = load()
        root = config_dir() / "projects"
        paths = [(path, False) for path in root.glob("*/*.jsonl")] + [(path, True) for path in root.glob("*/*/subagents/*.jsonl")]
        done = True
        for path, side in sorted(paths, key=lambda item: str(item[0])):
            if deadline is not None and time.monotonic() > deadline:
                done = False
                break
            entry = read_file(path, state["files"].get(str(path)), state["days"], side, deadline)
            done = done and not (isinstance(entry, dict) and entry.pop("cut", False))
            state["files"][str(path)] = entry
        state["at"] = int(time.time())
        state["complete"] = done
        talk_save.put(folder, "state.json", json.dumps(state))
    return state


def weighted(row):
    return row.get("input", 0) + WRITE * row.get("write", 0) + READ * row.get("read", 0) + OUTPUT * row.get("output", 0)


def share(row, names):
    return sum(WRITE * row.get("direct_" + name, 0) + READ * row.get("carried_" + name, 0) for name in names)


def by_day(days, app=None):
    merged = {}
    for key, row in days.items():
        when, _, name = key.partition("|")
        if app is not None and name != app:
            continue
        total = merged.setdefault(when, {})
        for field, value in row.items():
            total[field] = total.get(field, 0) + value
    return merged


def line(when, row):
    cost, prompts = weighted(row), row.get("prompts", 0)
    parts = {name: round(share(row, (name,))) for name in SOURCES}
    return {"day": when, "prompts": prompts, "calls": row.get("calls", 0), "summaries": row.get("summaries", 0),
            "cost": round(cost), "output": row.get("output", 0),
            "per_prompt": round(cost / prompts) if prompts else None,
            "harness": sum(parts[name] for name in HARNESS), "other": sum(parts[name] for name in OTHER),
            "harness_percent": round(100 * sum(parts[name] for name in HARNESS) / cost, 2) if cost else None,
            "other_percent": round(100 * sum(parts[name] for name in OTHER) / cost, 2) if cost else None,
            "parts": parts}


def version_key(text):
    return tuple(int(part) if part.isdigit() else 0 for part in str(text).split("."))


def fixed(root):
    sizes = {}
    for path in sorted(Path(root).glob("skills/*/SKILL.md")):
        try:
            sizes[path.parent.name] = tokens(path.read_text(encoding="utf-8"))
        except OSError:
            continue
    return sizes


def versions():
    found = []
    for path in (config_dir() / "plugins/cache/engineering-workflow/engineering-workflow").glob("*"):
        sizes = fixed(path)
        if sizes:
            try:
                at = int(path.stat().st_mtime)
            except OSError:
                continue
            found.append({"version": path.name, "at": at, "day": datetime.fromtimestamp(at).strftime("%Y-%m-%d"),
                          "skills": sizes, "total": sum(sizes.values())})
    return sorted(found, key=lambda item: version_key(item["version"]))


def report(state, days=DAYS):
    merged = by_day(state["days"])
    rows = [line(when, merged[when]) for when in sorted(merged)[-days:]]
    apps = {}
    for key in state["days"]:
        apps.setdefault(key.partition("|")[2], None)
    recent = sorted(merged)[-7:]
    per_app = []
    for name in apps:
        mine = by_day(state["days"], name)
        total = {}
        for when in recent:
            for field, value in mine.get(when, {}).items():
                total[field] = total.get(field, 0) + value
        if total.get("prompts"):
            per_app.append({**line("", total), "app": name})
    week = {}
    for when in recent:
        for field, value in merged[when].items():
            week[field] = week.get(field, 0) + value
    return {"at": state.get("at", 0), "complete": bool(state.get("complete")), "week": line("", week), "days": rows,
            "apps": sorted(per_app, key=lambda item: -item["cost"])[:12], "versions": versions(),
            "weights": {"write": WRITE, "read": READ, "output": OUTPUT, "bytes_per_token": BYTES_PER_TOKEN}}


WORDS = {
    "en": {"title": "Tokens", "back": "Boards", "week": "last 7 days", "perPrompt": "Tokens per request",
           "harness": "Harness text", "other": "Other fixed text", "share": "of all tokens",
           "chartA": "Weighted tokens per request, by day", "chartB": "Share of each day's tokens spent on fixed text",
           "note": "Weighted tokens: input 1, cache write {write}, cache read {read}, output {output}. Text size is an estimate "
                   "({bytes} bytes per token). Harness text is what the plugin's hooks and skills put into a conversation, "
                   "counted again on every later call until the conversation is summarised. Other fixed text is the skill "
                   "list, instruction files, and skills from outside the plugin.",
           "table": "Numbers", "day": "Day", "requests": "Requests", "version": "Installed", "apps": "Projects, last 7 days",
           "app": "Project", "versions": "Skill text per version", "tokens": "tokens", "same": "same", "partial":
           "The first read is not finished; numbers will grow.", "registry": "Registry hints", "notices": "Notices",
           "board": "Board hint", "plugin-skills": "Plugin skills", "at": "Measured"},
    "ko": {"title": "토큰", "back": "보드 목록", "week": "최근 7일", "perPrompt": "요청 1건당 토큰",
           "harness": "하네스 글", "other": "그 밖의 고정 글", "share": "전체 토큰 중",
           "chartA": "날짜별 요청 1건당 가중 토큰", "chartB": "날짜별 토큰 중 고정 글에 쓴 비율",
           "note": "가중 토큰은 입력 1, 캐시 쓰기 {write}, 캐시 읽기 {read}, 출력 {output}으로 환산한 값이에요. 글 크기는 "
                   "추정값이에요({bytes}바이트를 1토큰으로 계산). 하네스 글은 플러그인의 훅과 스킬이 대화에 넣는 글이고, "
                   "대화가 요약될 때까지 이후 호출마다 다시 계산돼요. 그 밖의 고정 글은 스킬 목록, 지침 파일, 플러그인 밖 스킬이에요.",
           "table": "숫자", "day": "날짜", "requests": "요청", "version": "설치", "apps": "프로젝트별, 최근 7일",
           "app": "프로젝트", "versions": "버전별 스킬 글 크기", "tokens": "토큰", "same": "변화 없음", "partial":
           "첫 읽기가 아직 끝나지 않았어요. 숫자가 더 늘어나요.", "registry": "등록부 후보", "notices": "알림",
           "board": "보드 안내", "plugin-skills": "플러그인 스킬", "at": "측정"},
}
CHART_STYLE = ("<style>.tk{--s1:#257de0;--s2:#f47230}@media (prefers-color-scheme:dark){.tk{--s1:#338ced;--s2:#e76624}}"
               ".tk .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:0 0 12px}"
               ".tk .big{font-size:28px;font-weight:600;line-height:1.2}.tk svg{width:100%;height:auto;display:block}"
               ".tk svg text{fill:var(--muted);font-size:10px}.tk .grid{stroke:var(--line);stroke-width:1}"
               ".tk .key{display:inline-flex;align-items:center;gap:6px;margin-right:14px;font-size:12px;color:var(--ink2)}"
               ".tk .key i{width:10px;height:10px;border-radius:2px;display:inline-block}"
               ".tk td,.tk th{padding:6px 10px;text-align:right;white-space:nowrap;min-width:0!important}"
               ".tk td:first-child,.tk th:first-child{text-align:left}.tk section{margin:0 0 12px}"
               ".tk rect.s1{fill:var(--s1)}.tk rect.s2{fill:var(--s2)}.tk rect:hover{opacity:.75}</style>")


def short(value):
    if value is None:
        return "–"
    if value >= 1e9:
        return f"{value / 1e9:.1f}B"
    if value >= 1e6:
        return f"{value / 1e6:.2f}M"
    if value >= 1e3:
        return f"{value / 1e3:.0f}k"
    return str(int(value))


def percent(value):
    return "–" if value is None else f"{value:.1f}%"


def chart(rows, series, label):
    step, wide, top, low, left = 30, 20, 12, 128, 44
    peak = max((sum(values) for _, values, _ in rows), default=0) or 1
    width = left + step * max(len(rows), DAYS) + 8
    parts = [f"<svg viewBox=\"0 0 {width} {low + 22}\" role=\"img\">"]
    for level in (0, .5, 1):
        y = low - (low - top) * level
        parts.append(f"<line class=\"grid\" x1=\"{left}\" x2=\"{width}\" y1=\"{y:.1f}\" y2=\"{y:.1f}\"/>"
                     f"<text x=\"{left - 6}\" y=\"{y + 3:.1f}\" text-anchor=\"end\">{html.escape(label(peak * level))}</text>")
    for place, (name, values, tip) in enumerate(rows):
        x, base = left + place * step + (step - wide) / 2, low
        for number, value in enumerate(values):
            tall = (low - top) * value / peak
            if tall <= 0:
                continue
            gap = 2 if number and tall > 3 else 0
            parts.append(f"<rect class=\"{series[number]}\" x=\"{x:.1f}\" y=\"{base - tall:.1f}\" width=\"{wide}\" "
                         f"height=\"{max(tall - gap, .5):.1f}\" rx=\"2\"><title>{html.escape(tip)}</title></rect>")
            base -= tall
        if place % 3 == (len(rows) - 1) % 3:
            parts.append(f"<text x=\"{x + wide / 2:.1f}\" y=\"{low + 14}\" text-anchor=\"middle\">{html.escape(name)}</text>")
    return "".join(parts) + "</svg>"


def page(data, lang="en", registry=False):
    import board
    words = WORDS.get(lang, WORDS["en"])
    esc = html.escape
    week, rows = data.get("week") or {}, data.get("days") or []
    installed = {}
    for item in data.get("versions") or []:
        installed[item["day"]] = item["version"]

    def tile(name, value, under):
        return (f"<div class=\"card\"><div class=\"meta\">{esc(name)}</div><div class=\"big\">{esc(value)}</div>"
                f"<div class=\"meta\">{esc(under)}</div></div>")

    def tip(row):
        mark = f" · {installed[row['day']]}" if row["day"] in installed else ""
        return (f"{row['day']}{mark} · {words['perPrompt']} {short(row['per_prompt'])} · {words['harness']} "
                f"{percent(row['harness_percent'])} · {words['other']} {percent(row['other_percent'])}")

    tiles = (tile(words["perPrompt"], short(week.get("per_prompt")), words["week"])
             + tile(words["harness"], percent(week.get("harness_percent")), words["share"])
             + tile(words["other"], percent(week.get("other_percent")), words["share"]))
    first = chart([(row["day"][5:], [row["per_prompt"] or 0], tip(row)) for row in rows], ["s1"], short)
    second = chart([(row["day"][5:], [row["harness_percent"] or 0, row["other_percent"] or 0], tip(row)) for row in rows],
                   ["s1", "s2"], percent)
    keys = (f"<span class=\"key\"><i style=\"background:var(--s1)\"></i>{esc(words['harness'])}</span>"
            f"<span class=\"key\"><i style=\"background:var(--s2)\"></i>{esc(words['other'])}</span>")
    head = "".join(f"<th>{esc(words[name])}</th>" for name in ("day", "version", "requests", "perPrompt", "harness",
                                                               "registry", "notices", "board", "plugin-skills", "other"))
    lines = "".join(
        f"<tr><td>{esc(row['day'])}</td><td>{esc(installed.get(row['day'], ''))}</td><td>{row['prompts']}</td>"
        f"<td>{short(row['per_prompt'])}</td><td>{percent(row['harness_percent'])}</td>"
        + "".join(f"<td>{short(row['parts'].get(name, 0))}</td>" for name in HARNESS)
        + f"<td>{percent(row['other_percent'])}</td></tr>" for row in reversed(rows))
    apps = "".join(f"<tr><td>{esc(row['app'])}</td><td>{row['prompts']}</td><td>{short(row['per_prompt'])}</td>"
                   f"<td>{percent(row['harness_percent'])}</td><td>{percent(row['other_percent'])}</td></tr>"
                   for row in data.get("apps") or [])
    sizes, before = "", None
    for item in data.get("versions") or []:
        change = "" if before is None else (words["same"] if item["total"] == before else f"{item['total'] - before:+d}")
        sizes = (f"<tr><td>{esc(item['version'])}</td><td>{esc(item['day'])}</td><td>{item['total']} {esc(words['tokens'])}</td>"
                 f"<td>{esc(change)}</td></tr>") + sizes
        before = item["total"]
    weights = data.get("weights") or {}
    note = words["note"].format(write=weights.get("write"), read=weights.get("read"), output=weights.get("output"),
                                bytes=weights.get("bytes_per_token"))
    at = datetime.fromtimestamp(data.get("at") or 0).strftime("%Y-%m-%d %H:%M")
    partial = "" if data.get("complete") else f"<p class=\"quiet\">{esc(words['partial'])}</p>"
    body = (f"{CHART_STYLE}<div class=\"tk\"><header>{board.site_tabs('tokens', board.LABELS.get(lang, board.LABELS["en"]), registry, True)}</header>"
            f"<p class=\"meta\">{esc(words['at'])} {at}</p>{partial}<div class=\"tiles\">{tiles}</div>"
            f"<section class=\"card\"><h2>{esc(words['chartA'])}</h2>{first}</section>"
            f"<section class=\"card\"><h2>{esc(words['chartB'])}</h2><div>{keys}</div>{second}</section>"
            f"<section class=\"card\"><h2>{esc(words['apps'])}</h2><table><thead><tr><th>{esc(words['app'])}</th>"
            f"<th>{esc(words['requests'])}</th><th>{esc(words['perPrompt'])}</th><th>{esc(words['harness'])}</th>"
            f"<th>{esc(words['other'])}</th></tr></thead><tbody>{apps}</tbody></table></section>"
            f"<section class=\"card\"><details><summary>{esc(words['table'])}</summary><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{lines}</tbody></table></details></section>"
            f"<section class=\"card\"><details><summary>{esc(words['versions'])}</summary><table><tbody>{sizes}</tbody></table>"
            f"</details></section><p class=\"meta\">{esc(note)}</p></div>")
    return board.page(words["title"], body, 0, lang)


def render(folder, lang="en"):
    try:
        data = json.loads((Path(folder) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict) or not isinstance(data.get("days"), list):
        return False
    talk_save.put(Path(folder), PAGE, page(data, lang, (Path(folder) / "registry.html").is_file()))
    return True


def write(data):
    folder = boards()
    folder.mkdir(parents=True, exist_ok=True)
    talk_save.put(folder, FILE, json.dumps(data, ensure_ascii=False))


def hook():
    data = report(scan(BUDGET))
    write(data)
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description="Measure what the harness costs in tokens: how much text its hooks and skills "
                                                 "put into conversations, what carrying that text costs on later calls, and "
                                                 "how many tokens a request takes, per day and per installed version.")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("report", help="read new transcript lines, write the board file, print the days")
    one.add_argument("--json", action="store_true")
    one.add_argument("--days", type=int, default=DAYS)
    sub.add_parser("fixed", help="print the size of the installed skill texts per version")
    args = parser.parse_args(argv)
    if args.command == "fixed":
        for item in versions():
            print(f"{item['version']:>8} {item['day']} {item['total']:>6} " + " ".join(f"{k}={v}" for k, v in item["skills"].items()))
        return 0
    state = scan()
    write(report(state))
    data = report(state, args.days)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return 0
    print("day        prompts   weighted  per prompt  harness%  other%  " + " ".join(HARNESS))
    for row in data["days"] + [{**data["week"], "day": "last 7 d"}]:
        print(f"{row['day']:10} {row['prompts']:>7} {row['cost'] / 1e6:>9.1f}M {(row['per_prompt'] or 0) / 1e3:>9.0f}k "
              f"{row['harness_percent'] or 0:>8.2f} {row['other_percent'] or 0:>7.2f}  "
              + " ".join(f"{row['parts'][name] / 1e6:.2f}M" for name in HARNESS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
