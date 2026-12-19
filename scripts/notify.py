#!/usr/bin/env python3
"""투고자에게 가는 자동 메일 (오르골 차트): 수록 알림과 순위 소식

build_charts.py가 만든 build/notices.json을 읽어, 차트 갱신이 끝난 뒤(배포 뒤) 보낸다.
  listed  수록 알림: 투고곡이 차트에 처음 진입했을 때 (매일 갱신 때)
  all10   처음 누적 차트 10위 안에 진입 (월요일 발표 때)
  all1    처음 누적 차트 1위 (월요일 발표 때)
  new1    그 주 신곡 1위 (월요일 발표 때)

받는 주소는 저장소에 두지 않는다. 그때마다 네티파이 투고 양식(song-submission)의 접수 기록에서
유튜브 영상 ID가 같은 가장 최근 투고의 이메일을 찾아 쓴다. 영상 ID로 못 찾으면 곡명+아티스트가 같은 투고로 찾는다
(투고와 다른 영상 링크로 차트에 넣었을 때). 주소는 화면·기록·파일 어디에도 찍지 않는다.

기록: 수록 알림을 보냈거나, 투고 기록을 찾지 못하면 data/milestones.csv에 (곡 id, listed)를 남긴다.
      보내기에 실패하면 남기지 않아 다음 갱신 때 다시 보낸다.
      순위 소식은 build_charts.py가 월요일 발표 때 이미 기록한다(실패하면 요약에 '직접 보내 주세요'로 나옴).
메일을 그만 받겠다는 투고자는 data/milestones.csv에 '곡 id,optout,날짜' 한 줄을 넣으면 그 곡의 메일을 모두 멈춘다.

필요한 값(환경 변수): RESEND_API_KEY, NETLIFY_AUTH_TOKEN, NETLIFY_SITE_ID

  python3 scripts/notify.py              보내기
  python3 scripts/notify.py --dry-run    보내지 않고 받을 메일 내용만 보기(네티파이도 부르지 않음)
"""
from __future__ import annotations

import argparse
import base64
import csv
import html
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

ROOT = S.ROOT
NOTICES = ROOT / "build" / "notices.json"
RESULT = ROOT / "build" / "notices_result.json"
SUMMARY = ROOT / "build" / "summary.md"
MILES = ROOT / "data" / "milestones.csv"
COVERS = ROOT / "site" / "data" / "covers.json"
MILE_F = ["id", "kind", "week"]
FORM = "song-submission"
FROM = "오르골 차트 <hello@orgelchart.com>"
REPLY_TO = "hello@orgelchart.com"
SITE = "https://orgelchart.com"
UA = "orgelchart-notify/1"


# ---------------------------------------------------------------- 메일 내용

def _box(title: str, rows: list[tuple[str, str, str | None]]) -> str:
    tr = "\n".join(
        f'<tr><td style="padding:4px 16px 4px 0;color:#555;white-space:nowrap;vertical-align:top">{html.escape(k)}</td>'
        f'<td style="padding:4px 0;color:#222;word-break:break-all">'
        + (f'<a href="{html.escape(link)}" style="color:#1a5fb4">{html.escape(v)}</a>' if link else html.escape(v))
        + "</td></tr>"
        for k, v, link in rows)
    return ('<table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:separate;width:100%;'
            'margin:0 0 16px;background:#f5f4f0;border:1px solid #dcdad3;border-radius:8px">'
            '<tr><td style="padding:14px 18px">'
            f'<div style="margin:0 0 6px;font-size:13px;font-weight:bold;color:#444">{html.escape(title)}</div>'
            f'<table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:14px">{tr}</table>'
            '</td></tr></table>')


def _wrap(paras: list[str]) -> str:
    return ('<div style="font-family:-apple-system,BlinkMacSystemFont,\'Apple SD Gothic Neo\',\'Malgun Gothic\',sans-serif;'
            'font-size:15px;line-height:1.7;color:#222;max-width:560px">' + "\n".join(paras) + "</div>")


