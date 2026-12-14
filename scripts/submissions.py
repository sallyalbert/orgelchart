#!/usr/bin/env python3
"""투고곡 자동 진입 (오르골 차트, 2026-12-14 결정)

투고 양식(네티파이 song-submission)으로 들어온 곡을 사람이 보지 않고 기계 기준으로 확인한다.
통과한 곡은 그날 갱신부터 차트에 진입하고(build/songs_all.csv에 투고곡 sub=y로 더함),
통과하지 못한 곡은 투고자에게 이유를 적은 메일을 한 번 보낸다. 투고한 그 곡만 들어가고,
그 창작자의 다른 곡은 따라 들어오지 않는다(창작자 명단은 운영자가 정한 명단 그대로).

기준 (오르골차트_정리.md '12월 14일 결정')
  - 투고 양식의 확인 칸을 모두 체크(AI로 직접 만든 곡, 유료 플랜, 한국어로 부른 곡, 게재 동의)
  - 링크가 열리는 공개 영상. 라이브 방송이 아님
  - 처음 공개가 2026-06-23 이후 (양식의 발매일과 유튜브 공개일 가운데 이른 날)
  - 길이 1분 30초~12분
  - 제목으로 보아 커버·모음·티저·라이브·리믹스·강좌가 아님, 드라마 회차가 아님 (자동 수록과 같은 규칙)
  - 일본어 가나만 있는 제목(다른 언어 버전)이 아님
  - 제목·설명·태그·채널 소개 가운데 한 곳에 AI 표기
  - data/skip.csv에서 rule=y(규칙 사유: 사람이 부름·커버·실존 인물·노래 아님·한국어 아님 등)인 영상·채널이 아님.
    rule이 빈 줄(운영자 판단으로 뺀 곳)은 투고를 막지 않는다 (12/14 결정 '(나)')
  - 같은 채널의 투고는 7일에 3곡까지
  - 승인한 창작자의 exclude 낱말(실존 인물 등)이 제목에 없음

운영자용 표시 (2026-12-14): 투고 양식을 /submit/?admin으로 열면 '운영자 참여곡'·'기업 홍보곡' 체크칸이 보인다.
  진입한 곡에 체크가 하나만 있고 연락받을 이메일이 운영 주소(@orgelchart.com)이면, 그 곡을 순위 없이
  '운영자 참여'(op=y) 또는 '기업 홍보곡'(corp=y)으로 싣는다. 다른 주소로 체크했거나 둘 다 체크했으면 따르지 않고 보통 곡으로 싣는다

기록: data/submissions.csv (투고 하나에 한 줄. 이메일 주소는 남기지 않는다)
  sub       네티파이 투고 id
  day       투고한 날(한국 시간). 차트의 NEW 표시와 '올린 날'로 쓴다
  video     유튜브 영상 ID
  channel   그 영상의 채널 ID (7일 3곡 제한을 채널마다 센다)
  status    in(진입) / out(받지 못함)
  reason    받지 못한 이유 (out일 때)
  title, artist, creator, released, music   진입한 곡을 차트에 보여 줄 값 (in일 때만, 화면에 공개되는 값)
  mailed    받지 못함 메일을 보낸 날 (out일 때). 비어 있으면 다음 갱신 때 다시 보낸다
  kind      op(운영자 참여) / corp(기업 홍보곡) / 빈칸. 운영자용 표시를 따른 진입곡만
한 번 정한 결과는 바꾸지 않는다: 받지 못한 투고는 고쳐서 다시 투고하면 새로 확인한다.
2026-12-14 전에 들어온 투고(시험 투고 등)는 보지 않는다.

  python3 scripts/submissions.py          확인해서 build/songs_all.csv와 data/submissions.csv에 반영
  python3 scripts/submissions.py --mail   (배포 뒤) 받지 못한 투고자에게 이유 메일
  python3 scripts/submissions.py --test   네티파이·유튜브 없이 가짜 투고로 규칙 시험

필요한 값: YOUTUBE_API_KEY, NETLIFY_AUTH_TOKEN, NETLIFY_SITE_ID (메일은 RESEND_API_KEY도)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import songs as S  # noqa: E402
import find_new as F  # noqa: E402
import collect as C  # noqa: E402
import notify as N  # noqa: E402

ROOT = S.ROOT
LOG = ROOT / "data" / "submissions.csv"
SKIP = ROOT / "data" / "skip.csv"
OUT_JSON = ROOT / "build" / "submissions.json"
OUT_MD = ROOT / "build" / "submissions.md"
LOG_F = ["sub", "day", "video", "channel", "status", "reason", "title", "artist", "creator", "released", "music", "mailed", "kind"]
FORM = "song-submission"
START = "2026-12-14"          # 이 날(한국 시간)부터 들어온 투고만 자동으로 본다
WEEK_CAP = 3                  # 같은 채널은 7일에 3곡까지
CONFIRMS = ("confirm_ai_made", "confirm_paid_plan", "confirm_listing")
# 12/14에 양식에 더한 칸. 바뀐 양식이 배포되기 전에 옛 양식으로 보낸 투고에는 이 칸이 아예 없으니, 칸이 있을 때만 본다
CONFIRM_NEW = "confirm_korean"
# 운영자용 표시 칸(양식을 ?admin으로 열 때만 보임). 운영 주소로 보낸 투고만 따른다 (2026-12-14)
KIND_FIELDS = (("kind_op", "op"), ("kind_corp", "corp"))
OP_DOMAIN = "orgelchart.com"
KST = F.KST

R_CONFIRM = "투고 양식의 확인 칸(AI로 직접 만든 곡, 유료 플랜, 한국어로 부른 곡, 게재 동의) 가운데 체크하지 않은 칸이 있습니다."
R_URL = "유튜브 영상 링크를 읽지 못했습니다. 곡 하나를 담은 영상의 주소(https://www.youtube.com/watch?v=…)로 보내 주세요."
R_GONE = "영상을 찾을 수 없습니다. 지워졌거나 비공개일 수 있습니다."
R_PRIVATE = "공개 영상이 아닙니다. 일부 공개·비공개 영상은 받지 않습니다."
R_LIVE = "라이브 방송 영상입니다."
R_DATE = "2026년 6월 23일 이전에 처음 공개된 곡입니다. 오르골 차트는 그 뒤에 나온 곡만 받습니다."
R_LEN = "영상 길이가 1분 30초~12분 밖입니다. 쇼츠·하이라이트·모음 영상은 받지 않습니다."
R_TITLE = "제목으로 보아 곡 하나를 담은 오리지널 영상이 아닙니다(커버·모음·티저·라이브·리믹스·강좌 등)."
R_DRAMA = "드라마 회차 영상으로 보입니다. 곡 하나를 담은 영상(MV·OST·리릭 비디오 등)으로 보내 주세요."
R_LANG = "한국어로 부른 곡이 아닌 것으로 보입니다(제목이 일본어)."
R_AI = ("영상 제목·설명·태그나 채널 소개에서 AI로 만들었다는 표기를 찾지 못했습니다. "
        "한 곳에 적어 두신 뒤 다시 투고해 주시면 새로 확인합니다.")
R_CAP = f"같은 채널의 투고는 7일에 {WEEK_CAP}곡까지 받습니다. 며칠 뒤 다시 보내 주세요."
R_EXCL = "수록 기준에 맞지 않는 곡(실존 인물 이름을 내건 곡 등)으로 정해 둔 낱말이 제목에 있습니다."
R_SKIP = "수록 기준에 맞지 않는 곳으로 정해 둔 채널·영상입니다({why})."


# ---------------------------------------------------------------- 읽기·쓰기

def read_log() -> list[dict]:
    if not LOG.exists():
        return []
    with open(LOG, encoding="utf-8-sig", newline="") as f:
        return [{k: (r.get(k) or "").strip() for k in LOG_F} for r in csv.DictReader(f)]


def write_log(rows: list[dict]) -> None:
    with open(LOG, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_F, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load_rule_skip() -> dict[str, dict]:
    """skip.csv 가운데 rule=y(규칙 사유)인 줄만: 투고도 막는다. {'video': {id: 이유}, 'channel': {...}, 'name': {...}}"""
    out = {"video": {}, "channel": {}, "name": {}}
    if not SKIP.exists():
        return out
    with open(SKIP, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            k = (r.get("kind") or "").strip().lower()
            v = (r.get("id") or "").strip()
            if k in out and v and S.yes(r.get("rule")):
                out[k][v.lower() if k == "name" else v] = (r.get("reason") or "").strip()
    return out


def clean(v, n: int = 100) -> str:
    s = unicodedata.normalize("NFKC", str(v or ""))
    s = re.sub(r"[\u0000-\u001f\u007f-\u009f  ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()[:n]


def created_day(s: dict) -> str:
    when = s.get("created_at") or ""
    try:
        return dt.datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(KST).date().isoformat()
    except ValueError:
        return ""


def fetch_subs(token: str, site: str) -> list[dict]:
    """네티파이 투고 기록(이메일 포함). 화면·파일에는 이메일을 남기지 않는다."""
    api = "https://api.netlify.com/api/v1"
    forms = N._get(f"{api}/sites/{urllib.parse.quote(site)}/forms", token)
    form = next((f for f in forms if f.get("name") == FORM), None)
    if not form:
        raise RuntimeError(f"네티파이에서 '{FORM}' 양식을 찾지 못함")
    subs, page = [], 1
    while page <= 50:
        got = N._get(f"{api}/forms/{form['id']}/submissions?per_page=100&page={page}", token)
        if not got:
            break
        subs += got
        if len(got) < 100:
            break
        page += 1
    return subs


# ---------------------------------------------------------------- 판정

def precheck(d: dict) -> tuple[str | None, str | None]:
    """(영상 ID, 이유). API 없이 볼 수 있는 것"""
    if clean(d.get("bot-field")):
        return None, "스팸"
    if any(str(d.get(k) or "").strip() != "예" for k in CONFIRMS) or (
            CONFIRM_NEW in d and str(d.get(CONFIRM_NEW) or "").strip() != "예"):
        return S.video_id(d.get("youtube_url") or ""), R_CONFIRM
    vid = S.video_id(d.get("youtube_url") or "")
    if not vid:
        return None, R_URL
    return vid, None


def declared_kind(d: dict) -> tuple[str, bool]:
    """(따를 표시 'op'·'corp'·'', 체크했지만 따르지 않았는지). 체크가 하나이고 이메일이 운영 주소일 때만 따른다"""
    got = [k for f, k in KIND_FIELDS if str(d.get(f) or "").strip() == "예"]
    if not got:
        return "", False
    mail = clean(d.get("email"), 120).lower()
    if len(got) == 1 and mail.endswith("@" + OP_DOMAIN):
        return got[0], False
    return "", True


def judge(d: dict, vid: str, v: dict | None, ch: dict | None, rule_skip: dict, creators: dict[str, list[dict]]) -> tuple[str | None, dict]:
    """(이유 또는 None, 곡 정보). v: videos.list 결과(snippet·contentDetails·status), ch: channels.list 결과"""
    if vid in rule_skip["video"]:
        return R_SKIP.format(why=rule_skip["video"][vid] or "규칙"), {}
    if not v:
        return R_GONE, {}
    sn, cd, st = v.get("snippet", {}), v.get("contentDetails", {}), v.get("status", {})
    cid = sn.get("channelId", "")
    cname = (sn.get("channelTitle") or "").strip()
    if cid in rule_skip["channel"]:
        return R_SKIP.format(why=rule_skip["channel"][cid] or "규칙"), {}
    if cname.lower() in rule_skip["name"]:
        return R_SKIP.format(why=rule_skip["name"][cname.lower()] or "규칙"), {}
    if st.get("privacyStatus", "public") != "public":
        return R_PRIVATE, {}
    if sn.get("liveBroadcastContent", "none") != "none":
        return R_LIVE, {}
    api_day = F.kst_day(sn.get("publishedAt", ""))
    form_day = clean(d.get("release_date"), 10)
    days = [x for x in (api_day.isoformat() if api_day else "", form_day if S.is_day(form_day) else "") if x]
    released = min(days) if days else ""
    if not released or released < F.FIRST_DAY.isoformat():
        return R_DATE, {}
    sec = F.seconds(cd.get("duration", ""))
    if not C.MIN_SEC <= sec <= C.MAX_SEC:
        return R_LEN, {}
    t = unicodedata.normalize("NFKC", sn.get("title", ""))
    if F.DROP_TITLE.search(t) or F.NOT_MUSIC.search(t) or C.NOT_SONG.search(t):
        return R_TITLE, {}
    if F.MAYBE_DRAMA.search(t) and not F.MUSIC_STRONG.search(t):
        return R_DRAMA, {}
    if F.KANA.search(t) and not F.HANGUL.search(t):
        return R_LANG, {}
    if not F.ai_signs(v, ch):
        return R_AI, {}
    # 창작자 목록에 있는 채널이면 그 창작자 이름으로 (곡 수 제한을 같은 이름으로 세려고).
    # 명단에서 뺀 창작자(status=n)도 이름은 같게 쓴다. 한 채널에 아티스트가 여럿이면 match 낱말로 고르고, 못 고르면 투고한 이름
    rows = creators.get(cid, [])
    known = None
    on = [c for c in rows if c["on"]]
    if on:
        known = C.assign(on, t, sn.get("description", ""))
    if not known and len(rows) == 1 and not rows[0]["match"]:
        known = rows[0]
    if known and any(w.casefold() in t.casefold() for w in known["exclude"]):
        return R_EXCL, {}
    return None, {"channel": cid, "known": known["creator"] if known else "", "released": released}


def evaluate(subs: list[dict], log: list[dict], fetch, rule_skip: dict, creators: dict[str, list[dict]]) -> dict:
    """새 투고를 판정한다. fetch(ids) -> (videos, channels). 이미 기록이 있는 투고는 그 결과를 그대로 쓴다."""
    done = {r["sub"]: r for r in log}
    fresh = []
    for s in sorted(subs, key=lambda s: s.get("created_at") or ""):
        sid = str(s.get("id") or "")
        day = created_day(s)
        if not sid or sid in done or not day or day < START:
            continue
        fresh.append((sid, day, s.get("data") or {}, s.get("created_at") or ""))
    pre = {sid: precheck(d) for sid, _, d, _ in fresh}
    ids = [vid for vid, why in pre.values() if vid and not why]
    vids, chans = fetch(ids) if ids else ({}, {})

    # 7일에 3곡: 이미 들어간 투고(기록)와 이번 투고를 채널마다 날짜 순서로 센다
    accepted_at: dict[str, list[str]] = {}
    for r in log:
        if r["status"] == "in" and r.get("channel"):
            accepted_at.setdefault(r["channel"], []).append(r["day"])
    in_video = {r["video"] for r in log if r["status"] == "in"}

    new_rows, ignored = [], []
    for sid, day, d, when in fresh:
        vid, why = pre[sid]
        info = {}
        if not why:
            v = vids.get(vid)
            ch = chans.get((v or {}).get("snippet", {}).get("channelId", ""))
            why, info = judge(d, vid, v, ch, rule_skip, creators)
        if why == "스팸":
            continue
        row = {"sub": sid, "day": day, "video": vid or "", "channel": info.get("channel", ""), "status": "out",
               "reason": why or "", "title": "", "artist": "", "creator": "", "released": "", "music": "", "mailed": "",
               "kind": ""}
        if not why:
            cid = info["channel"]
            artist = info["known"] or clean(d.get("artist"), 60)
            creator = artist
            key = cid
            recent = [x for x in accepted_at.get(key, []) if x > (dt.date.fromisoformat(day) - dt.timedelta(days=7)).isoformat()]
            if vid not in in_video and len(recent) >= WEEK_CAP:
                row["reason"] = R_CAP
            else:
                music = clean(d.get("music_url"), 300)
                row.update({"status": "in", "reason": "", "title": clean(d.get("song_title"), 100) or vid, "artist": artist,
                            "creator": creator, "released": info["released"],
                            "music": music if S.HTTPS.match(music) else ""})
                kind, skipped = declared_kind(d)
                row["kind"] = kind
                if skipped:
                    ignored.append(row)
                accepted_at.setdefault(key, []).append(day)
                in_video.add(vid)
        new_rows.append(row)
    return {"new": new_rows, "ignored": ignored}


def merge(log: list[dict], path: Path = S.ALL_CSV) -> dict:
    """진입한 투고(기록의 in)를 build/songs_all.csv에 넣는다. 같은 영상이 이미 있으면 투고곡으로 바꾼다."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [dict(r) for r in csv.DictReader(f)]
    by_v = {S.video_id(r.get("url")): r for r in rows}
    latest: dict[str, dict] = {}
    for r in log:                      # 같은 영상을 여러 번 투고했으면 가장 나중 것
        if r["status"] == "in" and r["video"]:
            latest[r["video"]] = r
    added, marked = 0, 0
    for vid, r in latest.items():
        have = by_v.get(vid)
        kind = r.get("kind", "")
        if have:
            have["sub"] = "y"
            if r["title"]:
                have["title"] = r["title"]
            if r["music"]:
                have["music"] = r["music"]
            if kind:                   # 운영자용 표시를 따른 투고면 그 표시로 (없으면 원래 표시를 그대로 둔다)
                have["op"] = "y" if kind == "op" else ""
                have["corp"] = "y" if kind == "corp" else ""
            have["note"] = (have.get("note") or "") + " · 투고"
            marked += 1
        else:
            rows.append({"id": f"yt_{vid}", "url": f"https://www.youtube.com/watch?v={vid}", "title": r["title"],
                         "artist": r["artist"], "creator": r["creator"] or r["artist"], "released": r["released"],
                         "added": r["day"], "sub": "y", "corp": "y" if kind == "corp" else "",
                         "op": "y" if kind == "op" else "", "suno": "", "music": r["music"],
                         "note": "투고 자동 진입"})
            added += 1
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=S.FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return {"added": added, "marked": marked}


