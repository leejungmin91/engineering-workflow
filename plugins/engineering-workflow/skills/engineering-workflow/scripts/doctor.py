import argparse
import json
import os
import sys
import time

try:
    import fcntl
except ImportError:
    fcntl = None
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import notices
import talk_save
import token_cost

DAYS = 7
RUN_DAYS = 3
MARK = '"isCompactSummary"'
HELD_BACK = 2
SYNC_ROWS = 10
SYNC_CHANGED = 200
SYNC_TIMES = 3
REPEAT = 20 * 3600
NOTICE_DAYS = 2
MAX_LISTED = 5
FILE = "checks.json"
PIN_GAP = 10
QUIET = ("skipped: not a save event", "skipped: transcript is missing")


def boards():
    custom = os.environ.get("HARNESS_BOARD_HOME")
    return Path(custom).expanduser() if custom else Path.home() / ".cache/engineering-workflow/boards"


def config_dirs():
    custom = os.environ.get("CLAUDE_CONFIG_DIR")
    found = []
    for place in [Path(custom).expanduser() if custom else Path.home() / ".claude"]:
        try:
            real = place.resolve()
        except OSError:
            continue
        if real.is_dir() and real not in found:
            found.append(real)
    return found


def transcripts(now):
    for base in config_dirs():
        for path in sorted((base / "projects").glob("*/*.jsonl")):
            try:
                recent = now - path.stat().st_mtime < DAYS * 86400
            except OSError:
                continue
            if recent and talk_save.SESSION.fullmatch(path.stem):
                yield path


def summarised_unsaved(path):
    try:
        lines, _ = talk_save.read_from(path, talk_save.load_offset(path.stem))
    except OSError:
        return 0
    cut = None
    for place, line in lines:
        if MARK in line:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("isCompactSummary") is True:
                cut = place
    if cut is None:
        return 0
    held = len(talk_save.exchanges([row for row in lines if row[0] < cut]))
    return held if held > HELD_BACK else 0


def folder_of(path):
    try:
        with open(path, "rb") as handle:
            for raw in handle.readlines(4 * 1024 * 1024):
                try:
                    entry = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(entry, dict) and isinstance(entry.get("cwd"), str):
                    return entry["cwd"]
    except OSError:
        return None
    return None


def check_talk(now, repair):
    missed, saved = [], 0
    for path in transcripts(now):
        if not summarised_unsaved(path):
            continue
        if repair:
            event = {"hook_event_name": "PreCompact", "session_id": path.stem, "transcript_path": str(path),
                     "cwd": folder_of(path)}
            environment, limit = os.environ.pop("CLAUDE_PROJECT_DIR", None), talk_save.FIRST_READ
            try:
                talk_save.FIRST_READ = max(limit, path.stat().st_size)
                saved += len(talk_save.save(event, now))
            except Exception:
                pass
            finally:
                talk_save.FIRST_READ = limit
                if environment is not None:
                    os.environ["CLAUDE_PROJECT_DIR"] = environment
        missed.append(path.stem[:8])
    if not missed:
        return []
    names = ", ".join(missed[:MAX_LISTED]) + (f" and {len(missed) - MAX_LISTED} more" if len(missed) > MAX_LISTED else "")
    done = f" The check saved {saved} notes now." if repair else ""
    return [{"key": "talk-unsaved", "names": names, "saved": saved,
             "text": f"Conversation notes were not saved before a summary in sessions {names}.{done}",
             "fix": "Read ~/.cache/engineering-workflow/hook-log/talk_save.jsonl for the reason."}]


def check_runs(now):
    try:
        lines = talk_save.run_log().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    counts = {}
    for line in lines:
        try:
            row = json.loads(line)
            at = datetime.fromisoformat(row["at"]).timestamp()
        except (ValueError, KeyError, TypeError):
            continue
        result = str(row.get("result", ""))
        if now - at < RUN_DAYS * 86400 and (result.startswith("error") or (
                result.startswith("skipped") and result not in QUIET)):
            counts[result] = counts.get(result, 0) + 1
    if not counts:
        return []
    listed = "; ".join(f"{name}" for name in sorted(counts, key=counts.get, reverse=True)[:MAX_LISTED])
    return [{"key": "talk-runs", "names": listed, "text": f"The conversation save hook did not save in the last {RUN_DAYS} days: {listed}.",
             "fix": "Read ~/.cache/engineering-workflow/hook-log/talk_save.jsonl."}]


def check_registry():
    apps = talk_save.registry_apps()
    if not apps:
        return []
    found = []
    known = set()
    for _, path in apps:
        try:
            known.add(path.resolve())
        except OSError:
            continue
    missing = []
    for parent in sorted({path.parent for path in known}):
        try:
            children = sorted(parent.iterdir())
        except OSError:
            continue
        for child in children:
            if (child / ".harness").is_dir() and child.resolve() not in known:
                missing.append(child.name)
    if missing:
        found.append({"key": "registry-apps", "names": ", ".join(missing[:MAX_LISTED]),
                      "text": "Projects with a .harness folder are not in the registry, so their records are never offered: "
                              + ", ".join(missing[:MAX_LISTED]) + ".",
                      "fix": "Add them to apps in ~/.config/engineering-workflow/registry.json, then run registry.py sync."})
    return found