def _p(s: str, small: bool = False) -> str:
    st = "margin:0 0 14px" + (";color:#555;font-size:13px" if small else "")
    return f'<p style="{st}">{s}</p>'


def _ul(items: list[str]) -> str:
    return '<ul style="margin:0 0 14px;padding-left:20px">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


def _sign(closing: str) -> str:
    """마지막 인사와 '오르골 차트 드림'. 자동 메일 안내(AUTO)는 그 아래 맨 끝에 작게."""
    return (_p(closing) + f'<p style="margin:0 0 18px">오르골 차트 드림<br><a href="{SITE}/">orgelchart.com</a></p>'
            + f'<p style="margin:0;color:#555;font-size:13px">{AUTO}</p>')


def _sign_text(closing: str) -> list[str]:
    return [closing, "", "오르골 차트 드림", f"{SITE}/", "", AUTO]


AUTO = "이 메일은 차트 갱신 때 자동으로 보내 드리는 메일입니다. 답장은 운영자가 직접 읽습니다."


def rank_text(n: dict) -> str:
    k = n["kind"]
    if k == "listed":
        parts = []
        if n.get("rankAll"):
            parts.append(f"오르골 차트 {n['rankAll']}위")
        if n.get("rankNew"):
            parts.append(f"오르골 신곡 차트 {n['rankNew']}위")
        return " · ".join(parts)
    if k == "all10":
        return f"오르골 차트 {n['rank']}위"
    if k == "all1":
        return "오르골 차트 1위"
    return f"{n['name']} 오르골 신곡 차트 1위" + ("" if n.get("official") else " (시범 운영 기간)")


ORDER = {"listed": 0, "all1": 1, "new1": 2, "all10": 3}


def _lead_rank(n: dict) -> tuple[str, str]:
    """(제목에 쓸 말, 첫 문장에 쓸 말)"""
    if n["kind"] == "all10":
        return "오르골 차트 10위 안에 진입했습니다", f"오르골 차트 {n['rank']}위로 10위 안에 진입했습니다"
    if n["kind"] == "all1":
        return ("오르골 차트 1위에 올랐습니다",) * 2
    return (f"{n['name']} 오르골 신곡 차트 1위에 올랐습니다",) * 2


def _also(n: dict, after_listed: bool) -> str:
    """같은 날 소식이 겹칠 때 덧붙이는 문장"""
    if n["kind"] == "all10":
        return f"오르골 차트{'에는' if after_listed else '에서도'} {n['rank']}위로 10위 안에 진입했습니다."
    if n["kind"] == "all1":
        return "오르골 차트에는 1위로 진입했습니다." if after_listed else "오르골 차트에서도 1위에 올랐습니다."
    return f"{n['name']} 오르골 신곡 차트 1위에도 올랐습니다."


BADGE_ATTACHED = "1위 배지 이미지를 붙여 보내 드립니다. 썸네일이나 앨범 소개에 자유롭게 쓰세요."
BADGE_BY_REPLY = "이 메일에 답장을 주시면 1위 배지 이미지를 보내 드리겠습니다."


BADGE_KINDS = {"new1": "badge-{week}.png", "all1": "badge-all-{week}.png"}   # 2026-12-19: 두 차트 1위 모두 배지


def badge_file(group: list[dict]) -> list[Path]:
    """정식 운영 1위 소식(오르골 신곡 차트 1위 new1, 처음 오르골 차트 1위 all1)이면 make_cards.py가 만든 배지 PNG들"""
    out = []
    for n in group:
        if n["kind"] in BADGE_KINDS and n.get("official"):
            f = ROOT / "build" / BADGE_KINDS[n["kind"]].format(week=n["week"])
            if f.exists() and f.stat().st_size > 1000:
                out.append(f)
    return out


