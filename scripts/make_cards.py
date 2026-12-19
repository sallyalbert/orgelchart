#!/usr/bin/env python3
"""오르골 차트 인스타그램 카드 뉴스(1080×1350) 만들기 (2026-12 API 전환판).

월요일 발표(build/announce.json)가 있을 때, 그 순간의 site/data/chart.json으로 카드 5장과 게시 문안을 만든다.
카드에는 조회수 숫자를 넣지 않는다(순위·곡명·창작자·발매일만). YouTube API로 받은 숫자는
30일 넘게 남길 수 없는데, 카드는 저장소와 인스타그램에 오래 남기 때문이다.

결과: site/cards/<주>/01-cover.png … 05-outro.png, caption.txt, meta.json. 최근 8주만 남긴다.
정식 운영 주(신곡 1위를 기록한 주)면 1위 배지도 build/badge-<주>.png로 만든다(투고곡이면 notify.py가 축하 메일에 붙임).
orgelchart.com/cards/ (메뉴에 없음, 검색 제외)에서 휴대폰으로 내려받는다.

필요한 것: playwright(파이썬)와 크로미움, 인터넷(구글 웹 글꼴).

  python3 scripts/make_cards.py          build/announce.json의 주
  python3 scripts/make_cards.py --keep 8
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
CHART = ROOT / "site" / "data" / "chart.json"
ANN = ROOT / "build" / "announce.json"
OUT = ROOT / "site" / "cards"
# 2026-12-19 운영자 결정: 표지(오르골 차트 1위) → 오르골 차트 TOP 5 → 오르골 신곡 차트 HOT 5 → 투고 안내 → 마지막 장.
# 카드에서는 누적 차트를 '오르골 차트', 신곡 차트를 '오르골 신곡 차트'로 부른다
SLIDES = [("cover", "01-cover"), ("all", "02-chart"), ("new", "03-new"), ("submit", "04-submit"), ("outro", "05-outro")]


def caption(c: dict, ann: dict) -> str:
    pilot = " (시범)" if ann.get("pilot") else ""
    lines = [f"🎵 오르골 차트 {ann['name']}{pilot}", ""]
    top = next((r for r in c["all"] if r.get("rank") == 1), None)
    if top:
        lines.append(f"오르골 차트 1위 「{top['title']}」 {top['artist']}")
    new1 = next((r for r in c["new"] if r.get("rank") == 1), None)
    if new1:
        lines.append(f"오르골 신곡 차트 1위 「{new1['title']}」 {new1['artist']}")
    lines += ["", "순위는 유튜브 누적 조회수 순 · 매일 한 번 갱신",
              "오르골 차트 전체 순위와 듣기: orgelchart.com (프로필 링크)", "차트 진입을 원하시면 투고: orgelchart.com/submit",
              "", "#오르골차트 #AI음악 #AI노래 #수노 #SunoAI #신곡차트"]
    return "\n".join(lines) + "\n"


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(root: Path = ROOT):
    h = functools.partial(Quiet, directory=str(root))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def render(dest: Path) -> list[Path]:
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
            for s, name in SLIDES:
                pg = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=1)
                pg.goto(f"{base}?s={s}", wait_until="networkidle")
                pg.wait_for_function("document.body.dataset.ready", timeout=30000)
                st = pg.evaluate("document.body.dataset.ready")
                if st != "1":
                    raise SystemExit(f"멈춤: {s} 카드를 그리지 못했습니다 ({st}). 글꼴(fonts.googleapis.com)에 연결되는지 확인하세요.")
                f = dest / f"{name}.png"
                pg.screenshot(path=str(f), clip={"x": 0, "y": 0, "width": 1080, "height": 1350})
                files.append(f)
                pg.close()
            b.close()
    finally:
        srv.shutdown()
    return files


def render_badge(week: str) -> Path | None:
    """사이트의 배지 페이지(/badge/?w=주)가 그린 PNG를 그대로 받아 build/badge-<주>.png로. 실패해도 카드는 계속."""
    import base64
    from playwright.sync_api import sync_playwright
    srv = serve(ROOT / "site")
    dest = ROOT / "build" / f"badge-{week}.png"
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/badge/?w={week}", wait_until="networkidle")
            pg.wait_for_selector("#out img", timeout=30000)
            data = pg.evaluate("""async () => {
                const r = await fetch(document.querySelector('#out img').src);
                const buf = new Uint8Array(await r.arrayBuffer());
                let s = ''; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
                return btoa(s);
            }""")
            b.close()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(base64.b64decode(data))
        return dest
    except Exception as e:  # noqa: BLE001
        print(f"::warning::1위 배지를 만들지 못했습니다({type(e).__name__}). 축하 메일에는 '답장 주시면 보내 드림'으로 나갑니다.")
        return None
    finally:
        srv.shutdown()


def update_index(keep: int) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    weeks = sorted([d for d in OUT.iterdir() if d.is_dir() and len(d.name) == 10], key=lambda d: d.name, reverse=True)
    for old in weeks[keep:]:
        shutil.rmtree(old)
    idx = {"weeks": []}
    for d in weeks[:keep]:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
        idx["weeks"].append({"week": d.name, "name": meta.get("name", d.name), "pilot": meta.get("pilot", False),
                             "files": sorted(p.name for p in d.glob("*.png"))})
    (OUT / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return idx


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", type=int, default=8, help="site/cards에 남길 주 수")
    a = ap.parse_args(argv)
    if not ANN.exists():
        print("이번 실행에는 월요일 발표가 없어 카드를 만들지 않습니다")
        return 0
    ann = json.loads(ANN.read_text(encoding="utf-8"))
    c = json.loads(CHART.read_text(encoding="utf-8"))
    dest = OUT / ann["week"]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    files = render(dest)
    (dest / "caption.txt").write_text(caption(c, ann), encoding="utf-8")
    (dest / "meta.json").write_text(json.dumps({"name": ann["name"], "pilot": ann.get("pilot", False)},
                                               ensure_ascii=False) + "\n", encoding="utf-8")
    update_index(a.keep)
    if ann.get("recorded"):
        badge = render_badge(ann["week"])
        if badge:
            print("1위 배지:", badge.relative_to(ROOT))
    print(f"{ann['week']} ({ann['name']}) 카드 {len(files)}장:")
    for f in files + [dest / "caption.txt"]:
        print("  ", f.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
