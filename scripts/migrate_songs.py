#!/usr/bin/env python3
"""예전 곡 목록(db/songs.jsonl, claude.ai 운영자 작업대 데이터베이스를 내보낸 것)을 data/songs.csv로 옮긴다.

API 전환 때 한 번(그리고 전환하는 날 최신 내보내기로 한 번 더) 쓴다.
조회수(views·total)와 쓰지 않는 칸(genre·mv·sample)은 옮기지 않는다.
data/songs.csv가 이미 있으면 그 파일의 note 칸은 곡 id가 같은 줄에 그대로 남긴다.

  python3 scripts/migrate_songs.py                  db/songs.jsonl → data/songs.csv
  python3 scripts/migrate_songs.py 다른/경로.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import songs as S  # noqa: E402


def main(argv: list[str]) -> int:
    src = Path(argv[0]) if argv else S.ROOT / "db" / "songs.jsonl"
    old_notes = {}
    if S.SONGS_CSV.exists():
        import csv
        with open(S.SONGS_CSV, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("id"):
                    old_notes[r["id"]] = r.get("note", "")
    rows = []
    for line in src.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        o = json.loads(line)
        d = dict(o["data"]) if isinstance(o.get("data"), dict) else dict(o)
        sid = o.get("id") or d.get("id")
        if d.get("sample"):
            continue
        artist = d.get("artist", "")
        creator = d.get("creator") or artist
        rows.append({
            "id": sid,
            "url": d.get("url", ""),
            "title": d.get("title", ""),
            "artist": artist,
            "creator": "" if creator == artist else creator,
            "released": d.get("released", ""),
            "added": d.get("addedAt", ""),
            "sub": "y" if (d.get("sub") or d.get("fromSub")) else "",
            "corp": "y" if d.get("corp") else "",
            "op": "y" if d.get("op") else "",
            "suno": d.get("suno", ""),
            "note": old_notes.get(sid, ""),
        })
    rows.sort(key=lambda r: (r["added"], r["creator"] or r["artist"], r["released"], r["title"]))
    S.write(rows)
    S.load()  # 옮긴 결과를 바로 검사한다
    print(f"{src} → {S.SONGS_CSV.relative_to(S.ROOT)}: {len(rows)}곡")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