# ---------------------------------------------------------------- 받지 못함 메일

def compose_out(title: str, artist: str, url: str, reason: str) -> dict:
    hi = f"안녕하세요, {artist}님. 오르골 차트입니다." if artist else "안녕하세요, 오르골 차트입니다."
    lead = f"보내 주신 「{title}」 투고를 확인했지만, 아래 이유로 이번에는 차트에 올리지 못했습니다."
    rows = [("곡명", title, None), ("아티스트", artist, None), ("유튜브 링크", url, url if url else None), ("이유", reason, None)]
    rows = [r for r in rows if r[1]]
    tips = ["이유를 고칠 수 있으면 고친 뒤 투고 양식으로 다시 보내 주세요. 새 투고로 다시 확인합니다.",
            "잘못 판단한 것 같으면 이 메일에 답장해 주세요. 운영자가 직접 확인합니다.",
            f'수록 기준: <a href="{N.SITE}/about/#g-rule">orgelchart.com/about</a>']
    body = N._wrap([N._p(html.escape(hi)), N._p(html.escape(lead)), N._box("확인한 투고", rows), N._ul(tips),
                    N._sign("보내 주셔서 고맙습니다.")])
    plain = [t.replace(f'<a href="{N.SITE}/about/#g-rule">orgelchart.com/about</a>', f"{N.SITE}/about/#g-rule") for t in tips]
    text = "\n".join([hi, "", lead, "", "확인한 투고", *[f"- {a}: {b}" for a, b, _ in rows], "",
                      *["- " + t for t in plain], "", *N._sign_text("보내 주셔서 고맙습니다.")])
    return {"subject": f"[오르골 차트] 이번에는 차트에 올리지 못했습니다: 「{title}」", "text": text, "html": body}


