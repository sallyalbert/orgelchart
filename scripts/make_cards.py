#!/usr/bin/env python3
"""오르골 차트 인스타그램 이미지 만들기.

site/data/charts/<주>.json 으로 카드 뉴스(1080×1350)를 PNG로 만들고(투표용 스토리 1080×1920은 --poll일 때만, 지금은 보류),
게시 문안(caption.txt)을 함께 쓴다. 결과는 site/cards/<주>/ 에 저장되고,
orgelchart.com/cards/ (메뉴에 없음, 검색 제외)에서 휴대폰으로 내려받을 수 있다.

필요한 것: playwright(파이썬)와 크로미움, 인터넷(구글 웹 글꼴).

쓰는 법
  python3 scripts/make_cards.py              가장 최근 주
  python3 scripts/make_cards.py --week 2026-11-23
  python3 scripts/make_cards.py --keep 8     site/cards에는 최근 8주만 남긴다(기본 8)
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import shutil
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
OUT = ROOT / "site" / "cards"
# 파일 이름은 영문으로(주소와 윈도 호환), 한국어 이름은 site/cards/index.html이 붙인다
ORD = {"cover": "01-cover", "all-1": "02-top1-10", "all-2": "03-top11-20", "new": "04-new", "creators": "05-creators",
       "submit": "06-submit", "outro": "07-outro"}
POLL = 4        # 인스타그램 투표 스티커 선택지 수
POLL_MAX = 12   # 스토리 투표에 넣을 창작자 대표곡 수(4곡씩 최대 3장)
OPT_LEN = 20    # 투표 선택지 글자 수(넘으면 줄임)


def poll_songs(c: dict) -> list[dict]:
    """창작자마다 대표곡 1곡. 순위 없는 창작자(운영자 참여·기업 홍보곡)는 뺀다."""
    return [e["best"] for e in c.get("creators", []) if e.get("rank")][:POLL_MAX]


def short(t: str, n: int = OPT_LEN) -> str:
    return t if len(t) <= n else t[: n - 1] + "…"


def md(s: str) -> str:
    return f"{int(s[5:7])}월 {int(s[8:10])}일"


def slides_for(c: dict, poll: bool = False) -> list[str]:
    ranked = [r for r in c["all"] if r.get("rank")]
    out = ["cover", "all-1"]
    if len(ranked) > 10:
        out.append("all-2")
    if c.get("new"):
        out.append("new")
    if c.get("creators"):
        out.append("creators")
    out += ["submit", "outro"]
    if poll:  # 스토리 투표는 보류(2026-11-30). --poll을 붙일 때만 만든다
        pages = max(1, -(-len(poll_songs(c)) // POLL))
        out += [f"story-{i}" for i in range(1, pages + 1)]
    return out


def caption(c: dict, poll: bool = False) -> str:
    pilot = " (시범)" if c.get("pilot") else ""
    ranked = [r for r in c["all"] if r.get("rank")][:5]
    lines = [f"🎵 오르골 차트 {c['name']}{pilot} · {md(c['week'])} – {md(c['end'])}", ""]
    lines += [f"{r['rank']}위 「{r['title']}」 {r['artist']}" for r in ranked]
    lines += ["", "전체 순위와 듣기 링크: orgelchart.com (프로필 링크)", "곡 투고: orgelchart.com/submit",
              "", "#오르골차트 #AI음악 #AI노래 #수노 #SunoAI #주간차트"]
    if not poll:
        return "\n".join(lines) + "\n"
    songs = poll_songs(c)
    pages = max(1, -(-len(songs) // POLL))
    lines += ["", f"— 스토리 투표 선택지: {pages}장, 장마다 투표 스티커 하나 —", "질문: 이번 주 가장 좋았던 곡은?"]
    for p in range(pages):
        lines += ["", f"[{p + 1}/{pages}]"] + [f"{p * POLL + i + 1}. {short(r['title'])}" for i, r in enumerate(songs[p * POLL:(p + 1) * POLL])]
    return "\n".join(lines) + "\n"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    h = functools.partial(Quiet, directory=str(ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def render(week: str, slides: list[str], dest: Path) -> list[Path]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SystemExit("멈춤: playwright가 없습니다. pip install playwright && playwright install chromium")
    srv = serve()
    base = f"http://127.0.0.1:{srv.server_address[1]}/scripts/cards/card.html"
    files = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            for s in slides:
                story = s.startswith("story-")
                h = 1920 if story else 1350
                pg = b.new_page(viewport={"width": 1080, "height": h}, device_scale_factor=1)
                url = f"{base}?w={week}&s=story&p={s.split('-')[1]}" if story else f"{base}?w={week}&s={s}"
                pg.goto(url, wait_until="networkidle")
                pg.wait_for_function("document.body.dataset.ready", timeout=30000)
                st = pg.evaluate("document.body.dataset.ready")
                if st != "1":
                    err = pg.evaluate("document.body.dataset.err || ''")
                    raise SystemExit(f"멈춤: {s} 카드를 그리지 못했습니다 ({st}) {err}. "
                                     "글꼴(fonts.googleapis.com)에 연결되는지 확인하세요.")
                f = dest / (f"story-poll-{s.split('-')[1]}.png" if story else f"{ORD[s]}.png")
                pg.screenshot(path=str(f), clip={"x": 0, "y": 0, "width": 1080, "height": h})
                files.append(f)
                pg.close()
            b.close()
    finally:
        srv.shutdown()
    return files


def update_index(keep: int) -> dict:
    weeks = sorted([d for d in OUT.iterdir() if d.is_dir() and len(d.name) == 10], key=lambda d: d.name, reverse=True)
    for old in weeks[keep:]:
        shutil.rmtree(old)
    weeks = weeks[:keep]
    idx = {"weeks": []}
    for d in weeks:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
        idx["weeks"].append({"week": d.name, "name": meta.get("name", d.name), "pilot": meta.get("pilot", False),
                             "files": sorted(p.name for p in d.glob("*.png"))})
    (OUT / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return idx


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--week", help="주 월요일 (YYYY-MM-DD). 없으면 가장 최근 주")
    ap.add_argument("--keep", type=int, default=8, help="site/cards에 남길 주 수")
    ap.add_argument("--poll", action="store_true", help="스토리 투표 그림도 만든다(지금은 보류 중)")
    a = ap.parse_args(argv)
    week = a.week or json.loads((DATA / "index.json").read_text(encoding="utf-8")).get("latest")
    if not week:
        print("만들 차트가 없습니다")
        return 0
    cf = DATA / "charts" / f"{week}.json"
    if not cf.exists():
        print(f"멈춤: {cf.relative_to(ROOT)} 가 없습니다")
        return 2
    c = json.loads(cf.read_text(encoding="utf-8"))
    dest = OUT / week
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    files = render(week, slides_for(c, a.poll), dest)
    (dest / "caption.txt").write_text(caption(c, a.poll), encoding="utf-8")
    (dest / "meta.json").write_text(json.dumps({"name": c["name"], "pilot": c.get("pilot", False)}, ensure_ascii=False) + "\n",
                                    encoding="utf-8")
    update_index(a.keep)
    print(f"{week} ({c['name']}) 카드 {len(files)}장:")
    for f in files:
        print("  ", f.relative_to(ROOT))
    print("  ", (dest / "caption.txt").relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
