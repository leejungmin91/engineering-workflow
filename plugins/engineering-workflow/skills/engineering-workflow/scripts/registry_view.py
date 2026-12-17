import argparse
import collections
import json
import os
import re
import socket
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import registry
import registry_hook as hook
import registry_judge_jev as jev
import registry_neo4j as graph

HIDDEN = ["commit", "asset", "source", "license"]
PAGE_NAME = "registry.html"
LOG_ROWS = 200
SYNC_ROWS = 20
WORDS = {
    "en": {
        "title": "Registry", "graph": "Graph", "shape": "Structure", "judge": "Judge", "models": "Models", "connect": "Connection",
        "search": "Find a node (name or id)", "hint": "Click a point to inspect it. Drag to move, wheel to zoom.",
        "reset": "Reset view", "links": "links", "hiddenToo": "including hidden types",
        "relHint": "click a relation to light it up and name its ends", "focus": "Neighbours only", "all": "Everything",
        "close": "Close", "more": "more", "cardsHint": "One card per node type; lines are the links between types with their counts. Cards can be dragged.",
        "prompts": "Logged prompts", "byJudge": "Outside / local", "latency": "Judge time p50 · p95",
        "attach": "Attached something (outside · local)", "flow": "How one prompt is handled", "recentN": "numbers from the last {n} prompts",
        "fPrompt": "Prompt", "fPromptD": "The hook receives the prompt. The log keeps no prompt text.",
        "fGraph": "Graph DB (Neo4j)", "fGraphD": "Finds skill, record, rule and conversation-note candidates by word score in the graph built from files. Changed files are synced by a separate process first.",
        "fJev": "Jev (outside judge)", "fJevD": "Reads the prompt and the candidates and keeps only the related ones (threshold {t}, limit {l}s).",
        "fLocal": "When Jev fails or is late, the local judge decides (score at least {ms}, at least {mr}% of the best): {k} times",
        "fHint": "Hint", "fHintD": "Up to {n} picks are attached to the prompt. Attached most often:",
        "perPrompt": "Candidates per prompt", "findTime": "Search incl. sync wait p50 · p95", "lastSync": "Last sync", "syncN": "{n} files",
        "noSync": "none logged yet", "calls": "Calls", "jtime": "Time p50 · p95", "attachRate": "Attached something",
        "avgPick": "Picks, when it picks", "noPicks": "nothing attached yet", "avgN": "{n} on average",
        "colGraph": "Graph DB found", "colJev": "Jev decided", "candN": "{n} candidates", "topIs": "top {id} · score {s}",
        "pickedK": "picked {n}", "pickedNone": "picked none", "syncLog": "Graph syncs (only those that changed something)",
        "sChanged": "Changed", "sRemoved": "Removed", "sHeld": "Held",
        "perDay": "Decisions per day", "timing": "Timing", "count": "Count", "rate": "Attached",
        "log": "Decisions", "every": "All", "outside": "Outside", "local": "Local", "failed": "Local after failure",
        "time": "Time", "who": "Judge", "secs": "Hook", "jsecs": "Judge", "decision": "Decision", "picked": "Attached",
        "pickedN": "attached {n} of {o}", "none": "{o} candidates, nothing fit", "empty": "no candidates",
        "how": "How a model is chosen", "m1": "Look at the role", "m1d": "A clear local edit, integration or debugging, or design, a new system, saved data and high-risk review.",
        "m2": "Follow the shared rule", "m2d": "Light work gets a light model, integration and debugging a standard one, the rest the strongest.",
        "m3": "Name it when work is handed out", "m3d": "A subagent's model, a board task's model and effort for run_queue.py. A session cannot change its own model and tells the user when it should.",
        "m4": "Record what ran", "m4d": "Work records name the model that ran (RAN_ON) and the one that reviewed (REVIEWED_BY); the registry adds them up.",
        "roles": "Roles in the rule", "role": "Role", "model": "Model", "r1": "Clear local edits", "r1m": "Light model",
        "r2": "Integration, debugging", "r2m": "Standard model", "r3": "Design, new systems, critical behaviour, saved data or schemas, high-risk review", "r3m": "Strongest model",
        "usage": "Use per model", "ran": "Records", "rev": "Reviews", "prefers": "Models skills ask for (PREFERS)",
        "noPrefers": "None yet. A skill names model, effort and fallback in its metadata to appear here.",
        "first": "first", "fallback": "fallback", "ruleText": "Rule text", "noRule": "No \"## Model selection\" section was found in the user's rules file.",
        "server": "Graph server", "state": "State", "up": "answering", "down": "not answering", "url": "HTTP address", "bolt": "Bolt address",
        "user": "User", "secret": "Password", "secretWhere": "not shown here; it is read from {where}", "nodesLinks": "Nodes · links · files",
        "version": "Version", "browser": "Neo4j Browser on this machine", "remote": "From another machine",
        "remoteText": "The server listens on this machine only. Open a tunnel over SSH, then use the addresses as if they were local:",
        "drawn": "Drawn {at}. The page is redrawn by registry_view.py; it checks every minute and reloads when the file changed.",
        "boards": "All boards", "tokens": "Tokens", "registry": "Registry",
        "ovTitle": "At a glance", "ovKeep": "Kept", "ovUse": "Each prompt", "ovSync": "sync, changed files only",
        "ovSave": "saved when done", "oTalk": "Chat notes", "oTalkD": "before summary, at end",
        "oRec": "Work records", "oRecD": "when a task ends", "oSkill": "Skills, rules", "oSkillD": "read from files",
        "oPrompt": "Prompt", "oPromptD": "the hook gets it", "oGraph": "Graph DB", "oGraphD": "{n} candidates by words",
        "oJev": "Jev", "oJevD": "picks up to {n}, else local", "oHint": "Attached", "oHintD": "added to the prompt",
        "oWork": "Claude works", "oWorkD": "model by role", "oAlt": "Chat notes, work records, skills and rules are synced into the graph DB. Each prompt is matched against it, Jev picks up to {n} candidates, they are attached to the prompt, and the finished work is saved again.",
    },
    "ko": {
        "title": "등록부", "graph": "그래프", "shape": "구성", "judge": "판단", "models": "모델", "connect": "연결",
        "search": "노드 찾기 (이름 또는 id)", "hint": "점을 누르면 자세히 보입니다. 끌어서 이동, 휠로 확대합니다.",
        "reset": "처음 보기", "links": "연결", "hiddenToo": "숨긴 종류 포함",
        "relHint": "관계를 누르면 그 관계만 밝혀지고 이름이 모두 보입니다", "focus": "이웃만 보기", "all": "전체 보기",
        "close": "닫기", "more": "개 더", "cardsHint": "점 종류마다 카드 하나. 선은 종류 사이의 연결과 개수입니다. 카드를 끌어 옮길 수 있습니다.",
        "prompts": "기록된 프롬프트", "byJudge": "외부 / 로컬 판단", "latency": "판단 시간 p50 · p95",
        "attach": "후보를 붙인 비율 (외부 · 로컬)", "flow": "질문 하나가 처리되는 흐름", "recentN": "숫자는 최근 {n}건 기준",
        "fPrompt": "프롬프트", "fPromptD": "훅이 질문을 받습니다. 기록에는 질문 글을 남기지 않습니다.",
        "fGraph": "그래프 DB (Neo4j)", "fGraphD": "파일로 만든 그래프에서 스킬·기록·규칙·대화 메모 후보를 단어 점수로 찾습니다. 바뀐 파일은 먼저 별도 프로세스가 동기화합니다.",
        "fJev": "Jev (외부 판단)", "fJevD": "질문과 후보 목록을 보고 관련 있는 것만 고릅니다(기준 {t}, 제한 {l}초).",
        "fLocal": "Jev가 실패하거나 늦으면 로컬 판단(점수 {ms} 이상, 최고의 {mr}% 이상)이 대신합니다: {k}건",
        "fHint": "붙인 힌트", "fHintD": "골라진 것을 {n}개까지 질문에 붙입니다. 많이 붙은 것:",
        "perPrompt": "질문당 후보", "findTime": "검색 + 동기화 대기 p50 · p95", "lastSync": "최근 동기화", "syncN": "파일 {n}개",
        "noSync": "아직 기록 없음", "calls": "호출", "jtime": "시간 p50 · p95", "attachRate": "붙인 비율",
        "avgPick": "고를 때 개수", "noPicks": "아직 붙인 것 없음", "avgN": "평균 {n}개",
        "colGraph": "그래프 DB가 찾은 것", "colJev": "Jev 판단", "candN": "후보 {n}개", "topIs": "1위 {id} · 점수 {s}",
        "pickedK": "{n}개 고름", "pickedNone": "고른 것 없음", "syncLog": "그래프 동기화 기록 (바뀐 것만)",
        "sChanged": "바뀐 파일", "sRemoved": "지운 파일", "sHeld": "보류",
        "perDay": "날짜별 판단", "timing": "시간", "count": "건수", "rate": "붙인 비율",
        "log": "판단 기록", "every": "전체", "outside": "외부", "local": "로컬", "failed": "실패 후 로컬",
        "time": "시각", "who": "판단", "secs": "훅", "jsecs": "판단", "decision": "결정", "picked": "붙인 것",
        "pickedN": "후보 {o}개 중 {n}개를 붙임", "none": "후보 {o}개, 붙일 만한 것 없음", "empty": "후보 없음",
        "how": "모델은 이렇게 정해집니다", "m1": "작업의 역할을 본다", "m1d": "가벼운 편집인지, 통합·디버깅인지, 설계·새 시스템·저장 데이터·고위험 검토인지.",
        "m2": "공통 규칙에 맞춘다", "m2d": "가벼운 일은 가벼운 모델, 통합·디버깅은 표준 모델, 나머지는 가장 강한 모델.",
        "m3": "일을 나눌 때 이름으로 적는다", "m3d": "서브에이전트의 모델, run_queue.py 작업의 model·effort. 세션은 자기 모델을 바꿀 수 없어 필요하면 사용자에게 알립니다.",
        "m4": "실제 쓴 모델을 남긴다", "m4d": "작업 기록에 실행 모델(RAN_ON)과 검토 모델(REVIEWED_BY)을 적고 등록부가 모아 봅니다.",
        "roles": "역할별 기준 (규칙에서)", "role": "역할", "model": "모델", "r1": "뚜렷한 작은 편집", "r1m": "가벼운 모델",
        "r2": "통합, 디버깅", "r2m": "표준 모델", "r3": "설계, 새 시스템, 중요한 동작, 저장 데이터·스키마 변경, 고위험 검토", "r3m": "가장 강한 모델",
        "usage": "모델별 사용", "ran": "작업 기록", "rev": "검토", "prefers": "스킬이 원하는 모델 (PREFERS)",
        "noPrefers": "아직 없습니다. 스킬 머리말 metadata에 model, effort, fallback을 적으면 여기에 나옵니다.",
        "first": "기본", "fallback": "대체", "ruleText": "규칙 원문", "noRule": "사용자 규칙 파일에서 \"## Model selection\" 절을 찾지 못했습니다.",
        "server": "그래프 서버", "state": "상태", "up": "응답함", "down": "응답 없음", "url": "HTTP 주소", "bolt": "Bolt 주소",
        "user": "사용자", "secret": "비밀번호", "secretWhere": "여기에 보이지 않습니다. {where}에서 읽습니다", "nodesLinks": "점 · 선 · 파일",
        "version": "버전", "browser": "이 기기의 Neo4j Browser", "remote": "다른 기기에서",
        "remoteText": "서버는 이 기기에서만 듣습니다. SSH로 터널을 연 뒤, 아래 주소를 이 기기에서처럼 씁니다:",
        "drawn": "{at}에 그렸습니다. registry_view.py가 다시 그리고, 페이지는 1분마다 확인해 바뀌었을 때만 다시 읽습니다.",
        "boards": "전체 보드", "tokens": "토큰", "registry": "등록부",
        "ovTitle": "한눈에 보기", "ovKeep": "쌓기", "ovUse": "질문마다", "ovSync": "바뀐 파일만 동기화",
        "ovSave": "끝나면 저장", "oTalk": "대화 메모", "oTalkD": "요약 직전 · 세션 끝",
        "oRec": "작업 기록", "oRecD": "작업이 끝날 때", "oSkill": "스킬 · 규칙", "oSkillD": "파일 그대로",
        "oPrompt": "프롬프트", "oPromptD": "훅이 받음", "oGraph": "그래프 DB", "oGraphD": "단어로 후보 {n}개",
        "oJev": "Jev 판단", "oJevD": "최대 {n}개 · 실패 시 로컬", "oHint": "붙인 비율", "oHintD": "질문에 붙여 전달",
        "oWork": "Claude 작업", "oWorkD": "모델은 역할별로", "oAlt": "대화 메모, 작업 기록, 스킬과 규칙이 그래프 DB로 동기화됩니다. 질문마다 그래프 DB에서 후보를 찾고, Jev가 최대 {n}개를 골라 질문에 붙이고, 끝난 작업은 다시 저장됩니다.",
    },
}
TYPES = {
    "en": {},
    "ko": {"app": "앱", "skill": "스킬", "rule": "규칙", "plugin": "플러그인", "tool": "도구", "model": "모델", "task": "작업",
           "decision": "결정", "record": "작업 기록", "commit": "커밋", "asset": "에셋", "source": "출처", "license": "라이선스", "talk": "대화",
           "session": "세션", "machine": "기기", "term": "용어", "checkout": "작업 사본"},
}


