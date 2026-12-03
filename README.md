# orgelchart

오르골 차트 [orgelchart.com](https://orgelchart.com) — AI Music Chart · AI 음악 차트. 사람이 쓰고 AI가 부른 국내 노래를
유튜브 누적 조회수 순으로 보여 준다. 로그인 없는 정적 사이트.

2026-12-04 API 전환: 조회수는 YouTube Data API로 받고, 깃허브 Actions가 매일 오전 10시(한국 시간)에 차트를 만들어
네티파이에 올린다. 설계와 결정 기록은 운영자 폴더의 `API전환_설계.md`.

## 폴더

| 경로 | 내용 |
| --- | --- |
| `data/songs.csv` | **곡 목록 원본.** 조회수는 적지 않는다. 칸 설명은 `scripts/songs.py` 맨 위. 엑셀로 열림(UTF-8 BOM) |
| `data/champions.csv` | 역대 신곡 1위(주·곡명·창작자·링크, 숫자 없음). 월요일 발표 때 Actions가 한 줄 더함 |
| `data/milestones.csv` | 투고곡 순위 소식을 이미 알린 기록(숫자 없음) |
| `site/` | 공개 사이트. `/` 차트(신곡·누적), `/about/` 차트 안내, `/submit/` 투고 양식(네티파이 양식), `/privacy/` 개인정보처리방침, `/badge/?w=주` 신곡 1위 배지(메뉴에 없음), `/cards/` 인스타그램 카드(메뉴에 없음) |
| `site/data/chart.json` | 화면이 읽는 차트. **저장소에 없다**(.gitignore). Actions가 매일 만들어 배포만 한다 |
| `site/data/site.json` | 연락처 이메일, 인스타그램 주소 |
| `site/cards/<주>/` | 월요일 발표 카드 5장과 게시 문안(조회수 숫자 없음). 최근 8주만 남김 |
| `site/covers/`, `site/data/covers.json` | 투고 때 사용 동의하고 받은 커버만 |
| `scripts/fetch_views.py` | YouTube API로 누적 조회수 받기 → `build/views.json`(저장소에 없음) |
| `scripts/build_charts.py` | 차트 만들기 → `site/data/chart.json`. 월요일 오전 10시 뒤면 그 전주 신곡 1위 발표 |
| `scripts/make_cards.py` | 월요일 발표 때 카드 만들기(플레이라이트·크로미움 필요) |
| `scripts/add_cover.py` | 커버 넣기·빼기 |
| `scripts/send_report.py` | 월요일 발표 때 운영자에게 카드 5장·캡션·요약(조회수 숫자 뺌)을 메일로 보냄(Resend). `--dry-run`으로 내용만 보기 |
| `netlify/functions/submission-created.mjs` | 투고를 받으면 투고자에게 접수 확인 메일을 자동으로 보냄(Resend). 사이트와 함께 배포됨 |
| `scripts/migrate_songs.py` | 예전 데이터베이스 내보내기를 `data/songs.csv`로 옮길 때 썼던 도구(2026-12-04 전환에 한 번 씀) |
| `.github/workflows/chart.yml` | 매일 오전 10시 갱신과 정식 배포. main에 곡 목록·사이트를 합쳐도 한 번 돈다. 맨 위 `DEPLOY_MODE`를 preview로 바꾸면 미리보기에만 올린다 |

## YouTube API 정책에 맞추려고 지키는 것

- 조회수는 YouTube가 준 숫자 그대로 보여 준다. 점수·증가분·합계 같은 새 지표를 만들지 않는다(개발자 정책 III.E.4.h)
- 받은 조회수는 저장소에 커밋하지 않는다. 매일 새로 받아 배포 파일에만 쓴다(III.E.4.b·d, 30일 저장 제한)
- 카드·역대 1위·투고곡 기록에는 숫자를 넣지 않는다
- 꼬리말에 YouTube 서비스 약관 링크와 동의 문구, 개인정보처리방침 링크(III.A), 차트 안내에 조회수 출처(III.F.2)
- API 키는 깃허브 Secrets에만 둔다. 이 저장소는 공개 저장소이므로 키를 파일에 절대 적지 않는다(III.D.1)

## 메일 (Resend, 2026-12-04)

- 보내는 주소 hello@orgelchart.com. Resend에는 orgelchart.com의 보내기만 연결했다(가비아 DNS: `resend._domainkey` TXT, `rsend`·`send` CNAME). 받는 메일은 그대로 Zoho
- 키 `RESEND_API_KEY`(보내기 전용)는 네티파이 환경 변수(접수 확인 메일)와 깃허브 Secrets(월요일 메일) 두 곳에만 둔다
- 자동으로 가는 메일은 둘뿐이다: 투고 접수 확인(투고자에게), 월요일 발표 자료(운영자에게). 수록·확인 요청·받지 못함·순위 소식은 운영자가 이메일_안내문대로 직접 보낸다
- Resend 무료 한도: 하루 100통, 한 달 3,000통

## 곡 넣기·고치기

`data/songs.csv`에 한 줄 더하고(작업 브랜치 → PR → 합치기), 다음 날 오전 10시 갱신부터 차트에 나온다.
급하면 Actions에서 '오르골 차트 갱신'을 손으로 실행(Run workflow)한다. 정식 배포 1번에 네티파이 15크레딧.

## 규칙 요약 (자세한 것은 사이트의 /about/)

- 누적 차트: 2026-06-23 이후 발매곡, 유튜브 누적 조회수 순, 창작자당 3곡
- 신곡 차트: 발매 8주(56일) 이내, 누적 조회수 순, 창작자당 1곡 (곡이 늘면 4주로)
- `op`(운영자 참여)·`corp`(기업 홍보곡): 순위 번호 없이 '–', 다른 곡 순위에서 뺌
- 운영자가 찾은 곡은 5,000회 이상(투고곡은 제한 없음). 미달이면 화면에서 숨기고 요약에 적는다. 수노 v6 예외는 2026-12-04에 없앰
- 매주 월요일 오전 10시 기준 신곡 차트 1위가 그 전주의 신곡 1위. 기록과 배지는 2027-01-04 주(1/11 기준)부터
- 투고곡(sub)이 처음 누적 10위 안·누적 1위·신곡 1위에 오르면 Actions 요약에 '투고곡 소식'으로 나온다 → 이메일로 알림

## 월요일 발표를 놓쳤을 때

Actions → 오르골 차트 갱신 → Run workflow → `announce_week`에 그 주 월요일(예: 2027-01-04)을 넣고 실행.
