"""오르골 차트 곡 목록(data/songs.csv) 읽기와 검사. 다른 스크립트가 함께 쓴다.

data/songs.csv 는 곡 목록의 원본이다(2026-12 API 전환부터). 조회수는 여기에 적지 않는다.
YouTube API로 받은 조회수는 30일 넘게 저장할 수 없어서, 매일 새로 받아 배포 파일에만 쓴다.

칸
  id        곡 id. 유튜브 곡은 yt_<영상 ID> (비워 두면 url에서 만든다)
  url       유튜브 영상 주소 (watch, youtu.be, shorts 모두 됨)
  title     곡명 (운영자가 적은 그대로 보여 준다)
  artist    아티스트 이름 (화면에 보이는 이름)
  creator   창작자 이름. 곡 수 제한(누적 3곡, 신곡 1곡)을 셀 때 쓴다. 비우면 artist와 같다
  released  발매일 YYYY-MM-DD. 한국 시간으로 처음 공개된 날
  added     차트에 올린 날 YYYY-MM-DD. 올린 뒤 7일 동안 NEW 표시
  sub       투고한 곡이면 y
  corp      기업 홍보곡이면 y (순위 없이 '–')
  op        운영자 참여 곡이면 y (순위 없이 '–')
  suno      수노 버전(아는 경우, 기록용). v6-mini(무료 플랜)는 받지 않는다
  music     음원 주소(멜론·지니·스포티파이 등). 투고 양식의 '음원 주소'를 그대로 넣는다.
            투고곡(sub=y)에만 '음원 듣기' 버튼으로 보인다. 운영자가 찾은 곡에는 넣지 않는다 (2026-12-04)
  note      운영자 메모 (화면에 나오지 않음)
"""

from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SONGS_CSV = ROOT / "data" / "songs.csv"
ALL_CSV = ROOT / "build" / "songs_all.csv"   # collect.py가 만든 자동 수록 결과(손 곡 + 자동 곡)
FIELDS = ["id", "url", "title", "artist", "creator", "released", "added", "sub", "corp", "op", "suno", "music", "note"]
YT = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/)|youtu\.be/)([\w-]{11})")
DAY = re.compile(r"^\d{4}-\d\d-\d\d$")
YES = {"y", "yes", "true", "1", "예", "o"}
HTTPS = re.compile(r"^https://[^\s<>\"']+$", re.I)


def video_id(url: str) -> str | None:
    m = YT.search(str(url or ""))
    return m.group(1) if m else None


def yes(x) -> bool:
    return str(x or "").strip().lower() in YES


def is_day(s) -> bool:
    if not isinstance(s, str) or not DAY.match(s):
        return False
    try:
        dt.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def load(path: Path = SONGS_CSV) -> list[dict]:
    """곡 목록을 읽어 다듬은 사전 목록으로 돌려준다. 문제가 있으면 ValueError."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        missing = [k for k in ("url", "title", "artist", "released") if k not in (rd.fieldnames or [])]
        if missing:
            raise ValueError(f"songs.csv에 칸이 없습니다: {', '.join(missing)}")
        rows = list(rd)
    songs, errs, ids = [], [], set()
    for i, r in enumerate(rows, 2):  # 1번 줄은 머리글
        r = {k: (v or "").strip() for k, v in r.items() if k}
        if not any(r.values()):
            continue
        vid = video_id(r.get("url"))
        sid = r.get("id") or (f"yt_{vid}" if vid else "")
        where = f"{i}번째 줄 {r.get('title')!r}"
        if not vid:
            errs.append(f"{where}: 유튜브 주소가 아닙니다 ({r.get('url')!r})")
        if sid and vid and sid != f"yt_{vid}":
            errs.append(f"{where}: id {sid}가 주소의 영상 ID와 다릅니다")
        if sid in ids:
            errs.append(f"{where}: 같은 곡이 두 번 있습니다 ({sid})")
        ids.add(sid)
        for k in ("title", "artist"):
            if not r.get(k):
                errs.append(f"{where}: {k} 칸이 비었습니다")
        if not is_day(r.get("released")):
            errs.append(f"{where}: 발매일(released)이 YYYY-MM-DD가 아닙니다")
        if r.get("added") and not is_day(r.get("added")):
            errs.append(f"{where}: 올린 날(added)이 YYYY-MM-DD가 아닙니다")
        if str(r.get("suno", "")).lower() == "v6-mini":
            errs.append(f"{where}: v6-mini(무료 플랜) 곡은 받지 않습니다")
        if r.get("music") and not HTTPS.match(r["music"]):
            errs.append(f"{where}: 음원 주소(music)는 https://로 시작하는 주소여야 합니다 ({r['music']!r})")
        if yes(r.get("corp")) and yes(r.get("op")):
            errs.append(f"{where}: 기업 홍보곡과 운영자 참여를 함께 켤 수 없습니다")
        songs.append({
            "id": sid,
            "video": vid,
            "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
            "title": r.get("title", ""),
            "artist": r.get("artist", ""),
            "creator": r.get("creator") or r.get("artist", ""),
            "released": r.get("released", ""),
            "added": r.get("added", ""),
            "sub": yes(r.get("sub")),
            "kind": "op" if yes(r.get("op")) else "corp" if yes(r.get("corp")) else None,
            "suno": r.get("suno", "").lower(),
            "music": r.get("music", ""),
        })
    if errs:
        raise ValueError("songs.csv에 문제가 있습니다:\n - " + "\n - ".join(errs))
    return songs


def load_all() -> list[dict]:
    """차트에 쓸 곡 목록. collect.py가 만든 build/songs_all.csv가 있으면 그것을, 없으면 data/songs.csv를 읽는다."""
    return load(ALL_CSV if ALL_CSV.exists() else SONGS_CSV)


def write(rows: list[dict], path: Path = SONGS_CSV) -> None:
    """엑셀에서 한글이 깨지지 않게 BOM을 붙여 쓴다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
