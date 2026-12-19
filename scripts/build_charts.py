#!/usr/bin/env python3
"""오르골 차트 화면 데이터 만들기 (2026-12 API 전환판).

순위는 YouTube가 보여 주는 누적 조회수 그대로 정한다. 점수·주간 증가분·합계는 만들지 않는다
(YouTube API 정책 III.E.4.h: API 데이터로 새 지표를 만들지 않음).

입력
  data/songs.csv         곡 목록 원본 (조회수 없음)
  build/views.json       scripts/fetch_views.py가 그날 받은 누적 조회수 (저장소에 올리지 않음)
  data/champions.csv     역대 신곡 1위 (주·곡명·창작자만, 숫자 없음)
  data/all_leaders.csv   주마다 누적 차트 1위 (주·곡명·창작자만, 숫자 없음). 2027-01-04 주부터 (12/9 결정)
  data/milestones.csv    투고곡 순위 소식을 이미 알렸는지 (숫자 없음)

출력
  site/data/chart.json   화면이 읽는 파일 (저장소에 올리지 않음. 매일 새로 만들어 배포만 한다)
  site/index.html        첫 화면 표시 사이에 누적 차트 목록(순위·곡명·아티스트, 조회수 숫자 없음)과 기준 시각을 글자로 써 넣는다.
                         자바스크립트를 읽지 않는 검색 로봇도 곡 이름을 읽게 하려고 (2026-12-18). 배포본에만 쓰고 커밋하지 않는다
  build/announce.json    월요일 발표가 있을 때 그 내용 (카드·요약용)
  build/notices.json     투고자에게 보낼 자동 메일 목록(수록 알림·순위 소식). scripts/notify.py가 보낸다
  build/summary.md       깃허브 Actions 요약
  data/champions.csv, data/all_leaders.csv, data/milestones.csv   월요일 발표 때 한 줄씩 더함
  data/new_counts.csv    월요일 발표 때 그 주 신곡 차트 팀 수 (2026-12-14, 경보용)

규칙 (2026-12-04 결정, 오르골차트 폴더의 API전환_설계.md)
  누적 차트: 2026-01-01부터 발매곡 전체(2026-12-19 결정, 전에는 6/23), 누적 조회수 순, 창작자당 3곡
  신곡 차트: 발매 8주(56일) 이내, 누적 조회수 순, 창작자당 1곡
  화면·메일·카드에서 부르는 이름(2026-12-19 결정): 누적 차트 = '오르골 차트', 신곡 차트 = '오르골 신곡 차트'.
  코드 안의 all·new, 주석의 '누적 차트'·'신곡 차트'는 그대로 둔다
  운영자 참여(op)·기업 홍보곡(corp): 순위 번호 없이 '–', 다른 곡 순위에서 뺌
  운영자가 찾은 곡은 조회수 5,000회 이상(투고곡은 제한 없음). 미달이면 화면에서 숨김 (수노 v6 예외는 2026-12-04에 없앰)
  매일 한 번 갱신(오전 10시 무렵), 매주 월요일 갱신 때 신곡 차트 1위를 그 전주(월~일)의 신곡 1위로 기록
  1위 기록과 배지는 정식 운영(2027-01-04 주)부터. 시범 주에는 기록하지 않음
  누적 차트 1위도 같은 때(월요일 발표, 2027-01-04 주부터) 기록만 해 둔다. 나중에 '4주 연속 1위 졸업·명예의 전당'에 쓴다
  (12/9 결정, 시작은 차트가 자리 잡은 뒤. 기업 홍보곡·운영자 참여 곡은 순위가 없어 1위가 되지 않음)
  투고곡(sub=y)에 음원 주소(music)가 있으면 '음원 듣기 · 플랫폼' 버튼을 붙인다 (2026-12-04)

  python3 scripts/build_charts.py
  python3 scripts/build_charts.py --now 2027-01-11T10:05   시험용 시각(한국 시간)
  python3 scripts/build_charts.py --check                  검사만
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import songs as S  # noqa: E402
import music_links as ML  # noqa: E402

ROOT = S.ROOT
VIEWS = ROOT / "build" / "views.json"
ANNOUNCE = ROOT / "build" / "announce.json"
SUMMARY = ROOT / "build" / "summary.md"
CHART = ROOT / "site" / "data" / "chart.json"
CHAMPS = ROOT / "data" / "champions.csv"
LEADERS = ROOT / "data" / "all_leaders.csv"
MILES = ROOT / "data" / "milestones.csv"
COUNTS = ROOT / "data" / "new_counts.csv"   # 주마다 신곡 차트에 오른 팀 수(숫자는 우리 차트의 팀 수뿐). 12/14 경보용
NOTICES = ROOT / "build" / "notices.json"
CARDS = ROOT / "site" / "cards"
HOME = ROOT / "site" / "index.html"
HOME_LIST = ("<!-- 목록: build_charts.py가 채움 -->", "<!-- /목록 -->")
HOME_WK = ("<!-- 기준: build_charts.py가 채움 -->", "<!-- /기준 -->")

CUTOFF = "2026-01-01"      # 이 날부터 발매곡만 (2026-12-19: 6/23 → 1/1)
OFFICIAL = "2027-01-04"    # 정식 운영 첫 주(월). 신곡 1위 기록과 배지는 이 주부터
NEW_DAYS = 56              # 신곡: 발매 8주 이내 (2026-12-04 결정. 곡이 늘면 28일로)
CAP_ALL, CAP_NEW = 3, 1
MIN_VIEWS = 5000
ANNOUNCE_HOUR = 9   # 월요일 9시 이후 갱신에서 발표. 매일 갱신은 네티파이 예약 함수가 오전 10시에 부른다(12/9). 화면 문구는 "매일 한 번"
KST = dt.timezone(dt.timedelta(hours=9))
ORD = ["첫째", "둘째", "셋째", "넷째", "다섯째"]
CHAMP_F = ["week", "name", "id", "title", "artist", "creator", "url"]
LEAD_F = ["week", "name", "id", "title", "artist", "creator", "url"]
MILE_F = ["id", "kind", "week"]
COUNT_F = ["week", "teams"]


def day(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def add(s: str, n: int) -> str:
    return (day(s) + dt.timedelta(days=n)).isoformat()


def monday(d: dt.date) -> str:
    return (d - dt.timedelta(days=d.weekday())).isoformat()


def week_name(w: str) -> str:
    """몇째 주인지는 그 주 목요일이 속한 달로 센다."""
    t = day(add(w, 3))
    return f"{t.year}년 {t.month}월 {ORD[math.ceil(t.day / 7) - 1]} 주"


def read_csv(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with open(p, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "") for k, v in r.items()} for r in csv.DictReader(f)]


def write_csv(p: Path, rows: list[dict], fields: list[str]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 차트 계산

def ranked(rows: list[dict], cap: int) -> list[dict]:
    """누적 조회수 순으로 놓고 창작자마다 cap곡까지. 순위는 op·corp를 빼고 정한다."""
    rows = sorted(rows, key=lambda r: (-r["views"], r["title"].casefold(), r["id"]))
    seen: dict[str, int] = {}
    out = []
    for r in rows:
        seen[r["creator"]] = seen.get(r["creator"], 0) + 1
        if seen[r["creator"]] <= cap:
            out.append(dict(r))
    k = 0
    for r in out:
        if r["kind"]:
            r["rank"] = None
        else:
            k += 1
            r["rank"] = k
    return out


def build(songs: list[dict], views: dict, today: dt.date) -> tuple[list, list, list, list]:
    got, missing = views.get("videos", {}), set(views.get("missing", []))
    t = today.isoformat()
    base, hidden, gone = [], [], []
    for s in songs:
        if not (CUTOFF <= s["released"] <= t):
            continue
        if s["video"] in missing or s["video"] not in got:
            gone.append(s)
            continue
        n = got[s["video"]]
        if not s["sub"] and n < MIN_VIEWS:
            hidden.append({**s, "views": n})
            continue
        base.append({
            "id": s["id"], "title": s["title"], "artist": s["artist"], "creator": s["creator"],
            "url": s["url"], "kind": s["kind"], "views": n, "released": s["released"],
            "isNew": bool(s["added"]) and s["added"] > add(t, -7),
            "sub": s["sub"], "video": s["video"],
            # 음원 듣기 버튼은 투고곡에만 (운영자가 찾은 곡은 music 칸이 있어도 쓰지 않는다)
            "music": {"url": s["music"], "label": ML.label(s["music"])} if s["sub"] and s["music"] else None,
        })
    all_rows = ranked(base, CAP_ALL)
    new_from = add(t, -(NEW_DAYS - 1))
    new_rows = ranked([r for r in base if r["released"] >= new_from], CAP_NEW)
    return all_rows, new_rows, hidden, gone


def public(r: dict) -> dict:
    o = {k: r[k] for k in ("id", "title", "artist", "creator", "url", "kind", "rank", "views", "released", "isNew")}
    if r.get("music"):
        o["music"] = r["music"]
    return o


# ---------------------------------------------------------------- 첫 화면 글자 (검색 로봇용, 2026-12-18)

def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


def when(iso) -> str:
    """chart.js의 when()과 같은 글자: '12월 18일 오전 10시'"""
    m = re.match(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)", str(iso or ""))
    if not m:
        return ""
    h, mi = int(m[4]), int(m[5])
    ap, h12 = ("오전" if h < 12 else "오후"), (12 if h == 12 else h % 12)
    return f"{int(m[2])}월 {int(m[3])}일 {ap} {h12}시" + (f" {mi}분" if mi else "")


def home_row(r: dict) -> str:
    """chart.js의 songRow와 같은 틀. 커버 대신 빈 칸, 조회수 숫자와 음원 버튼은 넣지 않는다."""
    if r["rank"] is None:
        lab = "운영자 참여" if r["kind"] == "op" else "기업 홍보곡"
        rk = f'<span class="exk {esc(r["kind"])}" aria-label="{lab}, 순위 없음">{lab.replace(" ", "<br>")}</span>'
    else:
        rk = f'<span class="n" aria-label="{r["rank"]}위">{r["rank"]}</span>'
    url = r["url"] if str(r["url"]).startswith("https://www.youtube.com/") else ""
    yt = (f'<a class="btn" href="{esc(url)}" target="_blank" rel="noopener" aria-label="{esc(r["title"])} 유튜브에서 보기">'
          "유튜브 보기</a>") if url else ""
    return (f'<li class="r"><div class="rk">{rk}</div><span class="mini" aria-hidden="true"></span>'
            f'<div class="info"><b class="t">{esc(r["title"])}</b><span class="a">{esc(r["artist"])}</span></div>'
            f'<div class="end">{yt}</div></li>')


def fill(text: str, mark: tuple[str, str], inner: str) -> str:
    i = text.find(mark[0])
    j = text.find(mark[1], i + len(mark[0])) if i >= 0 else -1
    if i < 0 or j < 0:
        raise ValueError(f"표시가 없습니다: {mark[0]}")
    return text[:i + len(mark[0])] + inner + text[j:]


def home_page(text: str, all_rows: list[dict], chart: dict) -> str:
    """첫 화면(site/index.html)의 표시 사이에 누적 차트 목록과 기준 시각을 넣는다. 다시 돌려도 같은 결과."""
    rows = "\n" + "\n".join(home_row(r) for r in all_rows) + "\n" if all_rows else ""
    text = fill(text, HOME_LIST, rows)
    wk = f"오르골 차트{' (시범)' if chart['pilot'] else ''}"
    if when(chart.get("asOf")):
        wk += f' · <span class="nw">{esc(when(chart["asOf"]))} 기준</span>'
    return fill(text, HOME_WK, wk)


# ---------------------------------------------------------------- 월요일 발표

def announce(all_rows, new_rows, week: str, champs: list[dict], miles: list[dict], leaders: list[dict]) -> dict:
    """그 전주(week, 월~일)의 발표. 정식 주면 신곡 1위와 누적 1위를 기록하고, 투고곡 순위 소식을 모은다."""
    official = week >= OFFICIAL
    top = next((r for r in new_rows if r["rank"] == 1), None)
    champ = None
    if official and top and not any(c["week"] == week for c in champs):
        champ = {"week": week, "name": week_name(week), **{k: top[k] for k in ("id", "title", "artist", "creator", "url")}}
        champs.append(champ)
    lead_top = next((r for r in all_rows if r["rank"] == 1), None)
    leader = None
    if official and lead_top and not any(x["week"] == week for x in leaders):
        leader = {"week": week, "name": week_name(week), **{k: lead_top[k] for k in ("id", "title", "artist", "creator", "url")}}
        leaders.append(leader)
    news, notices = [], []
    done = {(m["id"], m["kind"]) for m in miles}

    def note(kind: str, r: dict) -> None:
        notices.append({"kind": kind, "id": r["id"], "video": r["video"], "title": r["title"], "artist": r["artist"],
                        "rank": r["rank"], "week": week, "name": week_name(week), "official": official})

    for r in all_rows:
        if not r.get("sub") or not r["rank"]:
            continue
        if r["rank"] == 1 and (r["id"], "all1") not in done:
            news.append(f"처음 오르골 차트 1위: 「{r['title']}」 · {r['artist']}")
            miles.append({"id": r["id"], "kind": "all1", "week": week})
            if (r["id"], "all10") not in done:   # 1위로 바로 오르면 '10위 안' 소식은 따로 보내지 않는다
                miles.append({"id": r["id"], "kind": "all10", "week": week})
            note("all1", r)
        elif r["rank"] <= 10 and (r["id"], "all10") not in done:
            news.append(f"처음 오르골 차트 10위 안({r['rank']}위): 「{r['title']}」 · {r['artist']}")
            miles.append({"id": r["id"], "kind": "all10", "week": week})
            note("all10", r)
    if top and top.get("sub"):
        news.append(f"오르골 신곡 차트 1위: 「{top['title']}」 · {top['artist']}" + (" (배지는 요청하면 보냄)" if official else " (시범 주라 배지 없음)"))
        note("new1", top)
    teams = sum(1 for r in new_rows if r["rank"])
    return {"week": week, "name": week_name(week), "pilot": not official, "newTeams": teams, "champion": champ or (
        {k: top[k] for k in ("id", "title", "artist", "creator", "url")} if top else None), "recorded": bool(champ),
        "news": news, "notices": notices, "leader": leader, "leaderWeeks": streak(leaders, week) if leader else 0}


def streak(leaders: list[dict], week: str) -> int:
    """week까지 같은 곡이 누적 1위를 몇 주 연속 지켰는지 (기록이 이어진 주만 센다)"""
    by = {x["week"]: x["id"] for x in leaders}
    song, n, w = by.get(week), 0, week
    while song and by.get(w) == song:
        n += 1
        w = add(w, -7)
    return n


def listed(all_rows, new_rows, miles: list[dict]) -> list[dict]:
    """차트에 처음 보이는 투고곡 → 수록 알림 대상. 기록(milestones의 listed)은 메일을 보낸 뒤 notify.py가 남긴다."""
    done = {(m["id"], m["kind"]) for m in miles}
    rank_new = {r["id"]: r["rank"] for r in new_rows}
    out, seen = [], set()
    for r in all_rows + new_rows:
        if not r.get("sub") or r["id"] in seen or (r["id"], "listed") in done:
            continue
        seen.add(r["id"])
        a = next((x["rank"] for x in all_rows if x["id"] == r["id"]), None)
        out.append({"kind": "listed", "id": r["id"], "video": r["video"], "title": r["title"], "artist": r["artist"],
                    "rankAll": a, "rankNew": rank_new.get(r["id"]), "isNew": r["id"] in rank_new})
    return out


# ---------------------------------------------------------------- 실행

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--now", help="시험용 현재 시각(한국 시간), 예: 2027-01-11T10:05")
    ap.add_argument("--announce-week", help="이 주(월요일)의 발표를 지금 한다. 월요일 실행이 실패했을 때만")
    ap.add_argument("--no-announce", action="store_true", help="월요일이어도 발표하지 않는다")
    ap.add_argument("--check", action="store_true", help="검사만 하고 쓰지 않는다")
    a = ap.parse_args(argv)

    now = dt.datetime.fromisoformat(a.now).replace(tzinfo=KST) if a.now else dt.datetime.now(KST)
    today = now.date()
    try:
        songs = S.load_all()
    except ValueError as e:
        print("멈춤:", e)
        return 2
    if not VIEWS.exists():
        print("멈춤: build/views.json이 없습니다. scripts/fetch_views.py를 먼저 실행하세요.")
        return 2
    views = json.loads(VIEWS.read_text(encoding="utf-8"))

    all_rows, new_rows, hidden, gone = build(songs, views, today)
    champs, miles, leaders = read_csv(CHAMPS), read_csv(MILES), read_csv(LEADERS)

    # 월요일 첫 정기 갱신(오전 9시 41분)부터 그 전주를 발표한다(이미 했으면 건너뜀)
    ann = None
    week = None
    if a.announce_week:
        week = a.announce_week
    elif not a.no_announce and today.weekday() == 0 and now.hour >= ANNOUNCE_HOUR:
        week = add(today.isoformat(), -7)
    if week:
        if day(week).weekday() != 0:
            print(f"멈춤: --announce-week {week}는 월요일이 아닙니다")
            return 2
        already = (CARDS / week).exists() or any(c["week"] == week for c in champs)
        if already and not a.announce_week:
            week = None
        else:
            ann = announce(all_rows, new_rows, week, champs, miles, leaders)

    this_week = monday(today)
    chart = {
        "generated": now.isoformat(timespec="seconds"),
        "asOf": views.get("fetchedAt"),
        "source": views.get("source"),
        "pilot": this_week < OFFICIAL,
        "officialFrom": OFFICIAL,
        "newDays": NEW_DAYS,
        "week": {"start": this_week, "name": week_name(this_week), "announce": add(this_week, 7)},
        "new": [public(r) for r in new_rows],
        "all": [public(r) for r in all_rows],
        "champions": sorted(champs, key=lambda c: c["week"], reverse=True),
        # 주마다 오르골 차트(누적) 1위 — 배지 화면(/badge/?k=all)용, 곡명·창작자만 (2026-12-19)
        "leaders": sorted(leaders, key=lambda c: c["week"], reverse=True),
        "lastAnnounce": None,
    }
    if ann:
        chart["lastAnnounce"] = {k: ann[k] for k in ("week", "name", "pilot", "champion")}

    # 보고
    lines = [f"## 오르골 차트 {today.isoformat()} ({'시범' if chart['pilot'] else '정식'})",
             f"조회수 기준 {chart['asOf']} ({chart['source']}), 곡 {len(songs)}곡",
             f"오르골 신곡 차트 {len(new_rows)}곡 · 오르골 차트 {len(all_rows)}곡",
             f"음원 듣기 버튼 {len({r['id'] for r in all_rows + new_rows if r.get('music')})}곡 (투고곡만)",
             "", "### 오르골 신곡 차트 (발매 8주 이내)"]
    lines += [f"{r['rank'] or '–'}. {r['title']} · {r['artist']} — {r['views']:,}회" for r in new_rows[:5]]
    lines += ["", "### 오르골 차트 (누적)"]
    lines += [f"{r['rank'] or '–'}. {r['title']} · {r['artist']} — {r['views']:,}회" for r in all_rows[:5]]
    if hidden:
        lines += ["", "### 5,000회 미만이라 숨긴 곡 (운영자 선정곡)"] + [f"- {s['title']} · {s['artist']} ({s['views']:,}회)" for s in hidden]
    unused = [s for s in songs if s["music"] and not s["sub"]]
    if unused:
        lines += ["", "### 음원 주소가 있지만 투고곡이 아니라 버튼을 보이지 않는 곡"] + [f"- {s['title']} · {s['artist']}" for s in unused]
    if gone:
        lines += ["", "### 조회수를 받지 못해 뺀 곡 (지웠거나 비공개일 수 있음)"] + [f"- {s['title']} · {s['artist']} {s['url']}" for s in gone]
    if ann:
        lines += ["", f"### 월요일 발표: {ann['name']}{' (시범)' if ann['pilot'] else ''}"]
        c = ann["champion"]
        lines.append(f"신곡 1위: 「{c['title']}」 · {c['artist']}" + (" — 역대 1위에 기록함" if ann["recorded"] else "") if c else "오르골 신곡 차트에 곡이 없음")
        if ann["leader"]:
            x = ann["leader"]
            lines.append(f"오르골 차트 1위: 「{x['title']}」 · {x['artist']} — {ann['leaderWeeks']}주 연속, 기록함")
        lines.append(f"오르골 신곡 차트 팀 수: {ann['newTeams']}팀")
        lines.append("투고곡 소식: " + ("없음" if not ann["news"] else f"{len(ann['news'])}건 (자동 메일로 알림)"))
        lines += ["- " + n for n in ann["news"]]
    todo = listed(all_rows, new_rows, miles)
    if todo:
        lines += ["", "### 수록 알림 대상 (차트에 처음 진입한 투고곡, 자동 메일)"] + [f"- 「{t['title']}」 · {t['artist']}" for t in todo]
    report = "\n".join(lines)
    print(report)

    if a.check:
        print("\n(검사만 했습니다. 파일은 쓰지 않았습니다)")
        return 0
    write_json(CHART, chart)
    try:   # 첫 화면 글자는 없어도 차트는 돌아가므로, 실패해도 갱신은 계속한다
        HOME.write_text(home_page(HOME.read_text(encoding="utf-8"), all_rows, chart), encoding="utf-8")
    except (OSError, ValueError) as e:
        print("경고: 첫 화면에 차트 목록을 넣지 못했습니다:", e)
    write_json(NOTICES, {"date": today.isoformat(), "week": this_week, "items": todo + (ann["notices"] if ann else [])})
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(report + "\n", encoding="utf-8")
    if ann:
        write_json(ANNOUNCE, ann)
        write_csv(CHAMPS, sorted(champs, key=lambda c: c["week"]), CHAMP_F)
        write_csv(LEADERS, sorted(leaders, key=lambda c: c["week"]), LEAD_F)
        write_csv(MILES, miles, MILE_F)
        counts = [c for c in read_csv(COUNTS) if c.get("week") != ann["week"]]
        counts.append({"week": ann["week"], "teams": ann["newTeams"]})
        write_csv(COUNTS, sorted(counts, key=lambda c: c["week"])[-26:], COUNT_F)   # 반년치만
    elif ANNOUNCE.exists():
        ANNOUNCE.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main())
