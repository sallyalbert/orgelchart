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
const SITE = "https://orgelchart.com";
const STALE_HOURS = 36; // 차트가 이만큼 넘게 갱신되지 않았으면 운영자에게 경보 메일 (2026-12-14)

const env = (k) => globalThis.Netlify?.env?.get(k) || process.env[k];

// 감시 (2026-12-14): 깃허브 쪽이 통째로 멈추면 실패 메일도 오지 않으므로, 네티파이 쪽에서 차트가 갱신됐는지 본다.
// 매일 이 함수가 돌 때 orgelchart.com의 차트 파일 시각을 보고, 36시간 넘게 그대로면 hello@로 경보를 보낸다.
// 필요한 환경 변수: RESEND_API_KEY(접수 확인 메일과 같은 키). 받는 주소를 바꾸려면 REPORT_TO
async function alertMail(subject, text) {
  const key = env("RESEND_API_KEY");
  if (!key) {
    console.log(`경보를 보내지 못함(RESEND_API_KEY 없음): ${subject}`);
    return;
  }
  const day = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
  const r = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json", "Idempotency-Key": `watch-${day}-${subject.length}` },
    body: JSON.stringify({ from: "오르골 차트 <hello@orgelchart.com>", to: [env("REPORT_TO") || "hello@orgelchart.com"], subject, text }),
  });
  console.log(`경보 메일 ${r.ok ? "보냄" : "실패 " + r.status}: ${subject}`);
}

async function checkFresh() {
  try {
    const r = await fetch(`${SITE}/data/chart.json`, { headers: { "Cache-Control": "no-cache" } });
    const gen = (await r.json()).generated || "";
    const hours = (Date.now() - Date.parse(gen)) / 3600e3;
    if (!(hours <= STALE_HOURS)) {
      await alertMail(
        "[경보] [오르골 차트] 차트가 갱신되지 않고 있습니다",
        [
          `orgelchart.com의 차트가 ${Math.round(hours)}시간째 그대로입니다(마지막 갱신 ${gen || "모름"}).`,
          "",
          "확인할 곳",
          "- 깃허브 Actions → '오르골 차트 갱신'의 최근 실행이 실패했는지",
          "- 깃허브 토큰(GH_DISPATCH_TOKEN, 2027-12-09 만료)·네티파이 토큰(2027-12-31 만료)이 만료됐는지",
          "- 유튜브 API 키나 할당량 문제",
          "",
          "급하면 Actions에서 '오르골 차트 갱신'을 손으로 실행(Run workflow)하면 됩니다.",
          "",
          "이 메일은 네티파이 예약 함수(daily-chart)가 매일 차트를 살펴보고 자동으로 보냅니다.",
        ].join("\n")
      );
    }
  } catch (e) {
    await alertMail("[경보] [오르골 차트] 차트 파일을 읽지 못했습니다", `orgelchart.com/data/chart.json을 읽지 못했습니다: ${String(e).slice(0, 200)}`);
  }
}

export default async () => {
  await checkFresh();
  const token = env("GH_DISPATCH_TOKEN");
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
    const body = (await r.text().catch(() => "")).slice(0, 300);
    console.log(`부르기 실패: ${r.status} ${body}`);
    await alertMail(
      `[경보] [오르골 차트] 매일 갱신을 부르지 못했습니다 (${r.status})`,
      [
        `네티파이 예약 함수가 깃허브 '오르골 차트 갱신'을 부르지 못했습니다(응답 ${r.status}). 오늘은 깃허브 예비 예약(오후 2시 41분)이 대신 갱신합니다.`,
        r.status === 401 || r.status === 403
          ? "401·403이면 GH_DISPATCH_TOKEN이 만료됐거나 권한이 바뀐 것입니다. 깃허브에서 새 토큰을 만들어 네티파이 Keys and secrets의 같은 이름으로 바꿔 넣어 주세요."
          : "잠깐의 오류일 수 있습니다. 내일도 오면 확인해 주세요.",
      ].join("\n")
    );
  }
};

export const config = {
  schedule: "0 1 * * *", // 01:00 UTC = 오전 10시(한국 시간), 매일
};
