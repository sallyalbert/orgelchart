#!/usr/bin/env python3
"""투고곡의 '음원 듣기' 버튼 (2026-12-04 결정).

투고 양식의 '음원 주소(선택)'로 받은 주소를 data/songs.csv의 music 칸에 넣으면, 그 곡 카드에
'음원 듣기 · 멜론'처럼 플랫폼 이름이 붙은 버튼이 생긴다. 버튼은 투고곡(sub=y)에만 보인다.
운영자가 찾은 곡에는 넣지 않는다(투고 혜택).

유튜브 설명란에서 자동으로 찾는 방법은 2026-12-04에 시험했으나 41곡 중 0곡이라 쓰지 않는다.

짧은 주소(kko.to, spotify.link 등)는 어느 플랫폼인지 알려고 넘겨주는 주소(Location)만 한 번 따라가 본다.
페이지 내용은 읽지 않는다. 확인하지 못하면 플랫폼 이름 없이 '음원 듣기'로 둔다.

  python3 scripts/music_links.py <주소>      버튼 글자 미리 보기
"""

from __future__ import annotations

import sys
import urllib.error
import urllib.parse
import urllib.request

LABEL = {
    "melon": "멜론", "genie": "지니", "spotify": "스포티파이", "bugs": "벅스", "flo": "플로",
    "vibe": "바이브", "apple": "애플 뮤직", "ytmusic": "유튜브 뮤직",
}
SHORT_HOSTS = {"kko.to", "kko.kakao.com", "spotify.link", "spoti.fi", "bit.ly", "han.gl", "lrl.kr", "buly.kr",
               "url.kr", "me2.kr", "vo.la", "naver.me"}
UA = "orgelchart-link-check/1.0 (+https://orgelchart.com)"


def host_of(u: str) -> str:
    try:
        h = urllib.parse.urlsplit(u).hostname or ""
    except ValueError:
        return ""
    return h.lower().removeprefix("www.")


def platform(u: str) -> str | None:
    """주소의 음원 플랫폼. 모르면 None, 짧은 주소면 'short'"""
    h = host_of(u)
    if not h:
        return None
    if h == "melon.com" or h.endswith(".melon.com"):
        return "melon"
    if h == "genie.co.kr" or h.endswith(".genie.co.kr"):
        return "genie"
    if h.endswith("spotify.com"):
        return "spotify"
    if h.endswith("bugs.co.kr"):
        return "bugs"
    if h.endswith("music-flo.com") or h.endswith("flomuz.io"):
        return "flo"
    if h == "vibe.naver.com":
        return "vibe"
    if h == "music.apple.com":
        return "apple"
    if h == "music.youtube.com":
        return "ytmusic"
    if h in SHORT_HOSTS:
        return "short"
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)
_cache: dict[str, str | None] = {}


def resolve(u: str, hops: int = 5) -> str | None:
    """짧은 주소가 가리키는 플랫폼. 넘겨주는 주소만 보고 페이지 내용은 읽지 않는다."""
    if u in _cache:
        return _cache[u]
    cur, out = u, None
    for _ in range(hops):
        loc = None
        for method in ("HEAD", "GET"):
            req = urllib.request.Request(cur, method=method, headers={"User-Agent": UA})
            try:
                with _opener.open(req, timeout=8):
                    pass
                break
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308):
                    loc = e.headers.get("Location")
                    break
                if e.code in (403, 405) and method == "HEAD":
                    continue
                break
            except (urllib.error.URLError, TimeoutError, ValueError, OSError):
                break
        if not loc:
            break
        cur = urllib.parse.urljoin(cur, loc)
        p = platform(cur)
        if p and p != "short":
            out = p
            break
    _cache[u] = out
    return out


def label(u: str, follow: bool = True) -> str:
    """버튼 글자: '음원 듣기 · 멜론'. 플랫폼을 모르면 '음원 듣기'"""
    p = platform(u)
    if p == "short":
        p = resolve(u) if follow else None
    name = LABEL.get(p or "")
    return f"음원 듣기 · {name}" if name else "음원 듣기"


if __name__ == "__main__":
    for a in sys.argv[1:]:
        print(a, "→", label(a))
