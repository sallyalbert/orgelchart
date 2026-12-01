#!/usr/bin/env python3
"""오르골 차트 주간 차트 파일 만들기.

입력
  db/songs.jsonl  차트 데이터베이스 songs 컬렉션을 내보낸 것. 한 줄에 곡 하나.
                  db_list 결과 줄을 그대로 붙여도 되고({"data":{...},"id":...}),
                  {"id":..., "title":..., ...}처럼 풀어 써도 된다.
  db/meta.json    {"weekStart": "YYYY-MM-DD"}  지금 집계 중인 주의 월요일.

출력
  site/data/charts/<주 월요일>.json  마감된 주의 차트. 한 번 만든 주는 다시 만들지 않는다.
  site/data/index.json               최신 주, 지난 차트 목록(정식 주만), 역대 1위.

규칙은 오르골차트_정리.md와 claude.ai 차트 페이지(운영자 작업대)를 따른다.

쓰는 법
  python3 scripts/build_charts.py                 새로 마감된 주만 만든다
  python3 scripts/build_charts.py --expect 41     곡 수가 41이 아니면 멈춘다
  python3 scripts/build_charts.py --check         검사만 하고 아무것도 쓰지 않는다
  python3 scripts/build_charts.py --rebuild 2026-11-23   그 주를 다시 만든다(운영자 결정이 있을 때만)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_SONGS = ROOT / "db" / "songs.jsonl"
DB_META = ROOT / "db" / "meta.json"
OUT = ROOT / "site" / "data"
CHARTS = OUT / "charts"

CUTOFF = "2026-06-23"      # 이 날 이후 발매곡만
BADGE_FROM = "2027-01-04"  # 정식 운영과 1위(배지는 요청하면 보냄)가 시작되는 주
NEW1_FROM = "2026-11-30"   # 신곡 차트 창작자당 1곡이 시작되는 주
CAP = 3                    # 종합 차트 곡 수: 시범·정식 모두 모든 창작자 3곡 (2026-12-01 결정)
NEW_DAYS = 28              # 신곡: 주 마지막 날 기준 발매 4주 이내
DAY = re.compile(r"^\d{4}-\d\d-\d\d$")
URL = re.compile(r"^https?://\S+$", re.I)
ORD = ["첫째", "둘째", "셋째", "넷째", "다섯째"]


def d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def add(s: str, n: int) -> str:
    return (d(s) + dt.timedelta(days=n)).isoformat()


def is_day(s) -> bool:
    return isinstance(s, str) and bool(DAY.match(s))


def week_name(w: str) -> str:
    """몇째 주인지는 그 주 목요일이 속한 달로 센다."""
    t = d(add(w, 3))
    return f"{t.year}년 {t.month}월 {ORD[math.ceil(t.day / 7) - 1]} 주"


def num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def kind(s: dict):
    if s.get("op"):
        return "op"
    if s.get("corp"):
        return "corp"
    return None


def who(s: dict) -> str:
    return str(s.get("creator") or s.get("artist") or "")


def jround(x: float) -> int:
    """자바스크립트 Math.round와 같게 반올림."""
    return int(math.floor(x + 0.5))


# ---------------------------------------------------------------- 읽기와 검사

class DataError(Exception):
    pass


def parse_lines(text: str) -> list[dict]:
    songs = []
    for i, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except json.JSONDecodeError as e:
            raise DataError(f"songs.jsonl {i}번째 줄을 읽지 못했습니다: {e}") from None
        if isinstance(o.get("data"), dict):
            s = dict(o["data"])
            s["id"] = o.get("id")
        else:
            s = dict(o)
        songs.append(s)
    return songs


def load_songs() -> list[dict]:
    return parse_lines(DB_SONGS.read_text(encoding="utf-8"))


def validate(songs: list[dict]) -> list[str]:
    errs = []
    ids = set()
    for s in songs:
        sid = s.get("id")
        name = f"{sid} {s.get('title')!r}"
        if not isinstance(sid, str) or not sid:
            errs.append(f"id가 없는 곡: {s.get('title')!r}")
            continue
        if sid in ids:
            errs.append(f"id가 두 번 나옴: {sid}")
        ids.add(sid)
        for k in ("title", "artist"):
            if not isinstance(s.get(k), str) or not s.get(k).strip():
                errs.append(f"{name}: {k} 없음")
        if not is_day(s.get("released")):
            errs.append(f"{name}: 발매일(released) 형식이 YYYY-MM-DD가 아님")
        if s.get("addedAt") not in (None, "") and not is_day(s.get("addedAt")):
            errs.append(f"{name}: addedAt 형식이 YYYY-MM-DD가 아님")
        if s.get("url") and not URL.match(str(s.get("url"))):
            errs.append(f"{name}: url 형식이 이상함")
        v = s.get("views", {})
        if not isinstance(v, dict):
            errs.append(f"{name}: views가 객체가 아님")
            continue
        for w, n in v.items():
            if not is_day(w) or d(w).weekday() != 0:
                errs.append(f"{name}: views의 주 {w!r}가 월요일 날짜가 아님")
            if not isinstance(n, (int, float)) or isinstance(n, bool) or n < 0 or n != int(n):
                errs.append(f"{name}: views[{w}] = {n!r}는 0 이상의 정수가 아님")
    return errs


def previous_songs() -> list[dict] | None:
    """git에 마지막으로 커밋된 songs.jsonl. 없으면 None."""
    try:
        out = subprocess.run(
            ["git", "show", "HEAD:db/songs.jsonl"], cwd=ROOT, capture_output=True, check=True
        ).stdout.decode("utf-8")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    try:
        return parse_lines(out)
    except DataError:
        return None


def history_changes(old: list[dict], new: list[dict], before: str) -> list[str]:
    """before보다 앞선 주의 조회수 증가가 바뀐 곡. 옮겨 적다 생긴 실수를 잡으려는 검사."""
    o = {s["id"]: s for s in old if s.get("id")}
    out = []
    for s in new:
        p = o.get(s.get("id"))
        if not p:
            continue
        a, b = p.get("views") or {}, s.get("views") or {}
        for w in sorted(set(a) | set(b)):
            if w < before and a.get(w) != b.get(w):
                out.append(f"{s['id']} {s.get('title')!r} {w}: {a.get(w)} → {b.get(w)}")
    return out


# ---------------------------------------------------------------- 차트 계산

def views_of(s: dict, w: str) -> int:
    return int(num((s.get("views") or {}).get(w)))


def score_of(s: dict, w: str) -> dict:
    n = views_of(s, w)
    return {"views": n, "score": jround(math.sqrt(n))}  # 수노 버전 가산은 2026-12-01에 없앰


def cap_for(only_new: bool, w: str) -> int:
    if only_new:
        return 1 if w >= NEW1_FROM else CAP
    return CAP


def ranked(songs: list[dict], w: str, only_new: bool) -> list[dict]:
    end = add(w, 6)

    def elig(s):
        r = str(s.get("released") or "")
        if not (CUTOFF <= r <= end):
            return False
        if str(s.get("addedAt") or "") > end:
            return False
        if only_new and r < add(end, -(NEW_DAYS - 1)):
            return False
        return True

    rows = [{"s": s, **score_of(s, w)} for s in songs if elig(s)]
    rows.sort(key=lambda r: (-r["score"], str(r["s"].get("title", "")).casefold(), r["s"]["id"]))
    seen: dict[str, int] = {}
    out = []
    for r in rows:
        c = who(r["s"])
        seen[c] = seen.get(c, 0) + 1
        if seen[c] <= cap_for(only_new, w):
            out.append(r)
    return out


def song_out(r: dict) -> dict:
    s = r["s"]
    return {
        "id": s["id"],
        "title": s.get("title", ""),
        "artist": s.get("artist", ""),
        "creator": who(s),
        "url": s.get("url") if URL.match(str(s.get("url") or "")) else None,
        "kind": kind(s),
        "rank": r.get("rank"),
        "prev": r.get("prev"),
        "score": r["score"],
        "views": r["views"],
    }


def assign_ranks(rows: list[dict], prev_ranks: dict | None, key) -> None:
    k = 0
    for r in rows:
        if r.get("ex"):
            r["rank"] = None
            r["prev"] = None
        else:
            k += 1
            r["rank"] = k
            r["prev"] = prev_ranks.get(key(r)) if prev_ranks is not None else None


def creator_rows(song_rows: list[dict]) -> list[dict]:
    m: dict[str, dict] = {}
    for r in song_rows:
        c = who(r["s"])
        if not c:
            continue
        e = m.setdefault(c, {"name": c, "best": r, "total": 0, "ex": None})
        if kind(r["s"]):
            e["ex"] = kind(r["s"])
        e["total"] += r["score"]
        if r["score"] > e["best"]["score"]:
            e["best"] = r
    rows = list(m.values())
    rows.sort(key=lambda e: (-e["best"]["score"], -e["total"], e["name"].casefold()))
    return rows


def load_chart(w: str) -> dict | None:
    p = CHARTS / f"{w}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def prev_map(prev: dict | None, part: str) -> dict | None:
    if prev is None:
        return None
    if part == "creators":
        return {e["name"]: e["rank"] for e in prev.get("creators", []) if e.get("rank")}
    return {e["id"]: e["rank"] for e in prev.get(part, []) if e.get("rank")}


def build_week(songs: list[dict], w: str) -> dict:
    prev = load_chart(add(w, -7))
    chart = {
        "week": w,
        "end": add(w, 6),
        "announce": add(w, 7),
        "name": week_name(w),
        "pilot": w < BADGE_FROM,
        "hasPrev": prev is not None,
    }
    for part, only_new in (("all", False), ("new", True)):
        rows = ranked(songs, w, only_new)
        for r in rows:
            r["ex"] = bool(kind(r["s"]))
        assign_ranks(rows, prev_map(prev, part), key=lambda r: r["s"]["id"])
        chart[part] = [song_out(r) for r in rows]
        if part == "all":
            all_rows = rows

    crs = creator_rows(all_rows)
    for e in crs:
        e["ex"] = e["ex"] is not None
    pm = prev_map(prev, "creators")
    assign_ranks(crs, pm, key=lambda e: e["name"])
    chart["creators"] = [
        {
            "name": e["name"],
            "kind": kind_of_creator(e, all_rows),
            "rank": e["rank"],
            "prev": e["prev"],
            "score": e["best"]["score"],
            "total": e["total"],
            "best": {k: v for k, v in song_out(e["best"]).items() if k not in ("rank", "prev")},
        }
        for e in crs
    ]

    champ = None
    if not chart["pilot"]:
        top = next((x for x in chart["all"] if x["rank"] == 1), None)
        if top and top["score"] > 0:
            champ = {k: top[k] for k in ("id", "title", "artist", "creator", "url", "score")}
    chart["champion"] = champ
    return chart


def sub_news(songs: list[dict], c: dict) -> list[str]:
    """투고한 곡(sub·fromSub)이 그 주에 처음 종합 10위 안, 종합 1위, 신곡 차트 1위에 오르면 알릴 거리.
    이메일_안내문.md 6절 '순위 소식'으로 창작자에게 알린다."""
    subs = {s["id"] for s in songs if s.get("sub") or s.get("fromSub")}
    if not subs:
        return []
    past10 = set()
    for p in CHARTS.glob("*.json"):
        if p.stem < c["week"]:
            pc = json.loads(p.read_text(encoding="utf-8"))
            past10 |= {x["id"] for x in pc.get("all", []) if x.get("rank") and x["rank"] <= 10}
    out = []
    for x in c["all"]:
        if x["id"] in subs and x["rank"]:
            if x["rank"] == 1:
                out.append(f"종합 1위: 「{x['title']}」 · {x['artist']} (배지는 요청하면 보냄)")
            elif x["rank"] <= 10 and x["id"] not in past10:
                out.append(f"처음 종합 10위 안({x['rank']}위): 「{x['title']}」 · {x['artist']}")
    for x in c["new"]:
        if x["id"] in subs and x["rank"] == 1:
            out.append(f"신곡 차트 1위: 「{x['title']}」 · {x['artist']}")
    return out


def kind_of_creator(e: dict, rows: list[dict]):
    if not e["ex"]:
        return None
    for r in rows:
        if who(r["s"]) == e["name"] and kind(r["s"]):
            return kind(r["s"])
    return None


def has_chart_data(songs: list[dict], w: str) -> bool:
    return any(views_of(s, w) > 0 for s in songs)


# ---------------------------------------------------------------- 실행

def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def build_index(week_start: str) -> dict:
    files = sorted(CHARTS.glob("*.json"))
    weeks = []
    champs = []
    for f in files:
        c = json.loads(f.read_text(encoding="utf-8"))
        weeks.append({"week": c["week"], "name": c["name"], "pilot": c["pilot"]})
        if c.get("champion"):
            champs.append({"week": c["week"], "name": c["name"], **c["champion"]})
    weeks.sort(key=lambda x: x["week"], reverse=True)
    champs.sort(key=lambda x: x["week"], reverse=True)
    latest = weeks[0]["week"] if weeks else None
    return {
        "generated": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
        "latest": latest,
        "collecting": {"week": week_start, "name": week_name(week_start), "announce": add(week_start, 7)},
        "officialFrom": BADGE_FROM,
        "archive": [x["week"] for x in weeks if not x["pilot"]],
        "weeks": weeks,
        "champions": champs,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--expect", type=int, help="곡 수가 이 값이 아니면 멈춘다")
    ap.add_argument("--check", action="store_true", help="검사만 하고 쓰지 않는다")
    ap.add_argument("--rebuild", action="append", default=[], metavar="WEEK", help="이 주를 다시 만든다")
    ap.add_argument("--allow-history-change", action="store_true",
                    help="지난 주 조회수 증가가 바뀌어도 멈추지 않는다(운영자가 일부러 고쳤을 때만)")
    a = ap.parse_args(argv)

    try:
        songs = load_songs()
    except DataError as e:
        print("멈춤:", e)
        return 2
    meta = json.loads(DB_META.read_text(encoding="utf-8"))
    ws = meta.get("weekStart")
    if not is_day(ws) or d(ws).weekday() != 0:
        print(f"멈춤: db/meta.json의 weekStart {ws!r}가 월요일 날짜가 아닙니다")
        return 2

    errs = validate(songs)
    if a.expect is not None and len(songs) != a.expect:
        errs.append(f"곡 수가 {len(songs)}곡입니다. 데이터베이스는 {a.expect}곡입니다")
    if errs:
        print("멈춤: 데이터에 문제가 있습니다")
        for e in errs:
            print(" -", e)
        return 2

    closed = sorted({w for s in songs for w in (s.get("views") or {}) if w < ws})
    built = {p.stem for p in CHARTS.glob("*.json")}
    last_built = max(built) if built else ""

    old = previous_songs()
    if old is not None and last_built:
        ch = history_changes(old, songs, add(last_built, 7))
        if ch and not a.allow_history_change:
            print("멈춤: 이미 발표한 주의 조회수 증가가 지난 커밋과 다릅니다. 옮겨 적다 틀렸을 수 있습니다.")
            for c in ch:
                print(" -", c)
            print("데이터베이스를 다시 읽어 확인하고, 운영자가 일부러 고친 것이면 --allow-history-change를 붙이세요.")
            return 3

    todo = []
    for w in closed:
        if w in a.rebuild or (w not in built and w > last_built):
            if has_chart_data(songs, w):
                todo.append(w)
            else:
                print(f"{w} 주는 조회수 증가가 모두 0이라 건너뜁니다")
    for w in a.rebuild:
        if w not in closed:
            print(f"--rebuild {w}: 마감된 주가 아니라 건너뜁니다")

    report = []
    for w in todo:
        c = build_week(songs, w)
        n_rank = sum(1 for x in c["all"] if x["rank"])
        top = [x for x in c["all"] if x["rank"]][:5]
        report.append(f"{w} ({c['name']}{' 시범' if c['pilot'] else ''}): 종합 {len(c['all'])}곡(순위 {n_rank}), "
                      f"신곡 {len(c['new'])}곡, 창작자 {len(c['creators'])}팀")
        for x in top:
            report.append(f"   {x['rank']}. {x['title']} · {x['artist']} {x['score']}점 (+{x['views']:,})")
        news = sub_news(songs, c)
        report.append("   투고곡 소식: " + ("없음" if not news else f"{len(news)}건 (이메일_안내문 6절로 알림)"))
        report.extend("   - " + n for n in news)
        if not a.check:
            write_json(CHARTS / f"{w}.json", c)

    if not a.check:
        idx = build_index(ws)
        p = OUT / "index.json"
        old_idx = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        strip = lambda o: {k: v for k, v in (o or {}).items() if k != "generated"}
        if strip(old_idx) != strip(idx):   # 바뀐 것이 없으면 시각만 바꿔 쓰지 않는다
            write_json(p, idx)

    print(f"곡 {len(songs)}곡, 집계 중인 주 {ws}, 마감된 주 {', '.join(closed) or '없음'}")
    print("\n".join(report) if report else "새로 만든 주 없음")
    if a.check:
        print("(검사만 했습니다. 파일은 쓰지 않았습니다)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
