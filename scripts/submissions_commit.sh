#!/usr/bin/env bash
# 투고 확인을 돌리고 기록(data/submissions.csv)을 main에 올린다 (2026-12-14)
#
# 워크플로 '투고 확인'(submission.yml)과 매일 갱신(chart.yml)이 같이 쓴다. 둘이 거의 같은 때 돌아 먼저 올린 쪽이 있으면,
# 최신 main으로 되돌린 뒤 확인을 다시 돌린다(기록을 합치지 않고 새로 만든다). 메일은 Resend Idempotency-Key로 두 번 가지 않는다.
# 커밋에는 [skip ci] [skip netlify]를 붙인다(기록만 바뀌므로 배포하지 않음).
#
#   bash scripts/submissions_commit.sh [브랜치]   (기본 main)
set -euo pipefail
ref="${1:-main}"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
for try in 1 2 3; do
  python3 scripts/submissions.py --check
  git add data/submissions.csv
  if git diff --cached --quiet; then
    echo "투고 기록에 바뀐 것 없음"
    exit 0
  fi
  git commit -q -m "투고 확인 $(TZ=Asia/Seoul date '+%Y-%m-%d %H:%M') [skip ci] [skip netlify]"
  if git push -q origin "HEAD:${ref}"; then
    echo "투고 기록을 올림"
    exit 0
  fi
  echo "다른 실행이 먼저 올렸음: 최신 ${ref}에서 다시 확인 (${try}번째)"
  git fetch -q origin "${ref}"
  git reset -q --hard "origin/${ref}"
  sleep $((try * 5))
done
echo "::warning::투고 기록을 올리지 못했습니다(3번). 다음 확인 때 다시 합니다."
exit 1
