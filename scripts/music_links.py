#!/usr/bin/env python3
"""유튜브 영상 설명란에서 음원 주소를 골라 '음원 듣기' 버튼에 쓴다 (2026-12-04).

순서: 멜론 → 지니 → 스포티파이. 플랫폼마다 곡 주소를 앨범 주소보다 먼저 고른다.
아티스트 페이지, 링크 모음(링크트리 등)은 고르지 않는다.
짧은 주소(kko.to, spotify.link 등)는 한 번 따라가 어느 플랫폼인지 확인하고, 버튼에는 원래 짧은 주소를 그대로 쓴다.

설명란은 조회수와 같은 YouTube API 데이터다. 그래서 조회수처럼 매일 새로 읽어 그날 배포 파일에만 쓰고,
설명란 글은 어디에도 남기지 않는다. 저장소에도 커밋하지 않는다.
songs.csv의 music 칸에 운영자가 넣은 주소가 있으면 그것이 먼저다('-'면 버튼을 숨긴다).

  python3 scripts/music_links.py --report     지금 곡들의 설명란에서 무엇이 골라지는지 보고만 (시험용, YOUTUBE_API_KEY 필요)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import songs as S  # noqa: E402

AUTO = ["melon", "genie", "spotify"]          # 설명란에서 자동으로 고르는 순서
KIND_ORDER = {"song": 0, "album": 1}           # 같은 플랫폼이면 곡 → 앨범
LABEL = {
    "melon": "멜론", "genie": "지니", "spotify": "스포티파이", "bugs": "벅스", "flo": "플로",
    "vibe": "바이브", "apple": "애플 뮤직", "ytmusic": "유튜브 뮤직",
}
SHORT_HOSTS = {"kko.to", "kko.kakao.com", "spotify.link", "spoti.fi", "bit.ly", "han.gl", "lrl.kr", "buly.kr",
               "url.kr", "me2.kr", "vo.la", "naver.me"}
HUBS = {"linktr.ee", "lnk.to", "ffm.to", "fanlink.to", "fanlink.tv", "distrokid.com", "hypeddit.com", "smarturl.it",
        "song.link", "album.link", "odesli.co", "toneden.io", "linkfire.com", "lnk.bio", "litt.ly", "inpock.co.kr"}
URL_RE = re.compile(r"(?:https?://|(?<![\w.@/])(?=(?:www\.|m\.|m2\.)?(?:melon\.com|genie\.co\.kr|open\.spotify\.com|kko\.to)/))"
                    r"[^\s<>\"'()\[\]{}「」『』〈〉《》]+", re.I)
UA = "orgelchart-link-check/1.0 (+https://orgelchart.com)"


def host_of(u: str) -> str:
    try:
        h = urllib.parse.urlsplit(u).hostname or ""
    except ValueError:
        return ""
    return h.lower().removeprefix("www.")


def find_urls(text: str) -> list[str]:
    out = []
    for m in URL_RE.finditer(text or ""):
        u = m.group(0).rstrip(".,;:!?·…~")
        if not u.lower().startswith("http"):
            u = "https://" + u
        if u not in out:
            out.append(u)
    return out


def classify(u: str) -> tuple[str | None, str]:
    """(플랫폼, 종류). 종류: song·album·artist·other·short·hub"""
    h = host_of(u)
    try:
        p = urllib.parse.urlsplit(u)
    except ValueError:
        return None, "other"
    path, q = p.path.lower(), urllib.parse.parse_qs(p.query)
    if h.endswith("melon.com"):
        if "songid" in {k.lower() for k in q} or "/song/" in path:
            return "melon", "song"
        if "albumid" in {k.lower() for k in q} or "/album/" in path:
            return "melon", "album"
        if "/artist/" in path or "artistid" in {k.lower() for k in q}:
            return "melon", "artist"
        return "melon", "other"
    if h.endswith("genie.co.kr"):
        if "songinfo" in path or "xgnm" in q:
            return "genie", "song"
        if "albuminfo" in path or "axnm" in q:
            return "genie", "album"
        if "artistinfo" in path or "xxnm" in q:
            return "genie", "artist"
        if re.fullmatch(r"/[\w-]{3,12}", p.path or ""):
            return None, "short"          # genie.co.kr/AbC12 같은 공유용 짧은 주소
        return "genie", "other"
    if h.endswith("spotify.com"):
        seg = [x for x in path.split("/") if x and not x.startswith("intl-")]
        if seg[:1] == ["track"]:
            return "spotify", "song"
        if seg[:1] == ["album"]:
            return "spotify", "album"
        if seg[:1] == ["artist"]:
            return "spotify", "artist"
        return "spotify", "other"
    if h in SHORT_HOSTS:
        return None, "short"
    if h in HUBS or any(h.endswith("." + x) for x in HUBS):
        return None, "hub"
    if h.endswith("bugs.co.kr"):
        return "bugs", "song" if "/track/" in path else "album" if "/album/" in path else "other"
    if h.endswith("music-flo.com") or h.endswith("flomuz.io"):
        return "flo", "song" if "/track/" in path else "album" if "/album/" in path else "other"
    if h == "vibe.naver.com":
        return "vibe", "song" if "/track/" in path else "album" if "/album/" in path else "other"
    if h == "music.apple.com":
        return "apple", "song" if "i=" in p.query or "/song/" in path else "album" if "/album/" in path else "other"
    if h == "music.youtube.com":
        return "ytmusic", "other"
    return None, "other"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
_resolved: dict[str, str | None] = {}


def resolve(u: str, hops: int = 5) -> str | None:
    """짧은 주소가 가리키는 곳. 페이지 내용은 읽지 않고 넘겨주는 주소(Location)만 본다."""
    if u in _resolved:
        return _resolved[u]
    cur, out = u, None
    for _ in range(hops):
        loc = None
        for method in ("HEAD", "GET"):
            req = urllib.request.Request(cur, method=method, headers={"User-Agent": UA})
            try:
                with _opener.open(req, timeout=10):
                    pass
                break                                    # 200이면 더 넘겨주지 않음
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308):
                    loc = e.headers.get("Location")
                    break
                if e.code in (403, 405) and method == "HEAD":
                    continue
                break
            except (urllib.error.URLError, TimeoutError, ValueError):
                break
        if not loc:
            break
        cur = urllib.parse.urljoin(cur, loc)
        plat, kind = classify(cur)
        if plat:
            out = cur
            break
    _resolved[u] = out
    return out


def candidates(text: str, follow: bool = True) -> list[dict]:
    """설명란 글에서 찾은 음원 주소 후보. url은 버튼에 쓸 주소(짧은 주소면 짧은 주소 그대로)."""
    out = []
    for u in find_urls(text):
        plat, kind = classify(u)
        target = u
        if kind == "short" and follow:
            t = resolve(u)
            if t:
                target = t
                plat, kind = classify(t)
        out.append({"url": u, "target": target, "platform": plat, "kind": kind})
    return out


def pick(cands: list[dict]) -> dict | None:
    best = None
    for c in cands:
        if c["platform"] not in AUTO or c["kind"] not in KIND_ORDER:
            continue
        key = (AUTO.index(c["platform"]), KIND_ORDER[c["kind"]])
        if best is None or key < best[0]:
            best = (key, c)
    if not best:
        return None
    c = best[1]
    return {"url": c["url"], "platform": c["platform"], "kind": c["kind"]}


def from_description(text: str) -> dict | None:
    return pick(candidates(text))


def label(url: str, platform: str | None = None) -> str:
    """버튼 글자: '음원 듣기 · 멜론'. 모르는 곳이면 '음원 듣기'"""
    if not platform:
        plat, kind = classify(url)
        if kind == "short":
            t = resolve(url)
            plat = classify(t)[0] if t else None
        platform = plat
    name = LABEL.get(platform or "")
    return f"음원 듣기 · {name}" if name else "음원 듣기"


# ---------------------------------------------------------------- 시험 보고

def report() -> int:
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        print("멈춤: YOUTUBE_API_KEY가 없습니다")
        return 2
    songs = S.load()
    vids = sorted({s["video"] for s in songs if s["video"]})
    desc: dict[str, str] = {}
    for i in range(0, len(vids), 50):
        q = urllib.parse.urlencode({"part": "snippet", "id": ",".join(vids[i:i + 50]), "maxResults": 50, "key": key})
        with urllib.request.urlopen(f"https://www.googleapis.com/youtube/v3/videos?{q}", timeout=30) as r:
            for it in json.loads(r.read().decode("utf-8")).get("items", []):
                desc[it["id"]] = (it.get("snippet") or {}).get("description", "")
    rows, tally = [], {}
    for s in songs:
        cs = candidates(desc.get(s["video"], ""))
        p = pick(cs)
        k = p["platform"] if p else "없음"
        tally[k] = tally.get(k, 0) + 1
        others = sorted({f"{LABEL.get(c['platform'], c['platform'])}({c['kind']})" for c in cs
                         if c["platform"] and not (p and c["url"] == p["url"])})
        hubs = sorted({host_of(c["url"]) for c in cs if c["kind"] in ("hub", "short") and not c["platform"]})
        rows.append({"title": s["title"], "artist": s["artist"], "sub": s["sub"], "pick": p, "others": others,
                     "hubs": hubs, "got": s["video"] in desc})
    out = S.ROOT / "build" / "music-report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["| 곡 | 아티스트 | 고른 주소 | 설명란의 다른 음원 주소 | 링크 모음·짧은 주소 |", "| --- | --- | --- | --- | --- |"]
    for r in rows:
        p = r["pick"]
        lines.append(f"| {r['title']} | {r['artist']}{' (투고)' if r['sub'] else ''} | "
                     f"{(LABEL[p['platform']] + ' ' + p['kind'] + ' ' + p['url']) if p else ('—' if r['got'] else '영상 없음')} | "
                     f"{', '.join(r['others']) or ''} | {', '.join(r['hubs']) or ''} |")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # 로그(공개 저장소라 누구나 봄)에는 개수만
    print(f"곡 {len(songs)}곡: " + ", ".join(f"{LABEL.get(k, k)} {n}" for k, n in sorted(tally.items(), key=lambda x: -x[1])))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    sys.exit(report() if a.report else 0)
