/* 오르골 차트: 투고 양식 검사
   양식 자체는 네티파이 양식(data-netlify)이 받는다. 여기서는 보내기 전에 수록 기준에 어긋나는 값을 막는다. */
(() => {
const {today} = window.Orgel;
const $ = s => document.querySelector(s);
const form = $("#subform"), errbox = $("#errbox");
if (!form) return;
form.noValidate = true;

const CUTOFF = "2026-06-23";
const MAX_BYTES = 7.9e6;     /* 네티파이 양식은 요청 전체가 8MB를 넘으면 받지 않아, 다른 칸 몫을 조금 남긴다 */
const MIN_PX = 1000;
const YT = /^https?:\/\/(www\.|m\.|music\.)?(youtube\.com|youtu\.be)\/\S+$/i;
const HTTP = /^https?:\/\/\S+$/i;
const MAIL = /^[^\s@<>"']+@[^\s@<>"']+\.[^\s@<>"']+$/;

const date = $("#f-date");
date.max = today();

/* 운영자용 표시 칸(운영자 참여곡·기업 홍보곡): 주소에 ?admin이 있을 때만 보인다(2026-12-14).
   예전 차트 페이지의 '관리자에게만 보임' 칸과 같은 자리. 판정 쪽(scripts/submissions.py)은 운영 주소로 보낸 투고만 따른다 */
const OP_DOMAIN = "@orgelchart.com";
const adminBox = $("#admin-kind"), opBox = $("#c-op"), corpBox = $("#c-corp");
if (adminBox && new URLSearchParams(location.search).has("admin")) adminBox.hidden = false;

const cover = $("#f-cover"), consent = $("#c-cover"), coverOk = $("#cover-ok");
let coverCheck = Promise.resolve(null);   /* null이면 문제없음, 문자열이면 오류 문구 */

consent.addEventListener("change", () => {
  cover.disabled = !consent.checked;
  if (!consent.checked) { cover.value = ""; coverCheck = Promise.resolve(null); coverOk.hidden = true; setInvalid(cover, false); }
});

function readImage(file) {
  return new Promise(res => {
    const u = URL.createObjectURL(file), im = new Image();
    im.onload = () => { res({w: im.naturalWidth, h: im.naturalHeight}); URL.revokeObjectURL(u); };
    im.onerror = () => { res(null); URL.revokeObjectURL(u); };
    im.src = u;
  });
}

async function checkCover(file) {
  if (!file) return null;
  if (!/^image\/(jpeg|png|webp)$/.test(file.type)) return "커버 파일은 JPG, PNG, WebP 이미지여야 합니다.";
  if (file.size > MAX_BYTES) return `커버 파일이 ${(file.size / 1e6).toFixed(1)}MB입니다. 8MB보다 작게 줄여 주세요.`;
  const d = await readImage(file);
  if (!d) return "커버 이미지를 열지 못했습니다. 다른 파일로 시도해 주세요.";
  if (d.w !== d.h) return `커버 이미지가 ${d.w}×${d.h}px입니다. 가로와 세로가 같은 정사각형이어야 합니다.`;
  if (d.w < MIN_PX) return `커버 이미지가 ${d.w}×${d.h}px입니다. 1,000×1,000px 이상이어야 합니다.`;
  coverOk.textContent = `확인됨: ${d.w}×${d.h}px, ${file.size < 1e6 ? Math.max(1, Math.round(file.size / 1e3)) + "KB" : (file.size / 1e6).toFixed(1) + "MB"}`;
  return null;
}

cover.addEventListener("change", () => {
  coverOk.hidden = true;
  const f = cover.files && cover.files[0];
  coverCheck = checkCover(f);
  coverCheck.then(e => { setInvalid(cover, !!e); if (e) showErrors([[cover, e]]); else { if (f) coverOk.hidden = false; clearErrors(); } });
});

function setInvalid(el, on) { if (on) el.setAttribute("aria-invalid", "true"); else el.removeAttribute("aria-invalid"); }
function clearErrors() { errbox.hidden = true; errbox.innerHTML = ""; }
function showErrors(list) {
  errbox.innerHTML = `<p style="margin:0 0 6px">고쳐 주세요</p><ul style="margin:0;padding-left:1.2em">${list.map(([el, m]) => `<li><a href="#${el.id}" style="color:inherit">${m}</a></li>`).join("")}</ul>`;
  errbox.hidden = false;
}

errbox.addEventListener("click", e => {
  const a = e.target.closest("a[href^='#']");
  if (!a) return;
  e.preventDefault();
  const el = document.getElementById(a.getAttribute("href").slice(1));
  if (el) el.focus();
});

form.addEventListener("submit", async e => {
  e.preventDefault();
  const v = id => String($(id).value || "").trim();
  const errs = [];
  const need = (id, msg) => { if (!v(id)) errs.push([$(id), msg]); };
  need("#f-title", "곡명을 적어 주세요.");
  need("#f-artist", "아티스트 이름을 적어 주세요.");
  if (!v("#f-url")) errs.push([$("#f-url"), "유튜브 링크를 적어 주세요."]);
  else if (!YT.test(v("#f-url"))) errs.push([$("#f-url"), "유튜브 링크는 https://www.youtube.com/… 또는 https://youtu.be/… 형식이어야 합니다."]);
  const d = v("#f-date");
  if (!d) errs.push([date, "발매일을 골라 주세요."]);
  else if (d < CUTOFF) errs.push([date, "2026년 6월 23일 이후 처음 공개된 곡만 받습니다."]);
  else if (d > today()) errs.push([date, "발매일이 오늘보다 뒤입니다. 공개된 뒤에 투고해 주세요."]);
  if (v("#f-suno") && !HTTP.test(v("#f-suno"))) errs.push([$("#f-suno"), "수노 곡 링크는 https:// 로 시작해야 합니다."]);
  if (v("#f-music") && !/^https:\/\/\S+$/i.test(v("#f-music"))) errs.push([$("#f-music"), "음원 주소는 https:// 로 시작해야 합니다."]);
  if (!v("#f-mail")) errs.push([$("#f-mail"), "연락받을 이메일을 적어 주세요."]);
  else if (!MAIL.test(v("#f-mail"))) errs.push([$("#f-mail"), "이메일 주소 형식을 확인해 주세요."]);
  for (const [id, m] of [["#c-ai", "AI로 직접 만든 곡인지 확인해 주세요."], ["#c-paid", "유료 플랜에서 만든 곡인지 확인해 주세요."], ["#c-ko", "한국어로 부른 곡인지 확인해 주세요."], ["#c-list", "차트 게재에 동의해 주세요."]])
    if (!$(id).checked) errs.push([$(id), m]);
  if (opBox && corpBox && opBox.checked && corpBox.checked) errs.push([opBox, "운영자 참여곡과 기업 홍보곡은 함께 고를 수 없습니다."]);
  if (((opBox && opBox.checked) || (corpBox && corpBox.checked)) && !v("#f-mail").toLowerCase().endsWith(OP_DOMAIN))
    errs.push([$("#f-mail"), "운영자용 표시는 연락받을 이메일이 운영 주소(@orgelchart.com)일 때만 쓸 수 있습니다."]);
  if (consent.checked && cover.files && cover.files[0]) {
    const ce = await coverCheck;
    if (ce) errs.push([cover, ce]);
  }

  for (const el of form.querySelectorAll("[aria-invalid]")) setInvalid(el, false);
  if (errs.length) {
    for (const [el] of errs) setInvalid(el, true);
    showErrors(errs.map(([el, m]) => [el, m]));
    errbox.focus();
    return;
  }
  clearErrors();
  const b = $("#f-send");
  b.disabled = true; b.textContent = "보내는 중…";
  form.submit();
});

/* 뒤로 가기로 돌아왔을 때 단추를 다시 쓸 수 있게 */
window.addEventListener("pageshow", () => { const b = $("#f-send"); b.disabled = false; b.textContent = "투고 보내기"; });
})();