def mail(log: list[dict], subs: list[dict], key: str) -> list[str]:
    by_id = {str(s.get("id")): s for s in subs}
    lines = []
    today = dt.datetime.now(KST).date().isoformat()
    for r in log:
        if r["status"] != "out" or r["mailed"] or r["day"] < START:
            continue
        s = by_id.get(r["sub"])
        d = (s or {}).get("data") or {}
        to = clean(d.get("email") or (s or {}).get("email"), 120)
        title = clean(d.get("song_title")) or "(곡명 없음)"
        if "@" not in to:
            lines.append(f"- 이메일을 찾지 못해 보내지 못함: 「{title}」 ({r['reason'][:30]}…)")
            r["mailed"] = "no-email"
            continue
        url = f"https://www.youtube.com/watch?v={r['video']}" if r["video"] else ""
        try:
            N.send(key, to, compose_out(title, clean(d.get("artist"), 60), url, r["reason"]), f"reject-{r['sub']}")
        except RuntimeError as e:
            lines.append(f"- 보내지 못함({e}), 다음 갱신 때 다시: 「{title}」")
            continue
        r["mailed"] = today
        lines.append(f"- 받지 못함 메일 보냄: 「{title}」 — {r['reason']}")
        time.sleep(0.6)
    return lines


# ---------------------------------------------------------------- 보고

