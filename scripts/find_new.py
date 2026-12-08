#!/usr/bin/env python3
"""신곡 후보 찾기 (오르골 차트, 2026-12-05)

매주 일요일 YouTube API로 차트에 넣을 만한 새 곡을 찾아 운영자에게 메일로 보낸다.
차트에 자동으로 넣지는 않는다. AI가 불렀는지, 커버인지 같은 판단은 운영자가 한다.

찾는 곳
  1. 이미 차트에 있는 창작자 채널의 새 업로드 (채널마다 업로드 목록 1번, 할당량 1)
  2. data/search_terms.txt의 검색어로 지난 4주 안에 올라온 영상 (검색 1번에 검색 몫 1)
     매달 첫 일요일에는 기간 없이 6/23 이후 전체를 검색한다(전에 손으로 하던 월간 점검 대신)
  3. 새 창작자가 잡히면 그 채널의 6/23 이후 다른 곡도 조회수순으로 2곡까지 붙인다

거르는 기준 (오르골차트_정리.md '수록 기준'·'곡 찾는 방법')
  - 2026-06-23 이후 공개, 기존 창작자 곡은 최근 8주 안에 공개된 것만
  - 이미 곡목록(data/songs.csv)에 있거나 data/skip.csv에 있는 영상·채널은 뺌
  - 제목으로 보아 커버·모음·메들리·반복재생·노래방·티저·쇼츠는 뺌. 1분 이하·12분 넘는 영상도 뺌
  - 한국어 곡만 (제목·설명에 한글이 있거나 영상 언어가 한국어). 창작자 국적은 따지지 않는다(12/5 결정)
  - 노래만: 유튜브 음악 카테고리(10)이거나 제목에 MV·OST·가사 같은 표시. 뉴스·드라마 회차·예고편·브리핑은 뺌
  - 기업 홍보곡(corp=y) 채널은 새 업로드를 보지 않음(삼성증권처럼 노래가 아닌 영상이 대부분)
  - 기존 창작자는 최근 4주 안에 올린 곡만(곡 고르는 기준 '최근 4주 신곡 1곡')
  - 조회수 5,000회 이상이면 '후보', 기존 창작자 곡인데 아직 못 미치면 '지켜볼 곡'
  - 같은 채널은 조회수 상위 2곡만 보이고 나머지는 개수로
  - AI 표시: 제목·설명·태그·채널 소개의 AI·수노 표기. 유튜브 'AI로 제작' 표시는 남의 영상에서는
    API로 읽히지 않아(2026-12-05 시험, 1018개 모두 빈 값) 쓰지 않는다

메일에는 조회수 숫자를 넣지 않는다(YouTube API 정책: 받은 통계를 30일 넘게 보관하지 않음. 메일함은 오래 남는다).
깃허브 Actions 기록(공개 저장소라 누구나 봄)에는 개수만 남긴다.

  python3 scripts/find_new.py                    찾아서 메일 보내기 (YOUTUBE_API_KEY, RESEND_API_KEY)
  python3 scripts/find_new.py --dry-run          보내지 않고 build/candidates.md에만 쓰기
  python3 scripts/find_new.py --days 14          검색 기간(기본 28일)
  python3 scripts/find_new.py --wide             6/23 이후 전체 검색(매달 첫 일요일에는 저절로)
  python3 scripts/find_new.py --explain <영상 주소나 ID> ...   그 곡이 왜 후보에 없는지 build/explain.md에 씀
  python3 scripts/find_new.py --recheck 2026-10-14 [--also <영상> ...]   차트 창작자 채널(과 --also 영상의 채널)의
      그 날 이후 업로드를 빠짐없이 build/recheck.md에 씀(신곡 차트 다시 고르기용, 메일 없음, 숫자 없음)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import songs as S  # noqa: E402

API = "https://www.googleapis.com/youtube/v3/"
KST = dt.timezone(dt.timedelta(hours=9))
FIRST_DAY = dt.date(2026, 6, 23)          # 이 날 이후 처음 공개된 곡만
KNOWN_DAYS = 28                           # 기존 창작자: 최근 4주 신곡
PER_CHANNEL = 2                           # 채널마다 보여 줄 곡 수
SEARCH_DAYS = 28                          # 검색 기간 기본값(4주). 늦게 5천 회를 넘는 곡도 잡으려고
OTHER_PAGES = 2                           # 새 채널의 다른 곡을 볼 때 업로드 목록을 몇 쪽(50개씩)까지 읽을지
MIN_VIEWS = 5000                          # 운영자가 올리는 곡의 조회수 기준
TERMS = S.ROOT / "data" / "search_terms.txt"
SKIP = S.ROOT / "data" / "skip.csv"
OUT_MD = S.ROOT / "build" / "candidates.md"
FROM = "오르골 차트 <hello@orgelchart.com>"
DEFAULT_TO = "hello@orgelchart.com"

DROP_TITLE = re.compile(
    r"cover|커버|원곡|모음|메들리|medley|반복\s*재생|무한\s*반복|1\s*시간|버전|(?<![a-z])ver\.|ai\s*edit|노래가\s*되어\s*버린|불러\s*봤|\d+\s*hours?|playlist|플레이리스트|노래방|"
    r"\bMR\b|\binst\b|instrumental|teaser|티저|#shorts|\bshorts\b|비하인드|behind|메이킹|making film|"
    r"\(live\)|\[live\]|live\s*clip|live\s*ver|(?<!가상\s)(?<!가상)라이브|full album|앨범 전곡|전곡 듣기|광고|\bCF\b|\bTVC\b|쇼츠|외\s*\d+\s*곡|\d+\s*곡\s*연속|"
    r"remake|리메이크|remix|리믹스|fan-?made|팬\s*메이드|unofficial|립싱크|lip\s*sync|목소리\s*스타일|가사\s*해석|"
    r"guide\s*ver|실사판|실사화|답가|노래\s*자랑|오디션", re.I)
# 노래 영상이라는 강한 표시
MUSIC_STRONG = re.compile(r"\bM/?V\b|뮤직\s*비디오|music\s*video|\bOST\b|O\.S\.T|official\s*audio|lyric|리릭|visuali[sz]er|"
                          r"비주얼라이저|\(prod\.|\bprod\.\s", re.I)
# 노래가 아닌 영상: 늘 뺌
NOT_MUSIC = re.compile(r"뉴스|news|기자|브리핑|briefing|예고|trailer|코멘터리|commentary|하이라이트|highlight|통합본|몰아보기|"
                       r"asmr|what'?s in my bag|prologue|프롤로그|performance film|퍼포먼스 필름|챌린지|challenge|리액션|reaction|"
                       r"인터뷰|interview|브이로그|v-?log|강의|강좌|tutorial|만드는\s*법|하는\s*법|리뷰|review|연금|증시|투자|"
                       r"\[이슈\]|풀영화|full movie|외국\s*반응|해외\s*반응|반응\s*영상|정산|수익|꿀팁|사용법|만드는\s*방법|1위\s*해버|지는\s*법|쓰는\s*법|되는\s*법|suno\s*v\d|수노\s*(?:다운|v\d|팁|설정|사용)|\[긴급\]|세팅값|방송|music\s*core|음악중심|뮤직뱅크|인기가요|더\s*시즌즈|"
                       r"올리는\s*법|총정리|무료\s*배포|자동화|프롬프트|마스터링|PDF|사고쳤|직접\s*밝힌|만나봤|노래\s*순위|\d+\s*주차", re.I)
# 드라마 회차일 수 있는 영상: MV·OST 같은 강한 표시가 없으면 뺌
MAYBE_DRAMA = re.compile(r"\bEP\.?\s*\d|에피소드|episode|\d+\s*화(?![가-힣])|드라마|drama|숏드|side story|영화|special\s*ep\b|#\s*(?:ai)?bl\b", re.I)
KANA = re.compile(r"[\u3040-\u30ff]")
AI_TEXT = re.compile(r"(?<![a-z])ai(?![a-z])|에이아이|인공지능|suno|수노|udio|유디오|생성형|ai로 제작|ai노래|ai음악|ai 음악",
                     re.I)
HANGUL = re.compile(r"[가-힣]")
# 설명란은 'AI' 한 낱말만으로는 약함(번역·편집 도구 언급 등). 음악을 AI로 만들었다는 표현만 센다
AI_DESC = re.compile(r"suno|수노|udio|유디오|ai\s*로\s*제작|ai\s*(음악|노래|가수|창작|생성|작곡|보컬|아이돌|mv|뮤직|music|song|vocal|idol|generated)|"
                     r"(made|created|generated|produced)\s+(with|by|using)\s+ai|인공지능|생성형", re.I)


# ---------------------------------------------------------------- API

class Quota:
    units = 0
    searches = 0


def api(endpoint: str, params: dict, key: str) -> dict:
    q = urllib.parse.urlencode({**params, "key": key})
    req = urllib.request.Request(f"{API}{endpoint}?{q}", headers={"Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if endpoint == "search":
                    Quota.searches += 1
                else:
                    Quota.units += 1
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body).get("error", {})
                reason = ",".join(x.get("reason", "") for x in err.get("errors", [])) or err.get("status", "")
            except ValueError:
                reason = body[:120]
            if e.code == 404 or reason in ("playlistNotFound", "channelNotFound"):
                return {"items": [], "_missing": True}
            if e.code == 403 and "quota" in reason.lower():
                raise SystemExit(f"멈춤: YouTube API 할당량이 다 찼습니다 ({endpoint}, {reason})")
            if e.code < 500 and e.code != 429:
                raise SystemExit(f"멈춤: YouTube API 오류 {e.code} {reason} ({endpoint})")
        except urllib.error.URLError:
            pass
        time.sleep(3 * (attempt + 1))
    raise SystemExit(f"멈춤: YouTube API에 여러 번 연결하지 못했습니다 ({endpoint})")


def videos(ids: list[str], key: str, parts: str) -> dict[str, dict]:
    out = {}
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 50):
        r = api("videos", {"part": parts, "id": ",".join(ids[i:i + 50]), "maxResults": 50}, key)
        for it in r.get("items", []):
            out[it["id"]] = it
    return out


def channels(ids: list[str], key: str) -> dict[str, dict]:
    out = {}
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 50):
        r = api("channels", {"part": "snippet", "id": ",".join(ids[i:i + 50]), "maxResults": 50}, key)
        for it in r.get("items", []):
            out[it["id"]] = it
    return out


# ---------------------------------------------------------------- 보조

def kst_day(iso: str) -> dt.date | None:
    try:
        return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST).date()
    except (ValueError, AttributeError):
        return None


def seconds(iso: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def load_terms(path: Path = TERMS) -> list[str]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        t = line.split("#", 1)[0].strip()
        if t and t not in out:
            out.append(t)
    return out


def load_skip(path: Path = SKIP) -> dict[str, set]:
    sk = {"video": set(), "channel": set(), "name": set()}
    if not path.exists():
        return sk
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            k = (r.get("kind") or "").strip().lower()
            v = (r.get("id") or "").strip()
            if k in sk and v:
                sk[k].add(v.lower() if k == "name" else v)
    return sk


def ai_signs(v: dict, ch: dict | None) -> list[str]:
    sn = v.get("snippet", {})
    signs = []
    if AI_TEXT.search(sn.get("title", "")):
        signs.append("제목")
    if AI_DESC.search(sn.get("description", "")):
        signs.append("설명란")
    if any(AI_TEXT.search(t) for t in sn.get("tags", []) or []):
        signs.append("태그")
    if ch and AI_TEXT.search(ch.get("snippet", {}).get("description", "")):
        signs.append("채널 소개")
    return signs


def channel_link(ch: dict | None, cid: str) -> str:
    h = (ch or {}).get("snippet", {}).get("customUrl", "")
    return f"https://www.youtube.com/{h}" if h.startswith("@") else f"https://www.youtube.com/channel/{cid}"


def channel_songs(cid: str, key: str, pages: int, today: dt.date, in_chart: set | None = None) -> list[dict]:
    """채널의 6/23 이후 업로드를 조회수순으로. 노래가 아닐 수 있는 것에는 flags를 단다"""
    ups, token = [], None
    for _ in range(pages):
        q = {"part": "contentDetails", "playlistId": "UU" + cid[2:], "maxResults": 50}
        if token:
            q["pageToken"] = token
        r = api("playlistItems", q, key)
        got = [(it["contentDetails"]["videoId"], kst_day(it["contentDetails"].get("videoPublishedAt", "")))
               for it in r.get("items", []) if it.get("contentDetails", {}).get("videoId")]
        ups += [g for g, gd in got if gd and gd >= FIRST_DAY]
        token = r.get("nextPageToken")
        if not token or any(gd and gd < FIRST_DAY for _, gd in got):
            break
    since_new = today - dt.timedelta(days=KNOWN_DAYS)
    rows = []
    for uid, u in videos(ups, key, "snippet,statistics,contentDetails").items():
        usn = u.get("snippet", {})
        ud = kst_day(usn.get("publishedAt", ""))
        if not ud or ud < FIRST_DAY:
            continue
        t = unicodedata.normalize("NFKC", usn.get("title", ""))
        usec = seconds(u.get("contentDetails", {}).get("duration", ""))
        uv = int(u.get("statistics", {}).get("viewCount", 0) or 0)
        flags = []
        for rx, label in ((DROP_TITLE, "제외어"), (NOT_MUSIC, "노래 아님")):
            m = rx.search(t)
            if m:
                flags.append(f"{label} '{m.group(0)}'")
        if MAYBE_DRAMA.search(t) and not MUSIC_STRONG.search(t):
            flags.append("드라마 회차일 수 있음")
        if not 61 <= usec <= 720:
            flags.append("길이")
        if uv < MIN_VIEWS:
            flags.append("5천 미만")
        if in_chart and uid in in_chart:
            flags.append("곡목록에 있음")
        rows.append({"id": uid, "title": usn.get("title", "").strip(), "day": ud, "sec": usec, "views": uv,
                     "flags": flags, "recent": ud >= since_new})
    rows.sort(key=lambda x: -x["views"])
    return rows


# ---------------------------------------------------------------- 찾기

def find(key: str, today: dt.date, days: int, wide: bool = False) -> dict:
    songs = S.load()
    skip = load_skip()
    known_v = {s["video"] for s in songs if s["video"]} | skip["video"]

    # 1. 차트에 있는 곡의 채널
    meta = videos([s["video"] for s in songs if s["video"]], key, "snippet")
    ch_count: dict[str, int] = {}
    ch_name: dict[str, str] = {}
    corp_ch = set()
    for s in songs:
        cid = meta.get(s["video"], {}).get("snippet", {}).get("channelId")
        if cid:
            ch_count[cid] = ch_count.get(cid, 0) + 1
            ch_name[cid] = s["creator"] or s["artist"]
            if s.get("kind") == "corp":
                corp_ch.add(cid)
    known_ch = set(ch_count)
    watch_ch = known_ch - corp_ch - skip["channel"]

    # 2. 기존 채널의 최근 업로드
    since_new = today - dt.timedelta(days=KNOWN_DAYS)
    pool: dict[str, set] = {}             # 영상 ID → 찾은 경로
    missing_ch = []
    for cid in sorted(watch_ch):
        r = api("playlistItems", {"part": "contentDetails", "playlistId": "UU" + cid[2:], "maxResults": 25}, key)
        if r.get("_missing"):
            missing_ch.append(ch_name.get(cid, cid))
            continue
        for it in r.get("items", []):
            cd = it.get("contentDetails", {})
            d = kst_day(cd.get("videoPublishedAt", ""))
            vid = cd.get("videoId")
            if vid and d and d >= max(since_new, FIRST_DAY) and vid not in known_v:
                pool.setdefault(vid, set()).add("기존 창작자")

    # 3. 검색어
    start = FIRST_DAY if wide else max(FIRST_DAY, today - dt.timedelta(days=days))
    after = dt.datetime.combine(start, dt.time(), KST).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    terms = load_terms()
    for t in terms:
        r = api("search", {"part": "snippet", "q": t, "type": "video", "publishedAfter": after, "regionCode": "KR",
                           "relevanceLanguage": "ko", "order": "viewCount", "maxResults": 50}, key)
        for it in r.get("items", []):
            vid = it.get("id", {}).get("videoId")
            if vid and vid not in known_v and it.get("snippet", {}).get("channelId") not in corp_ch:
                pool.setdefault(vid, set()).add(f"검색 '{t}'")

    # 4. 자세히 보고 거르기
    info = videos(list(pool), key, "snippet,statistics,status,contentDetails")
    chs = channels([v["snippet"]["channelId"] for v in info.values() if v["snippet"].get("channelId") not in known_ch], key)
    out = {"known": [], "new": [], "unsure": [], "watch": []}
    dropped = {"규칙": 0}
    for vid, v in info.items():
        sn, cd = v.get("snippet", {}), v.get("contentDetails", {})
        cid = sn.get("channelId", "")
        ch = chs.get(cid)
        cname = sn.get("channelTitle", "")
        d = kst_day(sn.get("publishedAt", ""))
        views = int(v.get("statistics", {}).get("viewCount", 0) or 0)
        text = sn.get("title", "") + "\n" + sn.get("description", "")
        lang = (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "").lower()
        sec = seconds(cd.get("duration", ""))
        title = unicodedata.normalize("NFKC", sn.get("title", ""))   # 𝙋𝙡𝙖𝙮𝙡𝙞𝙨𝙩 같은 꾸민 글자도 Playlist로 읽게
        if cname.rstrip().endswith("- Topic"):
            dropped["규칙"] += 1
            continue
        # 채널 이름이 차트 창작자 이름을 품어도 같은 창작자로 묶지 않는다(조선힙합 Official은 조선힙합과 다른 창작자, 12/5)
        other_ch = False
        known = cid in known_ch
        strong = bool(MUSIC_STRONG.search(title))
        # 기존 창작자는 채널을 믿고, 검색으로 찾은 영상은 음악 카테고리이거나 MV·OST 같은 강한 표시가 있어야 함
        musical = known or strong or sn.get("categoryId") == "10"
        # 기존 창작자라도 제목에 한글이 없고 영상 언어가 한국어 아닌 다른 말로 적혀 있으면 뺌(인도네시아어 곡 등, 12/5)
        korean = lang.startswith("ko") or bool(HANGUL.search(title)) or (known and not KANA.search(title) and not lang)
        if (cid in skip["channel"] or cid in corp_ch or cname.lower() in skip["name"] or not d or d < FIRST_DAY
                or (known and d < since_new)
                or DROP_TITLE.search(title) or not 61 <= sec <= 720
                or sn.get("categoryId") == "25" or NOT_MUSIC.search(title) or (MAYBE_DRAMA.search(title) and not strong)
                or not musical
                or not korean or (KANA.search(title) and not HANGUL.search(title))
                or sn.get("liveBroadcastContent", "none") != "none"):
            dropped["규칙"] += 1
            continue
        row = {"id": vid, "title": sn.get("title", "").strip(), "channel": cname, "channelId": cid, "day": d.isoformat(),
               "views": views, "ai": ai_signs(v, ch), "how": sorted(pool[vid]), "already": ch_count.get(cid, 0),
               "known": known, "other_ch": other_ch, "chlink": channel_link(ch, cid), "more": 0}
        if views < MIN_VIEWS:
            if known:
                out["watch"].append(row)
            continue
        if known:
            out["known"].append(row)
        elif row["ai"]:
            out["new"].append(row)
        else:
            out["unsure"].append(row)
    for k in out:
        out[k] = top_per_channel(sorted(out[k], key=lambda r: -r["views"]))
    # 새 창작자: 그 채널의 6/23 이후 다른 곡(기준을 통과하는 것) 2곡까지
    shown = {r["id"] for k in out for r in out[k]}
    for cid in dict.fromkeys(r["channelId"] for r in out["new"] + out["unsure"]):
        others = [x for x in channel_songs(cid, key, OTHER_PAGES, today)
                  if not x["flags"] and x["id"] not in shown and x["id"] not in known_v][:PER_CHANNEL]
        for r in out["new"] + out["unsure"]:
            if r["channelId"] == cid:
                r["others"] = others
                break
    return {"today": today.isoformat(), "days": days, "wide": wide, "start": start.isoformat(),
            "terms": len(terms), "channels": len(watch_ch),
            "missing_channels": missing_ch, "looked": len(info), "dropped": dropped["규칙"], **out}


def top_per_channel(rows: list[dict], n: int = PER_CHANNEL) -> list[dict]:
    """채널마다 조회수 상위 n곡만 남기고, 남긴 마지막 곡에 '이 채널 후보 N곡 더'를 적는다"""
    seen: dict[str, list] = {}
    for r in rows:
        seen.setdefault(r["channelId"], []).append(r)
    keep = []
    for r in rows:
        group = seen[r["channelId"]]
        i = group.index(r)
        if i < n:
            if i == min(n, len(group)) - 1 and len(group) > n:
                r["more"] = len(group) - n
            keep.append(r)
    return keep


# ---------------------------------------------------------------- 글

def line(r: dict, show_count: bool = True) -> str:
    d = dt.date.fromisoformat(r["day"])
    bits = [f"「{r['title']}」 · {r['channel']} · {d.month}/{d.day} 공개"]
    if show_count:
        if r.get("other_ch"):
            bits.append("차트 창작자와 이름이 같은 다른 채널(같은 창작자인지 확인)")
        else:
            bits.append(f"이미 차트에 {r['already']}곡" if r["known"] else "차트에 없는 채널")
    if not r["known"]:
        bits.append("AI 표시: " + (", ".join(r["ai"]) if r["ai"] else "못 찾음"))
    if r.get("more"):
        bits.append(f"이 채널 후보 {r['more']}곡 더")
    text = "- " + " · ".join(bits) + f"\n  https://www.youtube.com/watch?v={r['id']}" + (
        "" if r["known"] else f"\n  채널: {r['chlink']}")
    for o in r.get("others", []):
        text += f"\n  같은 채널의 다른 곡: 「{o['title']}」 · {o['day'].month}/{o['day'].day} 공개 · https://www.youtube.com/watch?v={o['id']}"
    return text


def compose(res: dict) -> dict:
    n = len(res["known"]) + len(res["new"]) + len(res["unsure"])
    day = dt.date.fromisoformat(res["today"])
    subject = f"[오르골 차트] 신곡 후보 {n}곡 ({day.month}/{day.day})"
    period = ("이번 달 첫 일요일이라 6/23 이후 전체를" if res.get("wide") else f"지난 {res['days']}일 동안 올라온 영상을")
    parts = [f"{period} 검색어 {res['terms']}개로 찾고, 차트에 있는 창작자 {res['channels']}채널의 "
             f"최근 4주 업로드를 살펴봤습니다(기업 홍보곡 채널은 뺌). 조회수 {MIN_VIEWS:,}회 이상인 곡만 후보로 올렸고, 조회수순입니다."]
    secs = [
        ("차트에 있는 창작자의 새 곡", "", res["known"], True),
        ("새 창작자 후보 (AI 표시 있음)", "같은 채널의 다른 곡도 조회수순으로 2곡까지 붙였습니다. "
         "기준(조회수 상위 2곡 + 최근 4주 신곡 1곡)으로 골라 주세요.\n",
         res["new"], True),
        ("AI 표시를 찾지 못한 곡 (직접 확인)", "", res["unsure"], True),
        ("지켜볼 곡: 차트에 있는 창작자의 새 곡, 아직 5천 회 미만", "", res["watch"], False),
    ]
    k = 0
    for title, lead, rows, cnt in secs:
        if rows:
            k += 1
            cut = rows[:15] if title.startswith("AI 표시를") else rows
            tail = f"\n(외 {len(rows) - len(cut)}곡은 줄였습니다)" if len(cut) < len(rows) else ""
            parts.append(f"── {k}. {title} ──\n{lead}" + "\n".join(line(r, show_count=cnt) for r in cut) + tail)
    if not n and not res["watch"]:
        parts.append("이번 주에는 새 후보가 없습니다.")
    parts.append("확인할 것: 사람이 부른 곡이 아닌지(AI 아이돌·AI 가수), 커버·다른 언어 버전이 아닌지, "
                 "수노 무료 플랜(v6-mini) 곡이 아닌지, 창작자별 곡 수(12월까지 3곡).")
    parts.append("넣을 곡은 Claude에게 '이 곡 추가해 줘'라고 하시면 됩니다. 앞으로 보지 않을 곡이나 채널은 알려 주시면 "
                 "data/skip.csv에 넣어 다음부터 목록에서 뺍니다. 검색어는 data/search_terms.txt에서 바꿉니다.")
    if res["missing_channels"]:
        parts.append("업로드 목록을 읽지 못한 채널: " + ", ".join(res["missing_channels"]))
    parts.append("조회수 숫자는 YouTube API 정책 때문에 넣지 않았습니다. "
                 "이 메일은 깃허브 Actions가 매주 일요일 오전에 자동으로 보냅니다.")
    return {"subject": subject, "text": "\n\n".join(parts) + "\n", "count": n}


def explain(key: str, today: dt.date, days: int, ids: list[str]) -> str:
    """주어진 영상이 차트·후보에 없는 까닭을 규칙 하나하나로 적는다(조회수 숫자는 적지 않음)"""
    songs = S.load()
    skip = load_skip()
    in_chart = {s["video"]: s for s in songs if s["video"]}
    meta = videos(list(in_chart), key, "snippet")
    ch_count: dict[str, int] = {}
    corp_ch = set()
    for s in songs:
        cid = meta.get(s["video"], {}).get("snippet", {}).get("channelId")
        if cid:
            ch_count[cid] = ch_count.get(cid, 0) + 1
            if s.get("kind") == "corp":
                corp_ch.add(cid)
    info = videos(ids, key, "snippet,statistics,status,contentDetails")
    chs = channels([v["snippet"]["channelId"] for v in info.values()], key)
    since_new = today - dt.timedelta(days=KNOWN_DAYS)
    since_search = today - dt.timedelta(days=days)
    terms = load_terms()
    out = []
    for vid in ids:
        v = info.get(vid)
        head = f"## https://www.youtube.com/watch?v={vid}"
        if not v:
            out.append(f"{head}\n- API가 돌려주지 않음(지웠거나 비공개)\n")
            continue
        sn, cd = v.get("snippet", {}), v.get("contentDetails", {})
        cid = sn.get("channelId", "")
        ch = chs.get(cid, {})
        title = unicodedata.normalize("NFKC", sn.get("title", ""))
        d = kst_day(sn.get("publishedAt", ""))
        views = int(v.get("statistics", {}).get("viewCount", 0) or 0)
        sec = seconds(cd.get("duration", ""))
        lang = (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "").lower()
        known = cid in ch_count
        strong = MUSIC_STRONG.search(title)
        lines = [head, f"- 제목: {sn.get('title', '')}", f"- 채널: {sn.get('channelTitle', '')} ({channel_link(ch, cid)})",
                 f"- 공개일(한국 시간): {d}", f"- 길이: {sec // 60}분 {sec % 60}초 · 카테고리 {sn.get('categoryId')} · 영상 언어 {lang or '없음'}",
                 f"- 조회수: {'5천 회 이상' if views >= MIN_VIEWS else '5천 회 미만'}"]
        why = []
        if vid in in_chart:
            why.append("이미 곡목록에 있음")
        if vid in skip["video"] or cid in skip["channel"] or sn.get("channelTitle", "").lower() in skip["name"]:
            why.append("data/skip.csv에 있음")
        if cid in corp_ch:
            why.append("기업 홍보곡 채널")
        if known:
            why.append(f"차트에 있는 채널(이미 {ch_count[cid]}곡) → 업로드 목록으로 봄")
            if d and d < since_new:
                why.append(f"하지만 최근 4주({since_new} 이후) 업로드가 아니라 신곡 후보에서 빠짐")
        else:
            why.append("차트에 없는 채널 → 검색어로만 찾을 수 있음")
            if d and d < since_search:
                why.append(f"하지만 검색 기간(지난 {days}일, {since_search} 이후) 밖에 공개됨")
            hit = [t for t in terms if all(w.lower() in (title + " " + sn.get("description", "") + " " +
                                                          " ".join(sn.get("tags", []) or [])).lower() for w in t.split())]
            why.append("검색어 낱말이 모두 들어 있는 것: " + (", ".join(hit) if hit else "없음(검색에 잡히기 어려움)"))
        if d and d < FIRST_DAY:
            why.append("6/23 이전 공개")
        m = DROP_TITLE.search(title)
        if m:
            why.append(f"제목 제외어 '{m.group(0)}'")
        m = NOT_MUSIC.search(title)
        if m:
            why.append(f"노래 아닌 영상 표시 '{m.group(0)}'")
        m = MAYBE_DRAMA.search(title)
        if m and not strong:
            why.append(f"드라마 표시 '{m.group(0)}'가 있고 MV·OST 표시가 없음")
        if not (known or strong or sn.get("categoryId") == "10"):
            why.append("음악 카테고리가 아니고 제목에 MV·OST·Lyric 같은 표시도 없음")
        if not 61 <= sec <= 720:
            why.append("길이가 1분 이하이거나 12분 넘음")
        if not (lang.startswith("ko") or HANGUL.search(title) or (known and not KANA.search(title))):
            why.append("한국어 곡으로 보이지 않음(제목에 한글 없음, 영상 언어 표시 없음)")
        if views < MIN_VIEWS:
            why.append("조회수 5천 회 미만" + (" → '지켜볼 곡'" if known else ""))
        if sn.get("categoryId") == "25":
            why.append("뉴스 카테고리")
        signs = ai_signs(v, ch)
        lines.append("- AI 표시: " + (", ".join(signs) if signs else "제목·설명·태그·채널 소개에서 못 찾음"))
        lines.append("- 판단: " + " / ".join(why))
        out.append("\n".join(lines) + "\n")
    # 같은 채널의 6/23 이후 곡: 운영자가 '조회수 상위 2곡 + 최근 4주 신곡 1곡'을 고를 수 있게 (숫자 없이 순서만)
    for cid in dict.fromkeys(v["snippet"]["channelId"] for v in info.values()):
        if cid in corp_ch:
            continue
        rows = channel_songs(cid, key, 6, today, set(in_chart))
        name = chs.get(cid, {}).get("snippet", {}).get("title", cid)
        body = []
        for x in rows[:15]:
            fl = x["flags"] + (["최근 4주"] if x["recent"] else [])
            body.append(f"- {x['day'].month}/{x['day'].day} 「{x['title']}」 {x['sec'] // 60}:{x['sec'] % 60:02d}"
                        f"{' · ' + ', '.join(fl) if fl else ''}\n  https://www.youtube.com/watch?v={x['id']}")
        out.append(f"## {name}: 6/23 이후 업로드 {len(rows)}개 (조회수순)\n" + "\n".join(body) + "\n")
    return f"# 후보 누락 확인 ({today})\n\n" + "\n".join(out)


def recheck(key: str, today: dt.date, since: dt.date, also: list[str]) -> str:
    """신곡 차트 다시 고르기(2026-12-09): 차트 창작자 채널마다 since 이후 업로드를 모두 적는다.
    조회수 숫자는 적지 않고 '5천 미만' 표시만 단다(YouTube API 정책)."""
    songs = S.load()
    skip = load_skip()
    in_chart = {s["video"]: s for s in songs if s["video"]}
    meta = videos(list(in_chart), key, "snippet")
    ch_creator: dict[str, str] = {}
    corp_ch = set()
    for s in songs:
        cid = meta.get(s["video"], {}).get("snippet", {}).get("channelId")
        if cid:
            ch_creator.setdefault(cid, s["creator"] or s["artist"])
            if s.get("kind") == "corp":
                corp_ch.add(cid)
    extra = videos(also, key, "snippet") if also else {}
    extra_ch = [v["snippet"]["channelId"] for v in extra.values() if v.get("snippet", {}).get("channelId")]
    order = [c for c in ch_creator if c not in corp_ch and c not in skip["channel"]]
    order += [c for c in dict.fromkeys(extra_ch) if c not in order]
    chs = channels(order, key)
    out = [f"# 신곡 차트 다시 고르기: {since} 이후 업로드 ({today})\n",
           "표시: 곡목록에 있음 / 5천 미만 / 제외어·노래 아님·길이(쇼츠 등) / 제외 목록. 숫자는 적지 않음.\n"]
    for cid in order:
        rows = [x for x in channel_songs(cid, key, 4, today, set(in_chart)) if x["day"] >= since]
        name = chs.get(cid, {}).get("snippet", {}).get("title", cid)
        who = ch_creator.get(cid)
        head = f"## {who} — 채널 {name}" if who else f"## (새 창작자) 채널 {name}"
        head += f" · {channel_link(chs.get(cid), cid)}"
        body = []
        for x in sorted(rows, key=lambda r: r["day"]):
            fl = list(x["flags"])
            if x["id"] in skip["video"]:
                fl.append("제외 목록")
            body.append(f"- {x['day'].isoformat()} | {x['title']} | {x['sec'] // 60}:{x['sec'] % 60:02d} | "
                        f"{', '.join(fl) if fl else '-'} | https://www.youtube.com/watch?v={x['id']}")
        out.append(head + f" ({len(rows)}개)\n" + ("\n".join(body) if body else "- 없음") + "\n")
    return "\n".join(out)


def send(key: str, to: str, msg: dict, idem: str) -> None:
    body = json.dumps({"from": FROM, "to": [to], "subject": msg["subject"], "text": msg["text"]}).encode("utf-8")
    req = urllib.request.Request("https://api.resend.com/emails", data=body, method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "User-Agent": "orgelchart-candidates/1", "Idempotency-Key": idem})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                print(f"신곡 후보 메일을 보냈습니다 ({r.status})")
                return
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:
                raise SystemExit(f"신곡 후보 메일 실패: {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
        except urllib.error.URLError:
            pass
        time.sleep(5 * (attempt + 1))
    raise SystemExit("신곡 후보 메일 실패: 여러 번 시도했지만 보내지 못했습니다")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="메일을 보내지 않고 build/candidates.md에만 씀")
    ap.add_argument("--days", type=int, default=SEARCH_DAYS, help=f"검색 기간(일). 기본 {SEARCH_DAYS}")
    ap.add_argument("--wide", action="store_true", help="6/23 이후 전체 검색 (매달 첫 일요일에는 저절로)")
    ap.add_argument("--explain", nargs="+", metavar="영상", help="이 영상들이 왜 후보에 없는지 확인 (메일 없음)")
    ap.add_argument("--recheck", metavar="YYYY-MM-DD", help="이 날 이후 차트 창작자 채널 업로드를 모두 build/recheck.md에 (메일 없음)")
    ap.add_argument("--also", nargs="*", default=[], metavar="영상", help="--recheck에 더해 볼 채널의 영상 주소나 ID")
    ap.add_argument("--views", metavar="영상들", help="띄어쓰기로 나눈 영상 ID들. --views='ID ID'처럼 = 로 붙여 씀. "+"이 영상들의 지금 조회수를 build/views_snapshot.json에만 씀(운영자 시트용, 로그에는 숫자 없음)")
    a = ap.parse_args(argv)
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        print("멈춤: YOUTUBE_API_KEY가 없습니다")
        return 2
    today = dt.datetime.now(KST).date()
    if a.views:
        ids = [S.video_id(x) or x for x in a.views.split()]
        got = videos(ids, key, "statistics")
        snap = {vid: int(v.get("statistics", {}).get("viewCount", 0) or 0) for vid, v in got.items()}
        out = S.ROOT / "build" / "views_snapshot.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"at": dt.datetime.now(KST).isoformat(timespec="minutes"), "views": snap}), encoding="utf-8")
        print(f"{len(snap)}/{len(ids)}개 영상의 조회수를 build/views_snapshot.json에 썼습니다(숫자는 로그에 남기지 않음)")
        return 0
    if a.recheck:
        since = dt.date.fromisoformat(a.recheck)
        also = [S.video_id(x) or x for x in a.also]
        text = recheck(key, today, since, also)
        out = S.ROOT / "build" / "recheck.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"{since} 이후 업로드를 build/recheck.md에 썼습니다. 할당량: 일반 {Quota.units}")
        return 0
    if a.explain:
        ids = [S.video_id(x) or x for x in a.explain]
        text = explain(key, today, a.days, ids)
        out = S.ROOT / "build" / "explain.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"{len(ids)}개를 확인해 build/explain.md에 썼습니다")
        return 0
    wide = a.wide or (today.weekday() == 6 and today.day <= 7)   # 매달 첫 일요일
    res = find(key, today, a.days, wide)
    msg = compose(res)
    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text(f"제목: {msg['subject']}\n\n{msg['text']}", encoding="utf-8")
    # 공개 기록에는 개수만
    print(("6/23 이후 전체 검색. " if wide else f"지난 {a.days}일 검색. ") + f"살펴본 영상 {res['looked']}개 (규칙으로 뺀 것 {res['dropped']}개) → 후보 {msg['count']}곡"
          f" (기존 창작자 {len(res['known'])}, 새 창작자 {len(res['new'])}, 확인 필요 {len(res['unsure'])}),"
          f" 지켜볼 곡 {len(res['watch'])}곡. 할당량: 일반 {Quota.units}, 검색 {Quota.searches}.")
    if a.dry_run:
        print("시험 실행이라 메일은 보내지 않았습니다")
        return 0
    rkey = os.environ.get("RESEND_API_KEY", "").strip()
    if not rkey:
        print("::warning::RESEND_API_KEY가 없어 신곡 후보 메일을 보내지 않았습니다")
        return 0
    to = os.environ.get("REPORT_TO", "").strip() or DEFAULT_TO
    send(rkey, to, msg, f"candidates-{res['today']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