def compose(group: list[dict], cover: bool = False, badge_attached: bool = False) -> dict:
    """같은 곡의 소식(수록 알림·순위 소식)을 메일 한 통으로"""
    group = sorted(group, key=lambda n: ORDER[n["kind"]])
    top, rest = group[0], group[1:]
    title, artist = top["title"], top["artist"]
    hi = f"안녕하세요, {artist}님. 오르골 차트입니다."
    badge = any(n["kind"] in BADGE_KINDS and n.get("official") for n in group)

    if top["kind"] == "listed":
        rows = [("곡명", title, None), ("아티스트", artist, None)]
        if rank_text(top):
            rows.append(("순위", rank_text(top), None))
        rows.append(("차트 보기", "orgelchart.com", f"{SITE}/"))
        subject = f"[오르골 차트] 차트에 진입했습니다: 「{title}」"
        lead = "투고해 주신 곡이 오르골 차트에 진입했습니다. 투고해 주셔서 고맙습니다."
        cheer = " ".join(_also(n, True) for n in rest) + " 축하드립니다!" if rest else ""
        bullets = ["순위는 매일 한 번 바뀝니다. 처음 오르골 차트 10위 안에 진입하거나 오르골 차트·오르골 신곡 차트 1위에 오르면 이메일로 알려 드리겠습니다."]
        if badge:
            bullets.append(BADGE_ATTACHED if badge_attached else BADGE_BY_REPLY)
        if cover:
            bullets.append("보내 주신 커버는 차트와 인스타그램 카드에서 오르골 그림 대신 쓰겠습니다.")
        bullets.append(f'차트 안내: <a href="{SITE}/about/">orgelchart.com/about</a>')
        ask = "괜찮으시다면 영상 설명란에 아래 한 줄 부탁드립니다. 넣지 않으셔도 차트 순위에 영향을 미치지 않습니다."
        line = "오르골 차트 수록곡 · https://orgelchart.com"
        body_html = _wrap([_p(html.escape(hi)), _p(lead), *([_p(cheer)] if cheer else []), _box("진입한 곡", rows),
                           _ul(bullets), _p(ask),
                           f'<p style="margin:0 0 14px;padding:8px 12px;background:#f5f4f0;border-radius:6px;font-size:14px">{line}</p>',
                           _sign("감사합니다.")])
        plain = [b.replace(f'<a href="{SITE}/about/">orgelchart.com/about</a>', f"{SITE}/about/") for b in bullets]
        text = "\n".join([hi, "", lead, *([cheer] if cheer else []), "", "진입한 곡",
                          *[f"- {a}: {link or b}" for a, b, link in rows], "", *["- " + b for b in plain],
                          "", ask, "", "  " + line, "", *_sign_text("감사합니다.")])
        return {"subject": subject, "text": text, "html": body_html}

    head, lead_rank = _lead_rank(top)
    subject = f"[오르골 차트] {head}: 「{title}」"
    lead = f"투고해 주신 곡이 {lead_rank}. " + "".join(_also(n, False) + " " for n in rest) + "축하드립니다!"
    rows = [("곡명", title, None), ("아티스트", artist, None)]
    rows.append(("순위", " · ".join(rank_text(n) for n in group), None))
    rows.append(("차트 보기", "orgelchart.com", f"{SITE}/"))
    extra = []
    if badge:
        extra.append(BADGE_ATTACHED if badge_attached else BADGE_BY_REPLY)
    bye = "앞으로도 좋은 노래 기대하겠습니다. 감사합니다."
    body_html = _wrap([_p(html.escape(hi)), _p(html.escape(lead)), _box("순위 소식", rows), *[_p(e) for e in extra],
                       _sign(bye)])
    text = "\n".join([hi, "", lead, "", "순위 소식", *[f"- {a}: {link or b}" for a, b, link in rows], "",
                      *extra, *([""] if extra else []), *_sign_text(bye)])
    return {"subject": subject, "text": text, "html": body_html}


# ---------------------------------------------------------------- 네티파이 투고 기록

def _get(url: str, token: str):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise RuntimeError(f"네티파이 API {e.code}") from None
        except urllib.error.URLError:
            pass
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("네티파이 API에 닿지 못함")


