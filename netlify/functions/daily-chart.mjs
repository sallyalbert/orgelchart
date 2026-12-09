// 매일 오전 10시(한국 시간)에 깃허브 Actions의 '오르골 차트 갱신'을 부른다 (2026-12-09)
//
// 깃허브 예약 실행(schedule)은 정각 무렵에 몰려 몇 시간씩 늦거나(12/4 12시간, 12/7 8시간, 12/8 10시간) 건너뛰기도 한다.
// 그래서 네티파이 예약 함수가 정해진 시각에 깃허브 API로 워크플로를 직접 부른다(workflow_dispatch).
// 깃허브 쪽 예약(오후 2시 41분)은 예비로 남겨 두고, 그날 갱신이 이미 있으면 건너뛴다(.github/workflows/chart.yml).
//
// 필요한 환경 변수(네티파이 Project configuration → Environment variables, 범위에 Functions 포함):
//   GH_DISPATCH_TOKEN — 깃허브 fine-grained 토큰. 저장소 sallyalbert/orgelchart만, 권한은 Actions: Read and write 하나
// 토큰이 없거나 부르기에 실패하면 깃허브 예비 예약이 그날 갱신을 맡는다.
// 예약 함수는 정식 배포(orgelchart.com)에서만 돈다. 실행 기록은 네티파이 Logs → Functions → daily-chart.

const REPO = "sallyalbert/orgelchart";
const WORKFLOW = "chart.yml";

export default async () => {
  const token = globalThis.Netlify?.env?.get("GH_DISPATCH_TOKEN") || process.env.GH_DISPATCH_TOKEN;
  if (!token) {
    console.log("GH_DISPATCH_TOKEN이 없어 부르지 않았습니다. 깃허브 예비 예약이 대신 갱신합니다.");
    return;
  }
  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
      "User-Agent": "orgelchart-daily-chart",
    },
    body: JSON.stringify({ ref: "main" }),
  });
  if (r.status === 204) {
    console.log("오르골 차트 갱신을 불렀습니다(204).");
  } else {
    // 토큰 값은 남기지 않는다. 401·403이면 토큰 만료나 권한 문제다.
    console.log(`부르기 실패: ${r.status} ${(await r.text().catch(() => "")).slice(0, 300)}`);
  }
};

export const config = {
  schedule: "0 1 * * *", // 01:00 UTC = 오전 10시(한국 시간), 매일
};