def report(lines: list[str]) -> None:
    block = "\n".join(["", "### 투고곡 자동 진입", *lines]) + "\n"
    print(block)
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_MD, "a", encoding="utf-8") as f:
        f.write(block)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(block)


def by_channel() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for c in C.load_creators():
        out.setdefault(c["channel"], []).append(c)
    return out


# ---------------------------------------------------------------- 시험

def selftest() -> int:
    """네티파이·유튜브 없이 규칙을 시험한다."""
    def vid(t, sec="PT3M10S", day="2026-11-20T03:00:00Z", ch="UCx", desc="Music by Suno AI", privacy="public", title_ch="새 채널"):
        return {"snippet": {"title": t, "publishedAt": day, "channelId": ch, "channelTitle": title_ch, "description": desc,
                            "liveBroadcastContent": "none", "tags": []},
                "contentDetails": {"duration": sec}, "status": {"privacyStatus": privacy}}
    ok = {"confirm_ai_made": "예", "confirm_paid_plan": "예", "confirm_korean": "예", "confirm_listing": "예"}
    def sub(i, url, extra=None, when="2026-12-15T01:00:00Z", **kw):
        return {"id": f"s{i}", "created_at": when, "data": {**ok, "youtube_url": url, "song_title": f"곡{i}", "artist": "새 아티스트",
                                                             "release_date": "2026-11-20", "email": "fan@example.com",
                                                             **(extra or {}), **kw}}
    V = {
        "aaaaaaaaaa1": vid("새 노래 (Official MV)"),
        "aaaaaaaaaa2": vid("새 노래 커버"),
        "aaaaaaaaaa3": vid("새 노래 MV", sec="PT40S"),
        "aaaaaaaaaa4": vid("새 노래 MV", day="2026-06-01T03:00:00Z"),
        "aaaaaaaaaa5": vid("새 노래 MV", desc="그냥 노래"),
        "aaaaaaaaaa6": vid("新しい歌 MV"),
        "aaaaaaaaaa7": vid("도망친 개 EP.3"),
        "aaaaaaaaaa8": vid("사람 가수 MV", title_ch="BIGBANG"),
        "aaaaaaaaaa9": vid("남준이형 노래 MV", ch="UC65YWLte0L9y7GgaKqv_iVA", title_ch="김잉유"),
        "aaaaaaaaab1": vid("다른 노래 MV", ch="UC65YWLte0L9y7GgaKqv_iVA", title_ch="김잉유"),
        "aaaaaaaaab2": vid("비공개 MV", privacy="unlisted"),
        "aaaaaaaaac1": vid("하나 MV", ch="UCcap"), "aaaaaaaaac2": vid("둘 MV", ch="UCcap"),
        "aaaaaaaaac3": vid("셋 MV", ch="UCcap"), "aaaaaaaaac4": vid("넷 MV", ch="UCcap"),
        "aaaaaaaaad1": vid("블루룸 새 노래 MV", ch="UCGvOHbG9yoQua4RV7btHMxA", title_ch="블루룸 Blue Room"),
        "aaaaaaaaae1": vid("옛 양식 노래 MV", ch="UCold"),
        # 운영자용 표시 칸 (채널을 모두 달리해 7일 3곡 제한과 섞이지 않게)
        **{f"aaaaaaaaaf{n}": vid(f"표시 {n} MV", ch=f"UCkind{n}") for n in range(1, 6)},
    }
    subs = [sub(1, "https://youtu.be/aaaaaaaaaa1"), sub(2, "https://youtu.be/aaaaaaaaaa2"), sub(3, "https://youtu.be/aaaaaaaaaa3"),
            sub(4, "https://youtu.be/aaaaaaaaaa4", release_date="2026-06-01"), sub(5, "https://youtu.be/aaaaaaaaaa5"),
            sub(6, "https://youtu.be/aaaaaaaaaa6"), sub(7, "https://youtu.be/aaaaaaaaaa7"), sub(8, "https://youtu.be/aaaaaaaaaa8"),
            sub(9, "https://youtu.be/aaaaaaaaaa9"), sub(10, "https://youtu.be/aaaaaaaaab1"), sub(11, "https://youtu.be/aaaaaaaaab2"),
            sub(12, "https://youtu.be/aaaaaaaaac1"), sub(13, "https://youtu.be/aaaaaaaaac2"), sub(14, "https://youtu.be/aaaaaaaaac3"),
            sub(15, "https://youtu.be/aaaaaaaaac4"), sub(16, "https://youtu.be/aaaaaaaaaa1", extra={"confirm_korean": ""}),
            sub(17, "https://example.com/x"), sub(18, "https://youtu.be/aaaaaaaaad1"),
            sub(19, "https://youtu.be/aaaaaaaaaa1", when="2026-12-10T01:00:00Z"), sub(20, "https://youtu.be/aaaaaaaaae1")]
    subs[-1]["data"].pop("confirm_korean")  # s20: 한국어 칸이 생기기 전 옛 양식으로 보낸 투고
    op_mail = "hello@orgelchart.com"
    subs += [sub(21, "https://youtu.be/aaaaaaaaaf1", kind_op="예", email=op_mail),               # 운영 주소 → 운영자 참여
             sub(22, "https://youtu.be/aaaaaaaaaf2", kind_op="예"),                              # 다른 주소 → 따르지 않음
             sub(23, "https://youtu.be/aaaaaaaaaf3", kind_corp="예", email="Ops@OrgelChart.com"),  # 대소문자 달라도 운영 주소
             sub(24, "https://youtu.be/aaaaaaaaaf4", kind_op="예", kind_corp="예", email=op_mail),  # 둘 다 → 따르지 않음
             sub(25, "https://youtu.be/aaaaaaaaaf5", kind_op="예", email="x@orgelchart.com.example.net")]  # 흉내 낸 주소
    fetch = lambda ids: ({i: V[i] for i in ids if i in V}, {})
    res = evaluate(subs, [], fetch, load_rule_skip(), by_channel())
    got = {r["sub"]: (r["status"], r["reason"][:14], r.get("creator", "")) for r in res["new"]}
    expect = {"s1": "in", "s2": "out", "s3": "out", "s4": "out", "s5": "out", "s6": "out", "s7": "out", "s8": "out",
              "s9": "out", "s10": "in", "s11": "out", "s12": "in", "s13": "in", "s14": "in", "s15": "out", "s16": "out",
              "s17": "out", "s18": "in", "s20": "in", "s21": "in", "s22": "in", "s23": "in", "s24": "in", "s25": "in"}
    bad = 0
    for k, want in expect.items():
        st = got.get(k, ("(없음)",))[0]
        mark = "ok " if st == want else "XX "
        bad += st != want
        print(mark, k, got.get(k))
    if "s19" in got:
        print("XX  s19: 시작일 전 투고를 봄"); bad += 1
    print("김잉유 곡 창작자:", got["s10"][2], "· 블루룸 투고 창작자:", got["s18"][2])

    # 운영자용 표시: 판정 결과의 kind와, 따르지 않은 투고 목록
    kinds = {r["sub"]: r["kind"] for r in res["new"]}
    want_kind = {"s1": "", "s21": "op", "s22": "", "s23": "corp", "s24": "", "s25": ""}
    for k, want in want_kind.items():
        ok_ = kinds.get(k) == want
        bad += not ok_
        print("ok " if ok_ else "XX ", k, "표시", repr(kinds.get(k)), "(기대", repr(want) + ")")
    skipped = sorted(r["sub"] for r in res["ignored"])
    ok_ = skipped == ["s22", "s24", "s25"]
    bad += not ok_
    print("ok " if ok_ else "XX ", "따르지 않은 표시:", skipped)

    # 곡 목록에 들어가는지: 새 곡(s21 운영자 참여), 이미 있던 자동 수록 곡(s23 → 기업 홍보곡),
    # 표시 없이 투고한 운영자 참여 곡은 원래 표시를 지킴(s1 영상이 이미 op=y로 있음)
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "songs_all.csv"
        base = {k: "" for k in S.FIELDS}
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=S.FIELDS)
            w.writeheader()
            w.writerow({**base, "id": "yt_aaaaaaaaaf3", "url": "https://www.youtube.com/watch?v=aaaaaaaaaf3", "title": "자동",
                        "artist": "기업", "released": "2026-11-20"})
            w.writerow({**base, "id": "yt_aaaaaaaaaa1", "url": "https://www.youtube.com/watch?v=aaaaaaaaaa1", "title": "손",
                        "artist": "운영자", "released": "2026-11-20", "op": "y"})
        merge(res["new"], p)
        with open(p, encoding="utf-8-sig", newline="") as f:
            back = {S.video_id(r["url"]): r for r in csv.DictReader(f)}
    for v_, want_op, want_corp in (("aaaaaaaaaf1", "y", ""), ("aaaaaaaaaf3", "", "y"), ("aaaaaaaaaa1", "y", ""),
                                   ("aaaaaaaaaf2", "", ""), ("aaaaaaaaaf4", "", "")):
        r = back.get(v_, {})
        ok_ = r.get("op", "") == want_op and r.get("corp", "") == want_corp and r.get("sub") == "y"
        bad += not ok_
        print("ok " if ok_ else "XX ", "곡 목록", v_, "op", repr(r.get("op")), "corp", repr(r.get("corp")), "sub", repr(r.get("sub")))
    print("통과" if not bad else f"실패 {bad}건")
    return 1 if bad else 0