def export(store):
    n = store.node
    nodes = store.run(f"MATCH (x:{n}) OPTIONAL MATCH (x)-[r]-() RETURN x.id AS id, x.type AS type, "
                      "coalesce(x.name, x.id) AS name, count(r) AS degree")
    for node in nodes:
        node["name"] = str(node["name"])[:120]
    return {
        "nodes": nodes,
        "links": store.run(f"MATCH (a:{n})-[r]->(b:{n}) RETURN a.id AS s, b.id AS t, type(r) AS k"),
        "shape": store.run(f"MATCH (a:{n})-[r]->(b:{n}) RETURN a.type AS f, type(r) AS k, b.type AS t, count(*) AS c"),
        "ran": store.run(f"MATCH (:{n}:Record)-[:RAN_ON]->(m:{n}) RETURN m.name AS model, count(*) AS c ORDER BY c DESC"),
        "reviewed": store.run(f"MATCH (:{n}:Commit)-[:REVIEWED_BY]->(m:{n}) RETURN m.name AS model, count(*) AS c "
                              "ORDER BY c DESC"),
        "prefers": store.run(f"MATCH (s:{n}:Skill)-[p:PREFERS]->(m:{n}) RETURN s.name AS skill, m.name AS model, "
                             "p.order AS rank, p.effort AS effort ORDER BY skill, rank"),
    }


def decisions(folder):
    path = Path(folder).expanduser() / "hook.jsonl" if folder else None
    rows = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines() if path and path.is_file() else []
    except (OSError, UnicodeError):
        lines = []
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue
        chosen = item.get("chosen") if isinstance(item.get("chosen"), list) else []
        rows.append({"at": str(item.get("at", ""))[:19], "judge": str(item.get("judge", "local"))[:40],
                     "seconds": number(item.get("seconds")), "judge_seconds": number(item.get("judge_seconds")),
                     "offered": item.get("offered") if isinstance(item.get("offered"), int) else 0,
                     "top": str(item["top"])[:200] if isinstance(item.get("top"), str) else None,
                     "top_score": number(item.get("top_score")),
                     "chosen": [str(entry)[:200] for entry in chosen[:6]]})
    days = collections.defaultdict(lambda: {"outside": 0, "local": 0})
    for row in rows:
        days[row["at"][:10]]["outside" if row["judge"] == "outside" else "local"] += 1
    picks = collections.Counter(entry for row in rows[-LOG_ROWS:] for entry in row["chosen"])
    return {"rows": rows[::-1][:LOG_ROWS], "days": sorted(days.items())[-30:], "total": len(rows),
            "picks": picks.most_common(8), "syncs": syncs(folder)}