def check_sync(now):
    folder = os.environ.get("HARNESS_REGISTRY_LOG") or str(Path.home() / ".cache/engineering-workflow/registry-log")
    try:
        lines = (Path(folder).expanduser() / "sync.jsonl").read_text(encoding="utf-8").splitlines()[-SYNC_ROWS:]
    except OSError:
        return []
    big = 0
    for line in lines:
        try:
            row = json.loads(line)
            fresh = now - datetime.fromisoformat(row["at"]).timestamp() < RUN_DAYS * 86400
        except (ValueError, KeyError, TypeError):
            continue
        if fresh and isinstance(row.get("changed"), int) and row["changed"] > SYNC_CHANGED:
            big += 1
    if big < SYNC_TIMES:
        return []
    return [{"key": "sync-repeats",
             "text": f"The graph sync keeps rewriting more than {SYNC_CHANGED} files at a time, "
                     f"at least {SYNC_TIMES} times in its last {SYNC_ROWS} logged runs.",
             "fix": "Sessions on different plugin versions may be undoing each other; restart old sessions, then read registry-log/sync.jsonl."}]


def version_key(text):
    return tuple(int(part) if part.isdigit() else 0 for part in str(text).split("."))


def behind(pinned, newest):
    if pinned[:-1] != newest[:-1] or len(pinned) != len(newest):
        return pinned < newest
    return newest[-1] - pinned[-1] >= PIN_GAP


def on_hold(place):
    try:
        board = json.loads((Path(place) / ".harness" / "board.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(board, dict):
        return False
    return board.get("stage") == "hold" or ("stage" not in board and board.get("later") is True)


def check_plugins():
    old = []
    for base in config_dirs():
        try:
            data = json.loads((base / "plugins/installed_plugins.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        plugins = data.get("plugins") if isinstance(data, dict) else None
        for name, installs in (plugins or {}).items():
            if not name.startswith("engineering-workflow@") or not isinstance(installs, list):
                continue
            rows = [row for row in installs if isinstance(row, dict) and isinstance(row.get("version"), str)]
            newest = max((version_key(row["version"]) for row in rows), default=None)
            for row in rows:
                place = row.get("projectPath")
                if (isinstance(place, str) and Path(place).is_dir() and behind(version_key(row["version"]), newest)
                        and not on_hold(place)):
                    old.append(f"{Path(place).name} {row['version']}")
    if not old:
        return []
    return [{"key": "plugin-pins", "names": ", ".join(sorted(set(old))[:MAX_LISTED]),
             "text": "Projects are pinned to an older Engineering Workflow: " + ", ".join(sorted(set(old))[:MAX_LISTED]) + ".",
             "fix": "In that project run: claude plugin update engineering-workflow@engineering-workflow --scope project"}]


def run(now=None, repair=False):
    now = time.time() if now is None else now
    found = []
    for check in (lambda: check_talk(now, repair), lambda: check_runs(now), check_registry, lambda: check_sync(now), check_plugins):
        try:
            found.extend(check())
        except Exception as error:
            found.append({"key": "check-failed", "names": type(error).__name__, "text": f"A harness check stopped with {type(error).__name__}.", "fix": ""})
    return found


def write(found, now, hooked=False):
    folder = boards()
    folder.mkdir(parents=True, exist_ok=True)
    talk_save.put(folder, FILE, json.dumps({"at": int(now), "hook_at": int(now) if hooked else last_run(),
                                            "findings": found}, ensure_ascii=False))


def last_run():
    try:
        data = json.loads((boards() / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    return data.get("hook_at") if isinstance(data, dict) and isinstance(data.get("hook_at"), int) else 0


def hook(now=None):
    now = time.time() if now is None else now
    if now - last_run() < REPEAT:
        return []
    folder = boards()
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".checks.lock", "w") as guard:
        if fcntl:
            try:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return []
        if now - last_run() < REPEAT:
            return []
        found = run(now, repair=True)
        write(found, now, hooked=True)
        try:
            token_cost.hook()
        except Exception:
            pass
    for item in found:
        try:
            notices.add(f"HARNESS CHECK: {item['text']} {item['fix']}", NOTICE_DAYS, None, now)
        except (OSError, ValueError):
            continue
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check the harness for quiet failures: conversations summarised without "
                                                 "saved notes, save-hook errors, projects and notes missing from the registry, "
                                                 "a graph sync that keeps rewriting, and projects pinned to an old plugin.")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("run", help="print what is wrong now")
    one.add_argument("--repair", action="store_true", help="save the notes that were missed")
    one.add_argument("--json", action="store_true")
    sub.add_parser("hook", help="run at most once in 20 hours, save missed notes, post notices and the board file")
    args = parser.parse_args(argv)
    if args.command == "hook":
        try:
            sys.stdin.read()
        except OSError:
            pass
        try:
            hook()
        except Exception:
            return 0
        return 0
    now = time.time()
    found = run(now, repair=args.repair)
    write(found, now)
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=1))
    else:
        for item in found:
            print(f"- {item['text']}\n  {item['fix']}")
        if not found:
            print("No quiet failures found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