def name_key(title: str, artist: str) -> str:
    """곡명+아티스트로 찾을 때 쓰는 열쇠: 대소문자·띄어쓰기·문장부호를 가리지 않음"""
    norm = lambda x: "".join(ch for ch in str(x or "").casefold() if ch.isalnum())
    return f"{norm(title)}|{norm(artist)}"


def submitters(token: str, site: str) -> dict[str, str]:
    """유튜브 영상 ID → 그 영상의 가장 최근 투고 이메일.
    곡을 투고와 다른 영상 링크로 넣었을 때를 위해 '곡명|아티스트' 열쇠(name_key)로도 찾을 수 있게 함께 담는다."""
    api = "https://api.netlify.com/api/v1"
    forms = _get(f"{api}/sites/{urllib.parse.quote(site)}/forms", token)
    form = next((f for f in forms if f.get("name") == FORM), None)
    if not form:
        raise RuntimeError(f"네티파이에서 '{FORM}' 양식을 찾지 못함")
    subs, page = [], 1
    while page <= 50:
        got = _get(f"{api}/forms/{form['id']}/submissions?per_page=100&page={page}", token)
        if not got:
            break
        subs += got
        if len(got) < 100:
            break
        page += 1
    out: dict[str, tuple[str, str]] = {}
    for s in subs:
        d = s.get("data") or {}
        mail = (d.get("email") or s.get("email") or "").strip()
        if "@" not in mail or len(mail) > 120:
            continue
        when = s.get("created_at") or ""
        keys = [S.video_id(d.get("youtube_url") or "")]
        if d.get("song_title") and d.get("artist"):
            keys.append(name_key(d["song_title"], d["artist"]))
        for k in filter(None, keys):
            if k not in out or when > out[k][0]:
                out[k] = (when, mail)
    return {k: m for k, (_, m) in out.items()}


# ---------------------------------------------------------------- 보내기

def badge_name(f: Path) -> str:
    """build/badge-<주>.png → orgelchart-<주>-new-no1.png, build/badge-all-<주>.png → orgelchart-<주>-all-no1.png"""
    st = f.stem.removeprefix("badge-")
    return f"orgelchart-{st.removeprefix('all-')}-all-no1.png" if st.startswith("all-") else f"orgelchart-{st}-new-no1.png"


def send(key: str, to: str, msg: dict, idem: str, attach: list[Path] | None = None) -> None:
    payload = {"from": FROM, "to": [to], "reply_to": REPLY_TO, "subject": msg["subject"],
               "text": msg["text"], "html": msg["html"]}
    if attach:
        payload["attachments"] = [{"filename": badge_name(f), "content": base64.b64encode(f.read_bytes()).decode("ascii")}
                                  for f in attach]
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request("https://api.resend.com/emails", data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": UA,
        "Idempotency-Key": idem})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60):
                return
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise RuntimeError(f"Resend {e.code}") from None
        except urllib.error.URLError:
            pass
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("Resend에 닿지 못함")


def read_miles() -> list[dict]:
    if not MILES.exists():
        return []
    with open(MILES, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "") for k, v in r.items()} for r in csv.DictReader(f)]