def syncs(folder):
    path = Path(folder).expanduser() / "sync.jsonl" if folder else None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-SYNC_ROWS:] if path and path.is_file() else []
    except (OSError, UnicodeError):
        lines = []
    found = []
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            found.append({"at": str(item.get("at", ""))[:19], "seconds": number(item.get("seconds")),
                          **{key: item.get(key) if isinstance(item.get(key), int) else 0
                             for key in ("changed", "removed", "held", "skipped")}})
    return found[::-1]


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def rule_text(config):
    user = config.get("user")
    try:
        text = (Path(user) / "CLAUDE.md").read_text(encoding="utf-8") if user else ""
    except (OSError, UnicodeError):
        return ""
    found = re.search(r"^## Model selection[ \t]*\n(.*?)(?=^#{1,2}[ \t]|\Z)", text, re.S | re.M)
    return found.group(1).strip() if found else ""


def server(store):
    info = {"url": os.environ.get("HARNESS_NEO4J_URL", "http://127.0.0.1:7474").rstrip("/"),
            "user": os.environ.get("HARNESS_NEO4J_USER", "neo4j"),
            "password_from": ("HARNESS_NEO4J_PASSWORD" if os.environ.get("HARNESS_NEO4J_PASSWORD")
                              else "keychain item harness-neo4j"),
            "host": socket.gethostname(), "up": False}
    try:
        rows = store.run("CALL dbms.components() YIELD name, versions, edition RETURN name, versions[0] AS version, edition")
        info["version"] = " ".join(str(rows[0][key]) for key in ("name", "version", "edition")) if rows else ""
        info.update(graph.counts(store))
        info["up"] = True
    except (graph.StoreError, OSError, ValueError, KeyError, IndexError):
        pass
    return info


