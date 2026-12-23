#!/usr/bin/env python3
"""투고곡 자동 진입과 운영자 승인 (오르골 차트, 2026-12-14 결정)

투고 양식(네티파이 song-submission)으로 들어온 곡을 기계 기준으로 확인한다.
  - 통과하지 못한 곡: 투고자에게 이유를 적은 메일을 한 번 보낸다
  - 통과한 곡 가운데 창작자 명단(creators.csv status=y)에 있는 채널의 곡: 그대로 진입
  - 통과한 곡 가운데 명단 밖 창작자의 곡: 운영자에게 '승인·거절' 버튼이 달린 메일을 보내고 기다린다(wait).
    운영자가 승인하면 진입, 거절하면 고른 이유로 투고자에게 메일. 누를 때까지 기다린다(월요일 메일에 대기 목록)
진입한 곡은 다음 차트 갱신부터 보인다(build/songs_all.csv에 투고곡 sub=y로 더함). 투고한 그 곡만 들어가고,
그 창작자의 다른 곡은 따라 들어오지 않는다(창작자 명단은 운영자가 정한 명단 그대로).

승인·거절 (2026-12-14, 사람이 볼 것만 사람이 보게)
  - 버튼 링크: orgelchart.com/review/?sub=…&d=approve|reject&sig=… . sig는 깃허브 Secret REVIEW_SECRET으로 만든 서명
  - 그 페이지에서 한 번 더 누르면 네티파이 양식 'review'로 결정이 남는다(메일 프로그램이 링크를 미리 열어도 결정되지 않음)
  - 네티파이 함수 submission-created가 투고·결정이 들어올 때마다 워크플로 '투고 확인'(submission.yml)을 불러
    1~2분 안에 이 스크립트(--check)가 돈다. 매일 갱신(chart.yml)에서도 한 번 더 돈다(못 부른 경우 대비)
  - 서명이 맞지 않는 결정, 이미 정해진 투고에 대한 결정은 따르지 않는다

기준 (오르골차트_정리.md '12월 14일 결정')
  - 투고 양식의 확인 칸을 모두 체크(AI로 직접 만든 곡, 상업적 이용이 가능한 곡, 한국어로 부른 곡, 게재 동의)
  - 링크가 열리는 공개 영상. 라이브 방송이 아님
  - 처음 공개가 2026-01-01부터 (양식의 발매일과 유튜브 공개일 가운데 이른 날)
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
  day       투고한 날(한국 시간)
  video     유튜브 영상 ID
  channel   그 영상의 채널 ID (7일 3곡 제한을 채널마다 센다)
  status    in(진입) / out(받지 못함) / wait(운영자 승인 기다림)
  reason    받지 못한 이유 (out일 때)
  title, artist, creator, released, music   진입한 곡을 차트에 보여 줄 값 (in일 때만, 화면에 공개되는 값)
  mailed    받지 못함 메일을 보낸 날 (out일 때). 비어 있으면 다음 확인 때 다시 보낸다
  kind      op(운영자 참여) / corp(기업 홍보곡) / 빈칸. 운영자용 표시를 따른 진입곡만
  entered   진입한 날(in일 때). 차트의 '올린 날'(NEW 표시)로 쓴다
  asked     운영자에게 승인 요청 메일을 보낸 날 (wait일 때)
in·out으로 한 번 정한 결과는 바꾸지 않는다: 받지 못한 투고는 고쳐서 다시 투고하면 새로 확인한다.
wait는 확인할 때마다 다시 본다(그사이 영상이 지워졌으면 받지 못함).
2026-12-14 전에 들어온 투고(시험 투고 등)는 보지 않는다.

  python3 scripts/submissions.py --check          새 투고·결정을 확인해 data/submissions.csv에 쓰고, 메일(받지 못함·승인 요청)을 보냄
  python3 scripts/submissions.py --check --no-mail   메일 없이 기록만
  python3 scripts/submissions.py --merge          진입곡(in)을 build/songs_all.csv에 넣음 (collect.py 다음)
  python3 scripts/submissions.py --test           네티파이·유튜브 없이 가짜 투고로 규칙 시험

필요한 값: YOUTUBE_API_KEY, NETLIFY_AUTH_TOKEN, NETLIFY_SITE_ID. 메일은 RESEND_API_KEY,
승인 버튼은 REVIEW_SECRET(깃허브 Secret, 아무도 모르는 긴 글자). 승인 요청 메일 받는 주소는 REPORT_TO(없으면 hello@)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import hmac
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
LOG_F = ["sub", "day", "video", "channel", "status", "reason", "title", "artist", "creator", "released", "music", "mailed", "kind",
         "entered", "asked"]
FORM = "song-submission"
REVIEW_FORM = "review"        # 승인 페이지(site/review/)의 네티파이 양식: sub, decision, reason, sig
REVIEW_URL = "https://orgelchart.com/review/"
START = "2026-12-14"          # 이 날(한국 시간)부터 들어온 투고만 자동으로 본다
WEEK_CAP = 3                  # 같은 채널은 7일에 3곡까지
CONFIRMS = ("confirm_ai_made", "confirm_paid_plan", "confirm_listing")
# 12/14에 양식에 더한 칸. 바뀐 양식이 배포되기 전에 옛 양식으로 보낸 투고에는 이 칸이 아예 없으니, 칸이 있을 때만 본다
CONFIRM_NEW = "confirm_korean"
# 운영자용 표시 칸(양식을 ?admin으로 열 때만 보임). 운영 주소로 보낸 투고만 따른다 (2026-12-14)
KIND_FIELDS = (("kind_op", "op"), ("kind_corp", "corp"))
OP_DOMAIN = "orgelchart.com"
KST = F.KST

R_CONFIRM = "투고 양식의 확인 칸(AI로 직접 만든 곡, 상업적 이용이 가능한 곡, 한국어로 부른 곡, 게재 동의) 가운데 체크하지 않은 칸이 있습니다."
R_URL = "유튜브 영상 링크를 읽지 못했습니다. 곡 하나를 담은 영상의 주소(https://www.youtube.com/watch?v=…)로 보내 주세요."
R_GONE = "영상을 찾을 수 없습니다. 지워졌거나 비공개일 수 있습니다."
R_PRIVATE = "공개 영상이 아닙니다. 일부 공개·비공개 영상은 받지 않습니다."
R_LIVE = "라이브 방송 영상입니다."
R_DATE = "2026년 이전에 처음 공개된 곡입니다. 오르골 차트는 2026년 1월 1일부터 나온 곡만 받습니다."
R_LEN = "영상 길이가 1분 30초~12분 밖입니다. 쇼츠·하이라이트·모음 영상은 받지 않습니다."
R_TITLE = "제목으로 보아 곡 하나를 담은 오리지널 영상이 아닙니다(커버·모음·티저·라이브·리믹스·강좌 등)."
R_DRAMA = "드라마 회차 영상으로 보입니다. 곡 하나를 담은 영상(MV·OST·리릭 비디오 등)으로 보내 주세요."
R_LANG = "한국어로 부른 곡이 아닌 것으로 보입니다(제목이 일본어)."
R_AI = ("영상 제목·설명·태그나 채널 소개에서 AI로 만들었다는 표기를 찾지 못했습니다. "
        "한 곳에 적어 두신 뒤 다시 투고해 주시면 새로 확인합니다.")
R_CAP = f"같은 채널의 투고는 7일에 {WEEK_CAP}곡까지 받습니다. 며칠 뒤 다시 보내 주세요."
R_EXCL = "수록 기준에 맞지 않는 곡(실존 인물 이름을 내건 곡 등)으로 정해 둔 낱말이 제목에 있습니다."
R_SKIP = "수록 기준에 맞지 않는 곳으로 정해 둔 채널·영상입니다({why})."
# 운영자가 거절할 때 고르는 이유 (승인 페이지 site/review/의 선택지와 같은 이름)
R_OP = {
    "rule": "운영자가 확인한 결과, 수록 기준에 맞지 않는 곡으로 보았습니다.",
    "human": "운영자가 확인한 결과, 사람이 부른 곡으로 보았습니다.",
    "cover": "운영자가 확인한 결과, 커버나 다른 사람의 곡으로 보았습니다.",
    "person": "운영자가 확인한 결과, 실존 인물을 내건 곡으로 보았습니다.",
    "notsong": "운영자가 확인한 결과, 곡 하나를 담은 노래 영상이 아닌 것으로 보았습니다.",
    "content": "운영자가 확인한 결과, 차트에 싣기 어려운 내용이 담긴 영상으로 보았습니다.",
}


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


def fetch_subs(token: str, site: str, name: str = FORM, required: bool = True) -> list[dict]:
    """네티파이 양식 기록(투고는 이메일 포함). 화면·파일에는 이메일을 남기지 않는다.
    required=False면 양식이 아직 없을 때(배포 전) 빈 목록"""
    api = "https://api.netlify.com/api/v1"
    forms = N._get(f"{api}/sites/{urllib.parse.quote(site)}/forms", token)
    form = next((f for f in forms if f.get("name") == name), None)
    if not form:
        if not required:
            return []
        raise RuntimeError(f"네티파이에서 '{name}' 양식을 찾지 못함")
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


def sign(secret: str, sid: str, decision: str) -> str:
    """승인·거절 링크의 서명. 투고 id와 결정을 묶어, 링크를 고쳐 다른 투고나 반대 결정으로 쓰지 못하게 한다"""
    return hmac.new(secret.encode("utf-8"), f"{sid}:{decision}".encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def load_reviews(raw: list[dict], secret: str) -> tuple[dict[str, dict], int]:
    """네티파이 review 양식 기록 → ({투고 id: {'decision', 'code', 'at'}}, 서명이 틀린 수). 같은 투고는 마지막 결정"""
    out, bad = {}, 0
    for s in sorted(raw, key=lambda s: s.get("created_at") or ""):
        d = s.get("data") or {}
        if clean(d.get("bot-field")):
            continue
        sid = clean(d.get("sub"), 40)
        dec = clean(d.get("decision"), 10)
        sig = clean(d.get("sig"), 80)
        if not sid or dec not in ("approve", "reject"):
            continue
        if not secret or not hmac.compare_digest(sig, sign(secret, sid, dec)):
            bad += 1
            continue
        code = clean(d.get("reason"), 20)
        out[sid] = {"decision": dec, "code": code if code in R_OP else "rule", "at": s.get("created_at") or ""}
    return out, bad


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
    signs = F.ai_signs(v, ch)
    if not signs:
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
    # 명단에 있는 창작자(status=y)의 곡이면 바로 진입, 아니면 운영자 승인을 기다린다 (12/14)
    listed = bool(known and known["on"])
    return None, {"channel": cid, "known": known["creator"] if known else "", "released": released, "listed": listed,
                  "channel_title": cname, "video_title": sn.get("title", ""), "ai": signs, "sec": sec}


def evaluate(subs: list[dict], log: list[dict], fetch, rule_skip: dict, creators: dict[str, list[dict]],
             reviews: dict[str, dict] | None = None, today: str | None = None) -> dict:
    """새 투고와 승인을 기다리는 투고(wait)를 판정한다. fetch(ids) -> (videos, channels).
    in·out으로 이미 정해진 투고는 그대로 둔다. reviews: load_reviews()의 결과(운영자 결정).
    돌려주는 new는 이번에 새로 정하거나 다시 본 줄(같은 투고 id의 기록 줄을 바꿔 넣는다)."""
    reviews = reviews or {}
    today = today or dt.datetime.now(KST).date().isoformat()
    done = {r["sub"]: r for r in log if r["status"] in ("in", "out")}
    waiting = {r["sub"]: r for r in log if r["status"] == "wait"}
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

    new_rows, ignored, notes, used = [], [], {}, set()
    for sid, day, d, when in fresh:
        vid, why = pre[sid]
        info = {}
        if not why:
            v = vids.get(vid)
            ch = chans.get((v or {}).get("snippet", {}).get("channelId", ""))
            why, info = judge(d, vid, v, ch, rule_skip, creators)
        if why == "스팸":
            continue
        old = waiting.get(sid, {})
        row = {"sub": sid, "day": day, "video": vid or "", "channel": info.get("channel", ""), "status": "out",
               "reason": why or "", "title": "", "artist": "", "creator": "", "released": "", "music": "", "mailed": "",
               "kind": "", "entered": "", "asked": ""}
        if not why:
            rv = reviews.get(sid)
            if rv:
                used.add(sid)
            if not info["listed"] and rv and rv["decision"] == "reject":
                row["reason"] = R_OP[rv["code"]]
            elif not info["listed"] and not rv:
                # 명단 밖 창작자: 운영자가 승인할 때까지 기다린다. 승인 요청 메일을 보낸 날은 이어 간다
                row.update({"status": "wait", "reason": "", "asked": old.get("asked", "")})
                notes[sid] = info
            else:
                cid = info["channel"]
                artist = info["known"] or clean(d.get("artist"), 60)
                recent = [x for x in accepted_at.get(cid, [])
                          if x > (dt.date.fromisoformat(day) - dt.timedelta(days=7)).isoformat()]
                if vid not in in_video and len(recent) >= WEEK_CAP:
                    row["reason"] = R_CAP
                else:
                    music = clean(d.get("music_url"), 300)
                    row.update({"status": "in", "reason": "", "title": clean(d.get("song_title"), 100) or vid,
                                "artist": artist, "creator": artist, "released": info["released"],
                                "music": music if S.HTTPS.match(music) else "", "entered": today})
                    kind, skipped = declared_kind(d)
                    row["kind"] = kind
                    if skipped:
                        ignored.append(row)
                    accepted_at.setdefault(cid, []).append(day)
                    in_video.add(vid)
        new_rows.append(row)
    # 따르지 않은 결정: 이번에 본 투고인데 기준을 통과하지 못했거나, 투고 기록에 아예 없는 id.
    # 이미 정해진 투고(in·out)에 대한 지난 결정은 세지 않는다(매번 같은 말을 되풀이하지 않게)
    seen = {sid for sid, _, _, _ in fresh}
    all_ids = {str(s.get("id") or "") for s in subs}
    stray = sorted(sid for sid in reviews if sid not in used and (sid in seen or sid not in all_ids))
    return {"new": new_rows, "ignored": ignored, "notes": notes, "stray": stray}


def merge(log: list[dict], path: Path = S.ALL_CSV) -> dict:
    """진입한 투고(기록의 in)를 build/songs_all.csv에 넣는다. 같은 영상이 이미 있으면 투고곡으로 바꾼다.
    승인을 기다리는 투고(wait)는 넣지 않는다."""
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
                         "added": r.get("entered") or r["day"], "sub": "y", "corp": "y" if kind == "corp" else "",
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


# ---------------------------------------------------------------- 운영자 승인 요청 메일

def review_links(secret: str, sid: str, title: str, artist: str, vid: str) -> dict[str, str]:
    """승인·거절 페이지 주소. t·a·v는 페이지에 보여 주기만 하고, 결정은 sub·d·sig로만 정한다"""
    out = {}
    for dec in ("approve", "reject"):
        q = {"sub": sid, "d": dec, "sig": sign(secret, sid, dec), "t": title[:80], "a": artist[:40], "v": vid}
        out[dec] = REVIEW_URL + "?" + urllib.parse.urlencode(q)
    return out


def _button(href: str, label: str, solid: bool) -> str:
    st = ("display:inline-block;padding:12px 26px;margin:0 10px 10px 0;border-radius:8px;font-weight:bold;"
          "text-decoration:none;font-size:16px;" + ("background:#c0392b;color:#fff" if solid
                                                     else "background:#fff;color:#333;border:1px solid #999"))
    return f'<a href="{html.escape(href)}" style="{st}">{html.escape(label)}</a>'


def compose_review(d: dict, r: dict, note: dict, links: dict[str, str] | None) -> dict:
    """명단 밖 창작자의 투고가 기계 기준을 통과했을 때 운영자에게 보내는 메일(투고자 이메일은 넣지 않음)"""
    title = clean(d.get("song_title")) or "(곡명 없음)"
    artist = clean(d.get("artist"), 60)
    url = f"https://www.youtube.com/watch?v={r['video']}"
    sec = note.get("sec") or 0
    kind = {"op": "운영자 참여곡", "corp": "기업 홍보곡"}.get(declared_kind(d)[0], "")
    music = clean(d.get("music_url"), 300)
    rows = [("곡명", title, None), ("아티스트(투고)", artist, None), ("유튜브", url, url),
            ("채널", note.get("channel_title", ""), None), ("유튜브 제목", note.get("video_title", ""), None),
            ("발매일(투고)", clean(d.get("release_date"), 10), None),
            ("길이", f"{sec // 60}분 {sec % 60:02d}초" if sec else "", None),
            ("AI 표기", "·".join(note.get("ai") or []), None),
            ("음원 주소", music, music if S.HTTPS.match(music) else None),
            ("운영자용 표시", kind, None), ("투고한 날", r["day"], None)]
    rows = [x for x in rows if x[1]]
    lead = "창작자 명단에 없는 창작자의 투고가 기계 기준을 통과했습니다. 영상을 보고 승인하거나 거절해 주세요."
    after = ["승인하면 다음 갱신(매일 오전 10시) 때 차트에 들어가고, 투고자에게 진입 메일이 갑니다.",
             "거절하면 그 페이지에서 고른 이유로 투고자에게 메일이 갑니다.",
             "누르지 않으면 계속 기다립니다. 월요일 발표 메일에 기다리는 투고 목록이 붙습니다."]
    if links:
        buttons = _button(links["approve"], "승인", True) + _button(links["reject"], "거절", False)
        btn_text = [f"승인: {links['approve']}", f"거절: {links['reject']}"]
        hint = "버튼을 누르면 확인 페이지가 열리고, 거기서 한 번 더 눌러야 정해집니다."
    else:
        buttons = ""
        btn_text = []
        hint = ("승인 버튼을 만들 비밀값(REVIEW_SECRET)이 깃허브 Secrets에 없어 버튼을 넣지 못했습니다. "
                "넣은 뒤 다음 확인 때 버튼이 있는 메일을 다시 보냅니다.")
    body = N._wrap([N._p(html.escape(lead)), N._box("투고", rows), f'<div style="margin:0 0 6px">{buttons}</div>' if buttons else "",
                    N._p(html.escape(hint), small=True), N._ul([html.escape(a) for a in after]),
                    N._p("이 메일은 투고가 들어오면 깃허브 Actions(투고 확인)가 자동으로 보냅니다.", small=True)])
    text = "\n".join([lead, "", "투고", *[f"- {a}: {b}" for a, b, _ in rows], "", *btn_text, hint, "",
                      *["- " + a for a in after], "", "이 메일은 투고가 들어오면 깃허브 Actions(투고 확인)가 자동으로 보냅니다."])
    return {"subject": f"[오르골 차트 승인 요청] 「{title}」" + (f" · {artist}" if artist else ""), "text": text, "html": body}


def ask(log: list[dict], subs: list[dict], key: str, secret: str, notes: dict[str, dict], to: str) -> list[str]:
    """승인을 기다리는 투고 가운데 아직 요청 메일을 보내지 않은 것을 운영자에게 보낸다"""
    by_id = {str(s.get("id")): s for s in subs}
    lines = []
    today = dt.datetime.now(KST).date().isoformat()
    for r in log:
        if r["status"] != "wait" or r["asked"]:
            continue
        d = (by_id.get(r["sub"]) or {}).get("data") or {}
        title = clean(d.get("song_title")) or "(곡명 없음)"
        links = review_links(secret, r["sub"], title, clean(d.get("artist"), 60), r["video"]) if secret else None
        try:
            N.send(key, to, compose_review(d, r, notes.get(r["sub"], {}), links),
                   f"review-{r['sub']}" if links else f"review-nosecret-{r['sub']}-{today}")
        except RuntimeError as e:
            lines.append(f"- 승인 요청 메일을 보내지 못함({e}), 다음 확인 때 다시: 「{title}」")
            continue
        if links:
            r["asked"] = today
            lines.append(f"- 승인 요청 메일 보냄: 「{title}」")
        else:
            lines.append(f"- 승인 요청 메일을 버튼 없이 보냄(REVIEW_SECRET 없음): 「{title}」")
        time.sleep(0.6)
    return lines


# ---------------------------------------------------------------- 보고

def report(lines: list[str]) -> None:
    block = "\n".join(["", "### 투고 확인", *lines]) + "\n"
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
    """네티파이·유튜브 없이 규칙을 시험한다. 1차: 결정 없이, 2차: 운영자 승인·거절을 넣고 다시."""
    def vid(t, sec="PT3M10S", day="2026-11-20T03:00:00Z", ch="UCx", desc="Music by Suno AI", privacy="public", title_ch="새 채널"):
        return {"snippet": {"title": t, "publishedAt": day, "channelId": ch, "channelTitle": title_ch, "description": desc,
                            "liveBroadcastContent": "none", "tags": []},
                "contentDetails": {"duration": sec}, "status": {"privacyStatus": privacy}}
    ok = {"confirm_ai_made": "예", "confirm_paid_plan": "예", "confirm_korean": "예", "confirm_listing": "예"}
    def sub(i, url, extra=None, when="2026-12-15T01:00:00Z", **kw):
        return {"id": f"s{i}", "created_at": when, "data": {**ok, "youtube_url": url, "song_title": f"곡{i}", "artist": "새 아티스트",
                                                             "release_date": "2026-11-20", "email": "fan@example.com",
                                                             **(extra or {}), **kw}}
    # 시험용 명단 팀. 실제 명단(creators.csv)이 바뀌어도 시험이 깨지지 않게 가짜 채널을 더해 쓴다
    TEAM = "UCteam"
    roster = {**by_channel(), TEAM: [{"channel": TEAM, "creator": "시험 팀", "match": [], "exclude": ["남준"], "on": True, "ko": False}]}
    V = {
        "aaaaaaaaaa1": vid("새 노래 (Official MV)"),
        "aaaaaaaaaa2": vid("새 노래 커버"),
        "aaaaaaaaaa3": vid("새 노래 MV", sec="PT40S"),
        "aaaaaaaaaa4": vid("새 노래 MV", day="2025-12-01T03:00:00Z"),
        "aaaaaaaaaa5": vid("새 노래 MV", desc="그냥 노래"),
        "aaaaaaaaaa6": vid("新しい歌 MV"),
        "aaaaaaaaaa7": vid("도망친 개 EP.3"),
        "aaaaaaaaaa8": vid("사람 가수 MV", title_ch="BIGBANG"),
        "aaaaaaaaaa9": vid("남준이형 노래 MV", ch=TEAM, title_ch="시험 팀"),
        "aaaaaaaaab1": vid("다른 노래 MV", ch=TEAM, title_ch="시험 팀"),
        "aaaaaaaaab2": vid("비공개 MV", privacy="unlisted"),
        "aaaaaaaaac1": vid("하나 MV", ch="UCcap"), "aaaaaaaaac2": vid("둘 MV", ch="UCcap"),
        "aaaaaaaaac3": vid("셋 MV", ch="UCcap"), "aaaaaaaaac4": vid("넷 MV", ch="UCcap"),
        "aaaaaaaaad1": vid("블루룸 새 노래 MV", ch="UCGvOHbG9yoQua4RV7btHMxA", title_ch="블루룸 Blue Room"),
        "aaaaaaaaae1": vid("옛 양식 노래 MV", ch="UCold"),
        # 운영자용 표시 칸 (채널을 모두 달리해 7일 3곡 제한과 섞이지 않게)
        **{f"aaaaaaaaaf{n}": vid(f"표시 {n} MV", ch=f"UCkind{n}") for n in range(1, 6)},
        # 승인·거절 시험
        "aaaaaaaaag1": vid("거절할 노래 MV", ch="UCrej"), "aaaaaaaaag2": vid("가짜 서명 노래 MV", ch="UCfake"),
        "aaaaaaaaag3": vid("명단 팀 셋째 노래 MV", ch=TEAM, title_ch="시험 팀"),
    }
    subs = [sub(1, "https://youtu.be/aaaaaaaaaa1"), sub(2, "https://youtu.be/aaaaaaaaaa2"), sub(3, "https://youtu.be/aaaaaaaaaa3"),
            sub(4, "https://youtu.be/aaaaaaaaaa4", release_date="2025-12-01"), sub(5, "https://youtu.be/aaaaaaaaaa5"),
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
             sub(25, "https://youtu.be/aaaaaaaaaf5", kind_op="예", email="x@orgelchart.com.example.net"),  # 흉내 낸 주소
             sub(26, "https://youtu.be/aaaaaaaaag1"), sub(27, "https://youtu.be/aaaaaaaaag2"),
             sub(28, "https://youtu.be/aaaaaaaaag3")]
    fetch = lambda ids: ({i: V[i] for i in ids if i in V}, {})
    bad = 0

    def check_status(res, expect, title):
        nonlocal bad
        got = {r["sub"]: r for r in res["new"]}
        print(f"--- {title}")
        for k, want in expect.items():
            st = got[k]["status"] if k in got else "(없음)"
            ok_ = st == want
            bad += not ok_
            print("ok " if ok_ else "XX ", k, st, (got[k]["reason"][:24] if k in got else ""))
        return got

    # 1차: 운영자 결정 없음. 명단 밖 창작자의 곡은 기다림(wait), 명단(시험 팀)은 바로 진입
    r1 = evaluate(subs, [], fetch, load_rule_skip(), roster, {}, today="2026-12-15")
    want1 = {"s1": "wait", "s2": "out", "s3": "out", "s4": "out", "s5": "out", "s6": "out", "s7": "out", "s8": "out",
             "s9": "out", "s10": "in", "s11": "out", "s12": "wait", "s13": "wait", "s14": "wait", "s15": "wait",
             "s16": "out", "s17": "out", "s18": "wait", "s20": "wait", "s21": "wait", "s22": "wait", "s23": "wait",
             "s24": "wait", "s25": "wait", "s26": "wait", "s27": "wait", "s28": "in"}
    g1 = check_status(r1, want1, "1차(결정 없음)")
    if "s19" in g1:
        print("XX  s19: 시작일 전 투고를 봄"); bad += 1
    if g1["s10"]["creator"] != "시험 팀" or g1["s10"]["entered"] != "2026-12-15":
        print("XX  s10 창작자·진입일", g1["s10"]["creator"], g1["s10"]["entered"]); bad += 1
    if not (r1["notes"].get("s1", {}).get("channel_title") == "새 채널" and r1["notes"]["s1"].get("ai")):
        print("XX  승인 요청 메일에 쓸 정보 없음"); bad += 1
    log = apply([], r1["new"])
    log[[r["sub"] for r in log].index("s1")]["asked"] = "2026-12-15"     # 요청 메일을 보냈다고 치고

    # 2차: 운영자가 승인·거절. 서명이 틀린 결정(s27)과 기준을 통과 못 한 투고에 대한 결정(s2)은 따르지 않는다
    sec = "test-secret"
    def rv(i, sid, dec, code="", sig=None):
        return {"id": f"r{i}", "created_at": f"2026-12-15T0{i % 10}:00:00Z",
                "data": {"sub": sid, "decision": dec, "reason": code, "sig": sig if sig is not None else sign(sec, sid, dec)}}
    approve = ["s1", "s12", "s13", "s14", "s15", "s18", "s20", "s21", "s22", "s23", "s24", "s25"]
    raw = [rv(n, sid, "approve") for n, sid in enumerate(approve)]
    raw += [rv(20, "s26", "reject", "content"), rv(21, "s27", "approve", sig="0" * 32), rv(22, "s2", "approve"),
            rv(24, "s99", "approve"),   # 없는 투고 id
            rv(23, "s13", "reject", "cover", sig=sign(sec, "s13", "approve"))]   # 승인 서명을 거절로 바꿔 씀 → 따르지 않음
    reviews, nbad = load_reviews(raw, sec)
    if nbad != 2 or reviews["s13"]["decision"] != "approve":
        print("XX  서명 검사", nbad, reviews.get("s13")); bad += 1
    r2 = evaluate(subs, log, fetch, load_rule_skip(), roster, reviews, today="2026-12-16")
    want2 = {"s1": "in", "s12": "in", "s13": "in", "s14": "in", "s15": "out", "s18": "in", "s20": "in", "s21": "in",
             "s22": "in", "s23": "in", "s24": "in", "s25": "in", "s26": "out", "s27": "wait"}
    g2 = check_status(r2, want2, "2차(승인·거절 뒤)")
    for k in ("s10", "s28", "s2"):           # 이미 정해진 투고는 다시 보지 않음
        if k in g2:
            print("XX ", k, "이미 정해진 투고를 다시 봄"); bad += 1
    checks = [(g2["s15"]["reason"] == R_CAP, "s15 7일 3곡 제한"),
              (g2["s26"]["reason"] == R_OP["content"], "s26 거절 이유"),
              (g2["s1"]["entered"] == "2026-12-16" and g2["s1"]["day"] == "2026-12-15", "s1 진입일은 승인 뒤"),
              (r2["stray"] == ["s99"], f"따르지 않은 결정(없는 투고만, 이미 정해진 s2는 세지 않음) {r2['stray']}")]
    for ok_, what in checks:
        bad += not ok_
        print("ok " if ok_ else "XX ", what)
    log = apply(log, r2["new"])
    if sum(1 for r in log if r["sub"] == "s1") != 1:
        print("XX  기다리던 줄이 두 번 들어감"); bad += 1

    # 운영자용 표시: 판정 결과의 kind와, 따르지 않은 투고 목록
    kinds = {r["sub"]: r["kind"] for r in log}
    want_kind = {"s1": "", "s21": "op", "s22": "", "s23": "corp", "s24": "", "s25": ""}
    for k, want in want_kind.items():
        ok_ = kinds.get(k) == want
        bad += not ok_
        print("ok " if ok_ else "XX ", k, "표시", repr(kinds.get(k)), "(기대", repr(want) + ")")
    skipped = sorted(r["sub"] for r in r2["ignored"])
    ok_ = skipped == ["s22", "s24", "s25"]
    bad += not ok_
    print("ok " if ok_ else "XX ", "따르지 않은 표시:", skipped)

    # 승인 요청 메일: 버튼 링크에 맞는 서명, 투고자 이메일은 넣지 않음
    links = review_links(sec, "s27", "가짜 서명 노래", "새 아티스트", "aaaaaaaaag2")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(links["approve"]).query)
    msg = compose_review(subs[26]["data"], next(r for r in log if r["sub"] == "s27"), r2["notes"].get("s27", {}), links)
    msg0 = compose_review(subs[26]["data"], next(r for r in log if r["sub"] == "s27"), {}, None)
    checks = [(q["sig"][0] == sign(sec, "s27", "approve") and q["d"][0] == "approve", "승인 링크 서명"),
              ("fan@example.com" not in msg["text"] + msg["html"], "승인 요청 메일에 투고자 이메일 없음"),
              (links["reject"] in msg["text"] and "REVIEW_SECRET" in msg0["text"], "버튼·비밀값 없을 때 안내")]
    for ok_, what in checks:
        bad += not ok_
        print("ok " if ok_ else "XX ", what)

    # 곡 목록에 들어가는지: 새 곡(s21 운영자 참여), 이미 있던 자동 수록 곡(s23 → 기업 홍보곡),
    # 표시 없이 투고한 운영자 참여 곡은 원래 표시를 지킴(s1 영상이 이미 op=y로 있음), 기다리는 곡(s27)은 넣지 않음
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
        merge(log, p)
        with open(p, encoding="utf-8-sig", newline="") as f:
            back = {S.video_id(r["url"]): r for r in csv.DictReader(f)}
    for v_, want_op, want_corp in (("aaaaaaaaaf1", "y", ""), ("aaaaaaaaaf3", "", "y"), ("aaaaaaaaaa1", "y", ""),
                                   ("aaaaaaaaaf2", "", ""), ("aaaaaaaaaf4", "", "")):
        r = back.get(v_, {})
        ok_ = r.get("op", "") == want_op and r.get("corp", "") == want_corp and r.get("sub") == "y"
        bad += not ok_
        print("ok " if ok_ else "XX ", "곡 목록", v_, "op", repr(r.get("op")), "corp", repr(r.get("corp")), "sub", repr(r.get("sub")))
    ok_ = "aaaaaaaaag2" not in back and back.get("aaaaaaaaaf1", {}).get("added") == "2026-12-16"
    bad += not ok_
    print("ok " if ok_ else "XX ", "기다리는 곡은 곡 목록에 없음, 승인곡의 올린 날은 승인 날")
    print("통과" if not bad else f"실패 {bad}건")
    return 1 if bad else 0


# ---------------------------------------------------------------- 실행

def apply(log: list[dict], new_rows: list[dict]) -> list[dict]:
    """같은 투고 id의 기록 줄은 바꿔 넣고(승인을 기다리던 줄), 새 투고는 뒤에 붙인다"""
    pos = {r["sub"]: i for i, r in enumerate(log)}
    for r in new_rows:
        if r["sub"] in pos:
            log[pos[r["sub"]]] = r
        else:
            pos[r["sub"]] = len(log)
            log.append(r)
    return log


def check(log: list[dict], send_mail: bool) -> list[str]:
    """새 투고·운영자 결정을 확인해 기록을 고치고, 메일(받지 못함·승인 요청)을 보낸다"""
    token = os.environ.get("NETLIFY_AUTH_TOKEN", "").strip()
    site = os.environ.get("NETLIFY_SITE_ID", "").strip()
    ykey = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not (token and site and ykey):
        return ["- 네티파이·유튜브 값이 없어 새 투고는 보지 않음"]
    try:
        subs = fetch_subs(token, site)
    except RuntimeError as e:
        return [f"- 투고 기록을 읽지 못함({e}). 다음 확인 때 다시 봅니다"]
    lines = []
    secret = os.environ.get("REVIEW_SECRET", "").strip()
    try:
        raw = fetch_subs(token, site, REVIEW_FORM, required=False)
    except RuntimeError as e:
        raw = []
        lines.append(f"- 승인·거절 기록을 읽지 못함({e}). 다음 확인 때 다시 봅니다")
    reviews, bad = load_reviews(raw, secret)
    if raw and not secret:
        lines.append("- REVIEW_SECRET이 없어 승인·거절 결정을 따르지 못함(깃허브 Secrets에 넣어 주세요)")
    elif bad:
        lines.append(f"- 서명이 맞지 않는 승인·거절 {bad}건은 따르지 않음")

    def fetch(ids):
        vids = F.videos(ids, ykey, "snippet,contentDetails,status")
        chans = F.channels([v["snippet"]["channelId"] for v in vids.values() if v.get("snippet", {}).get("channelId")], ykey)
        return vids, chans

    res = evaluate(subs, log, fetch, load_rule_skip(), by_channel(), reviews)
    apply(log, res["new"])
    label = {"op": " (운영자 참여, 순위 없음)", "corp": " (기업 홍보곡, 순위 없음)"}
    for r in res["new"]:
        if r["status"] == "in":
            lines.append(f"- 진입: 「{r['title']}」 · {r['artist']}{label.get(r['kind'], '')}")
        elif r["status"] == "wait":
            lines.append(f"- 승인 기다림: {r['video']}" + (f" (요청 메일 {r['asked']})" if r["asked"] else ""))
        else:
            lines.append(f"- 받지 못함: {r['video'] or '(링크 없음)'} — {r['reason']}")
    for r in res["ignored"]:
        lines.append(f"- 운영자용 표시를 따르지 않음(운영 주소가 아니거나 둘 다 체크, 보통 곡으로 실음): 「{r['title']}」")
    if res["stray"]:
        lines.append(f"- 기준을 통과하지 못했거나 없는 투고에 대한 승인·거절 {len(res['stray'])}건은 따르지 않음")
    if send_mail:
        key = os.environ.get("RESEND_API_KEY", "").strip()
        if not key:
            lines.append("- RESEND_API_KEY가 없어 메일을 보내지 않음(다음 확인 때 다시)")
        else:
            to = os.environ.get("REPORT_TO", "").strip() or N.REPLY_TO
            lines += mail(log, subs, key)
            lines += ask(log, subs, key, secret, res["notes"], to)
    write_log(log)
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="새 투고·운영자 결정 확인, 기록, 메일")
    ap.add_argument("--no-mail", action="store_true", help="--check에서 메일을 보내지 않음")
    ap.add_argument("--merge", action="store_true", help="진입곡을 build/songs_all.csv에 넣기(collect.py 다음)")
    ap.add_argument("--mail", action="store_true", help="(예전 이름) --check와 같음")
    ap.add_argument("--test", action="store_true", help="가짜 투고로 규칙 시험")
    a = ap.parse_args(argv)
    if a.test:
        return selftest()
    if not (a.check or a.merge or a.mail):       # 아무것도 안 고르면 예전처럼 확인(메일 없이)과 반영을 함께
        a.check, a.merge, a.no_mail = True, True, True

    log = read_log()
    lines = []
    if a.check or a.mail:
        lines += check(log, send_mail=not a.no_mail)
        report(lines or ["- 새 투고·결정 없음"])
        lines = []
    if a.merge:
        m = merge(log)
        total_in = len({r["video"] for r in log if r["status"] == "in"})
        wait = [r for r in log if r["status"] == "wait"]
        lines.append(f"투고 진입곡 {total_in}곡(새로 더한 곡 {m['added']}, 자동 수록 곡을 투고곡으로 바꾼 곡 {m['marked']})"
                     + (f", 승인 기다림 {len(wait)}곡" if wait else ""))
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        OUT_JSON.write_text(json.dumps({"in": total_in, "out": sum(1 for r in log if r["status"] == "out"),
                                        "wait": len(wait)}, ensure_ascii=False) + "\n", encoding="utf-8")
        report(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
