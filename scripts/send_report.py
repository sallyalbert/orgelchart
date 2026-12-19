#!/usr/bin/env python3
"""월요일 발표 메일 (오르골 차트)

월요일 갱신에서 신곡 1위를 발표하면, 운영자에게 메일 한 통을 보낸다.
  - 인스타그램 카드 5장(PNG)을 첨부
  - 본문: 인스타그램 캡션, 그날 요약(신곡·누적 상위, 투고곡 소식, 빠진 곡)
  - 경보(2026-12-14): 신곡 차트 팀 수가 2주 연속 ALERT_TEAMS(기본 8)팀 미만이면 제목 앞에 [경보]
  - 승인을 기다리는 투고(2026-12-14): 명단 밖 창작자의 투고 가운데 운영자가 아직 승인·거절하지 않은 곡 목록
  - 월간 숫자(2026-12-14): 그달 첫 월요일 발표 메일에 지난 숫자를 붙인다. 신곡 차트 팀 수(주별),
    투고 자동 진입·받지 못함, 신고 건수(네티파이 report 양식), 사람이 저장소를 고친 횟수(봇이 아닌 커밋)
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
COUNTS = ROOT / "data" / "new_counts.csv"
SUBS = ROOT / "data" / "submissions.csv"
SUMMARY = ROOT / "build" / "summary.md"
CARDS = ROOT / "site" / "cards"
FROM = "오르골 차트 <hello@orgelchart.com>"
DEFAULT_TO = "hello@orgelchart.com"


def strip_views(text: str) -> str:
    """요약에서 조회수 숫자를 뺀다: '— 12,345회', '(12,345회)'"""
    text = re.sub(r"\s*—\s*[\d,]+회", "", text)
    text = re.sub(r"\s*\([\d,]+회\)", "", text)
    return text


def read_rows(p: Path) -> list[dict]:
    if not p.exists():
        return []
    import csv
    with open(p, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def alert_line(limit: int) -> str:
    """신곡 차트 팀 수가 2주 연속 limit팀 미만이면 경보 문장"""
    counts = [r for r in read_rows(COUNTS) if r.get("teams", "").isdigit()]
    if len(counts) >= 2 and all(int(r["teams"]) < limit for r in counts[-2:]):
        return (f"오르골 신곡 차트가 2주 연속 {limit}팀 미만입니다({counts[-2]['teams']}팀 → {counts[-1]['teams']}팀). "
                "명단 고정을 다시 볼 때입니다: 창작자 등록제, 명단 늘리기, 신곡 기간 조정 가운데 고르면 됩니다.")
    return ""


def waiting_block() -> str:
    """운영자 승인을 기다리는 투고(명단 밖 창작자의 곡, data/submissions.csv의 wait). 없으면 빈 글자"""
    rows = [r for r in read_rows(SUBS) if r.get("status") == "wait"]
    if not rows:
        return ""
    lines = [f"── 승인을 기다리는 투고 {len(rows)}곡 ──"]
    lines += [f"- https://www.youtube.com/watch?v={r['video']} (투고 {r['day']}, "
              + (f"승인 요청 메일 {r['asked']})" if r.get("asked") else "승인 요청 메일 아직 못 보냄)") for r in rows]
    lines.append("'[오르골 차트 승인 요청]' 메일의 승인·거절 버튼으로 정해 주세요. "
                 "요청 메일이 오지 않았으면 깃허브 Secrets에 REVIEW_SECRET이 있는지 확인해 주세요.")
    return "\n".join(lines)


def first_monday(ann: dict) -> bool:
    """발표한 날(그 주 다음 월요일)이 그달 첫 월요일인지"""
    import datetime as dt
    d = dt.date.fromisoformat(ann["week"]) + dt.timedelta(days=7)
    return d.day <= 7


def reports_count(days: int = 30) -> str:
    """네티파이 report(신고) 양식의 최근 접수 수. 값이 없으면 '모름'"""
    import datetime as dt
    import urllib.parse
    token = os.environ.get("NETLIFY_AUTH_TOKEN", "").strip()
    site = os.environ.get("NETLIFY_SITE_ID", "").strip()
    if not (token and site):
        return "모름(네티파이 값 없음)"
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import notify as N
        api = "https://api.netlify.com/api/v1"
        forms = N._get(f"{api}/sites/{urllib.parse.quote(site)}/forms", token)
        form = next((f for f in forms if f.get("name") == "report"), None)
        if not form:
            return "0건"
        got = N._get(f"{api}/forms/{form['id']}/submissions?per_page=100", token) or []
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).isoformat()
        return f"{sum(1 for s in got if (s.get('created_at') or '') >= since)}건"
    except Exception as e:  # 메일은 보내야 하므로 숫자만 포기
        return f"모름({e})"


def human_commits(days: int = 30) -> str:
    """봇이 아닌 커밋 수(운영자·Claude가 PR로 고친 횟수). 저장소 기록이 얕으면 '모름'"""
    import subprocess
    try:
        out = subprocess.run(["git", "log", f"--since={days} days ago", "--format=%an"], cwd=ROOT,
                             capture_output=True, text=True, timeout=30).stdout.splitlines()
    except Exception:
        return "모름"
    if not out:
        return "0회"
    return f"{sum(1 for a in out if 'github-actions' not in a)}회"


def monthly(ann: dict) -> str:
    import datetime as dt
    counts = read_rows(COUNTS)[-5:]
    since = (dt.date.fromisoformat(ann["week"]) + dt.timedelta(days=7 - 30)).isoformat()
    subs = [r for r in read_rows(SUBS) if r.get("day", "") >= since]
    lines = ["── 이달의 숫자 (지난 30일) ──",
             "오르골 신곡 차트 팀 수(주별): " + (" → ".join(f"{r['week'][5:]} {r['teams']}팀" for r in counts) or "기록 없음"),
             f"투고: 진입 {sum(1 for r in subs if r['status'] == 'in')}곡 · 받지 못함 {sum(1 for r in subs if r['status'] == 'out')}곡"
             f" · 승인 기다림 {sum(1 for r in subs if r['status'] == 'wait')}곡",
             f"신고: {reports_count()}",
             f"사람이 저장소를 고친 횟수: {human_commits()}",
             "경보가 없고 숫자가 크게 바뀌지 않았으면 할 일은 없습니다."]
    return "\n".join(lines)


def compose(ann: dict, summary: str, caption: str, cards: list[Path]) -> dict:
    ch = ann.get("champion")
    pilot = " (시범)" if ann.get("pilot") else ""
    alert = alert_line(int(os.environ.get("ALERT_TEAMS", "8") or 8))
    head = ("[경보] " if alert else "") + f"[오르골 차트] {ann['name']}{pilot} 발표"
    subject = head + (f": 신곡 1위 「{ch['title']}」" if ch else "")
    parts = []
    if alert:
        parts.append("⚠ 경보: " + alert)
    parts.append(waiting_block())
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
    if first_monday(ann):
        parts.append(monthly(ann))
    parts.append("이 메일은 깃허브 Actions가 월요일 갱신 때 자동으로 보냅니다.")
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