def build(config_path=None, log=None, lang="en", space="N"):
    config = json.loads(registry.config_path(config_path).read_text(encoding="utf-8"))
    lang = lang if lang in WORDS else "en"
    store = graph.connect(space)
    connection = server(store)
    data = export(store) if connection["up"] else {"nodes": [], "links": [], "shape": [], "ran": [], "reviewed": [],
                                                   "prefers": []}
    data.update({"hidden": HIDDEN, "judge": decisions(log or os.environ.get("HARNESS_REGISTRY_LOG")),
                 "rule": rule_text(config), "server": connection, "types": TYPES[lang],
                 "limits": {"t": jev.THRESHOLD, "l": hook.JUDGE_SECONDS, "ms": 5, "mr": 70, "n": 3},
                 "at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    text, words = script_json(data), script_json(WORDS[lang])
    return PAGE.replace("__LANG__", lang).replace("__WORDS__", words).replace("__DATA__", text)


def script_json(value):
    return (json.dumps(value, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c")
            .replace(">", "\\u003e").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def write(page, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    spare = folder / f".{PAGE_NAME}.{os.getpid()}.tmp"
    spare.write_text(page, encoding="utf-8")
    spare.replace(folder / PAGE_NAME)
    return folder / PAGE_NAME


def main(argv=None):
    import board
    parser = argparse.ArgumentParser(description="Draw the registry as one local page: the graph, its node types, the "
                                                 "prompt hook's judge decisions, how models are chosen and used, and "
                                                 "how to reach the graph server. Never shows a password.")
    parser.add_argument("--config", help="registry config (default as for registry.py)")
    parser.add_argument("--log", help="the hook's log folder (default: HARNESS_REGISTRY_LOG)")
    parser.add_argument("--lang", default=os.environ.get("HARNESS_REGISTRY_LANG", "en"), choices=sorted(WORDS))
    parser.add_argument("--out", help="folder for registry.html (default: the board pages folder)")
    args = parser.parse_args(argv)
    try:
        path = write(build(args.config, args.log, args.lang), args.out or board.home())
    except (OSError, ValueError, KeyError, TypeError, graph.StoreError) as error:
        print(f"INVALID: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    print(path)
    return 0


PAGE = r"""<!doctype html><html lang="__LANG__"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Registry</title><style>
:root{--page:#171818;--panel:#202121;--ink:#f1f0eb;--ink2:#c9cac3;--muted:#a3a49e;--line:#353733;--ring:rgba(255,255,255,.10);--glow:#d7edac}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);
font:14px/1.5 system-ui,-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;min-height:100vh}
nav{display:flex;justify-content:center;gap:24px;padding:22px 12px 0;flex-wrap:wrap}
nav button{font:inherit;font-size:15px;background:none;border:0;color:var(--muted);padding:6px 2px 10px;cursor:pointer;border-bottom:2px solid transparent}
nav button[aria-selected=true]{color:var(--ink);border-color:var(--ink)}
.site{display:flex;gap:22px;max-width:1080px;margin:0 auto;padding:18px 20px 0;border-bottom:1px solid var(--line)}
.site a{font-size:16px;font-weight:600;color:var(--muted);text-decoration:none;padding:4px 2px 10px;margin-bottom:-1px;border-bottom:2px solid transparent}
.site a[aria-current=page]{color:var(--ink);border-color:var(--glow)}.site a[hidden]{display:none}
main{max-width:1180px;margin:0 auto;padding:18px 20px 40px}.tab{display:none}.tab.on{display:block}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}
input[type=search]{font:inherit;background:var(--panel);border:1px solid var(--ring);color:var(--ink);border-radius:10px;padding:8px 12px;width:320px}
.chip{font:inherit;font-size:12px;border:1px solid var(--ring);background:var(--panel);color:var(--ink2);border-radius:999px;padding:3px 10px;cursor:pointer}
.chip[aria-pressed=false]{opacity:.45}.hint{color:var(--muted);font-size:12px;margin-left:auto}
.stage{position:relative;background:#141515;border:1px solid var(--ring);border-radius:16px;overflow:hidden;height:640px}
canvas{display:block;width:100%;height:100%;cursor:grab}
.zoom{position:absolute;top:12px;right:12px;display:flex;gap:6px}.zoom button{font:inherit;background:#282929;color:var(--ink);border:1px solid var(--ring);border-radius:8px;padding:4px 10px;cursor:pointer}
.side{position:absolute;right:12px;top:58px;bottom:12px;width:340px;background:rgba(18,24,32,.94);border:1px solid var(--ring);border-radius:12px;padding:12px 14px;display:none;overflow:auto}
.side h3{margin:0 0 4px;font-size:14px}.side .t{color:var(--muted);font-size:12px}.side li{font-size:12px;color:var(--ink2)}.side ul{padding-left:16px;margin:6px 0}
.side .grp button{font:inherit;font-size:12px;width:100%;display:flex;justify-content:space-between;background:#282929;border:1px solid var(--ring);color:var(--ink2);border-radius:8px;padding:5px 8px;cursor:pointer;margin-top:4px}
.side .grp button[aria-pressed=true]{border-color:var(--glow);color:var(--ink)}.side .acts{display:flex;gap:6px;margin-top:10px}
.side .acts button{font:inherit;font-size:12px;background:#282929;border:1px solid var(--ring);color:var(--ink);border-radius:8px;padding:4px 10px;cursor:pointer}
.cards{position:relative;height:800px;background:#141515;border:1px solid var(--ring);border-radius:16px;overflow:hidden;
background-image:linear-gradient(var(--line) 1px,transparent 1px),linear-gradient(90deg,var(--line) 1px,transparent 1px);background-size:40px 40px}
.card{position:absolute;width:160px;transform:translate(-50%,-50%);background:rgba(20,27,35,.95);border:1px solid var(--ring);border-radius:12px;padding:10px 12px;cursor:move;box-shadow:0 8px 24px rgba(0,0,0,.35)}
.card b{display:flex;align-items:center;gap:6px;font-size:13px}.card b i{width:8px;height:8px;border-radius:2px;display:inline-block;transform:rotate(45deg)}
.card .n{font-size:22px;font-weight:650;margin:2px 0}.card .ex{font-size:11px;color:var(--muted);line-height:1.4;max-height:44px;overflow:hidden}
svg.wires{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:14px}
.tile{background:var(--panel);border:1px solid var(--ring);border-radius:12px;padding:14px}.tile .k{color:var(--ink2);font-size:12px}.tile .v{font-size:24px;font-weight:650;font-variant-numeric:tabular-nums}
.box{background:var(--panel);border:1px solid var(--ring);border-radius:12px;padding:14px 16px;margin-bottom:14px}
.box h2{font-size:13px;margin:0 0 10px;color:var(--ink2)}table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;color:var(--muted);font-weight:600;font-size:12px;padding:6px 8px}td{padding:6px 8px;border-top:1px solid var(--line);vertical-align:top}
td.n,th.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}td.decision,th.decision{min-width:220px;white-space:normal;word-break:keep-all}td.mono.picked,th.picked{white-space:normal;word-break:break-all;min-width:240px}.scroll{overflow-x:auto}td.mono{white-space:nowrap}
.steps{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(4,1fr);gap:10px;counter-reset:s}
.steps li{counter-increment:s;background:#282929;border:1px solid var(--ring);border-radius:10px;padding:10px 12px;min-width:0}
.steps li::before{content:counter(s);display:inline-grid;place-items:center;width:20px;height:20px;border-radius:50%;background:#353733;color:var(--glow);font-size:12px;margin-right:8px}
.steps b{font-size:13px}.steps p{margin:6px 0 0;color:var(--muted);font-size:12px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px}.two .box{margin:0}
.days{display:flex;align-items:flex-end;gap:6px;height:120px}.days div{display:flex;flex-direction:column-reverse;gap:2px;width:22px}.days span{display:block;border-radius:3px}
.legend{font-size:12px;color:var(--ink2);display:flex;gap:14px;margin-top:8px}.legend i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:5px}
.meter{height:8px;border-radius:4px;background:#353733;overflow:hidden;min-width:80px}.meter i{display:block;height:100%;border-radius:4px}
.pill{display:inline-block;white-space:nowrap;font-size:11px;padding:1px 8px;border-radius:999px;background:#353733;color:var(--ink2)}.pill.out{background:#2d3a1f;color:#d7edac}
.filters{display:flex;gap:6px;margin-bottom:10px}.quote{white-space:pre-wrap;color:var(--ink2);font-size:13px;margin:0}
.mono{font:12px ui-monospace,Menlo,monospace;color:var(--ink2)}pre{background:#141515;border:1px solid var(--ring);border-radius:8px;padding:10px;overflow:auto;font:12px ui-monospace,Menlo,monospace;color:var(--ink)}
.ok{color:#0ca30c}.bad{color:#f08a8a}.foot{color:var(--muted);font-size:12px;text-align:center;margin-top:18px}
.flow{display:grid;grid-template-columns:minmax(0,.7fr) 18px minmax(0,1.2fr) 18px minmax(0,1.2fr) 18px minmax(0,1.3fr);gap:6px;align-items:start}
.fstep{background:#282929;border:1px solid var(--ring);border-radius:12px;padding:12px 14px;min-width:0}.fstep.s-db{border-color:#3d6b8a}.fstep.s-jev{border-color:#2f7d6d}
.fstep .sh{font-size:13px;font-weight:650;color:var(--ink);margin-bottom:6px}.fstep p{font-size:12px;color:var(--ink2);margin:0 0 10px;line-height:1.5}
.fstep dl{display:grid;grid-template-columns:auto auto;gap:5px 10px;margin:0;font-size:12px}.fstep dt{color:var(--muted)}.fstep dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
.fstep ol{list-style:none;margin:0;padding:0;font-size:12px}.fstep ol li{display:flex;gap:6px;align-items:baseline;margin-bottom:3px;min-width:0}.cnt{flex:none;width:34px;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}.fstep ol .chipid{flex:1;min-width:0;margin:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.big{font-size:26px;font-weight:650}
.arrow{display:grid;place-items:center;color:var(--muted);font-size:18px}
.fallback{margin-top:10px;border:1px dashed var(--ring);border-radius:8px;padding:6px 8px;font-size:11px;color:var(--muted);line-height:1.45}
table.log{table-layout:fixed;min-width:720px}table.log td{overflow-wrap:anywhere;word-break:normal}
.chipid{display:inline-block;max-width:100%;background:#282929;border:1px solid var(--ring);border-radius:6px;padding:1px 6px;margin:0 4px 4px 0;font-size:11px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;overflow-wrap:anywhere}.chipid b{color:var(--muted);font-weight:500}
.sub{font-size:11px;color:var(--muted)}div.sub{margin-top:3px;overflow-wrap:anywhere}
@media (max-width:760px){.flow{grid-template-columns:1fr}.arrow{transform:rotate(90deg)}.steps,.two,.grid{grid-template-columns:1fr}.side{width:auto;left:12px;top:auto;max-height:45%}input[type=search]{width:100%}}
</style></head><body>
<div class="site" id="site"></div><nav role="tablist"></nav><main>
<section class="tab on" id="graph"><div class="bar"><input type="search" id="q"><span id="types"></span><span class="hint" id="hint"></span></div>
<div class="stage"><canvas id="cv"></canvas><div class="zoom"><button id="zo">−</button><button id="zi">+</button><button id="zr"></button></div><div class="side" id="side"></div></div></section>
<section class="tab" id="shape"><div class="bar"><span class="hint" id="cardsHint" style="margin-left:0"></span></div><div class="cards" id="cards"><svg class="wires" id="wires"></svg></div></section>
<section class="tab" id="judge"></section><section class="tab" id="models"></section><section class="tab" id="connect"></section>
<p class="foot" id="foot"></p></main>
<script>
(() => {
const D = __DATA__, W = __WORDS__;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const fill = (s, o) => s.replace(/\{(\w+)\}/g, (_, k) => esc(o[k]));
const tabs = ['graph', 'shape', 'judge', 'models', 'connect'];
const nav = document.querySelector('nav');
const saved = (() => { try { return JSON.parse(sessionStorage.getItem('registry-view') || '{}'); } catch (e) { return {}; } })();
nav.innerHTML = tabs.map(t => `<button role="tab" data-tab="${t}" aria-selected="false">${esc(W[t === 'judge' ? 'judge' : t])}</button>`).join('');
document.getElementById('site').innerHTML = `<a href="index.html">${esc(W.boards)}</a><a href="registry.html" aria-current="page">${esc(W.registry)}</a><a href="tokens.html" id="tokens" hidden>${esc(W.tokens)}</a>`;
fetch('tokens.html', {method: 'HEAD', cache: 'no-store'}).then(r => { document.getElementById('tokens').hidden = !r.ok; }).catch(() => {});
const open = t => { nav.querySelectorAll('button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === t)));
  document.querySelectorAll('.tab').forEach(s => s.classList.toggle('on', s.id === t)); saved.tab = t;
  try { sessionStorage.setItem('registry-view', JSON.stringify(saved)); } catch (e) {} if (t === 'shape') wires(); if (t === 'graph') wake(); };
nav.querySelectorAll('button').forEach(b => b.onclick = () => open(b.dataset.tab));
document.getElementById('q').placeholder = W.search; document.getElementById('hint').textContent = W.hint;
document.getElementById('zr').textContent = W.reset; document.getElementById('cardsHint').textContent = W.cardsHint;
document.getElementById('foot').textContent = fill(W.drawn, {at: D.at});
const typeName = t => D.types[t] || t;
const HUES = ['#d7edac', '#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#9085e9', '#e66767', '#9aa5ad'];
const count = {}; D.nodes.forEach(n => { count[n.type] = (count[n.type] || 0) + 1; });
const order = Object.keys(count).sort((a, b) => count[b] - count[a]);
const hue = Object.fromEntries(order.map((t, i) => [t, HUES[Math.min(i, HUES.length - 1)]]));

const shown = new Set(order.filter(t => !D.hidden.includes(t)));
const cv = document.getElementById('cv'), ctx = cv.getContext('2d');
let kept = (() => { try { const v = JSON.parse(localStorage.getItem('registry-layout') || '{}'); return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; } catch (e) { return {}; } })();
let Wd = 0, Ht = 0, view = {x: 0, y: 0, k: .55}, nodes = [], links = [], byId = {}, picked = null, query = '', hit = null, relation = null, focus = false, heat = 1, drag = null, pan = null, moved = false;
function chips() { document.getElementById('types').innerHTML = order.map(t => `<button class="chip" data-t="${esc(t)}" aria-pressed="${shown.has(t)}"><span style="color:${hue[t]}">●</span> ${esc(typeName(t))} ${count[t]}</button>`).join(' ');
  document.querySelectorAll('#types .chip').forEach(b => b.onclick = () => { const t = b.dataset.t; shown.has(t) ? shown.delete(t) : shown.add(t); picked = null; side(); build(); chips(); }); }
function build() {
  const old = byId; byId = {};
  let known = 0;
  nodes = D.nodes.filter(n => shown.has(n.type)).map((n, i) => { const o = old[n.id] || kept[n.id], ok = o && isFinite(o.x) && isFinite(o.y); if (ok) known++; const m = Object.assign({}, n, ok ? {x: o.x, y: o.y} : {x: (Math.random() - .5) * 900, y: (Math.random() - .5) * 600}, {vx: 0, vy: 0, i, fresh: !ok}); byId[n.id] = m; return m; });
  links = D.links.filter(l => byId[l.s] && byId[l.t]).map(l => ({a: byId[l.s], b: byId[l.t], k: l.k}));
  const deg = {}; links.forEach(l => { deg[l.a.id] = (deg[l.a.id] || 0) + 1; deg[l.b.id] = (deg[l.b.id] || 0) + 1; });
  nodes.forEach(n => { n.seen = deg[n.id] || 0; n.r = 2.5 + Math.min(11, Math.sqrt(n.seen) * 1.3); });
  if (known) links.forEach(l => { const [f, k] = l.a.fresh && !l.b.fresh ? [l.a, l.b] : l.b.fresh && !l.a.fresh ? [l.b, l.a] : []; if (f && !f.near) { f.x = k.x + (Math.random() - .5) * 60; f.y = k.y + (Math.random() - .5) * 60; f.near = true; } });
  const settled = nodes.length && known >= nodes.length * .9; quick = Boolean(settled && known < nodes.length);
  heat = settled ? (quick ? .3 : .02) : 1; warm = settled ? 0 : 300; seek(); }
function seek() { hit = query ? new Set(nodes.filter(n => (n.name + ' ' + n.id).toLowerCase().includes(query))) : null; }
function step() {
  const cell = 120, grid = new Map(), key = (x, y) => x * 65536 + y;
  for (const n of nodes) { n.gx = Math.floor(n.x / cell); n.gy = Math.floor(n.y / cell); const k = key(n.gx, n.gy); (grid.get(k) || grid.set(k, []).get(k)).push(n); }
  for (const n of nodes) {
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (const m of grid.get(key(n.gx + dx, n.gy + dy)) || []) {
      if (m.i <= n.i) continue; const x = n.x - m.x, y = n.y - m.y, d2 = x * x + y * y + 64; if (d2 > cell * cell) continue;
      const f = 52 / d2, fx = x * f, fy = y * f; n.vx += fx; n.vy += fy; m.vx -= fx; m.vy -= fy; }
    n.vx -= n.x * .0006; n.vy -= n.y * .0006; }
  for (const l of links) { const x = l.b.x - l.a.x, y = l.b.y - l.a.y, d = Math.hypot(x, y) + .01, f = (d - 90) * .003;
    l.a.vx += x / d * f * 8; l.a.vy += y / d * f * 8; l.b.vx -= x / d * f * 8; l.b.vy -= y / d * f * 8; }
  for (const n of nodes) { if (n === drag) continue; n.vx = Math.max(-30, Math.min(30, n.vx)); n.vy = Math.max(-30, Math.min(30, n.vy)); n.x += n.vx * heat; n.y += n.vy * heat; n.vx *= .6; n.vy *= .6; }
  heat = Math.max(.02, heat * .985); }
function size() { const r = cv.getBoundingClientRect(); Wd = r.width; Ht = r.height; cv.width = Wd * devicePixelRatio; cv.height = Ht * devicePixelRatio; last = ''; }
function draw() {
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0); ctx.clearRect(0, 0, Wd, Ht);
  ctx.save(); ctx.translate(Wd / 2 + view.x, Ht / 2 + view.y); ctx.scale(view.k, view.k);
  const pad = 40 / view.k, x0 = (-Wd / 2 - view.x) / view.k - pad, x1 = (Wd / 2 - view.x) / view.k + pad;
  const y0 = (-Ht / 2 - view.y) / view.k - pad, y1 = (Ht / 2 - view.y) / view.k + pad;
  const mine = new Set(picked ? links.filter(l => (l.a === picked || l.b === picked) && (!relation || l.k === relation)) : []);
  const near = picked ? new Set([picked, ...[...mine].flatMap(l => [l.a, l.b])]) : null;
  const named = near ? new Set(near.size <= 26 || relation ? near : [picked, ...[...near].sort((a, b) => b.seen - a.seen).slice(0, 15)]) : null;
  ctx.lineWidth = .6 / view.k;
  const strong = 'rgba(127,209,193,' + (near ? .7 : .18) + ')', faint = 'rgba(127,209,193,.04)';
  for (const l of links) { const a = l.a, b = l.b; if (focus && near && !(near.has(a) && near.has(b))) continue;
    if ((a.x < x0 && b.x < x0) || (a.x > x1 && b.x > x1) || (a.y < y0 && b.y < y0) || (a.y > y1 && b.y > y1)) continue;
    ctx.strokeStyle = !near || mine.has(l) ? strong : faint;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); }
  const labels = [];
  for (const n of nodes) { if (focus && near && !near.has(n)) continue; const m = n.r * 2.4 + 100 / view.k; if (n.x < x0 - m || n.x > x1 + m || n.y < y0 - m || n.y > y1 + m) continue;
    const dim = (near && !near.has(n)) || (hit && !hit.has(n));
    ctx.globalAlpha = dim ? .15 : 1;
    if (n.r > 8 && !dim) { const g = ctx.createRadialGradient(n.x, n.y, 0, n.x, n.y, n.r * 2.4); g.addColorStop(0, hue[n.type] + '55'); g.addColorStop(1, 'transparent');
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(n.x, n.y, n.r * 2.4, 0, 7); ctx.fill(); }
    ctx.fillStyle = hue[n.type]; ctx.beginPath(); ctx.arc(n.x, n.y, n.r, 0, 7); ctx.fill();
    const core = Math.max(1, n.r * .35); if (core * view.k >= .8) { ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(n.x, n.y, core, 0, 7); ctx.fill(); }
    if (!dim && ((!near && n.r * view.k > 7) || (named && named.has(n)) || (hit && hit.has(n)))) labels.push(n); }
  ctx.globalAlpha = 1;
  if (labels.length > LABELS) { labels.sort((a, b) => b.seen - a.seen); labels.length = LABELS; }
  ctx.fillStyle = '#e4e5de'; ctx.textAlign = 'center';
  for (const n of labels) { ctx.font = `${(n.r > 9 ? 12 : 10) / view.k}px ui-monospace,Menlo,monospace`;
    const label = n.name.length > 34 ? n.name.slice(0, 33) + '…' : n.name; ctx.fillText(n.r > 9 ? label.toUpperCase() : label, n.x, n.y + n.r + 12 / view.k); }
  ctx.restore(); }
const LABELS = 120;
let warm = 0, last = '', asleep = false, quick = false;
const busy = () => warm > 0 || heat > .021 || drag;
function keep() { if (!nodes.length || warm > 0) return; const out = {}; D.nodes.forEach(n => { if (kept[n.id]) out[n.id] = kept[n.id]; }); nodes.forEach(n => { out[n.id] = {x: Math.round(n.x), y: Math.round(n.y)}; });
  kept = out; try { localStorage.setItem('registry-layout', JSON.stringify(out)); } catch (e) {} }
function loop() {
  const on = document.getElementById('graph').classList.contains('on');
  if (on) {
    const moving = busy(), t0 = performance.now();
    if (moving) { do { step(); if (quick) heat = Math.max(.02, heat * .945); if (warm > 0) warm--; } while (busy() && !drag && performance.now() - t0 < 14); if (!busy()) keep(); }
    const now = [view.x, view.y, view.k, Wd, Ht, picked && picked.id, query, relation, focus, nodes.length].join('|');
    if (moving || now !== last) { draw(); last = now; } }
  if (!on || (!busy() && !pan)) { asleep = true; return; }
  requestAnimationFrame(loop); }
const wake = () => { if (asleep) { asleep = false; requestAnimationFrame(loop); } };
['mousedown', 'mousemove', 'mouseup', 'wheel', 'click', 'input', 'keydown', 'resize', 'touchstart', 'visibilitychange'].forEach(t => addEventListener(t, wake, true));
const at = e => { const r = cv.getBoundingClientRect(); return {x: (e.clientX - r.left - Wd / 2 - view.x) / view.k, y: (e.clientY - r.top - Ht / 2 - view.y) / view.k}; };
const find = p => nodes.find(n => (n.x - p.x) ** 2 + (n.y - p.y) ** 2 < (n.r + 4 / view.k) ** 2);
cv.onmousedown = e => { drag = find(at(e)); pan = drag ? null : {x: e.clientX - view.x, y: e.clientY - view.y}; moved = false; };
addEventListener('mousemove', e => { if (drag) { const p = at(e); drag.x = p.x; drag.y = p.y; heat = .3; moved = true; } else if (pan) { view.x = e.clientX - pan.x; view.y = e.clientY - pan.y; moved = true; } });
addEventListener('mouseup', e => { if (!moved && e.target === cv) { const got = find(at(e)); if (got !== picked) relation = null; picked = got || null; if (!picked) focus = false; side(); } drag = null; pan = null; });
cv.addEventListener('wheel', e => { e.preventDefault(); view.k = Math.min(6, Math.max(.15, view.k * (e.deltaY < 0 ? 1.12 : .89))); }, {passive: false});
document.getElementById('zi').onclick = () => view.k = Math.min(6, view.k * 1.2);
document.getElementById('zo').onclick = () => view.k = Math.max(.15, view.k / 1.2);
document.getElementById('zr').onclick = () => { view = {x: 0, y: 0, k: .55}; picked = null; relation = null; focus = false; side(); };
document.getElementById('q').oninput = e => { query = e.target.value.trim().toLowerCase(); seek(); };
function side() { const el = document.getElementById('side'); if (!picked) { el.style.display = 'none'; return; }
  const all = D.links.filter(l => l.s === picked.id || l.t === picked.id), groups = {};
  all.forEach(l => { const k = (l.s === picked.id ? '→ ' : '← ') + l.k; (groups[k] = groups[k] || []).push(l); });
  el.innerHTML = `<h3>${esc(picked.name)}</h3><div class="t">${esc(typeName(picked.type))} · <span class="mono">${esc(picked.id)}</span></div>` +
    `<div class="t" style="margin-top:4px">${W.links} ${all.length} (${esc(W.hiddenToo)}) · ${esc(W.relHint)}</div><div class="grp">` +
    Object.entries(groups).sort((a, b) => b[1].length - a[1].length).map(([k, list]) => `<button data-k="${esc(k.slice(2))}" aria-pressed="${relation === k.slice(2)}"><span>${esc(k)}</span><span>${list.length}</span></button>` +
      (relation === k.slice(2) ? '<ul>' + list.slice(0, 30).map(l => `<li class="mono">${esc(l.s === picked.id ? l.t : l.s)}</li>`).join('') + (list.length > 30 ? `<li>+${list.length - 30} ${esc(W.more)}</li>` : '') + '</ul>' : '')).join('') +
    `</div><div class="acts"><button id="fx">${esc(focus ? W.all : W.focus)}</button><button id="cx">${esc(W.close)}</button></div>`;
  el.querySelectorAll('.grp button').forEach(b => b.onclick = () => { relation = relation === b.dataset.k ? null : b.dataset.k; side(); });
  el.querySelector('#fx').onclick = () => { focus = !focus; side(); };
  el.querySelector('#cx').onclick = () => { picked = null; relation = null; focus = false; side(); };
  el.style.display = 'block'; }
size(); addEventListener('resize', size); chips(); build(); loop();

const cards = document.getElementById('cards'), pos = {};
function placeCards() { const CW = cards.clientWidth || 1140, CH = cards.clientHeight || 800, cx = CW / 2, cy = CH / 2;
  const ring = order.filter(t => t !== 'app'), inner = ring.slice(0, 8), outer = ring.slice(8);
  const place = (list, rx, ry, turn) => list.forEach((t, i) => { const a = i / list.length * Math.PI * 2 - Math.PI / 2 + turn; pos[t] = [cx + Math.cos(a) * rx, cy + Math.sin(a) * ry]; });
  place(inner, Math.min(300, CW * .27), 205, 0); place(outer, CW / 2 - 100, CH / 2 - 75, Math.PI / Math.max(outer.length, 1)); pos.app = [cx, cy]; }
let placed = false;
function wires() { if (!placed) { placeCards(); order.forEach(t => {
    const ex = D.nodes.filter(n => n.type === t).sort((a, b) => b.degree - a.degree).slice(0, 3).map(n => esc(n.name.slice(0, 40))).join(' · ');
    const c = document.createElement('div'); c.className = 'card'; c.dataset.t = t; c.style.left = pos[t][0] + 'px'; c.style.top = pos[t][1] + 'px';
    c.innerHTML = `<b><i style="background:${hue[t]}"></i>${esc(typeName(t))} <span class="mono" style="margin-left:auto">${esc(t)}</span></b><div class="n">${count[t]}</div><div class="ex">${ex}</div>`;
    cards.appendChild(c);
    c.onmousedown = e => { const sx = e.clientX - c.offsetLeft, sy = e.clientY - c.offsetTop;
      const mv = ev => { c.style.left = (ev.clientX - sx) + 'px'; c.style.top = (ev.clientY - sy) + 'px'; wires(); };
      addEventListener('mousemove', mv); addEventListener('mouseup', () => removeEventListener('mousemove', mv), {once: true}); }; }); placed = true; }
  const pairs = {}; D.shape.forEach(s => { (pairs[s.f + '>' + s.t] = pairs[s.f + '>' + s.t] || []).push(s); });
  document.getElementById('wires').innerHTML = Object.values(pairs).map(list => {
    const a = cards.querySelector(`[data-t="${CSS.escape(list[0].f)}"]`), b = cards.querySelector(`[data-t="${CSS.escape(list[0].t)}"]`);
    if (!a || !b) return ''; const x1 = a.offsetLeft, y1 = a.offsetTop, x2 = b.offsetLeft, y2 = b.offsetTop; const label = list.map(s => s.k + ' ' + s.c).join(', ');
    if (a === b) return `<text x="${x1 + 70}" y="${y1 - 40}" fill="#8d8f88" font-size="10" font-family="ui-monospace,Menlo">↻ ${esc(label)}</text>`;
    const w = Math.min(3, .6 + Math.log10(list.reduce((s, x) => s + x.c, 0) + 1));
    return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="#2fb57f" stroke-opacity=".55" stroke-width="${w}" stroke-dasharray="5 5"/>` +
      `<text x="${(x1 + x2) / 2}" y="${(y1 + y2) / 2 - 4}" fill="#5fcf9a" font-size="10" text-anchor="middle" font-family="ui-monospace,Menlo">${esc(label)}</text>`; }).join(''); }

const J = D.judge, isOut = r => r.judge === 'outside', failed = r => r.judge !== 'outside' && r.judge !== 'local';
const outRows = J.rows.filter(isOut), localRows = J.rows.filter(r => !isOut(r));
const pct = (list, key, q) => { const v = list.map(r => r[key]).filter(x => typeof x === 'number').sort((a, b) => a - b); return v.length ? v[Math.min(v.length - 1, Math.floor(q * v.length))].toFixed(2) + 's' : '-'; };
const rate = list => list.length ? Math.round(100 * list.filter(r => r.chosen.length).length / list.length) + '%' : '-';
const peak = Math.max(1, ...J.days.map(d => d[1].outside + d[1].local));
let filter = 'all';
const secsOf = (values, q) => { const v = values.filter(x => typeof x === 'number').sort((a, b) => a - b); return v.length ? v[Math.min(v.length - 1, Math.floor(q * v.length))].toFixed(2) + 's' : '-'; };
const graphSecs = r => typeof r.seconds === 'number' ? Math.max(0, r.seconds - (r.judge_seconds || 0)) : null;
const short = id => { const tail = String(id).split(':').slice(1).join(':') || String(id); const last = tail.split('/').pop(); return (last.length > 46 ? last.slice(0, 45) + '…' : last); };
const kindOf = id => String(id).split(':')[0];
const kindName = id => (D.types && D.types[kindOf(id)]) || kindOf(id);
const chip = id => `<span class="chipid" title="${esc(id)}"><b>${esc(kindName(id))}</b> ${esc(short(id))}</span>`;
const ICONS = {
  talk: '<path d="M3 5h18v11H9l-5 4v-4H3z"/><path d="M7 9h10M7 12h6"/>',
  rec: '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4M9 12h7M9 16h7"/>',
  skill: '<path d="M4 5c3-1 6-1 8 1v14c-2-2-5-2-8-1z"/><path d="M20 5c-3-1-6-1-8 1v14c2-2 5-2 8-1z"/>',
  prompt: '<path d="M4 4h16v12H8l-4 4z"/><path d="M9 10h.01M12 10h.01M15 10h.01"/>',
  graph: '<circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="8" r="2.5"/><circle cx="10" cy="18" r="2.5"/><path d="M8.3 7l7.4 1M7 8.3l2.2 7.4M16.5 10l-4.8 6.3"/>',
  jev: '<path d="M4 5h16l-6 7v6l-4 2v-8z"/>',
  hint: '<path d="M12 4v16M4 12h16"/><rect x="3" y="3" width="18" height="18" rx="3"/>',
  work: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'};
function overview(tag) {
  const up = (D.server || {}).up, count = t => up ? (D.nodes || []).filter(x => x.type === t).length : '-';
  const offered = J.rows.map(r => r.offered).filter(n => typeof n === 'number');
  const avg = offered.length ? (offered.reduce((a, b) => a + b, 0) / offered.length).toFixed(0) : '-';
  const box = (x, y, icon, label, num, cap, color) => `<g transform="translate(${x - 85},${y - 36})">
<rect width="170" height="72" rx="12" fill="#282929" stroke="${color}"/>
<g transform="translate(12,12)" fill="none" stroke="${color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[icon]}</g>
<text x="44" y="24" fill="#f1f0eb" font-size="13" font-weight="650">${esc(label)}</text>
<text x="44" y="47" fill="#f1f0eb" font-size="${String(num).length > 11 ? 13 : 19}" font-weight="650">${esc(num)}</text>
<text x="12" y="64" fill="#a3a49e" font-size="11">${cap}</text></g>`;
  const arrow = (x1, x2, y) => `<path d="M${x1} ${y}H${x2 - 6}" stroke="#8d8f88" stroke-width="1.5" marker-end="url(#ah-${tag})"/>`;
  const K = '#c9a86a', B = '#3d6b8a', G = '#2f7d6d', P = '#8d8f88', C = '#3987e5';
  return `<div class="box"><h2>${esc(W.ovTitle)}</h2><div class="scroll"><svg viewBox="0 0 1120 300" role="img" aria-label="${fill(W.oAlt, D.limits)}" style="width:100%;min-width:760px;height:auto;display:block">
<defs><marker id="ah-${tag}" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#8d8f88"/></marker></defs>
<text x="10" y="24" fill="#a3a49e" font-size="12" font-weight="650">${esc(W.ovKeep)}</text>
<text x="10" y="172" fill="#a3a49e" font-size="12" font-weight="650">${esc(W.ovUse)}</text>
<path d="M1025 222H1090V18H520" fill="none" stroke="${C}" stroke-width="1.5" stroke-dasharray="5 4"/>
<path d="M730 18V39" fill="none" stroke="${C}" stroke-width="1.5" marker-end="url(#ah-${tag})"/><path d="M520 18V39" fill="none" stroke="${C}" stroke-width="1.5" marker-end="url(#ah-${tag})"/>
<text x="1084" y="130" fill="${C}" font-size="11" text-anchor="end">${esc(W.ovSave)}</text>
<path d="M520 111V146M730 111V146M940 111V146M940 146H300V178" fill="none" stroke="${B}" stroke-width="1.5" marker-end="url(#ah-${tag})"/>
<text x="420" y="140" fill="${B}" font-size="11">${esc(W.ovSync)}</text>
${box(520, 75, 'talk', W.oTalk, count('talk'), esc(W.oTalkD), K)}${box(730, 75, 'rec', W.oRec, count('record'), esc(W.oRecD), K)}${box(940, 75, 'skill', W.oSkill, up ? count('skill') + count('rule') : '-', esc(W.oSkillD), K)}
${arrow(175, 215, 222)}${arrow(385, 435, 222)}${arrow(605, 645, 222)}${arrow(815, 855, 222)}
${box(90, 222, 'prompt', W.oPrompt, J.total, esc(W.oPromptD), P)}${box(300, 222, 'graph', W.oGraph, (D.server || {}).nodes ?? '-', fill(W.oGraphD, {n: avg}), B)}
${box(520, 222, 'jev', W.oJev, pct(outRows, 'judge_seconds', .5), fill(W.oJevD, D.limits), G)}${box(730, 222, 'hint', W.oHint, rate(J.rows), esc(W.oHintD), G)}
${box(940, 222, 'work', W.oWork, ((D.ran || [])[0] || {}).model || '', esc(W.oWorkD), C)}</svg></div></div>`; }
function judgeTab() {
  const rows = J.rows.filter(r => filter === 'all' || (filter === 'outside') === isOut(r)).slice(0, 60);
  const S = D.server || {}, sync = (J.syncs || [])[0], picking = outRows.filter(r => r.chosen.length);
  const offered = J.rows.map(r => r.offered).filter(n => typeof n === 'number');
  const meanOffered = offered.length ? (offered.reduce((a, b) => a + b, 0) / offered.length).toFixed(1) : '-';
  const meanPicked = picking.length ? (picking.reduce((a, r) => a + r.chosen.length, 0) / picking.length).toFixed(1) : '-';
  document.getElementById('judge').innerHTML = `${overview('judge')}
<div class="grid"><div class="tile"><div class="k">${esc(W.prompts)}</div><div class="v">${J.total}</div></div>
<div class="tile"><div class="k">${esc(W.byJudge)}</div><div class="v">${outRows.length} / ${localRows.length}</div></div>
<div class="tile"><div class="k">${esc(W.latency)}</div><div class="v" style="font-size:20px">${pct(outRows, 'judge_seconds', .5)} · ${pct(outRows, 'judge_seconds', .95)}</div></div>
<div class="tile"><div class="k">${esc(W.attach)}</div><div class="v" style="font-size:20px">${rate(outRows)} · ${rate(localRows)}</div></div></div>
<div class="box"><h2>${esc(W.flow)} <span class="sub">· ${esc(fill(W.recentN, {n: J.rows.length}))}</span></h2><div class="flow">
<div class="fstep"><div class="sh">1 · ${esc(W.fPrompt)}</div><p>${esc(W.fPromptD)}</p><div class="big">${J.total}</div></div>
<div class="arrow" aria-hidden="true">→</div>
<div class="fstep s-db"><div class="sh">2 · ${esc(W.fGraph)}</div><p>${esc(W.fGraphD)}</p><dl>
<dt>${esc(W.nodesLinks)}</dt><dd>${S.up ? `${S.nodes} · ${S.links} · ${S.files}` : esc(W.down)}</dd>
<dt>${esc(W.perPrompt)}</dt><dd>${esc(fill(W.avgN, {n: meanOffered}))}</dd>
<dt>${esc(W.findTime)}</dt><dd>${secsOf(J.rows.map(graphSecs), .5)} · ${secsOf(J.rows.map(graphSecs), .95)}</dd>
<dt>${esc(W.lastSync)}</dt><dd>${sync ? `${esc(sync.at.slice(5, 16).replace('T', ' '))} · ${fill(W.syncN, {n: sync.changed + sync.removed})}` : esc(W.noSync)}</dd></dl></div>
<div class="arrow" aria-hidden="true">→</div>
<div class="fstep s-jev"><div class="sh">3 · ${esc(W.fJev)}</div><p>${fill(W.fJevD, D.limits)}</p><dl>
<dt>${esc(W.calls)}</dt><dd>${outRows.length}</dd>
<dt>${esc(W.jtime)}</dt><dd>${pct(outRows, 'judge_seconds', .5)} · ${pct(outRows, 'judge_seconds', .95)}</dd>
<dt>${esc(W.attachRate)}</dt><dd>${rate(outRows)}</dd>
<dt>${esc(W.avgPick)}</dt><dd>${esc(fill(W.avgN, {n: meanPicked}))}</dd></dl>
<div class="fallback">${fill(W.fLocal, {...D.limits, k: J.rows.filter(failed).length})}</div></div>
<div class="arrow" aria-hidden="true">→</div>
<div class="fstep s-hint"><div class="sh">4 · ${esc(W.fHint)}</div><p>${fill(W.fHintD, D.limits)}</p>${(J.picks || []).length ? `<ol>${J.picks.slice(0, 5).map(([id, c]) => `<li><span class="cnt">×${c}</span>${chip(id)}</li>`).join('')}</ol>` : `<p class="quote">${esc(W.noPicks)}</p>`}</div>
</div></div>
<div class="two"><div class="box"><h2>${esc(W.perDay)}</h2><div class="days">${J.days.map(([d, c]) => `<div title="${esc(d)}: ${c.outside} / ${c.local}"><span style="height:${c.outside / peak * 110}px;background:#d7edac"></span><span style="height:${c.local / peak * 110}px;background:#4a4d47"></span></div>`).join('')}</div>
<div class="legend"><span><i style="background:#d7edac"></i>${esc(W.outside)}</span><span><i style="background:#4a4d47"></i>${esc(W.local)}</span></div></div>
<div class="box"><h2>${esc(W.syncLog)}</h2>${(J.syncs || []).length ? `<table><thead><tr><th>${esc(W.time)}</th><th class="n">${esc(W.sChanged)}</th><th class="n">${esc(W.sRemoved)}</th><th class="n">${esc(W.sHeld)}</th><th class="n">${esc(W.timing)}</th></tr></thead><tbody>${J.syncs.slice(0, 8).map(x => `<tr><td class="mono">${esc(x.at.replace('T', ' '))}</td><td class="n">${x.changed}</td><td class="n">${x.removed}</td><td class="n">${x.held}</td><td class="n">${x.seconds ?? '-'}s</td></tr>`).join('')}</tbody></table>` : `<p class="quote">${esc(W.noSync)}</p>`}</div></div>
<div class="box"><h2>${esc(W.log)}</h2><div class="filters">${[['all', W.every], ['outside', W.outside], ['local', W.local]].map(([k, v]) => `<button class="chip" data-j="${k}" aria-pressed="${filter === k}">${esc(v)}</button>`).join('')}</div>
<div class="scroll"><table class="log"><colgroup><col style="width:150px"><col style="width:34%"><col style="width:22%"><col></colgroup>
<thead><tr><th>${esc(W.time)}</th><th>${esc(W.colGraph)}</th><th>${esc(W.colJev)}</th><th>${esc(W.picked)}</th></tr></thead><tbody>
${rows.map(r => `<tr><td class="mono">${esc(r.at.replace('T', ' '))}</td>
<td>${r.offered ? esc(fill(W.candN, {n: r.offered})) : esc(W.empty)} <span class="sub">${graphSecs(r) == null ? '' : graphSecs(r).toFixed(2) + 's'}</span>${r.top ? `<div class="sub">${fill(W.topIs, {id: kindName(r.top) + ' ' + short(r.top), s: r.top_score ?? '-'})}</div>` : ''}</td>
<td><span class="pill ${isOut(r) ? 'out' : ''}">${esc(isOut(r) ? W.outside : failed(r) ? W.failed : W.local)}</span> ${esc(r.chosen.length ? fill(W.pickedK, {n: r.chosen.length}) : W.pickedNone)} <span class="sub">${r.judge_seconds == null ? '' : r.judge_seconds + 's'}</span></td>
<td>${r.chosen.map(chip).join('')}</td></tr>`).join('')}</tbody></table></div></div>`;
  document.querySelectorAll('[data-j]').forEach(b => b.onclick = () => { filter = b.dataset.j; judgeTab(); }); }
judgeTab();

const usage = {}; D.ran.forEach(r => { (usage[r.model] = usage[r.model] || {ran: 0, rev: 0}).ran = r.c; });
D.reviewed.forEach(r => { (usage[r.model] = usage[r.model] || {ran: 0, rev: 0}).rev = r.c; });
const most = Math.max(1, ...Object.values(usage).map(u => u.ran + u.rev));
document.getElementById('models').innerHTML = `${overview('models')}
<div class="box"><h2>${esc(W.how)}</h2><ol class="steps">${[1, 2, 3, 4].map(i => `<li><b>${esc(W['m' + i])}</b><p>${esc(W['m' + i + 'd'])}</p></li>`).join('')}</ol></div>
<div class="two"><div class="box"><h2>${esc(W.roles)}</h2><table><thead><tr><th>${esc(W.role)}</th><th>${esc(W.model)}</th></tr></thead><tbody>
${[1, 2, 3].map(i => `<tr><td>${esc(W['r' + i])}</td><td>${esc(W['r' + i + 'm'])}</td></tr>`).join('')}</tbody></table></div>
<div class="box"><h2>${esc(W.usage)}</h2><table><thead><tr><th>${esc(W.model)}</th><th class="n">${esc(W.ran)}</th><th class="n">${esc(W.rev)}</th><th style="width:40%"></th></tr></thead><tbody>
${Object.entries(usage).sort((a, b) => (b[1].ran + b[1].rev) - (a[1].ran + a[1].rev)).map(([m, u]) => `<tr><td class="mono">${esc(m)}</td><td class="n">${u.ran}</td><td class="n">${u.rev}</td>
<td><div class="meter"><i style="width:${(u.ran + u.rev) / most * 100}%;background:linear-gradient(90deg,#3987e5 ${u.ran / Math.max(1, u.ran + u.rev) * 100}%,#d7edac 0)"></i></div></td></tr>`).join('')}</tbody></table>
<div class="legend"><span><i style="background:#3987e5"></i>${esc(W.ran)}</span><span><i style="background:#d7edac"></i>${esc(W.rev)}</span></div></div></div>
<div class="box"><h2>${esc(W.prefers)}</h2>${D.prefers.length ? '<table>' + D.prefers.map(p => `<tr><td>${esc(p.skill)}</td><td class="mono">${esc(p.model)}</td><td>${p.rank === 0 ? esc(W.first) : esc(W.fallback) + ' ' + esc(p.rank)}</td><td>${esc(p.effort || '')}</td></tr>`).join('') + '</table>' : `<p class="quote">${esc(W.noPrefers)}</p>`}</div>
<details class="box"><summary style="cursor:pointer;color:var(--ink2);font-size:13px">${esc(W.ruleText)}</summary><p class="quote" style="margin-top:10px">${esc(D.rule || W.noRule)}</p></details>`;

const S = D.server, http = S.url, host = (() => { try { return new URL(http).hostname; } catch (e) { return '127.0.0.1'; } })();
const bolt = `bolt://${host}:7687`;
document.getElementById('connect').innerHTML = `
<div class="box"><h2>${esc(W.server)}</h2><table>
<tr><td>${esc(W.state)}</td><td class="${S.up ? 'ok' : 'bad'}">${esc(S.up ? W.up : W.down)}</td></tr>
<tr><td>${esc(W.version)}</td><td class="mono">${esc(S.version || '-')}</td></tr>
<tr><td>${esc(W.url)}</td><td class="mono">${esc(http)}</td></tr><tr><td>${esc(W.bolt)}</td><td class="mono">${esc(bolt)}</td></tr>
<tr><td>${esc(W.user)}</td><td class="mono">${esc(S.user)}</td></tr><tr><td>${esc(W.secret)}</td><td>${fill(W.secretWhere, {where: S.password_from})}</td></tr>
<tr><td>${esc(W.nodesLinks)}</td><td class="mono">${S.up ? `${S.nodes} · ${S.links} · ${S.files}` : '-'}</td></tr>
<tr><td>${esc(W.browser)}</td><td class="mono">${esc(http.replace(/\/$/, ''))}/browser/</td></tr></table></div>
<div class="box"><h2>${esc(W.remote)}</h2><p class="quote">${esc(W.remoteText)}</p>
<pre>ssh -N -L 7474:${esc(host)}:7474 -L 7687:${esc(host)}:7687 ${esc(S.host)}</pre>
<pre>http://localhost:7474/browser/   (Connect URL: bolt://localhost:7687, ${esc(W.user)}: ${esc(S.user)})</pre></div>`;

open(tabs.includes(saved.tab) ? saved.tab : 'graph');
let stamp = null;
const changed = () => fetch(location.href, {method: 'HEAD', cache: 'no-store'}).then(r => { const m = r.headers.get('last-modified'); if (!m) return true; const was = stamp; stamp = m; return was !== null && was !== m; }, () => true);
changed();
addEventListener('pagehide', keep);
setInterval(() => { if (document.hidden || picked || query) return; changed().then(c => { if (c) { keep(); location.reload(); } }); }, 60000);
})();
</script></body></html>"""


if __name__ == "__main__":
    sys.exit(main())
