import argparse
import hashlib
import heapq
import html
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse

try:
    import fcntl
except ImportError:
    fcntl = None
from datetime import datetime
from pathlib import Path

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
STATUSES = ("doing", "todo", "blocked", "parked", "done")
MARKS = {"done": "✓", "doing": "▶", "todo": "○", "blocked": "✕", "parked": "⏸"}
BOARD = Path(".harness") / "board.json"
RESOLVED = re.compile(r"^\W*(?:decided\b|(?:결정됨|결정 완료)(?![가-힣]))|^~~|\[(?:done|resolved)\]", re.I)
FENCE_OPEN = re.compile(r"^\s*(`{3,}[^`]*|~{3,}.*)$")
FENCE_CLOSE = re.compile(r"^\s*(`{3,}|~{3,})\s*$")
PAGE = re.compile(r"[A-Za-z0-9_.-]+\.html")
LABELS = {
    "en": {
        "progress": "Progress", "of": "of", "tasks": "tasks done", "doing": "In progress", "todo": "To do",
        "blocked": "Blocked", "parked": "Parked", "done": "Done", "decisions": "Needs your decision",
        "none": "Nothing is waiting for you.", "look": "Look at", "default": "If you don't answer", "detail": "Details", "updated": "Updated",
        "all": "All boards", "drafts": "Drafts", "chosen": "Chosen draft", "archived": "Archived drafts", "nochosen": "No draft is chosen yet. Add its folder to \"chosen\" in .harness/drafts.json.", "project": "Project", "waiting": "Decisions", "empty": "No boards yet.",
        "list": "Tasks", "now": "Now", "next": "Next", "idle": "Nothing is in progress.", "optional": "Going ahead on the default · tell me only to change it", "stalled": "Looks stalled", "waited": "Waiting for your answer",
        "clear": "Nothing left to start.", "after": "after", "everyone": "Everyone", "records": "Recent work records",
        "need": "Decisions", "ok": "Nothing blocked", "signal": "Signal", "focus": "Now", "on": "On track", "more": "+{n} more",
        "order": "Boards with decisions or blocked work come first", "close": "Close", "picture": "Picture", "about": "About the drafts:", "nowTag": "Now", "draftTag": "Draft", "history": "Evidence: earlier drafts and commits", "earlierDraft": "Earlier draft", "why": "Why we ask", "path": "How it got here", "sources": "Sources",
        "prev": "Previous", "nextpic": "Next", "candidates": "Candidate apps", "candidatesNote": "Ideas under review. No project exists yet.", "registry": "Registry", "checks": "Harness checks", "tokens": "Tokens", "results": "Results", "allTime": "All time", "find": "Task or title", "showMore": "More", "latest": "Latest", "noMatch": "Nothing matches.", "board": "Board", "pictures": "{n} pictures", "released": "Released", "hold": "On hold", "stalledTasks": "Stalled tasks", "today": "today", "days": "{n} d", "checksNote": "Quiet failures found by doctor.py. Each line goes away when its cause is fixed.",
        "broken": "Board error: showing the last good state",
        "listen": "Listen to the options", "listenAll": "{n} files, opens in a new tab", "skipped": "{n} files were left out because they are too large or too many.", "back": "Back to the board", "pick": "Tell the number of the one you pick.",
    },
    "ko": {
        "progress": "전체 진행률", "of": "/", "tasks": "작업 완료", "doing": "진행 중", "todo": "남은 일",
        "blocked": "막힘", "parked": "보류", "done": "끝남", "decisions": "정해 주셔야 할 것",
        "none": "지금은 정해 주실 것이 없어요.", "look": "확인할 자료", "default": "답이 없으면", "detail": "자세히", "updated": "갱신",
        "all": "전체 보드", "drafts": "시안", "chosen": "선택된 시안", "archived": "보관된 시안", "nochosen": "아직 고른 시안이 없어요. .harness/drafts.json의 \"chosen\"에 폴더를 넣으면 여기에 보여요.", "project": "프로젝트", "waiting": "결정 대기", "empty": "아직 보드가 없어요.",
        "list": "작업", "now": "지금 하는 일", "next": "다음 차례", "idle": "진행 중인 작업이 없어요.", "optional": "기본값으로 진행 중 · 바꾸고 싶을 때만 말씀해 주세요", "stalled": "멈춘 것 같음", "waited": "답을 기다리는 중",
        "clear": "남은 작업이 없어요.", "after": "다음", "everyone": "전체", "records": "최근 작업 기록",
        "need": "결정 필요", "ok": "막힌 것 없음", "signal": "상태", "focus": "지금", "on": "문제 없음", "more": "외 {n}개",
        "order": "정해 주실 것이나 막힌 일이 있는 보드가 위에 와요", "close": "닫기", "picture": "그림", "about": "시안 설명", "nowTag": "지금", "draftTag": "견본", "history": "예전 시안과 기록", "earlierDraft": "이전 시안", "why": "왜 물어보나요", "path": "지금까지 바뀐 과정", "sources": "자료",
        "prev": "이전", "nextpic": "다음", "candidates": "후보 앱", "candidatesNote": "검토 중인 아이디어예요. 아직 프로젝트를 만들지 않았어요.", "registry": "등록부", "checks": "하네스 점검", "tokens": "토큰", "results": "결과 화면", "allTime": "전체 기간", "find": "작업 번호, 제목", "showMore": "더 보기", "latest": "가장 최근", "noMatch": "맞는 결과가 없어요.", "board": "보드", "pictures": "그림 {n}장", "released": "배포됨", "hold": "보류", "stalledTasks": "멈춘 것 같은 작업", "today": "오늘", "days": "{n}일째", "checksNote": "doctor.py가 찾은 조용한 실패예요. 원인을 고치면 줄이 사라져요.",
        "broken": "보드 오류: 마지막 정상 상태를 보여 줘요",
        "listen": "후보 듣기", "listenAll": "{n}개, 새 탭에서 열려요", "skipped": "{n}개는 너무 크거나 많아서 빠졌어요.", "back": "보드로 돌아가기", "pick": "마음에 드는 것의 번호를 알려 주세요.",
    },
}
BAR_ORDER = ("done", "doing", "parked", "blocked", "todo")
PICTURE_BYTES = 20 * 1024 * 1024
PICTURES = 8
PICTURE_KINDS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
SOUND_KINDS = (".ogg", ".oga", ".opus", ".wav", ".mp3", ".flac", ".m4a", ".aac")
VIDEO_KINDS = (".mp4", ".webm", ".mov", ".m4v")
MEDIA_FILES = 200
MEDIA_BYTES = 100 * 1024 * 1024
MEDIA_TOTAL = 600 * 1024 * 1024
NATURAL = re.compile(r"(\d+)")
DOCUMENT_KINDS = (".html", ".htm", ".md")
PATH_WORD = re.compile(r"`([^`\n]+)`|([^\s`'\"()<>,;]+)")
EMBED_START = re.compile(r"\]\(|\b(?:src|href)\s*=\s*", re.I)
DOCUMENT_BYTES = 2 * 1024 * 1024
FOLDER_ENTRIES = 5000
SOURCES = 20
EVIDENCE_SECONDS = 4.0
RECORDS = 5
STALE_HOURS = 24
STALE_DAYS = 3
DECISION_DAYS = 7
DECISIONS_NAMED = 5
DAY_MS = 86400000
STAGES = ("active", "released", "hold")
RELEASE_PLACES = 6
RELEASE_URL = re.compile(r"https?://[A-Za-z0-9.-]+(?::\d+)?(?:[/?#][!#-&(-;=?-\[\]_a-z~]*)?")
RELEASE_URL_LENGTH = 200
SINCE_SECONDS = 3.0
SINCE_COMMITS = 300
HISTORY_SECONDS = 6.0
_history = []
NOW_ROWS = 3
SINCE_KEPT = 1000
PRUNE_HOURS = 24
OVERVIEW_FORMAT = 4
FORMAT_MARK = re.compile(r'<meta name="harness-overview" content="(\d{1,6})">')
PRUNED = ".pruned"
ASSET_REF = re.compile(r"(?:drafts-assets|assets)/([0-9a-f]{16}\.[A-Za-z0-9]{1,5})")
COPY_FOLDERS = ("assets", "drafts-assets")
_names = {}
STYLE = """
:root{--page:#f8f8f3;--surface:#fff;--raised:#eeefe8;--ink:#252822;--ink2:#4a4e45;--muted:#64685e;--line:#daddd3;
--accent:#597731;--accent-bg:#d7edac;--accent-ink:#27341a;
--ring:rgba(37,40,34,.13);--done:#008300;--doing:#2a78d6;--parked:#eda100;--blocked:#d03b3b;--todo:#daddd3;
--warn-bg:#fdf3dc;--warn-ink:#7a5200;--bad-bg:#fbe5e5;--bad-ink:#9c1f1f;--good-bg:#e3f2e3;--good-ink:#006300}
@media (prefers-color-scheme:dark){:root{--page:#171818;--surface:#202121;--raised:#282929;--ink:#f1f0eb;--ink2:#c9cac3;--muted:#a3a49e;
--accent:#d7edac;--accent-bg:#d7edac;--accent-ink:#202a17;
--line:#353733;--ring:rgba(255,255,255,.10);--done:#0ca30c;--doing:#3987e5;--parked:#c98500;--todo:#3a3c38;
--warn-bg:#3a2c0a;--warn-ink:#f5c45a;--bad-bg:#3a1414;--bad-ink:#f08a8a;--good-bg:#12290f;--good-ink:#0ca30c}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:14px/1.5 system-ui,-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif}
main{max-width:1080px;margin:0 auto;padding:24px 20px 48px;overflow-wrap:anywhere}
header{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin-bottom:20px}
h1{font-size:22px;margin:0;font-weight:650}
h2{font-size:13px;margin:0 0 10px;color:var(--ink2);font-weight:600;display:flex;align-items:center;gap:8px}
a{color:inherit}.spacer{flex:1}.meta{color:var(--muted);font-size:12px}.wide{flex-basis:100%}
.chip{display:inline-flex;align-items:center;gap:4px;padding:1px 8px;border-radius:999px;font-size:12px;
background:var(--surface);box-shadow:inset 0 0 0 1px var(--ring);color:var(--ink2);white-space:nowrap;text-decoration:none}
.chip.warn{background:var(--warn-bg);color:var(--warn-ink);box-shadow:none}
.chip.bad{background:var(--bad-bg);color:var(--bad-ink);box-shadow:none}
.chip.good{background:var(--good-bg);color:var(--good-ink);box-shadow:none}
.card{background:var(--surface);border-radius:12px;box-shadow:inset 0 0 0 1px var(--ring);padding:16px;min-width:0}
.top{display:grid;grid-template-columns:1.4fr 1fr 1fr;gap:12px}
.top ul{list-style:none;padding:0;margin:0}.top li{margin:6px 0}
.id{font:12px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--muted);margin-right:6px}
.owner{font-size:12px;color:var(--muted);margin-left:6px}.sub{color:var(--ink2);font-size:13px}.quiet{color:var(--muted)}
.big{font-size:40px;font-weight:650;line-height:1.1;font-variant-numeric:tabular-nums}
.bar{display:flex;gap:2px;height:8px;margin:12px 0 8px}.bar span{border-radius:999px;min-width:4px}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--ink2)}
.legend i{display:inline-block;width:8px;height:8px;border-radius:999px;margin-right:5px}
section{margin-top:24px}.decisions{display:grid;gap:8px}.decision>*:not(.n){grid-column:2;min-width:0}.decision .plain{margin:6px 0 0}.decision .fallback{margin:6px 0 0}.decision .detail{margin:10px 0 0;font-size:12px;color:var(--muted);word-break:break-all}.listen-link{margin:8px 0 0}.listen{list-style:none;padding:0;display:grid;gap:8px}.listen li{display:grid;grid-template-columns:32px 1fr;gap:8px;padding:10px;border-radius:10px;background:var(--surface);box-shadow:0 0 0 1px var(--ring)}.listen audio{width:100%;margin-top:6px}.listen video{max-width:100%;margin-top:6px}
.decision{display:grid;grid-template-columns:28px 1fr;gap:2px 10px;padding:12px 14px;background:var(--surface);
border-radius:12px;box-shadow:inset 0 0 0 1px var(--ring)}
.decision .n{grid-row:span 2;color:var(--warn-ink);font-weight:650;font-size:13px}.decision b{font-weight:600}
.decision .more{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:12px;color:var(--muted)}
.filters{display:flex;gap:6px;margin:0 0 10px;flex-wrap:wrap}
.filters button{font:inherit;font-size:12px;border:0;border-radius:999px;padding:3px 10px;background:var(--surface);
color:var(--ink2);box-shadow:inset 0 0 0 1px var(--ring);cursor:pointer}
.filters button[aria-pressed=true]{background:var(--accent-bg);color:var(--accent-ink);box-shadow:none}
.group{margin-bottom:14px}.rows{background:var(--surface);border-radius:12px;box-shadow:inset 0 0 0 1px var(--ring)}
.row{display:grid;grid-template-columns:22px 92px 1fr auto;gap:2px 10px;padding:10px 14px;border-top:1px solid var(--line)}
.row[hidden]{display:none}.row>*{min-width:0}.row:first-child{border-top:0}.row .title{font-weight:500}.row.done .title{color:var(--ink2)}
.row .after{font-size:12px;color:var(--muted)}.row details{grid-column:3/5;font-size:12px;color:var(--ink2)}
.row summary{cursor:pointer;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;list-style:none}
.row summary::-webkit-details-marker{display:none}.row details[open] summary{white-space:normal}
details.aside{margin-top:14px}details.fold>summary{cursor:pointer;color:var(--ink2);font-weight:600;font-size:13px;margin-bottom:8px}
.mark{color:var(--muted)}.mark.doing{color:var(--doing)}.mark.done{color:var(--done)}
.mark.blocked{color:var(--blocked)}.mark.parked{color:var(--warn-ink)}
.spin{display:inline-block;width:10px;height:10px;margin-right:8px;border:2px solid var(--doing);border-right-color:transparent;border-radius:50%;vertical-align:-1px;animation:spin .9s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.spin{animation:none}}
.thumbs{grid-column:2;display:flex;flex-wrap:wrap;gap:8px;margin-top:6px}
.thumb{padding:0;border:0;background:none;cursor:zoom-in;border-radius:8px;box-shadow:inset 0 0 0 1px var(--ring)}
.thumb img{display:block;width:150px;height:110px;object-fit:cover;border-radius:8px}
.thumb{position:relative}.tag{position:absolute;font-size:10px;font-weight:600;padding:1px 6px;border-radius:999px;
background:rgba(0,0,0,.66);color:#fff;pointer-events:none}.tag.two{background:rgba(42,120,214,.88)}
.rows .tag.one{top:4px;left:4px}.rows .tag.two{top:calc(50% + 4px);left:4px}
.columns .tag.one{top:4px;left:4px}.columns .tag.two{top:4px;left:calc(50% + 4px)}
dialog.viewer .frame{position:relative;display:inline-block}dialog.viewer .frame .tag{font-size:13px;padding:3px 10px}
.why,.path{grid-column:2;margin-top:8px;font-size:13px;line-height:1.6;color:var(--ink);background:rgba(127,127,127,.06);border-radius:10px;padding:10px 12px}
.why b,.path b{display:block;font-size:12px;color:var(--warn-ink);margin-bottom:4px}.why p{margin:0 0 6px}.why p:last-child{margin:0}
.path ol{list-style:none;margin:0;padding:0 0 0 12px;border-left:2px solid var(--line)}.path li{display:flex;gap:10px;margin:4px 0}
.path .when{color:var(--muted);min-width:42px;font-variant-numeric:tabular-nums}.src{grid-column:2;font-size:11px;color:var(--muted);margin:6px 0 0}
.history{grid-column:2;margin-top:8px;font-size:12px;color:var(--ink2)}.history summary{cursor:pointer;color:var(--ink);font-weight:600}
.history ol{list-style:none;margin:6px 0 0;padding:0 0 0 12px;border-left:2px solid var(--line)}.history li{display:flex;gap:8px;align-items:center;margin:5px 0}
.history .when{color:var(--muted);min-width:58px;font-variant-numeric:tabular-nums}.thumb.mini img{width:56px;height:40px}
.shot{margin:0;width:150px}.shot figcaption{font-size:11px;line-height:1.4;color:var(--ink2);margin-top:4px}
.story{grid-column:2;margin:6px 0 0;font-size:12px;color:var(--ink2);line-height:1.5}.story b{color:var(--ink);font-weight:600;margin-right:4px}
.thumb:focus-visible{outline:2px solid var(--accent);outline-offset:2px}a:focus-visible,button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
dialog.viewer{border:0;padding:0;background:transparent;max-width:96vw;max-height:96vh;color:var(--ink)}
dialog.viewer::backdrop{background:rgba(0,0,0,.82)}
dialog.viewer img{display:block;max-width:96vw;max-height:84vh;object-fit:contain;margin:0 auto;border-radius:8px}
dialog.viewer .bar2{display:flex;gap:8px;align-items:center;justify-content:center;margin-top:10px;color:#f1f0eb;font-size:13px}
dialog.viewer button{font:inherit;font-size:13px;border:0;border-radius:999px;padding:4px 12px;background:#353733;color:#f1f0eb;cursor:pointer}
.records{padding-left:18px;margin:0;color:var(--ink2)}.records li{margin:4px 0}
table{width:100%;border-collapse:collapse}th{text-align:left;font-size:12px;color:var(--muted);font-weight:600;padding:8px 14px}
td{padding:12px 14px;border-top:1px solid var(--line);vertical-align:top}td:first-child{min-width:190px}td:first-child .meta{word-break:break-all}td:nth-child(2),td:nth-child(3){white-space:nowrap}td .bar{margin:4px 0 0;max-width:160px}
.ic{width:14px;height:14px;flex:none;vertical-align:-2px}
nav.site{display:flex;gap:22px;flex:1;border-bottom:1px solid var(--line)}
nav.site a{font-size:16px;font-weight:600;color:var(--muted);text-decoration:none;padding:4px 2px 10px;margin-bottom:-1px;border-bottom:2px solid transparent}
nav.site a:hover{color:var(--ink2)}nav.site a[aria-current=page]{color:var(--ink);border-color:var(--accent)}
.age{display:inline-flex;align-items:center;gap:4px;font-size:12px;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums;margin-left:8px}
.age .ic{display:none}.age.old{color:var(--warn-ink);font-weight:600}.age.old .ic{display:inline}
.chip.old{background:rgba(127,127,127,.16);box-shadow:none;font-weight:600}.chip[hidden]{display:none}
.tiles{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-bottom:6px}
.tile{display:block;background:var(--surface);border-radius:12px;box-shadow:inset 0 0 0 1px var(--ring);padding:12px 14px;text-decoration:none}
.tile .n{font-size:28px;font-weight:650;line-height:1.15;font-variant-numeric:tabular-nums}
.tile .l{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--ink2)}
.tile.warn{background:var(--warn-bg);box-shadow:none}.tile.warn .n,.tile.warn .l{color:var(--warn-ink)}
h2.stage{font-size:15px;color:var(--ink);font-weight:650}h2.stage .count{color:var(--muted);font-weight:500}
.pgrid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}
.pcard{background:var(--surface);border-radius:12px;box-shadow:inset 0 0 0 1px var(--ring);padding:14px 16px;min-width:0;display:grid;gap:10px;align-content:start}
.phead{display:flex;align-items:baseline;gap:8px}.phead a{text-decoration:none}.phead a:hover b{text-decoration:underline}.phead b{font-size:15px;font-weight:650}
.chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center}.chips:empty{display:none}.chips .chip{font-variant-numeric:tabular-nums}
.prog{display:grid;grid-template-columns:auto auto 1fr;align-items:center;gap:8px}.prog .pct{font-weight:650;font-variant-numeric:tabular-nums}.prog .bar{margin:0;height:6px}
.pnow{list-style:none;margin:0;padding:10px 0 0;border-top:1px solid var(--line);display:grid;gap:6px}
.pnow li{display:flex;align-items:center;gap:8px;font-size:13px;min-width:0}.pnow li>.ic{color:var(--doing)}
.pnow .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.pnow li.old .t,.pnow li.old>.ic{color:var(--muted)}
.rel{display:flex;flex-wrap:wrap;align-items:center;gap:8px;color:var(--good-ink)}.rel b{font-variant-numeric:tabular-nums}
.store{font-size:12px;padding:1px 8px;border-radius:6px;background:var(--good-bg);color:var(--good-ink)}a.store.live{text-decoration:underline;text-underline-offset:2px}a.store.live:hover{filter:brightness(.95)}
.holds{opacity:.85}.holds td{vertical-align:middle}.holds td:first-child a{text-decoration:none}.holds td:first-child .ic{margin-right:8px;color:var(--muted)}
@media (max-width:760px){.tiles{grid-template-columns:repeat(2,1fr)}.pgrid{grid-template-columns:1fr}.top{grid-template-columns:1fr}.row{grid-template-columns:22px 1fr}.row .id,.row .owner{display:none}
.row details{grid-column:2}.opt{display:none}}
"""
SCRIPT = """
(() => {
const ko = document.documentElement.lang === 'ko';
const words = ko ? ['방금', '분 전', '시간 전', '일 전'] : ['just now', 'm ago', 'h ago', 'd ago'];
const ago = (t) => { const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 60) return words[0]; if (s < 3600) return Math.floor(s / 60) + words[1];
  if (s < 86400) return Math.floor(s / 3600) + words[2]; return Math.floor(s / 86400) + words[3]; };
const tick = () => document.querySelectorAll('[data-at]').forEach((el) => { const t = Number(el.dataset.at);
  el.textContent = el.dataset.label + ' ' + ago(t); el.title = new Date(t).toLocaleString();
  el.classList.toggle('warn', Date.now() - t > Number(el.dataset.stale)); });
const DAY = 86400000, limit = Number(document.body.dataset.stale) || 3;
const age = () => { const now = Date.now();
  document.querySelectorAll('[data-since]').forEach((el) => { const d = Math.floor(Math.max(0, now - Number(el.dataset.since)) / DAY);
    const n = el.querySelector('.n'); if (n) n.textContent = d < 1 ? (ko ? '오늘' : 'today') : (ko ? d + '일째' : d + ' d');
    const lim = Number(el.dataset.limit) || limit;
    el.classList.toggle('old', d >= lim); const li = el.closest('li'); if (li) { li.classList.toggle('old', d >= lim);
      const spin = li.querySelector('.spin'); if (spin && d >= lim) spin.remove(); } });
  let total = 0;
  document.querySelectorAll('[data-doing]').forEach((card) => {
    const n = card.dataset.doing.split(',').filter((s) => s && Number(s) > 0 && now - Number(s) >= limit * DAY).length;
    const chip = card.querySelector('.chip.old'); if (chip) { chip.hidden = !n; const c = chip.querySelector('.n'); if (c) c.textContent = n; }
    if (!card.dataset.hold) total += n; });
  const sum = document.querySelector('[data-stale-total]'); if (sum) sum.textContent = total; };
tick(); age(); setInterval(() => { tick(); age(); }, 30000);
const key = 'board:' + location.pathname;
let saved = {}; try { saved = JSON.parse(sessionStorage.getItem(key) || '{}'); } catch (e) {}
document.querySelectorAll('details[id]').forEach((d) => { if (typeof saved[d.id] === 'boolean') d.open = saved[d.id]; });
const owner = (name) => { saved.owner = name;
  document.querySelectorAll('.filters button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.owner === name)));
  document.querySelectorAll('.row[data-owner]').forEach((r) => { r.hidden = name !== '*' && r.dataset.owner !== name; }); };
document.querySelectorAll('.filters button').forEach((b) => b.addEventListener('click', () => owner(b.dataset.owner)));
if (typeof saved.owner === 'string' && document.querySelector(`.filters button[data-owner="${CSS.escape(saved.owner)}"]`)) owner(saved.owner);
const viewer = document.querySelector('dialog.viewer');
if (viewer) {
  const big = viewer.querySelector('img'), caption = viewer.querySelector('.name');
  let group = [], at = 0;
  const show = (i) => { at = (i + group.length) % group.length; const b = group[at];
    big.src = b.dataset.full; big.alt = b.dataset.name; const frame = viewer.querySelector('.frame');
    frame.className = 'frame ' + (b.dataset.layout || ''); frame.querySelectorAll('.tag').forEach((t) => { t.hidden = !b.dataset.layout; }); caption.textContent = b.dataset.name + (group.length > 1 ? ' (' + (at + 1) + '/' + group.length + ')' : ''); };
  document.querySelectorAll('.thumb').forEach((b) => b.addEventListener('click', () => {
    const box = b.closest('.thumbs') || b.closest('ol'); group = box ? [...box.querySelectorAll('.thumb')] : [b];
    show(group.indexOf(b)); viewer.showModal(); }));
  viewer.querySelector('.prev').addEventListener('click', (e) => { e.stopPropagation(); show(at - 1); });
  viewer.querySelector('.next').addEventListener('click', (e) => { e.stopPropagation(); show(at + 1); });
  viewer.querySelector('.close').addEventListener('click', () => viewer.close());
  viewer.addEventListener('click', (e) => { if (e.target === viewer) viewer.close(); });
  viewer.addEventListener('keydown', (e) => { if (e.key === 'ArrowLeft') show(at - 1); if (e.key === 'ArrowRight') show(at + 1); });
  let from = null;
  viewer.addEventListener('touchstart', (e) => { from = e.touches.length === 1 ? e.touches[0].clientX : null; }, { passive: true });
  viewer.addEventListener('touchcancel', () => { from = null; });
  viewer.addEventListener('touchend', (e) => { if (from === null || e.touches.length) { from = null; return; } const moved = e.changedTouches[0].clientX - from; from = null;
    if (Math.abs(moved) > 40 && group.length > 1) show(at + (moved < 0 ? 1 : -1)); });
}
const refresh = Number(document.body.dataset.refresh);
if (refresh > 0) setInterval(() => { if (document.querySelector('dialog[open]')) return; document.querySelectorAll('details[id]').forEach((d) => { saved[d.id] = d.open; });
  try { sessionStorage.setItem(key, JSON.stringify(saved)); } catch (e) {} location.reload(); }, refresh * 1000);
})();
"""


