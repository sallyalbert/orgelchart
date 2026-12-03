#!/usr/bin/env python3
"""투고 때 받은 커버 이미지를 사이트에 넣거나 뺀다.

커버는 창작자가 투고 양식에서 '사이트와 인스타그램에서 쓰는 것에 동의'하고 보낸 이미지만 쓴다.
유튜브 썸네일 등 남의 이미지는 넣지 않는다.

  python3 scripts/add_cover.py <곡 id 또는 유튜브 주소> <이미지 파일>   넣기(같은 곡이면 바꾸기)
  python3 scripts/add_cover.py --remove <곡 id 또는 유튜브 주소>        빼기(빼 달라는 요청)
  python3 scripts/add_cover.py --list                                    목록

이미지는 가운데를 정사각형으로 잘라 600×600 JPEG로 줄이고, 사진 정보(EXIF 등)는 지운다.
결과: site/covers/<곡 id>.jpg 와 site/data/covers.json ({"<곡 id>": "<파일 이름>"}).
차트·카드는 covers.json에 있는 곡만 오르골 그림 대신 커버로 보여 준다.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "site" / "covers"
INDEX = ROOT / "site" / "data" / "covers.json"
SONGS = ROOT / "data" / "songs.csv"
SIZE = 600
YT = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/)|youtu\.be/)([\w-]{11})")
ID = re.compile(r"^[\w-]{1,80}$")


def song_id(x: str) -> str:
    m = YT.search(x)
    if m:
        return "yt_" + m.group(1)
    if ID.match(x):
        return x
    raise SystemExit(f"멈춤: 곡 id나 유튜브 주소가 아닙니다: {x!r}")


def known() -> dict[str, str]:
    import csv
    out = {}
    if SONGS.exists():
        with open(SONGS, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                m = YT.search(r.get("url") or "")
                sid = r.get("id") or (f"yt_{m.group(1)}" if m else "")
                if sid:
                    out[sid] = f"{r.get('title', '')} · {r.get('artist', '')}"
    return out


def write_index() -> dict[str, str]:
    m = {p.stem: p.name for p in sorted(DIR.glob("*.jpg"))}
    INDEX.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return m


def add(sid: str, src: Path) -> None:
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise SystemExit("멈춤: Pillow가 없습니다. pip install pillow")
    if not src.is_file():
        raise SystemExit(f"멈춤: 파일이 없습니다: {src}")
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)            # 휴대폰 사진의 회전 정보를 반영한 뒤
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        w, h = im.size
        if min(w, h) < 300:
            print(f"알림: 이미지가 작습니다({w}×{h}). 흐리게 보일 수 있습니다.")
        im = ImageOps.fit(im, (SIZE, SIZE), Image.LANCZOS)
        DIR.mkdir(parents=True, exist_ok=True)
        out = DIR / f"{sid}.jpg"
        im.save(out, "JPEG", quality=85, optimize=True, progressive=True)   # 새로 저장하므로 EXIF는 남지 않는다
    write_index()
    print(f"넣음: {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("song", nargs="?", help="곡 id(yt_...) 또는 유튜브 주소")
    ap.add_argument("image", nargs="?", type=Path, help="커버 이미지 파일")
    ap.add_argument("--remove", metavar="SONG", help="이 곡의 커버를 뺀다")
    ap.add_argument("--list", action="store_true", help="커버가 있는 곡 목록")
    a = ap.parse_args(argv)
    names = known()

    if a.list:
        m = write_index()
        for sid in m:
            print(sid, names.get(sid, "(데이터베이스 내보내기에 아직 없음)"))
        print(f"커버 {len(m)}곡")
        return 0
    if a.remove:
        sid = song_id(a.remove)
        p = DIR / f"{sid}.jpg"
        if p.exists():
            p.unlink()
            print(f"뺌: {p.relative_to(ROOT)}")
        else:
            print(f"{sid}: 커버가 없습니다")
        write_index()
        return 0
    if not a.song or not a.image:
        ap.error("곡과 이미지 파일을 함께 주세요")
    sid = song_id(a.song)
    if sid not in names:
        print(f"알림: {sid}는 data/songs.csv에 아직 없습니다(곡을 먼저 실어야 차트에 커버가 보입니다).")
    else:
        print(f"곡: {names[sid]}")
    add(sid, a.image)
    return 0


if __name__ == "__main__":
    sys.exit(main())
