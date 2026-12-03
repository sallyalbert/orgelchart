#!/usr/bin/env python3
"""월요일 발표 메일 (오르골 차트)

월요일 오전 10시 실행에서 신곡 1위를 발표하면, 운영자에게 메일 한 통을 보낸다.
  - 인스타그램 카드 5장(PNG)을 첨부
  - 본문: 인스타그램 캡션, 그날 요약(신곡·누적 상위, 투고곡 소식, 빠진 곡)
요약의 조회수 숫자는 메일에 넣지 않는다(YouTube API 정책: 받은 통계를 30일 넘게 보관하지 않음. 메일함은 오래 남는다).

필요한 값: 환경 변수 RESEND_API_KEY(보내기 전용 키). 받는 주소는 REPORT_TO(없으면 hello@orgelchart.com).
키가 없으면 경고만 하고 끝낸다(차트 갱신은 실패시키지 않는다).

  python3 scripts/send_report.py            # build/announce.json이 있을 때만 보냄
  python3 scripts/send_report.py --dry-run  # 보내지 않고 내용만 보여 줌
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANN = ROOT / "build" / "announce.json"
SUMMARY = ROOT / "build" / "summary.md"
CARDS = ROOT / "site" / "cards"
FROM = "오르골 차트 <hello@orgelchart.com>"
DEFAULT_TO = "hello@orgelchart.com"


def strip_views(text: str) -> str:
    """요약에서 조회수 숫자를 뺀다: '— 12,345회', '(12,345회)'"""
    text = re.sub(r"\s*—\s*[\d,]+회", "", text)
    text = re.sub(r"\s*\([\d,]+회\)", "", text)
    return text


def compose(ann: dict, summary: str, caption: str, cards: list[Path]) -> dict:
    ch = ann.get("champion")
    pilot = " (시범)" if ann.get("pilot") else ""
    head = f"[오르골 차트] {ann['name']}{pilot} 발표"
    subject = head + (f": 신곡 1위 「{ch['title']}」" if ch else "")
    parts = []
    if cards:
        parts.append(f"인스타그램 카드 {len(cards)}장을 첨부했습니다. 아래 캡션과 함께 올리시면 됩니다.")
    else:
        parts.append("이번 주는 카드를 만들지 못했습니다. 깃허브 Actions 기록을 확인해 주세요.")
    parts.append("카드는 https://orgelchart.com/cards/ 에서도 내려받을 수 있습니다." if cards else "")
    if ann.get("news"):
        parts.append("투고곡 소식은 투고자에게 자동 메일로 보냈습니다. 아래 요약의 '투고자 자동 메일'에서 "
                     "'직접 보내 주세요'라고 나온 곡만 이메일_안내문 6절로 보내 주세요.")
    parts.append("── 인스타그램 캡션 ──\n" + caption.strip() if caption.strip() else "")
    parts.append("── 오늘 요약 (조회수 숫자는 뺐습니다) ──\n" + strip_views(summary).replace("### ", "").replace("## ", "").strip())
    parts.append("이 메일은 깃허브 Actions가 월요일 오전 10시 갱신 때 자동으로 보냅니다.")
    text = "\n\n".join(p for p in parts if p) + "\n"
    atts = [{"filename": f.name, "content": base64.b64encode(f.read_bytes()).decode("ascii")} for f in cards]
    return {"subject": subject, "text": text, "attachments": atts}


def send(key: str, to: str, msg: dict, idem: str) -> None:
    body = json.dumps({"from": FROM, "to": [to], "subject": msg["subject"], "text": msg["text"],
                       **({"attachments": msg["attachments"]} if msg["attachments"] else {})}).encode("utf-8")
    req = urllib.request.Request("https://api.resend.com/emails", data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "User-Agent": "orgelchart-report/1", "Idempotency-Key": idem})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                print(f"월요일 메일을 보냈습니다 ({r.status})")
                return
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            if e.code < 500 and e.code != 429:
                raise SystemExit(f"월요일 메일 실패: {e.code} {detail}")
            print(f"다시 시도합니다: {e.code}")
        except urllib.error.URLError as e:
            print(f"다시 시도합니다: {e.reason}")
        time.sleep(5 * (attempt + 1))
    raise SystemExit("월요일 메일 실패: 여러 번 시도했지만 보내지 못했습니다")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="보내지 않고 내용만 보여 줌")
    a = ap.parse_args(argv)
    if not ANN.exists():
        print("이번 실행에는 월요일 발표가 없어 메일을 보내지 않습니다")
        return 0
    ann = json.loads(ANN.read_text(encoding="utf-8"))
    summary = SUMMARY.read_text(encoding="utf-8") if SUMMARY.exists() else ""
    dest = CARDS / ann["week"]
    cards = sorted(dest.glob("*.png")) if dest.exists() else []
    caption = (dest / "caption.txt").read_text(encoding="utf-8") if (dest / "caption.txt").exists() else ""
    msg = compose(ann, summary, caption, cards)
    to = os.environ.get("REPORT_TO", "").strip() or DEFAULT_TO
    if a.dry_run:
        size = sum(len(x["content"]) for x in msg["attachments"])
        print(f"받는 곳: {to}\n제목: {msg['subject']}\n첨부: {[x['filename'] for x in msg['attachments']]} (약 {size * 3 // 4 // 1024}KB)\n")
        print(msg["text"])
        return 0
    key = os.environ.get("RESEND_API_KEY", "").strip()
    if not key:
        print("::warning::RESEND_API_KEY가 없어 월요일 메일을 보내지 않았습니다. 카드는 orgelchart.com/cards/ 에 있습니다.")
        return 0
    send(key, to, msg, f"report-{ann['week']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