# ---------------------------------------------------------------- 실행

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mail", action="store_true", help="받지 못한 투고자에게 이유 메일 보내기(배포 뒤)")
    ap.add_argument("--test", action="store_true", help="가짜 투고로 규칙 시험")
    a = ap.parse_args(argv)
    if a.test:
        return selftest()

    token = os.environ.get("NETLIFY_AUTH_TOKEN", "").strip()
    site = os.environ.get("NETLIFY_SITE_ID", "").strip()
    log = read_log()

    if a.mail:
        key = os.environ.get("RESEND_API_KEY", "").strip()
        if not any(r["status"] == "out" and not r["mailed"] for r in log):
            print("받지 못함 메일을 보낼 투고가 없습니다")
            return 0
        if not (key and token and site):
            report(["- 받지 못함 메일을 보내지 못함(RESEND_API_KEY·네티파이 값 없음). 다음 갱신 때 다시 보냅니다"])
            return 0
        try:
            subs = fetch_subs(token, site)
        except RuntimeError as e:
            report([f"- 투고 기록을 읽지 못해 받지 못함 메일을 미룸({e})"])
            return 0
        lines = mail(log, subs, key)
        write_log(log)
        report(lines or ["- 보낼 메일 없음"])
        return 0

    lines = []
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if token and site and key:
        try:
            subs = fetch_subs(token, site)
        except RuntimeError as e:
            subs = []
            lines.append(f"- 투고 기록을 읽지 못함({e}). 새 투고는 다음 갱신 때 확인합니다")

        def fetch(ids):
            vids = F.videos(ids, key, "snippet,contentDetails,status")
            chans = F.channels([v["snippet"]["channelId"] for v in vids.values() if v.get("snippet", {}).get("channelId")], key)
            return vids, chans

        res = evaluate(subs, log, fetch, load_rule_skip(), by_channel())
        log += res["new"]
        write_log(log)
        label = {"op": " (운영자 참여, 순위 없음)", "corp": " (기업 홍보곡, 순위 없음)"}
        for r in res["new"]:
            if r["status"] == "in":
                lines.append(f"- 진입: 「{r['title']}」 · {r['artist']}{label.get(r['kind'], '')}")
            else:
                lines.append(f"- 받지 못함: {r['video'] or '(링크 없음)'} — {r['reason']}")
        for r in res["ignored"]:
            lines.append(f"- 운영자용 표시를 따르지 않음(운영 주소가 아니거나 둘 다 체크, 보통 곡으로 실음): 「{r['title']}」")
    else:
        lines.append("- 네티파이·유튜브 값이 없어 새 투고는 보지 않음(기록에 있는 진입곡만 반영)")
    m = merge(log)
    total_in = len({r["video"] for r in log if r["status"] == "in"})
    lines.insert(0, f"투고 진입곡 {total_in}곡(새로 더한 곡 {m['added']}, 자동 수록 곡을 투고곡으로 바꾼 곡 {m['marked']})")
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({"in": total_in, "out": sum(1 for r in log if r["status"] == "out")}, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    report(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
