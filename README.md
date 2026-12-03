# orgelchart

오르골 차트 [orgelchart.com](https://orgelchart.com) — AI Music Chart · AI 음악 차트. 사람이 쓰고 AI가 부른 국내 노래를 매주 소개한다.
로그인 없는 정적 사이트이고, 네티파이가 `site/` 폴더를 그대로 올린다(빌드 단계 없음).

## 폴더

| 경로 | 내용 |
| --- | --- |
| `site/` | 공개 사이트. `/` 차트, `/about/` 차트 안내, `/submit/` 투고 양식(네티파이 양식), `/submit/thanks/` 접수 완료, `/badge/?w=주` 1위 배지(메뉴에 없음, 검색 제외) |
| `site/data/charts/<주 월요일>.json` | 주마다 하나씩 만드는 차트 파일. **한 번 만든 주는 다시 고치지 않는다** |
| `site/data/index.json` | 최신 주, 집계 중인 주, 지난 차트 목록(정식 주만), 역대 1위 |
| `site/data/site.json` | 연락처 이메일, 인스타그램 주소. 정해지면 여기만 고친다 |
| `db/songs.jsonl` | claude.ai 차트 아티팩트 데이터베이스의 songs 컬렉션을 내보낸 것(한 줄에 한 곡, `db_list` 결과 줄 그대로) |
| `db/meta.json` | `{"weekStart": "집계 중인 주의 월요일"}` (데이터베이스 meta/state의 weekStart) |
| `scripts/build_charts.py` | 위 두 파일로 새로 마감된 주의 차트 파일과 index.json을 만든다 |
| `scripts/make_cards.py` | 차트 파일로 인스타그램 카드 뉴스(1080×1350) PNG와 게시 문안을 만든다. 투표용 스토리(1080×1920)는 `--poll`일 때만(보류 중). 템플릿은 `scripts/cards/card.html`. 플레이라이트와 크로미움 필요 |
| `scripts/add_cover.py` | 투고 때 받은 커버(사용 동의한 것만)를 600×600 JPEG로 줄여 `site/covers/<곡 id>.jpg`에 넣고 `site/data/covers.json`을 다시 쓴다. `--remove`로 빼기, `--list`로 목록 |
| `site/covers/` | 커버 이미지. covers.json에 있는 곡만 차트·카드에서 오르골 그림 대신 커버로 보인다. 유튜브 썸네일 등 남의 이미지는 넣지 않는다 |
| `site/cards/<주>/` | 위 도구의 결과. orgelchart.com/cards/ 에서 휴대폰으로 내려받음(메뉴에 없음, 검색 제외). 최근 8주만 남김 |

데이터의 원본은 claude.ai 차트 아티팩트(운영자 작업대)의 데이터베이스다. 이 저장소는 매주 그 내용을 받아 공개용 파일을 만든다.

## 매주 할 일 (주간 집계 예약 작업이 한다)

1. 데이터베이스에 그 주 조회수 증가를 기록하고 주간 마감
2. songs 컬렉션 전체를 `db/songs.jsonl`에, meta/state의 weekStart를 `db/meta.json`에 쓴다
3. `python3 scripts/build_charts.py --expect <데이터베이스 곡 수>`
   - 곡 수가 다르거나, 이미 발표한 주의 숫자가 지난 커밋과 다르면 멈춘다(옮겨 적다 생긴 실수를 잡으려고)
4. `python3 scripts/make_cards.py` (실패해도 차트 갱신은 계속)
5. `main`에 커밋하고 올리면 네티파이가 정식 배포한다(15크레딧)

## 규칙 요약 (자세한 것은 오르골차트_정리.md, 사이트의 /about/)

- 점수 = round(√(그 주 조회수 증가)). 수노 버전 가산과 장르는 2026-12-01에 없앰(버전은 무료 플랜 곡을 거르는 데만 씀)
- 2026년 12월까지 시범, 2027-01-04 주부터 정식. 종합 차트는 시범·정식 모두 창작자마다 3곡(2026-12-01 결정). 1위 배지는 요청하면 보낸다
- 신곡 차트: 발매 4주 이내, 2026-11-30 주부터 창작자당 1곡
- `op`(운영자 참여)·`corp`(기업 홍보곡)는 같은 방식으로 집계하되 순위 숫자 없이 '–', 1위 배지 없음
- 투고로 받은 곡은 데이터베이스에 `sub: true`를 넣어 기록해 둔다(지금은 순위·곡 수에 쓰지 않음)
- 지난 차트 메뉴는 정식 주만 보여 준다(시범 주는 목록에 없음)
- 투고한 곡(sub·fromSub)이 처음 종합 10위 안, 종합 1위, 신곡 차트 1위에 오르면 `build_charts.py`가 '투고곡 소식'으로 출력한다 → 창작자에게 이메일로 알림

## 커버 넣기

1. 네티파이 Forms의 투고에서 커버 파일을 내려받는다(커버 사용 동의가 '예'인 것만)
2. `python3 scripts/add_cover.py <유튜브 주소 또는 곡 id> <파일>`
3. 작업 브랜치에서 커밋 → PR → main에 합칠 때 `[skip netlify]`면 다음 주간 집계 배포 때 함께 공개된다

## 지난 주를 다시 만들어야 할 때

운영자가 결정한 경우에만: `python3 scripts/build_charts.py --rebuild 2027-01-04`
그 다음 주의 순위 변동(▲▼)은 다시 만든 주를 기준으로 하지 않으므로, 필요하면 뒤의 주도 함께 `--rebuild` 한다.