def text(value, label, required=True):
    if value is None and not required:
        return ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise ValueError(f"{label} must be text")
    return value.strip()


def load(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("board must be an object")
    items = raw.get("tasks")
    if not isinstance(items, list) or not items:
        raise ValueError("board needs at least one task")
    tasks, seen = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("task must be an object")
        key = item.get("id")
        if not isinstance(key, str) or not ID.fullmatch(key):
            raise ValueError("invalid task id")
        if key in seen:
            raise ValueError(f"duplicate task {key}")
        seen.add(key)
        status = item.get("status", "todo")
        if status not in STATUSES:
            raise ValueError(f"{key}: invalid status")
        after = item.get("after", [])
        if not isinstance(after, list) or not all(isinstance(dep, str) for dep in after):
            raise ValueError(f"{key}: after must be a list of task ids")
        tasks.append({"id": key, "title": text(item.get("title"), f"{key}: title"), "status": status,
                      "after": after, "owner": text(item.get("owner"), f"{key}: owner", False),
                      "note": text(item.get("note"), f"{key}: note", False)})
    for task in tasks:
        for dep in task["after"]:
            if dep not in seen:
                raise ValueError(f"{task['id']}: unknown dependency {dep}")
    decisions = []
    listed = raw.get("decisions", [])
    if not isinstance(listed, list):
        raise ValueError("decisions must be a list")
    for item in listed:
        if not isinstance(item, dict):
            raise ValueError("decision must be an object")
        if item.get("resolved") is True or any(
                RESOLVED.search(str(item.get(field) or "").strip()) for field in ("ask", "title")):
            continue
        if not isinstance(item.get("optional", False), bool):
            raise ValueError("decision optional must be true or false")
        decisions.append({"ask": text(item.get("ask"), "decision ask"), "since": asked(item.get("asked")),
                          "optional": item.get("optional", False),
                          "title": text(item.get("title"), "decision title", False),
                          "detail": text(item.get("detail"), "decision detail", False),
                          "look": text(item.get("look"), "decision look", False),
                          "default": text(item.get("default"), "decision default", False),
                          "images": images(item.get("images", [])),
                          "sounds": images(item.get("sounds", []), "sounds"),
                          "sounds_label": text(item.get("sounds_label"), "decision sounds_label", False),
                          "why": text(item.get("why"), "decision why", False),
                          "steps": [{"date": text(step.get("date"), "history date", False), "text": text(step.get("text"), "history text")}
                                            for step in (item.get("history") if isinstance(item.get("history"), list) else []) if isinstance(step, dict)],
                          "sources": sources(item.get("sources", []))})
    lang = raw.get("lang", "en")
    merge = raw.get("working_decisions", True)
    if not isinstance(merge, bool):
        raise ValueError("working_decisions must be true or false")
    later = raw.get("later", False)
    if not isinstance(later, bool):
        raise ValueError("later must be true or false")
    stage = raw.get("stage", "hold" if later else "active")
    if not isinstance(stage, str) or stage not in STAGES:
        raise ValueError(f"stage must be one of {', '.join(STAGES)}")
    given = raw.get("release", {})
    if not isinstance(given, dict):
        raise ValueError("release must be an object")
    where = given.get("where", [])
    if not isinstance(where, list) or len(where) > RELEASE_PLACES or not all(isinstance(place, str) for place in where):
        raise ValueError(f"release where must be a list of at most {RELEASE_PLACES} names")
    url = text(given.get("url"), "release url", False)
    if url and not (len(url) <= RELEASE_URL_LENGTH and RELEASE_URL.fullmatch(url)):
        raise ValueError("release url must be an http or https address")
    release = {"version": text(given.get("version"), "release version", False),
               "date": text(given.get("date"), "release date", False), "url": url,
               "where": [place.strip() for place in where if place.strip()]}
    return {"title": text(raw.get("title", "Work board"), "title"),
            "lang": lang if isinstance(lang, str) and lang in LABELS else "en",
            "tasks": tasks, "decisions": decisions, "working_decisions": merge, "later": stage == "hold",
            "stage": stage, "release": release}


def asked(value):
    if value is None:
        return 0
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError
        since = int(datetime.strptime(value, "%Y-%m-%d").timestamp() * 1000)
    except (TypeError, ValueError):
        raise ValueError("decision asked must be a date like 2026-12-21") from None
    if since > time.time() * 1000:
        raise ValueError("decision asked must not be a day in the future")
    return since


def sources(value):
    if not isinstance(value, list) or len(value) > SOURCES or not all(isinstance(entry, str) for entry in value):
        raise ValueError(f"decision sources must be a list of at most {SOURCES} paths")
    return [entry.strip() for entry in value if entry.strip()]


def images(value, field="images"):
    if not isinstance(value, list) or not all(isinstance(entry, str) and 0 < len(entry) <= 500 for entry in value):
        raise ValueError(f"decision {field} must be a list of paths")
    return list(value)


def inside(base, given, near=None):
    try:
        path = Path(given)
        path = path if path.is_absolute() else (near or base) / path
        path = path.resolve()
        path.relative_to(base)
        return path
    except (OSError, ValueError, RuntimeError):
        return None


def candidates(item, base):
    words = list(item.get("images", []))
    words += [quoted or plain for quoted, plain in PATH_WORD.findall(item.get("look", ""))]
    for word in words:
        path = inside(base, word.rstrip(".:"))
        if path is None or not path.exists():
            continue
        if path.is_dir():
            yield from ((picture, None) for picture in first_pictures(path))
        elif path.suffix.lower() in PICTURE_KINDS:
            yield path, None
        elif path.suffix.lower() in DOCUMENT_KINDS:
            text = read_inside(path, base)
            for link in embedded(text):
                found = inside(base, link, path.parent)
                if found is not None and found.suffix.lower() in PICTURE_KINDS:
                    yield found, path


def first_pictures(folder):
    names = []
    try:
        with os.scandir(folder) as entries:
            for count, entry in enumerate(entries):
                if count >= FOLDER_ENTRIES:
                    break
                if os.path.splitext(entry.name)[1].lower() in PICTURE_KINDS:
                    names.append(entry.name)
                    if len(names) > PICTURES * 4:
                        names = heapq.nsmallest(PICTURES, names)
    except OSError:
        return []
    return [Path(folder) / name for name in heapq.nsmallest(PICTURES, names)]


def read_inside(path, base):
    try:
        handle = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return ""
    try:
        opened = os.fstat(handle)
        now = Path(os.path.realpath(path))
        now.relative_to(base)
        if not stat.S_ISREG(opened.st_mode) or opened.st_size > DOCUMENT_BYTES or \
                (opened.st_dev, opened.st_ino) != (now.stat().st_dev, now.stat().st_ino):
            return ""
        with os.fdopen(os.dup(handle), "rb") as source:
            return source.read(DOCUMENT_BYTES).decode("utf-8", "replace")
    except (OSError, ValueError):
        return ""
    finally:
        os.close(handle)


def embedded(text):
    for start in EMBED_START.finditer(text):
        rest = text[start.end():start.end() + 600].lstrip()
        if not rest:
            continue
        if rest[0] in "\"'":
            end = rest.find(rest[0], 1)
            value = rest[1:end] if end > 0 else ""
        elif rest[0] == "<":
            end = rest.find(">")
            value = rest[1:end] if end > 0 else ""
        else:
            value = re.split(r"[\s)>]", rest, maxsplit=1)[0]
        link = urllib.parse.unquote(value.split("#")[0].split("?")[0]).strip()
        if link and "://" not in link and not link.startswith(("data:", "//")):
            yield link


FIGURE = re.compile(r"<(h[1-3])[^>]*>(.*?)</\1>|<figure[^>]*>(.*?)</figure>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")


def plain_text(value):
    return html.unescape(re.sub(r"\s+", " ", TAG.sub(" ", value))).strip()


def explainers(path, base, given):
    seen, folder = [], path.parent
    for candidate in [given] + [folder / "index.html", folder.parent / "index.html", folder.parent.parent / "index.html"]:
        if candidate is None or candidate in seen or inside(base, candidate) is None or not Path(candidate).is_file():
            continue
        seen.append(candidate)
        yield Path(candidate)


LAYOUT_NAME = re.compile(r"(now|before|current|old)_(above|left|top)_(sample|after|new|draft)_(below|right|bottom)", re.I)
LAYOUT_TEXT = re.compile(r"(위|왼쪽)\s*=\s*(지금|현재|이전)\s*,\s*(아래|오른쪽)\s*=\s*(견본|시안|새)", re.I)


def layout_for(name, caption):
    found = LAYOUT_NAME.search(name)
    if found:
        return "rows" if found.group(2).lower() in ("above", "top") else "columns"
    found = LAYOUT_TEXT.search(caption or "")
    if found:
        return "rows" if found.group(1) == "위" else "columns"
    return ""


def caption_for(path, base, given=None):
    for page in explainers(path, base, given):
        text = read_inside(page, base)
        section = ""
        for heading_tag, heading, figure in FIGURE.findall(text):
            if heading_tag:
                section = plain_text(heading)
                continue
            for link in embedded(figure):
                if inside(base, link, page.parent) == path:
                    caption = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", figure, re.S | re.I)
                    return (plain_text(caption.group(1)) if caption else ""), section
    return "", ""


CODE = re.compile(r"(?:^|_)([A-Z]{1,2})(\d+)([a-z]?)(?:_|$)")
NUMBERED = re.compile(r"^(\d+)_")


def words_of(name):
    return {part for part in NUMBERED.sub("", name).split("_") if part and not CODE.search("_" + part + "_") and not part.isdigit()}


def family(folder, base):
    code = CODE.search(folder.name)
    if not code:
        return [folder]
    mine, found = words_of(folder.name), [folder]
    number = NUMBERED.match(folder.name)
    try:
        siblings = [entry for entry in folder.parent.iterdir() if entry.is_dir() and not entry.is_symlink()]
    except OSError:
        return [folder]
    for other in siblings:
        theirs, rank = CODE.search(other.name), NUMBERED.match(other.name)
        if other == folder or not theirs or theirs.group(1) != code.group(1) or not words_of(other.name) & mine:
            continue
        if number and (not rank or int(rank.group(1)) >= int(number.group(1))):
            continue
        if inside(base, other) is not None:
            found.append(other)
    return sorted(found, key=lambda path: int(NUMBERED.match(path.name).group(1)) if NUMBERED.match(path.name) else 0)


def headings(page, base):
    text, current, found = read_inside(page, base), "", {}
    for heading_tag, heading, figure in FIGURE.findall(text):
        if heading_tag:
            current = plain_text(heading)
            continue
        for link in embedded(figure):
            target = inside(base, link, page.parent)
            if target is not None:
                found.setdefault(target.parent, current)
    return found


def evidence_for(item, base, deadline=None):
    folders = list(dict.fromkeys(Path(base / pic["name"]).parent for pic in item.get("pictures", [])))
    if not folders:
        return {"earlier": [], "commits": []}
    related = list(dict.fromkeys(path for folder in folders for path in family(folder, base)))
    sections = {}
    for page in explainers(folders[0] / "x", base, None):
        sections.update(headings(page, base))
    earlier = [{"name": path.name, "text": sections.get(path, ""), "picture": next(iter(first_pictures(path)), None)}
               for path in related if path not in folders]
    try:
        left = 3.0 if deadline is None else min(3.0, deadline - time.monotonic())
        if left <= 0.1:
            raise subprocess.TimeoutExpired("git", 0)
        log = subprocess.run(["git", "--no-optional-locks", "-C", str(base), "log", "-n", "8", "--date=short",
                              "--format=%h%x00%ad%x00%s", "--", *[str(path.relative_to(base)) for path in related]],
                             capture_output=True, text=True, timeout=left, check=True).stdout
        commits = [dict(zip(("hash", "date", "subject"), line.split("\0"))) for line in log.splitlines() if line.count("\0") == 2]
    except (OSError, subprocess.SubprocessError, ValueError):
        commits = []
    return {"earlier": earlier, "commits": commits[::-1]}


def pictures(item, root, folder):
    base = Path(root).resolve()
    found, seen = [], set()
    for path, document in candidates(item, base):
        try:
            info = path.stat()
        except OSError:
            continue
        if path in seen or not path.is_file() or info.st_size > PICTURE_BYTES or len(found) >= PICTURES:
            continue
        seen.add(path)
        try:
            target = keep_copy(path, base, Path(folder) / "assets")
        except OSError:
            continue
        caption, section = caption_for(path, base, document)
        found.append({"src": f"assets/{target.name}", "name": str(path.relative_to(base)), "caption": caption,
                      "section": section, "layout": layout_for(path.name, caption)})
        if len(found) >= PICTURES:
            break
    return found


def natural(name):
    return [int(part) if part.isdigit() else part.lower() for part in NATURAL.split(name)]


def media_files(item, base):
    kinds = SOUND_KINDS + VIDEO_KINDS
    for word in item.get("sounds", []):
        path = inside(base, word)
        if path is None or not path.exists():
            continue
        if path.is_file():
            if path.suffix.lower() in kinds:
                yield path
            continue
        found = []
        try:
            with os.scandir(path) as entries:
                for count, entry in enumerate(entries):
                    if count >= FOLDER_ENTRIES:
                        break
                    if os.path.splitext(entry.name)[1].lower() in kinds and entry.is_file(follow_symlinks=False):
                        found.append(entry.name)
        except OSError:
            continue
        yield from (path / name for name in sorted(found, key=natural))


def media(item, root, folder):
    base = Path(root).resolve()
    found, seen, skipped, total = [], set(), 0, 0
    for path in media_files(item, base):
        if path in seen:
            continue
        seen.add(path)
        try:
            info = path.stat()
        except OSError:
            continue
        if len(found) >= MEDIA_FILES or info.st_size > MEDIA_BYTES or total + info.st_size > MEDIA_TOTAL:
            skipped += 1
            continue
        try:
            target = keep_copy(path, base, Path(folder) / "assets", min(MEDIA_BYTES, MEDIA_TOTAL - total))
            size = target.stat().st_size
        except OSError:
            skipped += 1
            continue
        if total + size > MEDIA_TOTAL:
            skipped += 1
            continue
        total += size
        found.append({"src": f"assets/{target.name}", "name": str(path.relative_to(base)),
                      "video": path.suffix.lower() in VIDEO_KINDS})
    return found, skipped


def listen_name(root, item, back):
    key = json.dumps([str(Path(root).resolve()), back, item.get("title"), item["ask"], item.get("sounds", [])], ensure_ascii=False)
    return f"listen-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}.html"


def listen_page(board, item, back, words):
    esc = html.escape
    rows = []
    stems = [Path(clip["name"]).stem for clip in item["media"]]
    leads = [re.match(r"\d+", stem) for stem in stems]
    own = all(leads) and len({int(lead.group()) for lead in leads}) == len(leads)
    for number, clip in enumerate(item["media"], 1):
        tag = "video" if clip["video"] else "audio"
        label = str(int(leads[number - 1].group())) if own else str(number)
        rows.append(f"<li><span class=\"n\">{esc(label)}</span><div><b>{esc(stems[number - 1])}</b>"
                    f"<div class=\"meta\">{esc(clip['name'])}</div>"
                    f"<{tag} controls preload=\"none\" src=\"{esc(clip['src'])}\"></{tag}></div></li>")
    skipped = (f"<p class=\"quiet\">{esc(words['skipped'].format(n=item['media_skipped']))}</p>"
               if item.get("media_skipped") else "")
    title = item.get("title") or item["ask"]
    body = (f"<header><h1>{esc(item.get('sounds_label') or words['listen'])}</h1>"
            f"<a class=\"chip\" href=\"{esc(urllib.parse.quote(back))}#decisions\">{esc(words['back'])}</a></header>"
            f"<p><b>{esc(title)}</b></p><p class=\"quiet\">{esc(words['pick'])}</p>{skipped}"
            f"<ol class=\"listen\">{''.join(rows)}</ol>"
            "<script>document.addEventListener('play',(e)=>{document.querySelectorAll('audio,video').forEach((m)=>{if(m!==e.target)m.pause();});},true);</script>")
    return page(f"{title} - {board['title']}", body, 0, board["lang"])


def copy_inside(path, base, target, limit=PICTURE_BYTES):
    handle = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        opened = os.fstat(handle)
        now = Path(os.path.realpath(path))
        now.relative_to(base)
        if not stat.S_ISREG(opened.st_mode) or opened.st_size > limit or \
                (opened.st_dev, opened.st_ino) != (now.stat().st_dev, now.stat().st_ino):
            raise OSError("the picture changed while it was read")
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_name(f"{target.name}.{os.getpid()}.tmp")
        digest = hashlib.sha256()
        try:
            with os.fdopen(os.dup(handle), "rb") as source, open(spare, "wb") as sink:
                copied = 0
                while chunk := source.read(1 << 20):
                    copied += len(chunk)
                    if copied > limit:
                        raise OSError("the file grew past the limit while it was read")
                    digest.update(chunk)
                    sink.write(chunk)
            spare.replace(target)
        finally:
            spare.unlink(missing_ok=True)
    except ValueError as error:
        raise OSError("the picture left the project") from error
    finally:
        os.close(handle)
    return digest.hexdigest()


def names_file(place):
    return place.parent / f".{place.name}-names.json"


def copy_names(place):
    key = str(place)
    if key not in _names:
        try:
            loaded = json.loads(names_file(place).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            loaded = {}
        _names[key] = {k: v for k, v in loaded.items() if isinstance(k, str) and isinstance(v, str)} \
            if isinstance(loaded, dict) else {}
    return _names[key]


def save_names(place):
    try:
        write(names_file(place), json.dumps(copy_names(place), ensure_ascii=False))
    except OSError:
        pass


def keep_copy(path, base, place, limit=PICTURE_BYTES):
    info = path.stat()
    key = hashlib.sha256(f"{path}\n{info.st_mtime_ns}\n{info.st_size}".encode("utf-8")).hexdigest()[:24]
    names = copy_names(place)
    known = names.get(key)
    if known and ASSET_REF.fullmatch(f"assets/{known}") and (place / known).is_file():
        os.utime(place / known)
        return place / known
    staging = place / f".incoming-{os.getpid()}-{time.monotonic_ns()}{path.suffix.lower()}"
    try:
        digest = copy_inside(path, base, staging, limit)
        target = place / f"{digest[:16]}{path.suffix.lower()}"
        if target.is_file():
            os.utime(target)
        else:
            staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    names[key] = target.name
    save_names(place)
    return target


def prune(folder, now=None):
    now = time.time() if now is None else now
    keep = PRUNE_HOURS * 3600
    mark = folder / PRUNED
    try:
        if now - mark.stat().st_mtime < keep:
            return 0
    except OSError:
        pass
    used = set()
    for page_path in folder.rglob("*.html"):
        if any(part in COPY_FOLDERS for part in page_path.relative_to(folder).parts[:-1]):
            continue
        try:
            used.update(ASSET_REF.findall(page_path.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            return 0
    removed = 0
    for sub in COPY_FOLDERS:
        place = folder / sub
        try:
            entries = list(os.scandir(place))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.name in used or not entry.is_file(follow_symlinks=False) \
                        or now - entry.stat(follow_symlinks=False).st_mtime < keep:
                    continue
                os.unlink(entry.path)
                removed += 1
            except OSError:
                continue
        names = copy_names(place)
        for key in [k for k, v in names.items() if not (place / v).is_file()]:
            del names[key]
        save_names(place)
    try:
        write(mark, str(int(now)))
    except OSError:
        pass
    return removed


def waiting_text(body):
    lines, waiting, fence = [], False, None
    for line in body.splitlines():
        if fence is None:
            if line.startswith("## "):
                waiting = line.startswith("## Waiting for the user")
                continue
            if FENCE_OPEN.match(line):
                fence = re.match(r"^\s*(`{3,}|~{3,})", line).group(1)
            elif waiting:
                lines.append(line if line.strip() else "")
            continue
        closed = FENCE_CLOSE.match(line)
        if closed and closed.group(1)[0] == fence[0] and len(closed.group(1)) >= len(fence):
            fence = None
    return "\n".join(lines)


def waiting_items(body):
    asks = []
    for line in waiting_text(body).splitlines():
        if line.startswith("- "):
            asks.append(line[2:].strip())
        elif asks and line[:1].isspace() and line.strip():
            asks[-1] = f"{asks[-1]} {line.strip()}"
    return [ask for ask in asks if ask and ask.strip("().").lower() != "none"]


def working_decisions(root):
    try:
        body = (Path(root) / "WORKING.md").read_text(encoding="utf-8")
    except OSError:
        return []
    return [{"ask": ask, "look": "", "default": "", "images": []} for ask in waiting_items(body)
            if not RESOLVED.search(ask)]


ICONS = {
    "ask": '<circle cx="12" cy="12" r="9.5"/><path d="M9.5 9.5a2.6 2.6 0 1 1 3.9 2.2c-.9.5-1.4 1.1-1.4 2.1M12 17.2h.01"/>',
    "block": '<circle cx="12" cy="12" r="9.5"/><path d="M5.5 5.5l13 13"/>',
    "play": '<path d="M7 4.5v15l12-7.5z"/>',
    "clock": '<circle cx="12" cy="12" r="9.5"/><path d="M12 6.5V12l3.5 2"/>',
    "ship": '<path d="M12 15.5V3.5M7 8.5l5-5 5 5M4.5 20.5h15"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "check": '<circle cx="12" cy="12" r="9.5"/><path d="M8 12.5l3 3 5-6"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    "image": '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><circle cx="8.5" cy="10" r="1.6"/><path d="M4 18l5.5-5 3.5 3 3-2.5 4 4"/>',
}


def icon(name, label=""):
    shown = f'role="img" aria-label="{html.escape(label)}"' if label else 'aria-hidden="true"'
    return (f'<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round" {shown}>{ICONS[name]}</svg>')


def history_since(root, board_path, wanted, deadline):
    try:
        rel = Path(os.path.relpath(board_path, root)).as_posix()
        log = subprocess.run(["git", "-C", str(root), "log", f"-n{SINCE_COMMITS}", "--format=%H %ct", "--", rel],
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=max(0.1, deadline - time.monotonic()), check=True).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    found, alive = {}, dict(wanted)
    for line in log.splitlines():
        if not alive or time.monotonic() > deadline:
            break
        sha, _, stamp = line.partition(" ")
        try:
            shown = subprocess.run(["git", "-C", str(root), "show", f"{sha}:./{rel}"], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace",
                                   timeout=max(0.1, deadline - time.monotonic()), check=True).stdout
            old = {item["id"]: item.get("status", "todo") for item in json.loads(shown)["tasks"]}
            when = int(stamp) * 1000
        except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
            break
        for key in list(alive):
            if old.get(key) == alive[key]:
                found[key] = when
            else:
                del alive[key]
    return found


def stamp_since(board, root, board_path, folder, keep=True):
    moment = int(Path(board_path).stat().st_mtime * 1000)
    path = Path(folder) / f"{slug(root)}.since"
    known, built = None, 0
    if keep:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if (isinstance(raw, dict) and type(raw.get("board")) is int and isinstance(raw.get("doing"), dict)
                    and all(type(value) is int and value > 0 for value in raw["doing"].values())):
                known, built = raw["doing"], raw["board"]
        except (OSError, ValueError, RecursionError):
            known = None
    doing = [task["id"] for task in board["tasks"] if task["status"] == "doing"]
    if known is None:
        past = {}
        if doing:
            if not _history:
                _history.append(time.monotonic() + HISTORY_SECONDS)
            if time.monotonic() >= _history[0]:
                keep = False
            else:
                past = history_since(root, board_path, {key: "doing" for key in doing},
                                     min(time.monotonic() + SINCE_SECONDS, _history[0]))
        fresh = {key: min(past.get(key, moment), moment) for key in doing}
    else:
        fresh = {key: known.get(key, moment) for key in doing}
    for task in board["tasks"]:
        task["since"] = fresh.get(task["id"], 0)
    if keep and built <= moment and (fresh != known or built != moment):
        try:
            write(path, json.dumps({"board": moment, "doing": fresh}))
        except OSError:
            pass
    return board


def days_since(since, now=None):
    now = int(time.time() * 1000) if now is None else now
    return max(0, now - since) // DAY_MS


def age_mark(since, words, now=None, limit=STALE_DAYS, label="stalled"):
    if not since:
        return ""
    days = days_since(since, now)
    shown = words["today"] if days < 1 else words["days"].format(n=days)
    return (f"<span class=\"age{' old' if days >= limit else ''}\" data-since=\"{int(since)}\" data-limit=\"{limit}\">"
            f"{icon('clock', words[label])}<span class=\"n\">{html.escape(shown)}</span></span>")


def release_line(release, words):
    if not (release.get("version") or release.get("where") or release.get("date") or release.get("url")):
        return ""
    esc = html.escape
    url = release.get("url", "")
    shown = url.split("://", 1)[-1].rstrip("/")
    return (f"<div class=\"rel\">{icon('ship', words['released'])}"
            + (f"<b>{esc(release['version'])}</b>" if release.get("version") else "")
            + "".join(f"<span class=\"store\">{esc(place)}</span>" for place in release.get("where", []))
            + (f"<span class=\"meta\">{esc(release['date'])}</span>" if release.get("date") else "")
            + (f"<a class=\"store live\" href=\"{esc(url)}\" target=\"_blank\" rel=\"noopener\">{esc(shown)}</a>" if url else "")
            + "</div>")


def asking(board):
    return [item for item in board["decisions"] if not item.get("optional")]


def decisions_note(board, working=(), now=None):
    own = asking(board)
    found = own + list(working)
    optional = len(board["decisions"]) - len(own)
    aside = (f" {optional} more are optional (their default is in use)." if optional else "")
    if not found:
        return (f" Open decisions on the board: 0.{aside} When the user answers one, set \"resolved\": true on it."
                if optional else "")
    old = [item for item in own if item.get("since") and days_since(item["since"], now) >= DECISION_DAYS]
    undated = [item for item in own if not item.get("since")]
    names = "; ".join((item.get("title") or item["ask"])[:60] for item in found[:DECISIONS_NAMED])
    more = f"; +{len(found) - DECISIONS_NAMED}" if len(found) > DECISIONS_NAMED else ""
    note = (f" Open decisions on the board: {len(found)} ({names}{more}). When the user answers one, in chat too, "
            "set \"resolved\": true on it and keep their words in its default or history. "
            "A report that asks nothing is not a decision: put it in a task note. "
            "Give a new decision \"asked\": \"YYYY-MM-DD\", and \"optional\": true when its default is already in use "
            "and no work waits for the answer; only the others are counted as waiting." + aside)
    if working:
        note += (f" {len(working)} of them are lines under \"Waiting for the user\" in WORKING.md: "
                 "start a settled line with \"Decided\".")
    if old:
        note += f" Waiting {DECISION_DAYS} days or more: {len(old)}; check each is still open."
    if undated:
        note += f" Without an asked date: {len(undated)}."
    return note


def stale_tasks(board, now=None):
    return [(task["id"], days_since(task["since"], now)) for task in board["tasks"]
            if task["status"] == "doing" and task.get("since") and days_since(task["since"], now) >= STALE_DAYS]


def counts(board):
    result = {status: 0 for status in STATUSES}
    for task in board["tasks"]:
        result[task["status"]] += 1
    total = len(board["tasks"])
    return result, total, 100 * result["done"] // total


def page(title, body, refresh, lang="en"):
    return (f"<!doctype html><html lang=\"{lang}\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{html.escape(title)}</title><style>{STYLE}</style></head>"
            f"<body data-refresh=\"{int(refresh)}\" data-stale=\"{STALE_DAYS}\"><main>{body}</main><script>{SCRIPT}</script></body></html>")


def viewer(words):
    esc = html.escape
    return (f"<dialog class=\"viewer\" aria-label=\"{esc(words['picture'])}\"><div class=\"frame\"><img alt=\"\">"
            f"<span class=\"tag one\" hidden>{esc(words['nowTag'])}</span><span class=\"tag two\" hidden>{esc(words['draftTag'])}</span></div><div class=\"bar2\">"
            f"<button class=\"prev\" type=\"button\">{esc(words['prev'])}</button><span class=\"name\"></span>"
            f"<button class=\"next\" type=\"button\">{esc(words['nextpic'])}</button>"
            f"<button class=\"close\" type=\"button\">{esc(words['close'])}</button></div></dialog>")


def fill(status):
    return f"var(--{status})"


def bar(tally, total, percent, words):
    parts = "".join(f"<span style=\"flex:{tally[status]};background:{fill(status)}\" "
                    f"title=\"{html.escape(words[status])} {tally[status]}\"></span>"
                    for status in BAR_ORDER if tally[status])
    label = ", ".join(f"{words[status]} {tally[status]}" for status in BAR_ORDER if tally[status])
    return (f"<div class=\"bar\" role=\"progressbar\" aria-valuemin=\"0\" aria-valuemax=\"100\" "
            f"aria-valuenow=\"{percent}\" aria-label=\"{html.escape(label)}\">{parts}</div>")


def legend(tally, words):
    return "<div class=\"legend\">" + "".join(
        f"<span><i style=\"background:{fill(status)}\"></i>{MARKS[status]} {html.escape(words[status])} "
        f"{tally[status]}</span>" for status in BAR_ORDER if tally[status]) + "</div>"


def fresh(at, words):
    return (f"<span class=\"chip\" data-at=\"{int(at)}\" data-stale=\"{STALE_HOURS * 3600000}\" "
            f"data-label=\"{html.escape(words['updated'])}\">{html.escape(words['updated'])}</span>")


def signals(decisions, blocked, words, link=""):
    found = []
    if decisions:
        found.append(f"<a class=\"chip warn\" href=\"{link}#decisions\">{html.escape(words['need'])} {decisions}</a>")
    if blocked:
        found.append(f"<span class=\"chip bad\">{MARKS['blocked']} {html.escape(words['blocked'])} {blocked}</span>")
    return found


def ready(task, states):
    return all(states.get(name) == "done" for name in task["after"])


def recent(root):
    folder = Path(root) / ".harness" / "records"
    found = []
    try:
        files = sorted(folder.glob("*.md"), key=lambda path: (path.name[:10], path.stat().st_mtime), reverse=True)[:RECORDS]
    except OSError:
        return found
    for path in files:
        try:
            head = re.search(r'^title:[ \t]*"?(.*?)"?[ \t]*$', path.read_text(encoding="utf-8")[:4000], re.M)
        except (OSError, UnicodeError):
            continue
        found.append((path.name[:10], head.group(1) if head and head.group(1) else path.stem))
    return found


def runner_stalled(root, source):
    if os.name == "nt":
        return None
    try:
        git_dir = subprocess.run(["git", "-C", str(root), "rev-parse", "--absolute-git-dir"], capture_output=True,
                                 text=True, timeout=5, check=True).stdout.strip()
        marker = json.loads((Path(git_dir) / "run_queue.doing").read_text(encoding="utf-8"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not isinstance(marker, dict) or not isinstance(marker.get("pid"), int):
        return None
    if not source or marker.get("board") != source:
        return None
    try:
        os.kill(marker["pid"], 0)
    except ProcessLookupError:
        return marker.get("task")
    except OSError:
        return None
    return None


def focus(board):
    states = {task["id"]: task["status"] for task in board["tasks"]}
    doing = [task for task in board["tasks"] if task["status"] == "doing"]
    upcoming = [task for task in board["tasks"] if task["status"] == "todo" and ready(task, states)]
    waiting = [task for task in board["tasks"] if task["status"] == "todo" and not ready(task, states)]
    return states, doing, upcoming, waiting


def render(board, root, stamp, refresh=5, at=0, tabs=None):
    words = LABELS[board["lang"]]
    esc = html.escape
    tally, total, percent = counts(board)
    states, doing, upcoming, waiting = focus(board)

    def line(task, note="", spin=""):
        return (f"<li>{spin}<span class=\"id\">{esc(task['id'])}</span>{esc(task['title'])}"
                f"<span class=\"owner\">{esc(task['owner'])}</span>{note}</li>")

    def held(task):
        before = ", ".join(name for name in task["after"] if states.get(name) != "done")
        return line(task, f"<div class=\"sub\">{esc(before)} {esc(words['after'])}</div>")

    stalled = runner_stalled(root, board.get("source"))

    def running(task):
        if task["id"] == stalled:
            return line(task, f"<span class=\"chip bad\">{esc(words['stalled'])}</span>")
        old = bool(task.get("since")) and days_since(task["since"]) >= STALE_DAYS
        return line(task, age_mark(task.get("since", 0), words),
                    spin="" if old else "<span class=\"spin\" aria-hidden=\"true\"></span>")

    marks = signals(len(asking(board)), tally["blocked"], words) or [
        f"<span class=\"chip good\">{MARKS['done']} {esc(words['ok'])}</span>"]
    if board.get("stage") == "hold":
        marks = [f"<span class=\"chip\">{icon('pause')} {esc(words['hold'])}</span>"] + marks
    shipped = release_line(board.get("release", {}), words) if board.get("stage") == "released" else ""
    if board.get("stage") == "released" and not shipped:
        marks = [f"<span class=\"chip good\">{icon('ship')} {esc(words['released'])}</span>"] + marks
    head = (f"<header><h1>{esc(board['title'])}</h1>{''.join(marks)}<span class=\"spacer\"></span>"
            f"{fresh(at, words)}<a class=\"meta\" href=\"index.html\">{esc(words['all'])}</a>"
            + (f"<div class=\"wide\">{shipped}</div>" if shipped else "")
            + f"<div class=\"meta wide\">{esc(str(root))} · {esc(stamp)}</div>"
            + (f"<div class=\"wide\">{project_tabs('board', tabs[0], words, tabs[1], tabs[2])}</div>"
               if tabs and (tabs[1] or tabs[2]) else "") + "</header>")
    now = (f"<div class=\"card\"><h2>{esc(words['now'])}</h2><ul>"
           + ("".join(running(task) for task in doing) or f"<li class=\"quiet\">{esc(words['idle'])}</li>") + "</ul></div>")
    upcoming_html = "".join(line(task) for task in upcoming[:3]) or "".join(held(task) for task in waiting[:2])
    nxt = (f"<div class=\"card\"><h2>{esc(words['next'])}</h2><ul>"
           + (upcoming_html or f"<li class=\"quiet\">{esc(words['clear'])}</li>") + "</ul></div>")
    progress = (f"<div class=\"card\"><h2>{esc(words['progress'])}</h2><div class=\"big\">{percent}%</div>"
                f"<div class=\"sub\">{tally['done']} {esc(words['of'])} {total} {esc(words['tasks'])}</div>"
                f"{bar(tally, total, percent, words)}{legend(tally, words)}</div>")
    body = head + f"<div class=\"top\">{now}{nxt}{progress}</div>"

    asks = []
    aside = []
    for number, item in enumerate(sorted(board["decisions"], key=lambda item: bool(item.get("optional"))), 1):
        extra = (f"<p class=\"fallback\"><b>{esc(words['default'])}</b> {esc(item['default'])}</p>" if item["default"] else "")
        fine = " · ".join(esc(part) for part in (item.get("detail"), item["look"]) if part)
        fine = f"<p class=\"detail\">{esc(words['detail'])}: {fine}</p>" if fine else ""
        if item.get("listen"):
            extra += (f"<p class=\"listen-link\"><a class=\"chip good\" href=\"{esc(item['listen'])}\" target=\"_blank\" rel=\"noopener\">"
                      f"▶ {esc(item.get('sounds_label') or words['listen'])}</a> "
                      f"<span class=\"quiet\">{esc(words['listenAll'].format(n=len(item['media'])))}</span></p>")
        elif item.get("media_skipped"):
            extra += f"<p class=\"listen-link\"><span class=\"chip warn\">{esc(words['skipped'].format(n=item['media_skipped']))}</span></p>"
        thumbs = "".join(
            f"<figure class=\"shot\"><button class=\"{esc(' '.join(['thumb'] + ([pic['layout']] if pic.get('layout') else [])))}\" type=\"button\" data-full=\"{esc(pic['src'])}\" "
            f"data-layout=\"{esc(pic.get('layout') or '')}\" "
            f"data-name=\"{esc(pic.get('caption') or pic['name'])}\" aria-label=\"{esc(words['picture'])}: "
            f"{esc(pic.get('caption') or pic['name'])}\"><img src=\"{esc(pic['src'])}\" alt=\"\" loading=\"lazy\">"
            + (f"<span class=\"tag one\">{esc(words['nowTag'])}</span><span class=\"tag two\">{esc(words['draftTag'])}</span>"
               if pic.get("layout") else "") + "</button>"
            f"<figcaption>{esc(pic.get('caption') or Path(pic['name']).name)}</figcaption></figure>"
            for pic in item.get("pictures", []))
        sections = list(dict.fromkeys(pic.get("section") for pic in item.get("pictures", []) if pic.get("section")))
        story = "".join(f"<p class=\"story\"><b>{esc(words['about'])}</b> {esc(text)}</p>" for text in sections)
        thumbs = f"{story}<div class=\"thumbs\">{thumbs}</div>" if thumbs else ""
        reason = ""
        if item.get("why"):
            reason = ("<div class=\"why\"><b>" + esc(words['why']) + "</b>" + "".join(f"<p>{esc(line)}</p>" for line in item["why"].split("\n") if line.strip()) + "</div>")
        if item.get("steps"):
            reason += ("<div class=\"path\"><b>" + esc(words['path']) + "</b><ol>" + "".join(
                f"<li><span class=\"when\">{esc(step['date'])}</span><span>{esc(step['text'])}</span></li>" for step in item["steps"]) + "</ol></div>")
        if item.get("sources"):
            reason += "<p class=\"src\">" + esc(words['sources']) + ": " + ", ".join(f"<code>{esc(source)}</code>" for source in item["sources"]) + "</p>"
        past = item.get("evidence") or {}
        steps = "".join(
            f"<li><span class=\"when\">{esc(words['earlierDraft'])}</span>"
            + (f"<button class=\"thumb mini\" type=\"button\" data-full=\"{esc(entry['thumb']['src'])}\" data-name=\"{esc(entry['text'] or entry['name'])}\" data-layout=\"{esc(entry['thumb'].get('layout') or '')}\"><img src=\"{esc(entry['thumb']['src'])}\" alt=\"\"></button>" if entry.get("thumb") else "")
            + f"<span>{esc(entry['text'] or entry['name'])}</span></li>" for entry in past.get("earlier", []))
        steps += "".join(f"<li><span class=\"when\">{esc(commit['date'][5:])}</span><span class=\"id\">{esc(commit['hash'])}</span>"
                         f"<span>{esc(commit['subject'])}</span></li>" for commit in past.get("commits", []))
        if steps:
            thumbs += (f"<details class=\"history\" id=\"history-{number}\"><summary>{esc(words['history'])}</summary>"
                       f"<ol>{steps}</ol></details>")
        thumbs = reason + thumbs
        waited = "" if item.get("optional") else age_mark(item.get("since", 0), words, limit=DECISION_DAYS, label="waited")
        head = (f"<b>{esc(item['title'])}{waited}</b><p class=\"plain\">{esc(item['ask'])}</p>" if item.get("title")
                else f"<b>{esc(item['ask'])}{waited}</b>")
        (aside if item.get("optional") else asks).append(
            f"<div class=\"decision\"><span class=\"n\">{number}</span>{head}"
            f"<div class=\"more\">{extra}</div>{thumbs}{fine}</div>")
    count = f"<span class=\"chip warn\">{len(asks)}</span>" if asks else ""
    if any(item.get("pictures") for item in board["decisions"]):
        body += viewer(words)
    body += (f"<section id=\"decisions\"><h2>{esc(words['decisions'])} {count}</h2>"
             + (f"<div class=\"decisions\">{''.join(asks)}</div>" if asks else f"<p class=\"quiet\">{esc(words['none'])}</p>")
             + (f"<details class=\"fold aside\" id=\"optional\"><summary>{esc(words['optional'])} {len(aside)}</summary>"
                f"<div class=\"decisions\">{''.join(aside)}</div></details>" if aside else "")
             + "</section>")

    owners = sorted({task["owner"] for task in board["tasks"] if task["owner"] and task["status"] != "done"})
    filters = ""
    if len(owners) > 1:
        filters = (f"<div class=\"filters\"><button data-owner=\"*\" aria-pressed=\"true\">{esc(words['everyone'])}</button>"
                   + "".join(f"<button data-owner=\"{esc(name)}\" aria-pressed=\"false\">{esc(name)}</button>"
                             for name in owners) + "</div>")

    def row(number, task):
        status = task["status"]
        before = [name for name in task["after"] if states.get(name) != "done"]
        after = (f" <span class=\"after\">{esc(', '.join(before))} {esc(words['after'])}</span>"
                 if before and status != "done" else "")
        note = (f"<details id=\"note-{esc(task['id'])}\"><summary>{esc(task['note'])}</summary>{esc(task['note'])}</details>"
                if task["note"] else "")
        return (f"<div class=\"row {status}\" data-owner=\"{esc(task['owner'])}\"><span class=\"mark {status}\" "
                f"aria-label=\"{esc(words[status])}\">{MARKS[status]}</span><span class=\"id\">{esc(task['id'])}</span>"
                f"<span class=\"title\">{esc(task['title'])}{after}</span><span class=\"owner\">{esc(task['owner'])}</span>"
                f"{note}</div>")

    numbered = list(enumerate(board["tasks"]))
    groups = ""
    for status in ("doing", "blocked", "parked", "todo"):
        rows = [row(number, task) for number, task in numbered if task["status"] == status]
        if rows:
            groups += (f"<div class=\"group\"><h2><span class=\"mark {status}\">{MARKS[status]}</span>"
                       f"{esc(words[status])} <span class=\"chip\">{len(rows)}</span></h2>"
                       f"<div class=\"rows\">{''.join(rows)}</div></div>")
    finished = [row(number, task) for number, task in numbered if task["status"] == "done"]
    if finished:
        groups += (f"<details class=\"fold\" id=\"done\"><summary>{MARKS['done']} {esc(words['done'])} "
                   f"{len(finished)}</summary><div class=\"rows\">{''.join(finished)}</div></details>")
    body += f"<section><h2>{esc(words['list'])}</h2>{filters}{groups}</section>"

    written = recent(root)
    if written:
        body += (f"<section><h2>{esc(words['records'])}</h2><ul class=\"records\">"
                 + "".join(f"<li><span class=\"id\">{esc(day)}</span>{esc(title)}</li>" for day, title in written)
                 + "</ul></section>")
    return page(board["title"], body, refresh, board["lang"])


DRAFTS = Path(".harness") / "drafts.json"
DRAFT_IMAGES = 24
DRAFT_SKIP = {"node_modules", "Library", ".git", "drafts-assets"}
DRAFT_STYLE = """
.drafts{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.drafts figure{margin:0;background:var(--surface);box-shadow:inset 0 0 0 1px var(--ring);border-radius:8px;padding:6px}
.drafts img{width:100%;height:120px;object-fit:contain;background:var(--raised);border-radius:4px}
.drafts figcaption{font-size:11px;color:var(--ink2);margin-top:4px;word-break:break-all}
details.draft{margin:8px 0}details.draft>summary{cursor:pointer;font-weight:600;padding:4px 0}
details.draft>summary span{color:var(--muted);font-weight:400;margin-left:6px}
.chosen{border:2px solid var(--accent);border-radius:10px;padding:10px}
"""


def draft_config(root):
    path = Path(root) / DRAFTS
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    folders = data.get("folders") if isinstance(data, dict) else None
    chosen = data.get("chosen", []) if isinstance(data, dict) else None
    if not (isinstance(folders, list) and isinstance(chosen, list)
            and all(isinstance(item, str) for item in folders + chosen)):
        raise ValueError("drafts.json needs \"folders\" and \"chosen\" as lists of paths")
    return folders, chosen


def draft_key(root, item):
    base = Path(root).resolve()
    given = Path(item) if Path(item).is_absolute() else base / item
    try:
        return given.resolve().relative_to(base).as_posix()
    except (OSError, ValueError, RuntimeError):
        return None


def draft_folders(root, folders):
    base = Path(root).resolve()
    found = []
    for rel in folders:
        try:
            top = (base / rel).resolve()
            top.relative_to(base)
        except (OSError, ValueError, RuntimeError):
            continue
        if not top.is_dir():
            continue
        for current, names, files in os.walk(top):
            names[:] = sorted(name for name in names if name not in DRAFT_SKIP)
            if any(Path(name).suffix.lower() in PICTURE_KINDS for name in files):
                rel = Path(current).relative_to(base).as_posix()
                if rel not in found:
                    found.append(rel)
    return found


def draft_block(root, folder, rel, opened, words):
    base = Path(root).resolve()
    target = base / rel
    names = sorted(name for name in os.listdir(target)
                   if Path(name).suffix.lower() in PICTURE_KINDS and (target / name).is_file())
    cells = []
    for name in names[:DRAFT_IMAGES]:
        source = target / name
        try:
            info = source.stat()
            if info.st_size > PICTURE_BYTES:
                continue
            copied = keep_copy(source, base, folder / "drafts-assets")
        except OSError:
            continue
        cells.append(f"<figure><a href=\"drafts-assets/{copied.name}\" target=\"_blank\">"
                     f"<img src=\"drafts-assets/{copied.name}\" loading=\"lazy\" alt=\"\"></a>"
                     f"<figcaption>{html.escape(name)}</figcaption></figure>")
    rest = len(names) - DRAFT_IMAGES
    more = f"<p class=\"meta\">+{rest}</p>" if rest > 0 else ""
    attr = " open" if opened else ""
    return (f"<details class=\"draft\"{attr}><summary>{html.escape(rel)}<span>{len(names)}</span></summary>"
            f"<div class=\"drafts\">{''.join(cells)}</div>{more}</details>")


def base_of(root):
    return Path(root).resolve()


def drafts_page(root, folder, lang, shots=0):
    config = draft_config(root)
    if config is None:
        return None
    folders, chosen = config
    words = LABELS[lang]
    esc = html.escape
    found = draft_folders(root, folders)
    picks = []
    for item in chosen:
        key = draft_key(root, item)
        if key and key not in picks and (base_of(root) / key).is_dir():
            picks.append(key)
    rest = [rel for rel in found if rel not in picks]
    top = "".join(draft_block(root, folder, rel, True, words) for rel in picks) or f"<p class=\"quiet\">{esc(words['nochosen'])}</p>"
    bottom = "".join(draft_block(root, folder, rel, False, words) for rel in rest)
    body = (f"<header><h1>{esc(Path(root).name)}</h1><span class=\"spacer\"></span>"
            f"<a class=\"meta\" href=\"index.html\">{esc(words['all'])}</a>"
            f"<div class=\"wide\">{project_tabs('drafts', slug(root), words, shots, True)}</div></header>"
            f"<div class=\"card chosen\"><h2>{esc(words['chosen'])}</h2>{top}</div>"
            f"<div class=\"card\"><h2>{esc(words['archived'])} ({len(rest)})</h2>{bottom}</div>")
    return page(f"{Path(root).name} {words['drafts']}", body, 0, lang).replace("</style>", DRAFT_STYLE + "</style>", 1)


def drafts_content(root, folder, lang, name, shots=0):
    try:
        return drafts_page(root, folder, lang, shots)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, RuntimeError) as problem:
        return page(f"{name} drafts", f"<p class=\"quiet\">{html.escape(str(problem)[:300] or type(problem).__name__)}</p>", 0, lang)


SHOTS = Path(".harness") / "shots"
RESULT_CARDS = 90
RESULT_PICTURES = 4
RESULT_RECORDS = 600
RESULT_SECONDS = 3.0
RECORD_BYTES = 256 * 1024
RESULT_STEP = 20
RESULT_STYLE = """
.rbar{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin:0 0 18px}
.rbar .sum{display:flex;gap:14px;color:var(--ink2);font-size:13px;font-variant-numeric:tabular-nums}
.rbar .sum span,.rbar label{display:inline-flex;align-items:center;gap:6px}.rbar label{color:var(--muted)}
.rbar select,.rbar input{font:inherit;font-size:13px;color:var(--ink);background:var(--surface);border:0;border-radius:8px;
box-shadow:inset 0 0 0 1px var(--ring);padding:6px 10px;min-height:34px}.rbar input{width:200px;max-width:100%}
.gallery{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 24px}.rcard{min-width:0}
.stage{position:relative;background:var(--raised);border-radius:12px;box-shadow:inset 0 0 0 1px var(--ring);overflow:hidden}
.stage .top{position:absolute;left:14px;right:14px;top:10px;display:flex;justify-content:space-between;align-items:center;
pointer-events:none;font-size:12px;color:var(--ink2)}.stage .top .n{display:inline-flex;align-items:center;gap:4px;font-variant-numeric:tabular-nums}
.stage .thumbs{display:flex;flex-wrap:nowrap;gap:12px;align-items:center;overflow-x:auto;padding:42px 18px 18px;margin:0;min-height:350px;scroll-snap-type:x proximity}
.stage .thumb{flex:0 0 auto;scroll-snap-align:center}.stage .thumb:first-child{margin-left:auto}.stage .thumb:last-child{margin-right:auto}
.stage .thumb img{width:auto;height:auto;max-height:290px;max-width:440px}.stage .thumb img.vec{height:290px;object-fit:contain}
.rcard .t{padding:10px 2px 0}.rcard .t b{display:block;font-weight:600}
.rcard .t .meta{display:flex;gap:8px;align-items:center;margin-top:2px;font-variant-numeric:tabular-nums}
.rcard .latest{margin-left:auto;color:var(--accent);display:inline-flex;gap:4px;align-items:center}
.rmore{display:block;margin:28px auto 0;font:inherit;font-size:13px;color:var(--ink);background:var(--surface);border:0;border-radius:8px;
box-shadow:inset 0 0 0 1px var(--ring);padding:8px 20px;cursor:pointer}.rmore[hidden]{display:none}
@media (max-width:760px){.gallery{grid-template-columns:1fr}.stage .thumbs{min-height:320px}.stage .thumb img.vec{height:260px}.stage .thumb img{max-height:260px;max-width:280px}}
"""
RESULT_SCRIPT = """
(() => {
const cards = [...document.querySelectorAll('.rcard')], month = document.querySelector('#rmonth'), find = document.querySelector('#rfind');
const more = document.querySelector('.rmore'), none = document.querySelector('.rnone');
if (!month || !find || !more || !none) return;
const step = Number(more.dataset.step) || 20; let shown = step;
const draw = () => { const m = month.value, q = find.value.trim().toLowerCase(); let hit = 0;
  cards.forEach((c) => { const ok = (!m || c.dataset.month === m) && (!q || c.dataset.text.includes(q)); if (ok) hit += 1; c.hidden = !ok || hit > shown; });
  more.hidden = hit <= shown; none.hidden = hit > 0; };
month.addEventListener('change', () => { shown = step; draw(); }); find.addEventListener('input', () => { shown = step; draw(); });
more.addEventListener('click', () => { shown += step; draw(); }); draw();
})();
"""
RECORD_HEAD = re.compile(r'^(title|task):[ \t]*"?(.*?)"?[ \t]*$', re.M)


def is_unity(root):
    base = Path(root)
    mark = Path("ProjectSettings") / "ProjectVersion.txt"
    try:
        return (base / mark).is_file() or any((child / mark).is_file() for child in base.iterdir() if child.is_dir())
    except OSError:
        return False


def result_cards(root, board):
    base = Path(root).resolve()
    titles = {task["id"]: task["title"] for task in board["tasks"]}
    cards, used, by_task = [], set(), {}
    folder = base / SHOTS
    try:
        groups = sorted(child for child in folder.iterdir() if child.is_dir() and not child.is_symlink() and ID.fullmatch(child.name))
    except OSError:
        groups = []
    for group in groups:
        try:
            files = [path for path in sorted(group.iterdir(), key=lambda path: natural(path.name))
                     if path.suffix.lower() in PICTURE_KINDS and path.is_file() and not path.is_symlink()]
            newest = max((path.stat().st_mtime for path in files), default=0)
        except OSError:
            continue
        if not files:
            continue
        used.update(files)
        card = {"day": datetime.fromtimestamp(newest).strftime("%Y-%m-%d"), "at": newest, "task": group.name,
                "title": titles.get(group.name, ""), "files": files}
        by_task[group.name] = card
        cards.append(card)
    try:
        records = sorted((base / ".harness" / "records").glob("*.md"), key=lambda path: path.name, reverse=True)[:RESULT_RECORDS]
    except OSError:
        records = []
    deadline = time.monotonic() + RESULT_SECONDS
    for order, path in enumerate(records):
        if time.monotonic() > deadline:
            break
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                body = handle.read(RECORD_BYTES)
        except OSError:
            continue
        head = dict(RECORD_HEAD.findall(body[:4000]))
        files = []
        for found in PATH_WORD.finditer(body):
            word = (found.group(1) or found.group(2)).strip().rstrip(".:")
            if not word.lower().endswith(PICTURE_KINDS):
                continue
            try:
                target = (base / word).resolve()
                target.relative_to(base)
                if target.is_file() and target not in used and target not in files:
                    files.append(target)
            except (OSError, ValueError, RuntimeError):
                continue
        if not files:
            continue
        task = head.get("task", "") if ID.fullmatch(head.get("task", "")) else ""
        known = by_task.get(task) if task else None
        if known:
            known["files"] += [target for target in files if target not in known["files"]]
            known["day"] = max(known["day"], path.name[:10])
            continue
        card = {"day": path.name[:10], "at": -order, "task": task, "title": titles.get(task) or head.get("title") or path.stem,
                "files": files}
        if task:
            by_task[task] = card
        cards.append(card)
    for card in cards:
        card["count"] = len(card["files"])
        card["files"] = card["files"][:RESULT_PICTURES]
    cards.sort(key=lambda card: (card["day"], card["at"]), reverse=True)
    return cards[:RESULT_CARDS]


def project_tabs(current, name, words, shots, drafts):
    shown = [("board", f"{name}.html", words["board"], True),
             ("results", f"{name}-results.html", f"{words['results']} {shots}" if shots else words["results"], shots > 0),
             ("drafts", f"{name}-drafts.html", words["drafts"], drafts)]
    return "<nav class=\"site\">" + "".join(
        f"<a href=\"{html.escape(link)}\"{' aria-current=\"page\"' if key == current else ''}>{html.escape(label)}</a>"
        for key, link, label, on in shown if on or key == current) + "</nav>"


def results_page(root, folder, board, name, drafts):
    words = LABELS[board["lang"]]
    esc = html.escape
    base = Path(root).resolve()
    blocks, months, shown, total = "", [], 0, 0
    for card in result_cards(root, board):
        pics, count = "", 0
        for path in card["files"]:
            try:
                if path.stat().st_size > PICTURE_BYTES:
                    continue
                copied = keep_copy(path, base, Path(folder) / "assets")
            except OSError:
                continue
            pics += (f"<button class=\"thumb\" type=\"button\" data-full=\"assets/{copied.name}\" data-name=\"{esc(card['title'])}\">"
                     f"<img{' class=\"vec\"' if path.suffix.lower() == '.svg' else ''} src=\"assets/{copied.name}\" loading=\"lazy\" "
                     f"alt=\"{esc(path.name)}\"></button>")
            count += 1
        if not pics:
            continue
        month = card["day"][:7]
        if month not in months:
            months.append(month)
        mark = f"<span class=\"id\">{esc(card['task'])}</span>" if card["task"] else "<span></span>"
        latest = "" if shown else f"<span class=\"latest\">{icon('clock')}{esc(words['latest'])}</span>"
        blocks += (f"<article class=\"rcard\" data-month=\"{esc(month)}\" data-text=\"{esc((card['task'] + ' ' + card['title']).lower())}\">"
                   f"<div class=\"stage\"><div class=\"top\">{mark}<span class=\"n\">{icon('image', words['picture'])}{max(card['count'], count)}</span></div>"
                   f"<div class=\"thumbs\">{pics}</div></div><div class=\"t\"><b>{esc(card['title'])}</b>"
                   f"<div class=\"meta\"><span>{esc(card['day'])}</span>{latest}</div></div></article>")
        shown += 1
        total += max(card['count'], count)
    if not shown:
        return None, 0
    options = "".join(f"<option value=\"{esc(month)}\">{esc(month.replace('-', '.'))}</option>" for month in sorted(months, reverse=True))
    tools = (f"<div class=\"rbar\"><div class=\"sum\"><span>{icon('check', words['tasks'])}{shown}</span>"
             f"<span>{icon('image', words['picture'])}{total}</span></div><span class=\"spacer\"></span>"
             f"<label>{icon('calendar')}<select id=\"rmonth\" aria-label=\"{esc(words['allTime'])}\">"
             f"<option value=\"\">{esc(words['allTime'])}</option>{options}</select></label>"
             f"<label>{icon('search')}<input id=\"rfind\" type=\"search\" placeholder=\"{esc(words['find'])}\" "
             f"aria-label=\"{esc(words['find'])}\"></label></div>")
    body = (f"<header><h1>{esc(board['title'])}</h1><span class=\"spacer\"></span>"
            f"<a class=\"meta\" href=\"index.html\">{esc(words['all'])}</a>"
            f"<div class=\"wide\">{project_tabs('results', name, words, shown, drafts)}</div></header>{tools}"
            f"<div class=\"gallery\">{blocks}</div><p class=\"quiet rnone\" hidden>{esc(words['noMatch'])}</p>"
            f"<button class=\"rmore\" type=\"button\" data-step=\"{RESULT_STEP}\" hidden>{esc(words['showMore'])}</button>{viewer(words)}")
    content = page(f"{board['title']} · {words['results']}", body, 0, board["lang"]).replace("</style>", RESULT_STYLE + "</style>", 1)
    content = content.replace("</body>", f"<script>{RESULT_SCRIPT}</script></body>", 1)
    content.encode("utf-8")
    return content, shown


def results_content(root, folder, board, name, drafts):
    try:
        return results_page(root, folder, board, name, drafts)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, RuntimeError):
        return None, 0


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save_shot(board_path, task, files):
    board_path = Path(os.path.abspath(board_path))
    root = board_path.parent.parent if board_path.parent.name == BOARD.parent.name else board_path.parent
    if task not in {item["id"] for item in load(board_path)["tasks"]}:
        raise ValueError(f"no task {task} on the board")
    sources = [Path(os.path.abspath(name)) for name in files]
    for source in sources:
        if source.suffix.lower() not in PICTURE_KINDS or not source.is_file():
            raise ValueError(f"not a picture file: {source}")
        if source.stat().st_size > PICTURE_BYTES:
            raise ValueError(f"picture is larger than {PICTURE_BYTES // (1024 * 1024)} MB: {source}")
    target = root / SHOTS / task
    target.mkdir(parents=True, exist_ok=True)
    if target.resolve() != root.resolve() / SHOTS / task:
        raise ValueError(f"{(SHOTS / task).as_posix()} leads outside the project")
    saved = []
    for source in sources:
        digest = file_digest(source)
        place, number = target / source.name, 1
        while place.is_symlink() or (place.exists() and file_digest(place) != digest):
            number += 1
            place = target / f"{source.stem}-{number}{source.suffix}"
        if not place.exists():
            with tempfile.NamedTemporaryFile("wb", dir=target, prefix=".incoming-", delete=False) as handle:
                temporary = Path(handle.name)
            try:
                shutil.copyfile(source, temporary)
                temporary.replace(place)
            finally:
                temporary.unlink(missing_ok=True)
        saved.append(place)
    try:
        common = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-common-dir"], capture_output=True, text=True,
                                timeout=5, check=True).stdout.strip()
        ignored = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", str(target / "probe")], capture_output=True,
                                 timeout=5).returncode == 0
        if common and not ignored:
            exclude = (root / common if not Path(common).is_absolute() else Path(common)) / "info" / "exclude"
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with open(exclude, "a", encoding="utf-8") as handle:
                handle.write(f"\n{SHOTS.as_posix()}/\n")
    except (OSError, subprocess.SubprocessError):
        pass
    return saved


CANDIDATES = "candidates.json"
CANDIDATE_ROWS = 50
CHECKS = "checks.json"
CHECK_ROWS = 10
CHECK_KO = {
    "talk-unsaved": ("요약 전에 대화 메모가 저장되지 않은 세션: {names}.", "원인은 ~/.cache/engineering-workflow/hook-log/talk_save.jsonl에서 볼 수 있어요."),
    "talk-runs": ("대화 저장 훅이 최근에 저장하지 못했어요: {names}.", "~/.cache/engineering-workflow/hook-log/talk_save.jsonl을 보세요."),
    "registry-apps": (".harness가 있는데 등록부에 없어서 기록이 검색되지 않는 프로젝트: {names}.",
                      "~/.config/engineering-workflow/registry.json의 apps에 넣고 registry.py sync를 돌리세요."),
    "sync-repeats": ("그래프 동기화가 많은 파일을 계속 다시 쓰고 있어요.", "버전이 다른 세션이 서로 덮어쓰는 것일 수 있어요. 오래된 세션을 재시작하세요."),
    "plugin-pins": ("옛 버전 Engineering Workflow에 고정된 프로젝트: {names}.",
                    "그 프로젝트에서: claude plugin update engineering-workflow@engineering-workflow --scope project"),
    "check-failed": ("점검 하나가 오류로 멈췄어요: {names}.", ""),
}
CHECK_SAVED_KO = " 지금 {saved}개를 저장했어요."


def candidate_text(value, limit):
    kept = "".join(char for char in value if char.isprintable() or char == " ")
    return kept.encode("utf-8", "replace").decode("utf-8").strip()[:limit]


def token_page(folder, lang):
    try:
        import token_cost
        return token_cost.render(folder, lang)
    except Exception:
        return False


def check_rows(folder):
    try:
        data = json.loads((Path(folder) / CHECKS).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return []
    rows = []
    for item in data.get("findings", []) if isinstance(data, dict) and isinstance(data.get("findings"), list) else []:
        if len(rows) >= CHECK_ROWS:
            break
        if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
            fix = item.get("fix") if isinstance(item.get("fix"), str) else ""
            row = {"text": candidate_text(item["text"], 400), "fix": candidate_text(fix, 300),
                   "at": data["at"] * 1000 if type(data.get("at")) is int else 0}
            known = CHECK_KO.get(item.get("key")) if isinstance(item.get("key"), str) else None
            names = candidate_text(item["names"], 300) if isinstance(item.get("names"), str) else ""
            if known and (names or "{names}" not in known[0]):
                row["ko"] = known[0].replace("{names}", names)
                if type(item.get("saved")) is int and item["saved"] > 0:
                    row["ko"] += CHECK_SAVED_KO.replace("{saved}", str(item["saved"]))
                row["ko_fix"] = known[1]
            rows.append(row)
    return rows


def candidate_rows(folder):
    try:
        listed = json.loads((Path(folder) / CANDIDATES).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return []
    base = Path(os.path.realpath(folder))
    rows = []
    for item in listed if isinstance(listed, list) else []:
        if len(rows) >= CANDIDATE_ROWS:
            break
        if not isinstance(item, dict) or not all(isinstance(item.get(key, ""), str) for key in ("title", "note", "status", "page")):
            continue
        title, link = candidate_text(item.get("title", ""), 120), item.get("page", "").strip()
        if not title:
            continue
        href = ""
        parts = link.split("/")
        if (link and link == candidate_text(link, 1000) and "\\" not in link
                and all(part and part not in (".", "..") for part in parts)):
            try:
                target = Path(os.path.realpath(base.joinpath(*parts)))
                if target.is_file() and base in target.parents:
                    href = "/".join(urllib.parse.quote(part, safe="") for part in parts)
            except (OSError, ValueError):
                href = ""
        rows.append({"title": title, "note": candidate_text(item.get("note", ""), 300),
                     "status": candidate_text(item.get("status", ""), 40), "href": href})
    return rows


def site_tabs(current, words, registry=True, tokens=True):
    shown = [("boards", "index.html", words["all"], True), ("registry", "registry.html", words["registry"], registry),
             ("tokens", "tokens.html", words["tokens"], tokens)]
    return "<nav class=\"site\">" + "".join(
        f"<a href=\"{link}\"{' aria-current=\"page\"' if key == current else ''}>{html.escape(label)}</a>"
        for key, link, label, on in shown if on or key == current) + "</nav>"


def overview(entries, lang, refresh=5, registry=False, candidates=(), checks=(), tokens=False, now=None):
    words = LABELS[lang]
    esc = html.escape
    now = int(time.time() * 1000) if now is None else now

    def order(entry):
        return (not entry.get("error"), -(entry["decisions"] + entry.get("blocked", 0)), -entry["doing"],
                entry["title"].casefold())

    def old(entry):
        return sum(1 for value in entry.get("since", []) if value and days_since(value, now) >= STALE_DAYS)

    def chips(entry):
        if isinstance(entry.get("error"), str) and entry["error"]:
            return (f"<span class=\"chip bad\" title=\"{esc(entry['error'])}\">{MARKS['blocked']} {esc(words['broken'])}</span>"
                    f"<div class=\"meta\">{esc(entry['error'])}</div>")
        found = []
        if entry["decisions"]:
            found.append(f"<a class=\"chip warn\" href=\"{esc(entry['page'])}#decisions\">{icon('ask', words['decisions'])}"
                         f"{entry['decisions']}</a>")
        if entry.get("blocked", 0):
            found.append(f"<span class=\"chip bad\">{icon('block', words['blocked'])}{entry['blocked']}</span>")
        stale = old(entry)
        found.append(f"<span class=\"chip old\"{'' if stale else ' hidden'}>{icon('clock', words['stalledTasks'])}"
                     f"<span class=\"n\">{stale}</span></span>")
        if entry.get("shots") and entry.get("results"):
            found.append(f"<a class=\"chip\" href=\"{esc(entry['results'])}\">{icon('image', words['results'])}{entry['shots']}</a>")
        if entry.get("drafts") and PAGE.fullmatch(str(entry["drafts"])):
            found.append(f"<a class=\"chip\" href=\"{esc(entry['drafts'])}\">{esc(words['drafts'])}</a>")
        return "".join(found)

    def tally_of(entry):
        tally = {status: 0 for status in STATUSES}
        tally.update({key: value for key, value in entry.get("tally", {}).items() if key in tally})
        if not any(tally.values()):
            tally.update({"done": entry["done"], "doing": entry["doing"], "todo": entry["total"] - entry["done"] - entry["doing"]})
        return tally

    def progress(entry):
        return (f"<span class=\"pct\">{entry['percent']}%</span><span class=\"meta\">{entry['done']} {esc(words['of'])} "
                f"{entry['total']}</span>{bar(tally_of(entry), entry['total'], entry['percent'], words)}")

    def since_list(entry):
        return ",".join(str(value) for value in entry.get("since", []))

    def card(entry):
        doing = entry.get("now", [])
        lines = "".join(
            f"<li class=\"{'old' if item['since'] and days_since(item['since'], now) >= STALE_DAYS else ''}\">"
            f"{icon('play', words['doing'])}<span class=\"t\">{esc(item['title'])}</span>{age_mark(item['since'], words, now)}</li>"
            for item in doing[:NOW_ROWS])
        if entry["doing"] > NOW_ROWS:
            lines += f"<li class=\"quiet\">{esc(words['more'].format(n=entry['doing'] - NOW_ROWS))}</li>"
        if not lines:
            lines = f"<li class=\"quiet\">{esc(entry.get('focus') or words['idle'])}</li>"
        shipped = release_line(entry.get("release", {}), words) if entry["stage"] == "released" else ""
        return (f"<article class=\"pcard\" data-doing=\"{since_list(entry)}\"><div class=\"phead\">"
                f"<a href=\"{esc(entry['page'])}\" title=\"{esc(entry['root'])}\"><b>{esc(entry['title'])}</b></a>"
                f"<span class=\"spacer\"></span>{fresh(entry.get('at', 0), words)}</div>{shipped}"
                f"<div class=\"chips\">{chips(entry)}</div><div class=\"prog\">{progress(entry)}</div>"
                f"<ul class=\"pnow\">{lines}</ul></article>")

    def held(entry):
        return (f"<tr data-doing=\"{since_list(entry)}\" data-hold=\"1\"><td>{icon('pause', words['hold'])}"
                f"<a href=\"{esc(entry['page'])}\" title=\"{esc(entry['root'])}\"><b>{esc(entry['title'])}</b></a></td>"
                f"<td><div class=\"chips\">{chips(entry)}</div></td><td><div class=\"prog\">{progress(entry)}</div></td>"
                f"<td>{fresh(entry.get('at', 0), words)}</td></tr>")

    groups = {stage: [] for stage in STAGES}
    for entry in sorted(entries, key=order):
        groups[entry.get("stage") if entry.get("stage") in groups else ("hold" if entry.get("later") is True else "active")].append(entry)
    marks = {"active": "play", "released": "ship", "hold": "pause"}
    names = {"active": words["doing"], "released": words["released"], "hold": words["hold"]}

    def section(stage):
        found = groups[stage]
        if not found:
            return ""
        inner = (f"<div class=\"card holds\" style=\"padding:0\"><table><tbody>{''.join(held(entry) for entry in found)}"
                 "</tbody></table></div>" if stage == "hold" else
                 f"<div class=\"pgrid\">{''.join(card(entry) for entry in found)}</div>")
        return (f"<section id=\"{stage}\"><h2 class=\"stage\">{icon(marks[stage])}{esc(names[stage])}"
                f"<span class=\"count\">{len(found)}</span></h2>{inner}</section>")

    def tile(link, number, mark, label, extra=""):
        return (f"<a class=\"tile{extra}\" href=\"#{link}\"><div class=\"n\"{' data-stale-total' if mark == 'clock' else ''}>"
                f"{number}</div><div class=\"l\">{icon(mark)}{esc(label)}</div></a>")

    live = groups["active"] + groups["released"]
    asks = sum(entry["decisions"] for entry in live)
    first = "active" if groups["active"] else "released"
    tiles = ""
    if entries:
        tiles = ("<div class=\"tiles\">" + tile(first, asks, "ask", words["decisions"], " warn" if asks else "")
                 + "".join(tile(stage, len(groups[stage]), marks[stage], names[stage]) for stage in STAGES)
                 + tile(first, sum(old(entry) for entry in live), "clock", words["stalledTasks"]) + "</div>")
    table = "".join(section(stage) for stage in STAGES) if entries else f"<p class=\"quiet\">{esc(words['empty'])}</p>"
    ideas = ""
    if candidates:
        lines = []
        for item in candidates:
            name = f"<b>{esc(item['title'])}</b>"
            if item["href"]:
                name = f"<a href=\"{esc(item['href'])}\">{name}</a>"
            mark = f"<span class=\"chip warn\">{esc(item['status'])}</span>" if item["status"] else ""
            lines.append(f"<tr><td>{name}</td><td>{mark}</td><td class=\"sub\">{esc(item['note'])}</td></tr>")
        ideas = (f"<section id=\"candidates\"><h2>{esc(words['candidates'])}"
                 f"<span class=\"meta\">{esc(words['candidatesNote'])}</span></h2>"
                 f"<div class=\"card\" style=\"padding:0\"><table><tbody>{''.join(lines)}</tbody></table></div></section>")
    alarm = ""
    if checks:
        local = lang == "ko"
        lines = "".join(f"<tr><td><span class=\"chip bad\">{MARKS['blocked']}</span> "
                        f"{esc(item['ko'] if local and 'ko' in item else item['text'])}"
                        f"<div class=\"meta\">{esc(item['ko_fix'] if local and 'ko' in item else item['fix'])}</div></td></tr>"
                        for item in checks)
        alarm = (f"<section id=\"checks\"><h2>{esc(words['checks'])} {len(checks)}"
                 f"<span class=\"meta\">{esc(words['checksNote'])} {fresh(checks[0]['at'], words)}</span></h2>"
                 f"<div class=\"card\" style=\"padding:0\"><table><tbody>{lines}</tbody></table></div></section>")
    body = (f"<header>{site_tabs('boards', words, registry, tokens)}</header>{tiles}{alarm}{table}{ideas}")
    return page(words["all"], body, refresh, lang).replace(
        "<meta charset=\"utf-8\">", f"<meta charset=\"utf-8\"><meta name=\"harness-overview\" content=\"{OVERVIEW_FORMAT}\">", 1)


def extras(entry):
    entry.setdefault("stage", "hold" if entry.get("later") is True else "active")
    entry.setdefault("release", {})
    entry.setdefault("now", [])
    entry.setdefault("since", [])
    entry.setdefault("results", "")
    entry.setdefault("shots", 0)
    if not (type(entry["shots"]) is int and 0 <= entry["shots"] <= RESULT_CARDS and isinstance(entry["results"], str)
            and (not entry["results"] or PAGE.fullmatch(entry["results"]))):
        return False
    release, now, since = entry["release"], entry["now"], entry["since"]
    if not (isinstance(entry["stage"], str) and entry["stage"] in STAGES and isinstance(release, dict) and isinstance(now, list)
            and isinstance(since, list) and len(since) <= SINCE_KEPT and all(type(value) is int and value >= 0 for value in since)):
        return False
    where = release.get("where", [])
    url = release.get("url", "")
    if not (isinstance(url, str) and (not url or (len(url) <= RELEASE_URL_LENGTH and RELEASE_URL.fullmatch(url)))):
        return False
    if not (isinstance(release.get("version", ""), str) and isinstance(release.get("date", ""), str)
            and isinstance(where, list) and len(where) <= RELEASE_PLACES and all(isinstance(place, str) for place in where)):
        return False
    if not (len(now) <= NOW_ROWS and all(
            isinstance(item, dict) and isinstance(item.get("title"), str) and type(item.get("since")) is int and item["since"] >= 0
            for item in now)):
        return False
    try:
        "".join([release.get("version", ""), release.get("date", ""), *where, *(item["title"] for item in now)]).encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def newer_overview(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            found = FORMAT_MARK.search(handle.read(4096))
    except OSError:
        return False
    return bool(found) and int(found.group(1)) > OVERVIEW_FORMAT


def home():
    custom = os.environ.get("HARNESS_BOARD_HOME")
    if custom and Path(custom).expanduser().is_absolute():
        return Path(custom).expanduser()
    return Path.home() / ".cache" / "engineering-workflow" / "boards"


def slug(root):
    name = re.sub(r"[^A-Za-z0-9_.-]+", "-", Path(root).name).strip("-.") or "project"
    return f"{name}-{hashlib.sha256(str(root).encode('utf-8')).hexdigest()[:8]}"


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def summary(board, root, board_path, name, stamp, at):
    tally, total, percent = counts(board)
    _, doing, upcoming, _ = focus(board)
    shown = " · ".join(f"{MARKS['doing']} {task['title']}" for task in doing[:2])
    if len(doing) > 2:
        shown += f" · {LABELS[board['lang']]['more'].format(n=len(doing) - 2)}"
    now = (shown if doing else
           f"{LABELS[board['lang']]['next']}: {upcoming[0]['title']}" if upcoming else "")
    return {"title": board["title"], "root": str(root), "board": str(board_path), "page": f"{name}.html",
            "percent": percent, "done": tally["done"], "total": total, "doing": tally["doing"],
            "decisions": len(asking(board)), "optional": len(board["decisions"]) - len(asking(board)), "blocked": tally["blocked"], "tally": tally, "focus": now,
            "stamp": stamp, "at": at, "lang": board["lang"], "later": board.get("later", False),
            "stage": board.get("stage", "active"), "release": board.get("release", {}),
            "now": [{"title": task["title"], "since": int(task.get("since", 0))} for task in doing[:NOW_ROWS]],
            "since": [int(task.get("since", 0)) for task in doing[:SINCE_KEPT]]}


def draw(board_path, root, folder, back=None, keep=True):
    board = stamp_since(load(board_path), root, board_path, folder, keep)
    board["source"] = str(Path(board_path).resolve())
    if board["working_decisions"]:
        board["decisions"] = board["decisions"] + working_decisions(root)
    deadline = time.monotonic() + EVIDENCE_SECONDS
    for item in board["decisions"]:
        item["pictures"] = pictures(item, root, folder)
        item["evidence"] = evidence_for(item, Path(root).resolve(), deadline)
        item["media"], item["media_skipped"] = media(item, root, folder) if item.get("sounds") else ([], 0)
        if item["media"]:
            back = back or f"{slug(root)}.html"
            item["listen"] = listen_name(root, item, back)
            write(Path(folder) / item["listen"], listen_page(board, item, back, LABELS[board["lang"]]))
        for entry in item["evidence"]["earlier"]:
            if entry["picture"]:
                copied = pictures({"images": [str(entry["picture"])]}, root, folder)
                entry["thumb"] = copied[0] if copied else None
    moment = board_path.stat().st_mtime
    stamp = datetime.fromtimestamp(moment).strftime("%Y-%m-%d %H:%M")
    return board, stamp, int(moment * 1000)


def publish(board_path, root=None, out=None):
    board_path = Path(os.path.abspath(board_path))
    root = Path(os.path.abspath(root)) if root else (
        board_path.parent.parent if board_path.parent.name == BOARD.parent.name else board_path.parent)
    folder, name = (Path(out).parent, None) if out else (home(), slug(root))
    board, stamp, at = draw(board_path, root, folder, Path(out).name if out else f"{name}.html", keep=not out)
    if out:
        write(Path(out), render(board, root, stamp, at=at))
        return Path(out)
    entry = summary(board, root, board_path, name, stamp, at)
    results, shots = results_content(root, folder, board, name, (Path(root) / DRAFTS).is_file())
    drafts = drafts_content(root, folder, board["lang"], name, shots)
    write(folder / f"{name}.html", render(board, root, stamp, at=at, tabs=(name, shots, drafts is not None)))
    if drafts is not None:
        write(folder / f"{name}-drafts.html", drafts)
        entry["drafts"] = f"{name}-drafts.html"
    entry["results"], entry["shots"] = (f"{name}-results.html", shots) if results else ("", 0)
    if results:
        write(folder / f"{name}-results.html", results)
    write(folder / f"{name}.json", json.dumps(entry, ensure_ascii=False))
    entries = []
    for listed in sorted(folder.glob("*.json")):
        if listed.name == CANDIDATES:
            continue
        try:
            entry = json.loads(listed.read_text(encoding="utf-8"))
            texts = all(isinstance(entry[key], str) for key in ("title", "root", "board", "page", "stamp"))
            numbers = all(type(entry[key]) is int for key in ("percent", "done", "total", "doing", "decisions"))
            if not (texts and numbers and PAGE.fullmatch(entry["page"]) and Path(entry["board"]).is_file()):
                continue
            other = Path(entry["board"])
            config = Path(entry["root"]) / DRAFTS
            newest = max([other.stat().st_mtime] + ([config.stat().st_mtime] if config.is_file() else []))
            stale = (newest > listed.stat().st_mtime or "tally" not in entry or "at" not in entry or "later" not in entry or "stage" not in entry or "since" not in entry or "shots" not in entry or "optional" not in entry
                     or "error" in entry or ("drafts" in entry) != config.is_file())
            if listed.stem != name and stale and slug(entry["root"]) == listed.stem:
                try:
                    again, again_stamp, again_at = draw(other, Path(entry["root"]), folder, f"{listed.stem}.html")
                    entry = summary(again, Path(entry["root"]), other, listed.stem, again_stamp, again_at)
                    results, shots = results_content(Path(entry["root"]), folder, again, listed.stem, config.is_file())
                    refreshed = drafts_content(Path(entry["root"]), folder, again["lang"], listed.stem, shots)
                    write(folder / f"{listed.stem}.html", render(again, Path(entry["root"]), again_stamp, at=again_at,
                                                                 tabs=(listed.stem, shots, refreshed is not None)))
                    if refreshed is not None:
                        write(folder / f"{listed.stem}-drafts.html", refreshed)
                        entry["drafts"] = f"{listed.stem}-drafts.html"
                    entry["results"], entry["shots"] = (f"{listed.stem}-results.html", shots) if results else ("", 0)
                    if results:
                        write(folder / f"{listed.stem}-results.html", results)
                except Exception as problem:
                    text = (str(problem)[:200] or type(problem).__name__).encode("utf-8", "backslashreplace")
                    entry["error"] = text.decode("utf-8")
                try:
                    write(listed, json.dumps(entry, ensure_ascii=False))
                except OSError:
                    pass
            entry.setdefault("blocked", 0)
            entry.setdefault("at", 0)
            entry.setdefault("focus", "")
            entry.setdefault("later", False)
            tally = entry.get("tally", {})
            if not extras(entry):
                continue
            if not (type(entry["later"]) is bool and type(entry["blocked"]) is int and type(entry["at"]) is int and isinstance(entry["focus"], str)
                    and isinstance(tally, dict) and all(type(value) is int and value >= 0 for value in tally.values())):
                continue
            entries.append(entry)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            continue
    content = overview(entries, board["lang"], registry=(folder / "registry.html").is_file(), candidates=candidate_rows(folder),
                       checks=check_rows(folder), tokens=token_page(folder, board["lang"]))
    with open(folder / ".overview.lock", "w") as guard:
        if fcntl:
            fcntl.flock(guard, fcntl.LOCK_EX)
        if not newer_overview(folder / "index.html"):
            write(folder / "index.html", content)
    prune(folder)
    return folder / f"{name}.html"


def launch(path):
    if os.environ.get("HARNESS_BOARD_OPEN", "1").strip().lower() in ("0", "false", "no", "off"):
        return
    target = str(Path(path).resolve())
    try:
        if sys.platform == "win32":
            os.startfile(target)
            return
        opener = "open" if sys.platform == "darwin" else shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, target], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return


def show_when_work_starts(path, root, doing, open_page=True):
    marker = home() / f"{slug(root)}.opened"
    current = True
    try:
        known = json.loads(marker.read_text(encoding="utf-8"))
        current = isinstance(known, dict) and isinstance(known.get("doing"), list)
        before = set(known["doing"]) if current else set(doing)
    except (OSError, ValueError, TypeError):
        current = False
        before = set(doing) if marker.exists() else None
    opened = before is not None and bool(set(doing) - before)
    if opened and open_page:
        launch(path)
    if before is None or not current or set(doing) != before:
        write(marker, json.dumps({"doing": sorted(doing)}, ensure_ascii=False))
    return opened


def find_root(event):
    cwd = event.get("cwd")
    start = Path(os.path.abspath(cwd if isinstance(cwd, str) and cwd else os.getcwd()))
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    if project:
        return Path(os.path.abspath(project)), start
    for folder in (start, *start.parents):
        if (folder / BOARD).is_file():
            return folder, start
    return start, start


def same_file(first, second):
    try:
        return os.path.samefile(first, second)
    except OSError:
        return os.path.normcase(os.path.abspath(first)) == os.path.normcase(os.path.abspath(second))


def hook(event):
    if not isinstance(event, dict):
        return None
    name = event.get("hook_event_name")
    if name not in ("SessionStart", "PostToolUse", "Stop"):
        return None
    root, start = find_root(event)
    board_path = root / BOARD
    if not board_path.is_file():
        return None
    if name == "PostToolUse":
        tool_input = event.get("tool_input")
        target = tool_input.get("file_path") if isinstance(tool_input, dict) else None
        if not isinstance(target, str) or not target or not same_file(start / target, board_path):
            return None
    try:
        output = publish(board_path, root)
    except Exception as error:
        return {"systemMessage": f"board: {BOARD.as_posix()} was not rendered: {type(error).__name__}: {error}"}
    try:
        doing = [task["id"] for task in load(board_path)["tasks"] if task["status"] == "doing"]
    except (OSError, ValueError, KeyError, TypeError):
        doing = []
    show_when_work_starts(output, root, doing, open_page=name != "SessionStart")
    if name == "SessionStart":
        note = ""
        capture = "" if is_unity(root) else (
            " When a finished task changed an app screen, keep one capture of the result: "
            f"python3 {Path(__file__).resolve()} shot <task id> <picture>.")
        try:
            old = stale_tasks(stamp_since(load(board_path), root, board_path, home()))
        except (OSError, ValueError, KeyError, TypeError):
            old = []
        if old:
            listed = ", ".join(f"{key} ({days} d)" for key, days in old[:5]) + (f", +{len(old) - 5}" if len(old) > 5 else "")
            note = (f" Marked doing for {STALE_DAYS} days or more: {listed}. Set each to done, parked, or blocked "
                    "if that is its real state, or keep it and say in its note what is still running.")
        try:
            shown = load(board_path)
            note += decisions_note(shown, working_decisions(root) if shown["working_decisions"] else ())
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": (
            f"Progress board: {BOARD.as_posix()} renders to {output}. Edit the JSON when a task changes state "
            f"or a decision is parked or settled. Never edit the HTML.{note}{capture}")}}
    return None


def newest_copy():
    here = Path(__file__).resolve()
    if len(here.parents) < 5:
        return None
    version_dir = here.parents[3]
    rel = here.relative_to(version_dir)

    def number(path):
        try:
            return tuple(int(part) for part in path.name.split("."))
        except ValueError:
            return None

    mine = number(version_dir)
    if mine is None:
        return None
    best = None
    try:
        for other in version_dir.parent.iterdir():
            found = number(other)
            if found and found > mine and (other / rel).is_file() and (best is None or found > best[0]):
                best = (found, other / rel)
    except OSError:
        return None
    return best[1] if best else None


def main():
    if not os.environ.get("HARNESS_BOARD_NEWEST"):
        newer = newest_copy()
        if newer:
            os.environ["HARNESS_BOARD_NEWEST"] = "1"
            os.execv(sys.executable, [sys.executable, str(newer), *sys.argv[1:]])
    parser = argparse.ArgumentParser(description="Render a task board from .harness/board.json to one local HTML page.")
    commands = parser.add_subparsers(dest="command", required=True)
    draw = commands.add_parser("render", help="render a board file")
    draw.add_argument("board", nargs="?", default=str(BOARD))
    draw.add_argument("--out", help="write the page here and skip the shared overview")
    draw.add_argument("--open", action="store_true", help="open the page in the default browser")
    commands.add_parser("hook", help="read a SessionStart, PostToolUse, or Stop hook event from standard input")
    shot = commands.add_parser("shot", help="keep result pictures of a task in .harness/shots/<task>/ for the results page")
    shot.add_argument("task")
    shot.add_argument("pictures", nargs="+")
    shot.add_argument("--board", default=str(BOARD))
    args = parser.parse_args()
    if args.command == "shot":
        try:
            saved = save_shot(args.board, args.task, args.pictures)
            publish(args.board)
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
            print(f"INVALID: {type(error).__name__}: {error}", file=sys.stderr)
            return 2
        print("\n".join(str(path) for path in saved))
        return 0
    if args.command == "hook":
        try:
            result = hook(json.load(sys.stdin))
        except Exception:
            return 0
        if result:
            print(json.dumps(result, ensure_ascii=False))
        return 0
    try:
        output = publish(args.board, out=args.out)
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as error:
        print(f"INVALID: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    print(output)
    if args.open:
        launch(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
