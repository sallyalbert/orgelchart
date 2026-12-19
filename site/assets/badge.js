/* 오르골 차트: 1위 배지 만들기 (/badge/?w=주 월요일&k=new|all)
   메뉴에 없는 페이지. 1위 축하 이메일에 이 주소를 넣거나, 여기서 받은 PNG를 붙여 보낸다.
   k=new(기본): 오르골 신곡 차트 1위 — data/chart.json의 champions
   k=all: 오르골 차트 1위 — data/chart.json의 leaders (2026-12-19 결정: 두 차트 1위 모두 매주 배지. 요청하면 보냄)
   plain=1: 곡명·창작자를 뺀 배지(인스타그램 카드의 1위 칸용. 카드에는 곡명이 크게 따로 있음)
   곡명·창작자만 쓰고 조회수는 없다. */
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

/* 두 배지는 색과 글자로 구분한다 (2026-12-19)
   all: 빨강 바탕 — 큰 글씨 '오르골 차트' + '1위'
   new: 먹색 바탕 — 작은 '오르골' + 큰 '신곡 차트' + '1위' */
const KIND = {
  all: {bg: "#a8142d", lines: [["오르골 차트", 132, 540, 262]], label: "오르골 차트 1위"},
  new: {bg: "#1d1917", lines: [["오르골", 64, 300, 196], ["신곡 차트", 118, 520, 312]], label: "오르골 신곡 차트 1위"},
};

async function draw(champ, kind, plain = false) {
  const K = KIND[kind];
  const SANS = "'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif";
  const DISPLAY = "'Black Han Sans', 'Noto Sans KR', sans-serif";
  const sub = champ.name;
  const text = sub + champ.title + champ.artist;
  try {
    await Promise.all([
      document.fonts.load(`400 150px 'Black Han Sans'`, "오르골 신곡 차트1위"),
      document.fonts.load(`700 40px 'Noto Sans KR'`, text),
    ]);
  } catch (_) {}
  const cv = document.createElement("canvas");
  cv.width = cv.height = SIZE;
  const x = cv.getContext("2d");
  const C = SIZE / 2;
  x.fillStyle = "#e9b949"; x.beginPath(); x.arc(C, C, 392, 0, Math.PI * 2); x.fill();
  x.fillStyle = K.bg; x.beginPath(); x.arc(C, C, 362, 0, Math.PI * 2); x.fill();
  x.strokeStyle = "#e9b949"; x.lineWidth = 3; x.setLineDash([2, 10]); x.beginPath(); x.arc(C, C, 350, 0, Math.PI * 2); x.stroke(); x.setLineDash([]);
  /* 차트 이름과 '1위'를 원 안에서 크게, 주 이름과 곡 정보는 작게 (12/1 결정) */
  x.textAlign = "center"; x.textBaseline = "alphabetic";
  for (const [t, size, maxW, y] of K.lines) {
    x.fillStyle = "#fff"; x.font = `400 ${fitSize(x, t, DISPLAY, size, maxW)}px ${DISPLAY}`; x.fillText(t, C, y);
  }
  x.fillStyle = "#e9b949"; x.font = `400 ${fitSize(x, "1위", DISPLAY, 300, 600)}px ${DISPLAY}`; x.fillText("1위", C, 540);
  if (plain) {   // 카드용: 주 이름만 조금 크게
    x.fillStyle = "#f6dc9a"; x.font = `700 36px ${SANS}`; x.fillText(sub, C, 630);
  } else {
    x.fillStyle = "#f6dc9a"; x.font = `700 26px ${SANS}`; x.fillText(sub, C, 598);
    x.fillStyle = "#fff"; x.fillText(fitText(x, champ.title, 700, SANS, 30, 470), C, 644);
    x.fillStyle = "#f6dc9a"; x.fillText(fitText(x, champ.artist, 700, SANS, 22, 360), C, 680);
  }
  return new Promise(res => cv.toBlob(res, "image/png"));
}

(async () => {
  const params = new URLSearchParams(location.search);
  let c;
  try { c = await getJSON("/data/chart.json"); } catch (_) { $("#bl").textContent = "차트 정보를 불러오지 못했습니다."; return; }
  const kind = params.get("k") === "all" ? "all" : "new";
  const lists = {all: c.leaders || [], new: c.champions || []};
  const hall = (k, title) => lists[k].length ? `<h3 style="margin-top:40px">${title}</h3><ol class="hallist">${lists[k].map(x => `<li><span><b>${esc(x.name)}</b> ${esc(x.title)} · ${esc(x.artist)}</span><a class="btn" href="/badge/?w=${esc(x.week)}&amp;k=${k}">배지 보기</a></li>`).join("")}</ol>` : "";
  const others = hall("all", "역대 오르골 차트 1위 배지") + hall("new", "역대 오르골 신곡 차트 1위 배지");
  const list = lists[kind];
  const w = params.get("w") || (list[0] && list[0].week);
  const champ = list.find(x => x.week === w);
  const label = KIND[kind].label;
  if (!champ) {
    $("#bl").textContent = list.length ? `이 주에는 ${label} 배지가 없습니다.` : "아직 1위 배지가 없습니다. 배지는 2027년 1월 첫째 주 1위(1월 11일 발표)부터 드립니다.";
    $("#out").innerHTML = others;
    return;
  }
  document.title = `${champ.name} ${label} 배지 — 오르골 차트`;
  $("#bt").textContent = `${champ.name} ${label} 배지`;
  $("#bl").textContent = `「${champ.title}」 ${champ.artist}, ${label}를 축하합니다. 배지 이미지를 내려받아 썸네일이나 앨범 소개에 자유롭게 쓰세요.`;
  const blob = await draw(champ, kind, params.get("plain") === "1");
  const url = URL.createObjectURL(blob);
  const file = `orgelchart-${champ.week}-${kind}-no1.png`;
  const link = "https://orgelchart.com/";
  const line = kind === "all" ? `🏆 오르골 차트 ${champ.name} 1위 (AI 음악 차트) ${link}` : `🏆 오르골 신곡 차트 ${champ.name} 1위 (AI 음악 차트) ${link}`;
  $("#out").innerHTML = `<img src="${url}" width="400" height="400" alt="${esc(champ.name)} ${label} 배지: ${esc(champ.title)}, ${esc(champ.artist)}"><p class="acts"><a class="btn solid" href="${url}" download="${esc(file)}">배지 이미지 내려받기 (PNG)</a></p><p class="note">영상 설명란에 붙여 넣을 문구</p><p class="copyline" id="line">${esc(line)}</p><p class="acts"><button class="btn" id="copy" type="button">문구 복사</button><a class="btn" href="/">차트 보기</a></p>${others}`;
  $("#copy").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(line); toast("복사했습니다"); } catch (_) { toast("문구를 길게 눌러 복사해 주세요"); }
  });
})();
})();
