#!/usr/bin/env python3
"""자동 수록 (2026-12-09 결정): 승인한 창작자의 곡을 기준에 따라 저절로 모은다.

운영자는 곡을 고르지 않고 창작자만 고른다(data/creators.csv의 status=y).
승인한 창작자 채널의 2026년 이후 업로드 가운데 아래 기준을 통과한 곡이 매일 두 차트에 들어간다.

  - 2026-01-01부터 공개(한국 시간, 2026-12-19에 6/23에서 바꿈)
  - 길이 1분 30초~12분 (하이라이트·쇼츠·상황극·연주 모음을 거름)
  - 제목으로 보아 커버·모음·티저·라이브·리믹스·쇼츠·예고·강좌가 아님 (find_new.py와 같은 규칙)
  - 한국어 곡: 제목에 한글이 있거나, 영상 언어가 한국어이거나, 영어 제목이면 설명란이 한국어(다른 언어 버전을 거름).
    가사는 한국어인데 제목·설명란이 영어인 창작자는 creators.csv의 ko=y로 한국어 곡으로 본다(12/10 RAVEC)
  - 한 채널에 아티스트가 여럿이면 creators.csv의 match 낱말이 제목(없으면 설명란)에 있어야 하고,
    exclude 낱말이 제목에 있으면 뺌
  - 같은 창작자의 같은 곡이 다시 올라오면(MV 재공개 등) 먼저 공개된 영상만
  - data/skip.csv의 영상·채널은 뺌
  - 조회수 5,000회 이상 (build_charts.py가 거름. 투고곡은 예외)

data/songs.csv는 이제 '손으로 넣는 곡'이다: 투고곡(sub)·기업 홍보곡(corp)·운영자 참여 곡(op)과,
승인한 창작자의 곡 가운데 제목·발매일을 고쳐 보여 줄 곡. 승인하지 않은 창작자의 곡은 투고곡이 아니면 빠진다.
data/titles.csv(영상 ID → 보여 줄 곡명)로 자동으로 뽑은 곡명을 고칠 수 있다.

곡 제목·공개일·조회수는 YouTube API에서 매일 새로 받아 build/에만 쓰고 저장소에 올리지 않는다(API 정책).

  python3 scripts/collect.py            build/songs_all.csv, build/collect.md, build/collect.json
  python3 scripts/collect.py --offline  API 없이 data/songs.csv만으로 build/songs_all.csv를 만든다(시험용)

결과는 fetch_views.py·build_charts.py가 data/songs.csv 대신 읽는다(songs.load_all).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import songs as S  # noqa: E402
import find_new as F  # noqa: E402  (API 호출과 제목 규칙을 함께 쓴다)

CREATORS = S.ROOT / "data" / "creators.csv"
TITLES = S.ROOT / "data" / "titles.csv"
OUT_CSV = S.ROOT / "build" / "songs_all.csv"
OUT_MD = S.ROOT / "build" / "collect.md"
OUT_JSON = S.ROOT / "build" / "collect.json"
MIN_SEC, MAX_SEC = 90, 720
NOT_SONG = re.compile(r"소개합니다|introducing|논란|축제|universe\s*film|concept\s*film|character\s*film|세계관|"
                      r"short\s*film|cinematic\s*short|888\s*hz|\d+\s*hz|좀비\s*활극|ファンメイド|팬\s*메이드|공지|대회|정해\s*주세요|"
                      r"이벤트|안내\s*영상|구독자\s*\d|감사\s*인사|q\s*&\s*a|라이브\s*방송", re.I)
PAGES = 40                      # 채널마다 업로드 목록을 50개씩 몇 쪽까지(2026년 이전이 나오면 멈춤). 12/19: 12 → 40(기준일 1/1에서 600개로 모자란 채널이 있음)


# ---------------------------------------------------------------- 읽기

def load_creators(path: Path = CREATORS) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]
    out = []
    for r in rows:
        if not r.get("channel") or not r.get("creator"):
            continue
        out.append({"channel": r["channel"], "creator": r["creator"],
                    "match": [w for w in r.get("match", "").split("|") if w.strip()],
                    "exclude": [w for w in r.get("exclude", "").split("|") if w.strip()],
                    "on": S.yes(r.get("status")),
                    "ko": S.yes(r.get("ko"))})
    return out


def load_titles(path: Path = TITLES) -> dict[str, str]:
    if not path.exists():
        return {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {(r.get("video") or "").strip(): (r.get("title") or "").strip()
                for r in csv.DictReader(f) if (r.get("video") or "").strip() and (r.get("title") or "").strip()}


# ---------------------------------------------------------------- 곡명 뽑기

MVMARK = r"(?:official\s*)?(?:special\s*|short\s*)?(?:m/?v|music\s*video|뮤직\s*비디오|공식\s*뮤직비디오)"
TAG = (r"(?:" + MVMARK + r"|(?:official\s*)?(?:lyric(?:s)?(?:\s*video)?|visuali[sz]er|audio)|eng\s*sub|"
       r"kr\s*/?\s*(?:rom\s*/?\s*)?en\s*lyrics|kor/eng|full\s*ver\.?|official)")
TAG_BOX = re.compile(r"[\[(【〔][^\])】〕]*?(?<![\w가-힣])" + TAG + r"(?![\w가-힣])[^\])】〕]*[\])】〕]", re.I)
TAG_WORD = re.compile(r"(?<![\w가-힣])" + TAG + r"(?![\w가-힣])", re.I)
MV_WORD = re.compile(r"(?<![\w가-힣])" + MVMARK + r"(?![\w가-힣])", re.I)
COLLAB = re.compile(r"^\s*\[[^\]]*\s[xX×]\s[^\]]*\]\s*")       # [기관 X 창작자] 같은 앞머리
PROD = re.compile(r"\(\s*prod\.[^)]*\)", re.I)
HASH = re.compile(r"#[^\s#]+")
GENRE_EN = re.compile(r"korean\s*(?:gugak\s*)?fusion\s*(?:pop|music|hip-?hop)?|virtual\s*k-?pop|k-?pop\s*아이돌", re.I)
GENRE_ONLY = re.compile(r"(?:국악|감성|퓨전|팝|록|락|힙합|트로트|트롯|발라드|댄스|포크|조선|인디|밴드|노래|음악|\s)+")
SEP = re.compile(r"\s*[|｜│ㅣᅵ]\s*|\s+[-–—]\s+|\s*[-–—]\s+(?=[A-Za-z가-힣])")
QUOTE = re.compile(r"「([^」]{1,60})」|『([^』]{1,60})』|‘([^’]{1,60})’|“([^”]{1,60})”|\"([^\"]{1,60})\"|(?<![A-Za-z])'((?:[^']|'(?=[A-Za-z])){1,60})'(?![A-Za-z])")
LEAD_BOX = re.compile(r"^\s*\[[^\]]{1,30}\]\s*(?=\S)")
LEFT = " \t-–—:|｜·•~.,!?…*_"
RIGHT = " \t-–—:|｜·•~,*_"


def _strip_symbols(t: str) -> str:
    return "".join(ch for ch in t if unicodedata.category(ch) not in ("So", "Sk", "Cs", "Co"))


def _plain_len(t: str) -> int:
    return len(re.sub(r"\([^)]*\)|\s", "", t))


def song_title(raw: str, names: list[str]) -> str:
    """유튜브 제목에서 곡명만 뽑는다. 틀리면 data/titles.csv로 고친다."""
    t = unicodedata.normalize("NFKC", raw)
    t = _strip_symbols(HASH.sub(" ", t))
    t = COLLAB.sub("", t)
    t = GENRE_EN.sub(" ", PROD.sub(" ", TAG_BOX.sub(" ", t)))
    cleaned = []
    for seg in SEP.split(t):
        if not seg or not seg.strip():
            continue
        marked = bool(MV_WORD.search(seg))
        s2 = TAG_WORD.sub(" ", seg)
        for n in sorted({x for x in names if x}, key=len, reverse=True):
            s2 = re.sub(r"\(?\s*" + re.escape(n) + r"\s*\)?(?:\s*신곡)?", " ", s2, flags=re.I)
        s2 = LEAD_BOX.sub("", re.sub(r"\(\s*\)|\[\s*\]", " ", s2))
        s2 = re.sub(r"\s+", " ", s2).lstrip(LEFT).rstrip(RIGHT)
        if not s2 or re.fullmatch(r"(?:신곡|new|official|ai\s*\S*)", s2, re.I) or GENRE_ONLY.fullmatch(s2):
            continue
        cleaned.append((s2, marked))
    if not cleaned:
        q = QUOTE.search(t)
        return next(g for g in q.groups() if g) if q else re.sub(r"\s+", " ", t).strip(LEFT)
    pick = cleaned[0][0]
    marked = [s for s, m in cleaned if m]
    if marked and marked[0] != pick and _plain_len(marked[0]) < _plain_len(pick):
        pick = marked[0]                       # '훅 가사 | 곡명 Official MV' 꼴
    short = [s for s, _ in cleaned[1:] if _plain_len(s) <= 10]
    if _plain_len(pick) > 20 and short:
        pick = short[0]                        # '긴 소개 문구 - 곡명' 꼴
    quoted = False
    q = QUOTE.search(pick)
    if q and (len(pick) - len(q.group(0)) <= 12 or q.start() == 0):
        pick = next(g for g in q.groups() if g)  # 아티스트 '곡명' 꼴, 또는 "곡명" 뒤 소개
        quoted = True
    b = re.search(r"\[([^\]]{1,40})\]", pick)
    if b and re.search(r"신곡|의\s*$", pick[:b.start()]):
        pick = b.group(1)                      # ChaeA의 신곡 [곡명]
    m = re.match(r"^(.+?\([A-Za-z][^)]*\))\s+[가-힣].*$", pick)
    if m:
        pick = m.group(1)                      # 곡명 (English) 뒤에 붙은 한 줄 소개를 뗌
    m = None if quoted else re.match(r"^(.{2,20}?[!?])\s+[가-힣].{6,}$", pick)
    if m:
        pick = m.group(1)                      # 곡명! 뒤에 붙은 한 줄 소개를 뗌
    pick = pick.lstrip(LEFT).rstrip(RIGHT)
    if not pick:
        q = QUOTE.search(t)
        pick = next(g for g in q.groups() if g) if q else re.sub(r"\s+", " ", t).strip(LEFT)
    return pick


DESC_TITLE = re.compile(r"^[\s\-•·*🎵🎶🎧🎼]*(?:title|track|song|곡명|제목)\s*[:：]\s*(.{1,60}?)\s*$", re.I | re.M)


def declared_title(desc: str) -> str | None:
    """설명란에 'Title : 곡명', 'Track: 곡명', '곡명 : …'처럼 적혀 있으면 그것을 쓴다."""
    m = DESC_TITLE.search(unicodedata.normalize("NFKC", desc or ""))
    if not m:
        return None
    t = _strip_symbols(m.group(1)).strip(LEFT)
    return t if t and F.HANGUL.search(t + " ") or (t and len(t) <= 40) else None


def title_key(t: str) -> str:
    t = unicodedata.normalize("NFKC", t).casefold()
    t = re.sub(r"\([^)]*\)", "", t)              # (영어 제목) 같은 덧붙임은 빼고 비교
    return re.sub(r"[\W_]+", "", t)


# ---------------------------------------------------------------- 모으기

def korean_song(sn: dict, t: str) -> bool:
    """한국어 곡인지: 제목에 한글이 있거나, 영상 언어가 한국어이거나, 영어 제목이라도 설명란(가사·소개)이 한국어면 받는다.
    일본어 가나만 있는 제목, 영상 언어가 다른 말로 적힌 영어 제목은 뺀다(다른 언어 버전)."""
    if F.KANA.search(t) and not F.HANGUL.search(t):
        return False
    if F.HANGUL.search(t):
        return True
    lang = (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "").lower()
    if lang:
        return lang.startswith("ko")
    return len(F.HANGUL.findall(sn.get("description", ""))) >= 20


def ko_creator(cands: list[dict], t: str, desc: str) -> bool:
    """creators.csv에서 ko=y인 창작자의 곡이면 제목·설명란이 영어여도 한국어 곡으로 본다.
    가사는 한국어인데 소개를 영어로 쓰는 채널(12/10 RAVEC). 가나만 있는 제목(일본어판)은 그래도 뺀다."""
    if F.KANA.search(t) and not F.HANGUL.search(t):
        return False
    c = assign(cands, t, desc)
    return bool(c and c.get("ko"))


def assign(cands: list[dict], title: str, desc: str) -> dict | None:
    """한 채널의 승인 행 가운데 이 영상의 창작자를 고른다."""
    if len(cands) == 1 and not cands[0]["match"]:
        return cands[0]
    def hit(words, text):
        return any(re.search(w, text, re.I) for w in words)
    for c in cands:
        if hit(c["match"], title):
            return c
    m = re.search(r"(?:노래|vocal|보컬|singer)\s*[:：]\s*([^\n]+)", desc, re.I)
    if m:
        for c in cands:
            if hit([w.lstrip("^") for w in c["match"]], m.group(1)):
                return c
    free = [c for c in cands if not c["match"]]
    return free[0] if free else None


def collect(key: str, today: dt.date) -> dict:
    creators = load_creators()
    on = [c for c in creators if c["on"]]
    skip = F.load_skip()
    titles = load_titles()
    manual = S.load()
    by_ch: dict[str, list[dict]] = {}
    for c in creators:
        by_ch.setdefault(c["channel"], []).append(c)

    found, review, dropped = [], [], {}
    for cid in dict.fromkeys(c["channel"] for c in on):
        if cid in skip["channel"]:
            continue
        ups, token = [], None
        for _ in range(PAGES):
            q = {"part": "contentDetails", "playlistId": "UU" + cid[2:], "maxResults": 50}
            if token:
                q["pageToken"] = token
            r = F.api("playlistItems", q, key)
            if r.get("_missing"):
                review.append({"why": "채널 업로드 목록을 읽지 못함", "channel": cid})
                break
            got = [(it["contentDetails"]["videoId"], F.kst_day(it["contentDetails"].get("videoPublishedAt", "")))
                   for it in r.get("items", []) if it.get("contentDetails", {}).get("videoId")]
            ups += [g for g, gd in got if gd and gd >= F.FIRST_DAY]
            token = r.get("nextPageToken")
            if not token or any(gd and gd < F.FIRST_DAY for _, gd in got):
                break
        names = [c["creator"] for c in by_ch[cid]] + [re.sub(r"\s*\(.*\)", "", c["creator"]) for c in by_ch[cid]]
        names += [w.lstrip("^") for c in by_ch[cid] for w in c["match"]]
        names += [w for w in re.split(r"[\s|·—-]+", by_ch[cid][0].get("channel_title", "")) if len(w) >= 3]
        for vid, v in F.videos(ups, key, "snippet,statistics,contentDetails").items():
            sn, cd = v.get("snippet", {}), v.get("contentDetails", {})
            raw = sn.get("title", "").strip()
            t = unicodedata.normalize("NFKC", raw)
            d = F.kst_day(sn.get("publishedAt", ""))
            sec = F.seconds(cd.get("duration", ""))
            views = int(v.get("statistics", {}).get("viewCount", 0) or 0)
            names_ch = names + [sn.get("channelTitle", "")] + [
                w for w in re.split(r"[\s|·—()-]+", sn.get("channelTitle", "")) if len(w) >= 3 and (F.HANGUL.search(w) or w.isupper())]
            why = None
            if vid in skip["video"]:
                why = "제외 목록"
            elif not d or d < F.FIRST_DAY:
                why = "2026년 이전"
            elif sn.get("liveBroadcastContent", "none") != "none":
                why = "라이브 방송"
            elif not MIN_SEC <= sec <= MAX_SEC:
                why = "길이(1분 30초 미만·12분 넘음)"
            elif F.DROP_TITLE.search(t) or F.NOT_MUSIC.search(t) or NOT_SONG.search(t):
                why = "제목(커버·모음·티저·라이브·강좌 등)"
            elif not korean_song(sn, t) and not ko_creator(by_ch[cid], t, sn.get("description", "")):
                why = "한국어 곡이 아님(다른 언어 버전 등)"
            if why:
                dropped[why] = dropped.get(why, 0) + 1
                continue
            c = assign([x for x in by_ch[cid]], t, sn.get("description", ""))
            if c is None:
                review.append({"why": "이 채널의 승인하지 않은 아티스트일 수 있음", "video": vid, "raw": raw,
                               "channel": sn.get("channelTitle", ""), "day": d.isoformat(), "enough": views >= F.MIN_VIEWS})
                continue
            if not c["on"]:
                dropped["승인하지 않은 아티스트"] = dropped.get("승인하지 않은 아티스트", 0) + 1
                continue
            if any(w.casefold() in t.casefold() for w in c["exclude"]):
                dropped["창작자 제외 낱말"] = dropped.get("창작자 제외 낱말", 0) + 1
                continue
            music = sn.get("categoryId") == "10" or bool(F.MUSIC_STRONG.search(t))
            if F.MAYBE_DRAMA.search(t) and not F.MUSIC_STRONG.search(t):
                review.append({"why": "드라마 회차일 수 있음(넣지 않음)", "video": vid, "raw": raw, "creator": c["creator"],
                               "day": d.isoformat(), "enough": views >= F.MIN_VIEWS})
                continue
            declared = declared_title(sn.get("description", ""))
            if declared and SEP.search(declared):
                declared = song_title(declared, names_ch)
            found.append({"video": vid, "raw": raw, "creator": c["creator"], "day": d.isoformat(), "sec": sec,
                          "views": views, "music": music, "names": names_ch, "fixed": titles.get(vid) or declared,
                          "title": titles.get(vid) or declared or song_title(raw, names_ch),
                          "titled": vid in titles})

    # 여러 곡에 똑같이 붙는 머리말(예: '힐링음악 | 곡명', '도망친 개 OST｜곡명')은 곡명이 아니다: 빼고 다시 뽑는다
    per: dict[tuple, int] = {}
    for f in found:
        per[(f["creator"], title_key(f["title"]))] = per.get((f["creator"], title_key(f["title"])), 0) + 1
    for f in found:
        if not f["fixed"] and per[(f["creator"], title_key(f["title"]))] >= 3:
            again = song_title(f["raw"], f["names"] + [f["title"]])
            if again and title_key(again) != title_key(f["title"]):
                f["title"] = again

    # 손으로 넣는 곡: 투고·기업·운영자 곡은 그대로, 그 밖에는 승인한 창작자 곡만
    approved = {c["creator"] for c in on}
    keep_manual, gone_manual = [], []
    for s in manual:
        if s["sub"] or s["kind"] or s["creator"] in approved:
            keep_manual.append(s)
        else:
            gone_manual.append(s)
    manual_v = {s["video"] for s in keep_manual}

    # 같은 곡 다시 올림(MV 재공개·가사 영상 등): 창작자·곡명이 같으면 영상 하나만 센다.
    # 손으로 넣은 곡이 있으면 그것, 없으면 조회수가 가장 많은 영상. 발매일은 가장 먼저 공개된 날.
    manual_keys = {(s["creator"], title_key(s["title"])): s["video"] for s in keep_manual}
    groups: dict[tuple, list] = {}
    for f in found:
        if f["video"] in manual_v:
            continue
        groups.setdefault((f["creator"], title_key(f["title"]) or f["video"]), []).append(f)
    autos, dupes = [], []
    for k, g in groups.items():
        g.sort(key=lambda f: (-f["views"], f["day"]))
        if k in manual_keys:
            dupes += [{**f, "same": manual_keys[k]} for f in g]
            continue
        best = dict(g[0])
        best["day"] = min(f["day"] for f in g)
        autos.append(best)
        dupes += [{**f, "same": best["video"]} for f in g[1:]]
    autos.sort(key=lambda f: (f["creator"], f["day"]))

    rows = []
    for s in keep_manual:
        rows.append({"id": s["id"], "url": s["url"], "title": s["title"], "artist": s["artist"], "creator": s["creator"],
                     "released": s["released"], "added": s["added"], "sub": "y" if s["sub"] else "",
                     "corp": "y" if s["kind"] == "corp" else "", "op": "y" if s["kind"] == "op" else "",
                     "suno": s["suno"], "music": s["music"], "note": "손으로 넣은 곡"})
    for f in autos:
        rows.append({"id": f"yt_{f['video']}", "url": f"https://www.youtube.com/watch?v={f['video']}", "title": f["title"],
                     "artist": f["creator"], "creator": f["creator"], "released": f["day"], "added": f["day"],
                     "note": "자동"})
    return {"today": today.isoformat(), "rows": rows, "autos": autos, "dupes": dupes, "review": review,
            "dropped": dropped, "gone_manual": gone_manual, "creators_on": len(on), "manual": len(keep_manual)}


def top_songs(key: str) -> dict:
    """창작자 목록의 모든 행(승인 여부·제외 목록과 상관없이)마다 2026년 이후 대표곡(조회수가 가장 많은 곡)을 찾는다.
    운영자 시트에 보여 주려는 것이며 차트에는 쓰지 않는다. 결과는 build/top.json에만 쓴다(하루 뒤 지워지는 파일)."""
    creators = load_creators()
    titles = load_titles()
    by_ch: dict[str, list[dict]] = {}
    for c in creators:
        by_ch.setdefault(c["channel"], []).append(c)
    out: dict[str, dict] = {}
    for cid, rows in by_ch.items():
        ups, token = [], None
        for _ in range(PAGES):
            q = {"part": "contentDetails", "playlistId": "UU" + cid[2:], "maxResults": 50}
            if token:
                q["pageToken"] = token
            r = F.api("playlistItems", q, key)
            if r.get("_missing"):
                break
            got = [(it["contentDetails"]["videoId"], F.kst_day(it["contentDetails"].get("videoPublishedAt", "")))
                   for it in r.get("items", []) if it.get("contentDetails", {}).get("videoId")]
            ups += [g for g, gd in got if gd and gd >= F.FIRST_DAY]
            token = r.get("nextPageToken")
            if not token or any(gd and gd < F.FIRST_DAY for _, gd in got):
                break
        names = [c["creator"] for c in rows] + [w.lstrip("^") for c in rows for w in c["match"]]
        for vid, v in F.videos(ups, key, "snippet,statistics,contentDetails").items():
            sn, cd = v.get("snippet", {}), v.get("contentDetails", {})
            raw = sn.get("title", "").strip()
            t = unicodedata.normalize("NFKC", raw)
            sec = F.seconds(cd.get("duration", ""))
            if (not MIN_SEC <= sec <= MAX_SEC or F.DROP_TITLE.search(t) or F.NOT_MUSIC.search(t) or NOT_SONG.search(t)
                    or (not korean_song(sn, t) and not ko_creator(rows, t, sn.get("description", "")))
                    or sn.get("liveBroadcastContent", "none") != "none"
                    or (F.MAYBE_DRAMA.search(t) and not F.MUSIC_STRONG.search(t))):
                continue
            c = assign(rows, t, sn.get("description", ""))
            if c is None or any(w.casefold() in t.casefold() for w in c["exclude"]):
                continue
            views = int(v.get("statistics", {}).get("viewCount", 0) or 0)
            o = out.setdefault(c["creator"], {"n5k": 0, "n": 0, "best": None})
            o["n"] += 1
            o["n5k"] += views >= F.MIN_VIEWS
            if not o["best"] or views > o["best"]["views"]:
                names_ch = names + [sn.get("channelTitle", "")]
                o["best"] = {"video": vid, "views": views, "day": F.kst_day(sn.get("publishedAt", "")).isoformat(), "raw": raw,
                             "title": titles.get(vid) or declared_title(sn.get("description", "")) or song_title(raw, names_ch)}
    return out


def write_out(res: dict) -> None:
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=S.FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(res["rows"])
    # 운영자 확인용(숫자 없음): 자동으로 들어온 곡과 확인할 것
    enough = [a for a in res["autos"] if a["views"] >= F.MIN_VIEWS]
    lines = [f"# 자동 수록 ({res['today']})", "",
             f"승인한 창작자 {res['creators_on']}팀 · 손으로 넣은 곡 {res['manual']}곡 · 자동으로 찾은 곡 {len(res['autos'])}곡"
             f"(그 가운데 5천 회 이상 {len(enough)}곡)", ""]
    lines.append("## 자동으로 들어가는 곡 (5천 회 이상)")
    for a in sorted(enough, key=lambda a: (a["creator"], a["day"])):
        mark = "" if a["music"] else " · 음악 카테고리 아님"
        lines.append(f"- {a['creator']} · {a['day']} · 「{a['title']}」{mark} — {a['raw']} · https://www.youtube.com/watch?v={a['video']}")
    if res["dupes"]:
        lines += ["", "## 같은 곡 다시 올림으로 보고 뺀 영상"]
        for a in res["dupes"]:
            lines.append(f"- {a['creator']} · {a['day']} · 「{a['title']}」 — {a['raw']} (먼저 나온 영상 {a['same']})")
    if res["review"]:
        lines += ["", "## 확인할 것 (넣지 않음)"]
        for r in res["review"]:
            lines.append(f"- {r['why']}: {r.get('creator') or r.get('channel', '')} · {r.get('day', '')} · {r.get('raw', '')}"
                         + (f" · https://www.youtube.com/watch?v={r['video']}" if r.get("video") else "")
                         + ("" if r.get("enough", True) else " · 5천 미만"))
    if res["gone_manual"]:
        lines += ["", "## 승인하지 않은 창작자라 빠진 손 곡"]
        for s in res["gone_manual"]:
            lines.append(f"- {s['creator']} 「{s['title']}」")
    lines += ["", "## 규칙으로 거른 영상 수", *[f"- {k}: {n}개" for k, n in sorted(res["dropped"].items(), key=lambda x: -x[1])]]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    OUT_JSON.write_text(json.dumps({"today": res["today"], "auto": [
        {k: a[k] for k in ("video", "creator", "day", "title", "raw")} | {"enough": a["views"] >= F.MIN_VIEWS}
        for a in res["autos"]]}, ensure_ascii=False, indent=1), encoding="utf-8")


def offline() -> None:
    rows = []
    for s in S.load():
        rows.append({**s, "sub": "y" if s["sub"] else "", "corp": "y" if s["kind"] == "corp" else "",
                     "op": "y" if s["kind"] == "op" else ""})
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=S.FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="API 없이 data/songs.csv만으로 만든다")
    ap.add_argument("--top", action="store_true", help="창작자마다 대표곡과 조회수를 build/top.json에 (운영자 시트용, 차트에 안 씀)")
    a = ap.parse_args(argv)
    if a.offline:
        offline()
        print("API 없이 data/songs.csv만으로 build/songs_all.csv를 만들었습니다")
        return 0
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        print("멈춤: YOUTUBE_API_KEY가 없습니다")
        return 2
    today = dt.datetime.now(F.KST).date()
    if a.top:
        top = top_songs(key)
        OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
        (S.ROOT / "build" / "top.json").write_text(json.dumps({"at": dt.datetime.now(F.KST).isoformat(timespec="minutes"),
                                                               "top": top}, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"창작자 {len(top)}팀의 대표곡을 build/top.json에 썼습니다(숫자는 로그에 남기지 않음). 할당량: 일반 {F.Quota.units}")
        return 0
    res = collect(key, today)
    write_out(res)
    enough = sum(1 for a in res["autos"] if a["views"] >= F.MIN_VIEWS)
    # 공개 기록(Actions 로그)에는 개수만
    print(f"승인 창작자 {res['creators_on']}팀, 손으로 넣은 곡 {res['manual']}곡, 자동 {len(res['autos'])}곡(5천 회 이상 {enough}곡), "
          f"재공개로 뺀 영상 {len(res['dupes'])}개, 확인할 것 {len(res['review'])}개. 할당량: 일반 {F.Quota.units}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
