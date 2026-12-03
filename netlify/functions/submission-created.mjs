// 투고 접수 확인 메일 (오르골 차트)
//
// 네티파이가 투고 양식(song-submission)에서 스팸 검사를 통과한 제출을 받을 때마다 이 함수를 부른다.
// 파일 이름 submission-created가 곧 "양식 제출" 이벤트 이름이다(네티파이의 이벤트 함수 규칙).
// 하는 일: 투고자에게 "투고가 접수되었습니다" 메일 한 통을 Resend로 보낸다. 수록·확인·거절 메일은 운영자가 직접 보낸다.
//
// 필요한 환경 변수(네티파이 Project configuration → Environment variables): RESEND_API_KEY (보내기 전용 키)
// 키가 없거나 보내기에 실패해도 투고 접수 자체에는 영향이 없다(투고는 이미 네티파이에 저장된 뒤다).

const FORM = "song-submission";
const FROM = "오르골 차트 <hello@orgelchart.com>";
const REPLY_TO = "hello@orgelchart.com";
const SITE = "https://orgelchart.com";

// 투고자가 쓴 글을 메일에 옮길 때: 줄바꿈·제어 문자를 없애고 길이를 자른다
export function clean(v, max = 100) {
  return String(v ?? "")
    .replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, max);
}

const esc = (s) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

export function validEmail(s) {
  return s.length <= 120 && /^[^\s@<>()",;:]+@[^\s@<>()",;:]+\.[^\s@<>()",;:]+$/.test(s);
}

// 유튜브 주소일 때만 메일에 링크로 넣는다(다른 주소를 퍼 나르는 데 쓰이지 않게)
export function youtube(u) {
  try {
    const url = new URL(clean(u, 300));
    const host = url.hostname.replace(/^(www|m|music)\./, "");
    if (url.protocol === "https:" && (host === "youtube.com" || host === "youtu.be")) return url.href;
  } catch {}
  return "";
}

export function compose(data) {
  const title = clean(data.song_title) || "(곡명 없음)";
  const artist = clean(data.artist, 60);
  const link = youtube(data.youtube_url);
  const d = clean(data.release_date, 10).match(/^(\d{4})-(\d{2})-(\d{2})$/);
  const date = d ? `${+d[1]}년 ${+d[2]}월 ${+d[3]}일` : "";
  const f = data.cover_file;
  const cover = data.cover_consent === "예" && f && (typeof f === "string" || f.url || f.filename) ? "보내 주심" : "";

  const rows = [
    ["곡명", title],
    ["아티스트", artist],
    ["유튜브 링크", link],
    ["발매일", date],
    ["커버", cover],
  ].filter(([, v]) => v);

  const subject = `[오르골 차트] 투고가 접수되었습니다: 「${title}」`;

  const text = [
    "안녕하세요, 오르골 차트입니다.",
    "",
    `「${title}」${artist ? ` (${artist})` : ""} 투고가 접수되었습니다. 보내 주셔서 고맙습니다.`,
    "",
    "운영자가 수록 기준을 확인한 뒤 이 주소로 결과를 알려 드립니다.",
    "- 수록이 정해지면 알림을 보내 드립니다. 다음 날 오전 10시 갱신부터 차트에 진입합니다.",
    "- 수록하지 못하는 곡이면 그 이유를 알려 드립니다.",
    "",
    "접수 내용",
    ...rows.map(([k, v]) => `- ${k}: ${v}`),
    "",
    "잘못된 내용이 있으면 이 메일에 답장으로 알려 주세요.",
    "",
    "이 메일은 투고가 접수되면 자동으로 보내 드리는 메일입니다.",
    "투고하신 적이 없다면 이 메일은 지우셔도 됩니다.",
    "",
    "오르골 차트",
    `${SITE}/`,
  ].join("\n");

  const p = (s) => `<p style="margin:0 0 14px">${s}</p>`;
  const html = `<div style="font-family:-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;font-size:15px;line-height:1.7;color:#222;max-width:560px">
${p("안녕하세요, 오르골 차트입니다.")}
${p(`「${esc(title)}」${artist ? ` (${esc(artist)})` : ""} 투고가 접수되었습니다. 보내 주셔서 고맙습니다.`)}
${p("운영자가 수록 기준을 확인한 뒤 이 주소로 결과를 알려 드립니다.")}
<ul style="margin:0 0 14px;padding-left:20px">
<li>수록이 정해지면 알림을 보내 드립니다. 다음 날 오전 10시 갱신부터 차트에 진입합니다.</li>
<li>수록하지 못하는 곡이면 그 이유를 알려 드립니다.</li>
</ul>
<table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:separate;width:100%;margin:0 0 16px;background:#f5f4f0;border:1px solid #dcdad3;border-radius:8px">
<tr><td style="padding:14px 18px">
<div style="margin:0 0 6px;font-size:13px;font-weight:bold;color:#444">접수 내용</div>
<table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:14px">
${rows
  .map(
    ([k, v]) =>
      `<tr><td style="padding:4px 16px 4px 0;color:#555;white-space:nowrap;vertical-align:top">${k}</td><td style="padding:4px 0;color:#222;word-break:break-all">${
        k === "유튜브 링크" ? `<a href="${esc(v)}" style="color:#1a5fb4">${esc(v)}</a>` : esc(v)
      }</td></tr>`
  )
  .join("\n")}
</table>
</td></tr>
</table>
${p("잘못된 내용이 있으면 이 메일에 답장으로 알려 주세요.")}
<p style="margin:0 0 14px;color:#555;font-size:13px">이 메일은 투고가 접수되면 자동으로 보내 드리는 메일입니다. 투고하신 적이 없다면 이 메일은 지우셔도 됩니다.</p>
<p style="margin:0">오르골 차트<br><a href="${SITE}/">orgelchart.com</a></p>
</div>`;

  return { subject, text, html };
}

export default async (req) => {
  let payload;
  try {
    ({ payload } = await req.json());
  } catch {
    return new Response("bad request", { status: 400 });
  }
  if (!payload || (payload.form_name && payload.form_name !== FORM)) return new Response("skip");

  const data = payload.data || {};
  if (clean(data["bot-field"])) return new Response("skip");
  const to = clean(data.email, 120);
  if (!validEmail(to)) {
    console.log("접수 확인 메일 건너뜀: 이메일 주소 형식이 아님");
    return new Response("skip");
  }

  const key = (globalThis.Netlify?.env?.get("RESEND_API_KEY")) || process.env.RESEND_API_KEY;
  if (!key) {
    console.log("접수 확인 메일 건너뜀: RESEND_API_KEY가 없음");
    return new Response("no key");
  }

  const { subject, text, html } = compose(data);
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${key}`,
      "Content-Type": "application/json",
      // 네티파이가 같은 이벤트를 다시 보내도 메일이 두 번 가지 않게
      ...(payload.id ? { "Idempotency-Key": `receipt-${payload.id}` } : {}),
    },
    body: JSON.stringify({ from: FROM, to: [to], reply_to: REPLY_TO, subject, text, html }),
  });
  if (!res.ok) {
    console.log(`접수 확인 메일 실패: ${res.status} ${(await res.text()).slice(0, 300)}`);
    return new Response("send failed", { status: 502 });
  }
  console.log(`접수 확인 메일 보냄: ${payload.id || ""}`);
  return new Response("ok");
};
