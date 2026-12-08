#!/usr/bin/env python3
"""YouTube Data API로 곡마다 누적 조회수를 받아 build/views.json에 쓴다.

키는 환경 변수 YOUTUBE_API_KEY로만 받는다(깃허브 Actions 비밀값). 키를 화면이나 파일에 남기지 않는다.
build/ 폴더는 저장소에 올리지 않는다(.gitignore). YouTube API 정책상 다른 채널의 조회수는
30일 넘게 저장할 수 없으므로, 받은 숫자는 그날 배포 파일을 만드는 데만 쓴다.

요청: videos.list(part=statistics), 한 번에 영상 50개. 요청 1번에 할당량 1단위(하루 기본 10,000단위).

  python3 scripts/fetch_views.py                  API로 받기
  python3 scripts/fetch_views.py --mock db/songs.jsonl   시험용: 예전 데이터베이스의 마지막 누적 조회수로 대신한다

결과 build/views.json
  {"fetchedAt": "2026-12-08T10:00:12+09:00", "source": "youtube-api",
   "videos": {"<영상 ID>": 1234567, ...}, "missing": ["<영상 ID>", ...]}
  missing: API가 돌려주지 않은 영상(지웠거나 비공개로 바꾼 영상)
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import songs as S  # noqa: E402

OUT = S.ROOT / "build" / "views.json"
API = "https://www.googleapis.com/youtube/v3/videos"
KST = dt.timezone(dt.timedelta(hours=9))
BATCH = 50


def now_kst() -> str:
    return dt.datetime.now(KST).isoformat(timespec="seconds")


def call(ids: list[str], key: str) -> dict:
    q = urllib.parse.urlencode({"part": "statistics", "id": ",".join(ids), "maxResults": BATCH, "key": key})
    req = urllib.request.Request(f"{API}?{q}", headers={"Accept": "application/json"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body).get("error", {})
                reason = ",".join(x.get("reason", "") for x in err.get("errors", [])) or err.get("status", "")
                msg = err.get("message", "")
            except ValueError:
                reason, msg = "", body[:200]
            if e.code >= 500:
                last = f"HTTP {e.code} {reason}"
                time.sleep(5 * (attempt + 1))
                continue
            # 400·403: 키가 틀렸거나 할당량을 넘었거나 API를 켜지 않은 경우. 다시 해도 같다
            raise SystemExit(f"멈춤: YouTube API가 요청을 거절했습니다 (HTTP {e.code} {reason}). {msg}")
        except (urllib.error.URLError, TimeoutError) as e:
            last = f"연결 실패: {getattr(e, 'reason', e)}"
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"멈춤: YouTube API에 연결하지 못했습니다 ({last})")


def fetch(vids: list[str], key: str) -> tuple[dict, list[str]]:
    got: dict[str, int] = {}
    for i in range(0, len(vids), BATCH):
        part = vids[i:i + BATCH]
        data = call(part, key)
        for it in data.get("items", []):
            v = (it.get("statistics") or {}).get("viewCount")
            if v is not None and str(v).isdigit():
                got[it["id"]] = int(v)
    missing = [v for v in vids if v not in got]
    return got, missing


def mock(vids: list[str], path: Path) -> tuple[dict, list[str]]:
    got = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        o = json.loads(line)
        d = o.get("data") if isinstance(o.get("data"), dict) else o
        vid = S.video_id(d.get("url", ""))
        if vid and isinstance(d.get("total"), int):
            got[vid] = d["total"]
    return {v: got[v] for v in vids if v in got}, [v for v in vids if v not in got]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mock", type=Path, help="시험용: 이 jsonl의 total 값을 조회수로 쓴다(API를 부르지 않음)")
    a = ap.parse_args(argv)
    try:
        songs = S.load_all()
    except ValueError as e:
        print("멈춤:", e)
        return 2
    vids = sorted({s["video"] for s in songs if s["video"]})
    if a.mock:
        got, missing = mock(vids, a.mock)
        source = "mock"
    else:
        key = os.environ.get("YOUTUBE_API_KEY", "").strip()
        if not key:
            print("멈춤: YOUTUBE_API_KEY가 없습니다. 깃허브 저장소 Settings → Secrets에 넣어 주세요.")
            return 2
        got, missing = fetch(vids, key)
        source = "youtube-api"
    if vids and not got:
        print("멈춤: 조회수를 하나도 받지 못했습니다. 키와 API 사용 설정을 확인하세요.")
        return 2
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"fetchedAt": now_kst(), "source": source, "videos": got, "missing": missing},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"영상 {len(vids)}개 중 {len(got)}개 조회수 받음 ({source}, 요청 {-(-len(vids) // BATCH)}번)")
    for v in missing:
        print(f"  받지 못함(지웠거나 비공개일 수 있음): {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