def write_miles(rows: list[dict]) -> None:
    with open(MILES, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MILE_F, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


LABEL = {"listed": "수록 알림", "all10": "오르골 차트 10위 안 소식", "all1": "오르골 차트 1위 소식", "new1": "오르골 신곡 차트 1위 소식"}


def report(lines: list[str]) -> None:
    if not lines:
        return
    block = "\n".join(["", "### 투고자 자동 메일", *lines]) + "\n"
    print(block)
    for p in [SUMMARY, Path(os.environ["GITHUB_STEP_SUMMARY"]) if os.environ.get("GITHUB_STEP_SUMMARY") else None]:
        if p:
            with open(p, "a", encoding="utf-8") as f:
                f.write(block)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="보내지 않고 내용만 보기")
    a = ap.parse_args(argv)
    if not NOTICES.exists():
        print("build/notices.json이 없습니다. build_charts.py를 먼저 실행하세요.")
        return 0
    data = json.loads(NOTICES.read_text(encoding="utf-8"))
    miles = read_miles()
    stop = {m["id"] for m in miles if m["kind"] == "optout"}
    items = [n for n in data.get("items", []) if n["id"] not in stop]
    if not items:
        print("투고자에게 보낼 자동 메일이 없습니다")
        return 0
    covers = json.loads(COVERS.read_text(encoding="utf-8")) if COVERS.exists() else {}

    groups: dict[str, list[dict]] = {}
    for n in items:
        groups.setdefault(n["id"], []).append(n)

    if a.dry_run:
        for g in groups.values():
            m = compose(g, cover=g[0]["id"] in covers, badge_attached=bool(badge_file(g)))
            print(f"=== {' + '.join(LABEL[n['kind']] for n in sorted(g, key=lambda n: ORDER[n['kind']]))} ===\n"
                  f"제목: {m['subject']}\n\n{m['text']}\n")
        return 0

    key = os.environ.get("RESEND_API_KEY", "").strip()
    token = os.environ.get("NETLIFY_AUTH_TOKEN", "").strip()
    site = os.environ.get("NETLIFY_SITE_ID", "").strip()
    lines, results = [], []
    if not (key and token and site):
        lines = [f"- 보내지 못함(설정 없음: RESEND_API_KEY·NETLIFY 값 확인) — {LABEL[n['kind']]} 「{n['title']}」 · {n['artist']}"
                 for n in items]
        report(lines)
        print("::warning::투고자 자동 메일에 필요한 값이 없어 보내지 못했습니다")
        return 0
    try:
        who = submitters(token, site)
    except RuntimeError as e:
        report([f"- 투고 기록을 읽지 못해 보내지 못함({e}). 수록 알림은 다음 갱신 때 다시 보냅니다. "
                f"순위 소식은 직접 보내 주세요: " + ", ".join(f"{LABEL[n['kind']]} 「{n['title']}」" for n in items)])
        print("::warning::네티파이 투고 기록을 읽지 못했습니다")
        return 0

    week = data.get("week", "")
    for sid, g in groups.items():
        g = sorted(g, key=lambda n: ORDER[n["kind"]])
        n0 = g[0]
        what = f"{' + '.join(LABEL[n['kind']] for n in g)} 「{n0['title']}」 · {n0['artist']}"
        has_listed = n0["kind"] == "listed"
        to = who.get(n0["video"]) or who.get(name_key(n0["title"], n0["artist"]))
        if not to:
            lines.append(f"- 투고 기록에서 이메일을 찾지 못함 — 직접 보내 주세요: {what}")
            results += [{"kind": n["kind"], "id": sid, "status": "no-email"} for n in g]
            if has_listed:
                miles.append({"id": sid, "kind": "listed", "week": week})
                write_miles(miles)
            continue
        stamp = "once" if has_listed else (n0.get("week") or week)
        badge = badge_file(g)
        try:
            send(key, to, compose(g, cover=sid in covers, badge_attached=bool(badge)),
                 f"{'-'.join(n['kind'] for n in g)}-{sid}-{stamp}", attach=badge)
        except RuntimeError as e:
            lines.append(f"- 보내지 못함({e})" + (" — 다음 갱신 때 다시 보냅니다: " if has_listed and len(g) == 1
                                                 else " — 직접 보내 주세요: ") + what)
            results += [{"kind": n["kind"], "id": sid, "status": "failed"} for n in g]
            continue
        lines.append(f"- 보냄: {what}" + (" (1위 배지 첨부)" if badge else ""))
        results += [{"kind": n["kind"], "id": sid, "status": "sent"} for n in g]
        if has_listed:
            miles.append({"id": sid, "kind": "listed", "week": week})
            write_miles(miles)
        time.sleep(0.6)   # Resend 무료: 1초에 2통까지

    write_miles(miles)
    RESULT.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    report(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
