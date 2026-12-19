#!/usr/bin/env python3
"""오르골 차트 인스타그램 카드 뉴스(1080×1350) 만들기 (2026-12 API 전환판).

월요일 발표(build/announce.json)가 있을 때, 그 순간의 site/data/chart.json으로 카드 6장과 게시 문안을 만든다.
카드에는 조회수 숫자를 넣지 않는다(순위·곡명·창작자·발매일만). YouTube API로 받은 숫자는
30일 넘게 남길 수 없는데, 카드는 저장소와 인스타그램에 오래 남기 때문이다.

결과: site/cards/<주>/01-cover.png … 06-outro.png, caption.txt, meta.json. 최근 8주만 남긴다.
정식 운영 주면 1위 배지도 만든다(2026-12-19: 두 차트 모두 매주): 오르골 신곡 차트 1위 build/badge-<주>.png,
오르골 차트 1위 build/badge-all-<주>.png. 투고곡이면 notify.py가 1위 소식 메일에 붙인다. 그 밖에는 요청하면 보낸다.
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
# 2026-12-19 운영자 결정: 표지(오르골 차트 1위, 아래에 이번 주 신곡 1위 한 줄) → 오르골 차트 TOP 5 →
# 이번 주 신곡 1위(한 장) → 오르골 신곡 차트 HOT 5 → 투고 안내 → 마지막 장.
# 카드에서는 누적 차트를 '오르골 차트', 신곡 차트를 '오르골 신곡 차트'로 부른다
SLIDES = [("cover", "01-cover"), ("all", "02-chart"), ("new1", "03-new1"), ("new", "04-new"), ("submit", "05-submit"),
          ("outro", "06-outro")]
TOP = 5   # 카드·캡션에 싣는 곡 수 (card.html의 TOP과 같게)


def caption(c: dict, ann: dict) -> str:
    """카드와 같은 순서로 두 차트 5위까지 곡명·창작자를 모두 적는다(카드는 5곡이라 이름이라도 더 알리려고, 2026-12-19).
    순위 없는 곡(운영자 참여·기업 홍보곡)은 캡션에서 뺀다."""
    pilot = " (시범)" if ann.get("pilot") else ""
    lines = [f"🎵 오르골 차트 {ann['name']}{pilot}"]
    for head, rows in ((f"오르골 차트 TOP {TOP}", c["all"]), (f"오르골 신곡 차트 HOT {TOP}", c["new"])):
        top = [r for r in rows if r.get("rank") and r["rank"] <= TOP]
        if top:
            lines += ["", f"[{head}]", *[f"{r['rank']}위 「{r['title']}」 {r['artist']}" for r in top]]
    lines += ["", "순위는 유튜브 누적 조회수 순 · 매일 한 번 갱신",
              f"{TOP + 1}위 아래와 전체 순위·듣기: orgelchart.com (프로필 링크)", "차트 진입을 원하시면 투고: orgelchart.com/submit",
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


CARD_BADGES = ROOT / "build" / "card_badges.json"   # 카드의 1위 칸에 넣을 배지(정식 주만). card.html이 읽는다


def render_badge(week: str, kind: str = "new", plain: bool = False) -> Path | None:
    """사이트의 배지 페이지(/badge/?w=주&k=new|all)가 그린 PNG를 그대로 받아 build/에. 실패해도 카드는 계속.
    new(오르골 신곡 차트 1위) → build/badge-<주>.png, all(오르골 차트 1위) → build/badge-all-<주>.png
    plain=True(곡명·창작자 뺀 카드용) → build/badge-card-<new|all>-<주>.png"""
    import base64
    from playwright.sync_api import sync_playwright
    srv = serve(ROOT / "site")
    dest = ROOT / "build" / (f"badge-card-{kind}-{week}.png" if plain else
                             f"badge-{week}.png" if kind == "new" else f"badge-all-{week}.png")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/badge/?w={week}&k={kind}{'&plain=1' if plain else ''}",
                    wait_until="networkidle")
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
        print(f"::warning::1위 배지({kind})를 만들지 못했습니다({type(e).__name__}). 소식 메일에는 '답장 주시면 보내 드림'으로 나갑니다.")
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
    # 정식 주면 카드의 1위 칸(표지·이번 주 신곡 1위)에 배지를 넣는다 (2026-12-19). 시범 주는 오르골 그림 그대로
    kinds = [k for k, ok in (("all", ann.get("leader")), ("new", ann.get("recorded"))) if ok]
    card_badges = {}
    for kind in kinds:
        f = render_badge(ann["week"], kind, plain=True)
        if f:
            card_badges[kind] = "/" + f.relative_to(ROOT).as_posix()
    CARD_BADGES.write_text(json.dumps(card_badges) + "\n", encoding="utf-8")
    files = render(dest)
    (dest / "caption.txt").write_text(caption(c, ann), encoding="utf-8")
    (dest / "meta.json").write_text(json.dumps({"name": ann["name"], "pilot": ann.get("pilot", False)},
                                               ensure_ascii=False) + "\n", encoding="utf-8")
    update_index(a.keep)
    for kind in kinds:
        badge = render_badge(ann["week"], kind)
        if badge:
            print(f"1위 배지({kind}):", badge.relative_to(ROOT))
    print(f"{ann['week']} ({ann['name']}) 카드 {len(files)}장:")
    for f in files + [dest / "caption.txt"]:
        print("  ", f.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
