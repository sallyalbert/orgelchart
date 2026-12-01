/* 오르골 차트: 1위 배지 만들기 (/badge/?w=주 월요일)
   메뉴에 없는 페이지. 1위 축하 이메일에 이 주소를 넣거나, 여기서 받은 PNG를 붙여 보낸다. */
(() => {
const {esc, getJSON, toast} = window.Orgel;
const $ = s => document.querySelector(s);
const SIZE = 800;

function svgImage(svg) {
  return new Promise((res, rej) => {
    const im = new Image();
    im.onload = () => res(im);
    im.onerror = rej;
    im.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  });
}

function fitSize(ctx, text, family, size, maxW) {
  let s = size;
  ctx.font = `400 ${s}px ${family}`;
  while (ctx.measureText(text).width > maxW && s > 40) { s -= 4; ctx.font = `400 ${s}px ${family}`; }
  return s;
}

function fitText(ctx, text, weight, family, size, maxW) {
  let s = size;
  ctx.font = `${weight} ${s}px ${family}`;
  while (ctx.measureText(text).width > maxW && s > 18) { s -= 2; ctx.font = `${weight} ${s}px ${family}`; }
  if (ctx.measureText(text).width > maxW) {
    let t = text;
    while (t.length > 1 && ctx.measureText(t + "…").width > maxW) t = t.slice(0, -1);
    return t + "…";
  }
  return text;
}

async function draw(c, champ) {
  const SANS = "'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif";
  const DISPLAY = "'Black Han Sans', 'Noto Sans KR', sans-serif";
  const text = "오르골 차트" + c.name + champ.title + champ.artist;
  try {
    await Promise.all([
      document.fonts.load(`400 150px 'Black Han Sans'`, "오르골 차트1위"),
      document.fonts.load(`700 40px 'Noto Sans KR'`, text),
    ]);
  } catch (_) {}
  const cv = document.createElement("canvas");
  cv.width = cv.height = SIZE;
  const x = cv.getContext("2d");
  const C = SIZE / 2;
  x.fillStyle = "#e9b949"; x.beginPath(); x.arc(C, C, 392, 0, Math.PI * 2); x.fill();
  x.fillStyle = "#a8142d"; x.beginPath(); x.arc(C, C, 362, 0, Math.PI * 2); x.fill();
  x.strokeStyle = "#e9b949"; x.lineWidth = 3; x.setLineDash([2, 10]); x.beginPath(); x.arc(C, C, 350, 0, Math.PI * 2); x.stroke(); x.setLineDash([]);
  /* '오르골 차트'와 '1위'를 원 안에서 최대한 크게, 주 이름과 곡 정보는 작게 (12/1 결정) */
  x.textAlign = "center"; x.textBaseline = "alphabetic";
  x.fillStyle = "#fff"; x.font = `400 ${fitSize(x, "오르골 차트", DISPLAY, 132, 540)}px ${DISPLAY}`; x.fillText("오르골 차트", C, 262);
  x.fillStyle = "#e9b949"; x.font = `400 ${fitSize(x, "1위", DISPLAY, 300, 600)}px ${DISPLAY}`; x.fillText("1위", C, 540);
  x.fillStyle = "#f6dc9a"; x.font = `700 26px ${SANS}`; x.fillText(c.name, C, 598);
  x.fillStyle = "#fff"; x.fillText(fitText(x, champ.title, 700, SANS, 30, 470), C, 644);
  x.fillStyle = "#f6dc9a"; x.fillText(fitText(x, champ.artist, 700, SANS, 22, 360), C, 680);
  return new Promise(res => cv.toBlob(res, "image/png"));
}

(async () => {
  const params = new URLSearchParams(location.search);
  let idx;
  try { idx = await getJSON("/data/index.json"); } catch (_) { $("#bl").textContent = "차트 정보를 불러오지 못했습니다."; return; }
  const champs = idx.champions || [];
  const w = params.get("w") || (champs[0] && champs[0].week);
  const others = champs.length ? `<h3 style="margin-top:40px">역대 1위 배지</h3><ol class="hallist">${champs.map(x => `<li><span><b>${esc(x.name)}</b> ${esc(x.title)} · ${esc(x.artist)}</span><a class="btn" href="/badge/?w=${esc(x.week)}">배지 보기</a></li>`).join("")}</ol>` : "";
  if (!w || !/^\d{4}-\d\d-\d\d$/.test(w)) { $("#bl").textContent = "아직 1위 배지가 없습니다. 배지는 2027년 1월 첫째 주 차트(1월 11일 발표)부터 드립니다."; $("#out").innerHTML = others; return; }
  let c;
  try { c = await getJSON(`/data/charts/${w}.json`); } catch (_) { c = null; }
  if (!c || !c.champion) {
    $("#bl").textContent = c && c.pilot ? `${c.name}는 시범 운영 주라 1위 배지가 없습니다. 배지는 2027년 1월 첫째 주 차트부터 드립니다.` : "이 주에는 1위 배지가 없습니다.";
    $("#out").innerHTML = others;
    return;
  }
  const champ = c.champion;
  document.title = `${c.name} 1위 배지 — 오르골 차트`;
  $("#bt").textContent = `${c.name} 1위 배지`;
  $("#bl").textContent = `「${champ.title}」 ${champ.artist}, 1위를 축하합니다. 배지 이미지를 내려받아 썸네일이나 앨범 소개에 자유롭게 쓰세요.`;
  const blob = await draw(c, champ);
  const url = URL.createObjectURL(blob);
  const file = `orgelchart-${c.week}-no1.png`;
  const link = `https://orgelchart.com/?w=${c.week}`;
  const line = `🏆 오르골 차트 ${c.name} 1위 (AI 음악 차트) ${link}`;
  $("#out").innerHTML = `<img src="${url}" width="400" height="400" alt="${esc(c.name)} 오르골 차트 1위 배지: ${esc(champ.title)}, ${esc(champ.artist)}"><p class="acts"><a class="btn solid" href="${url}" download="${esc(file)}">배지 이미지 내려받기 (PNG)</a></p><p class="note">영상 설명란에 붙여 넣을 문구</p><p class="copyline" id="line">${esc(line)}</p><p class="acts"><button class="btn" id="copy" type="button">문구 복사</button><a class="btn" href="${esc(link)}">그 주 차트 보기</a></p>${others}`;
  $("#copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(line); toast("복사했습니다"); } catch (_) { toast("문구를 길게 눌러 복사해 주세요"); }
  });
})();
})();
