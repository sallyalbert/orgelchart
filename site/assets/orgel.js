/* 오르골 차트 공통: 글자 처리, 날짜, 오르골 상자 그림, 꼬리말 연락처 */
(() => {
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const okUrl = u => /^https?:\/\/\S+$/i.test(String(u || "")) ? String(u) : "";
const okMail = m => /^[^\s@<>"']+@[^\s@<>"']+\.[^\s@<>"']+$/.test(String(m || "")) ? String(m) : "";
const isDay = s => /^\d{4}-\d\d-\d\d$/.test(String(s || ""));
const s2d = s => new Date(s + "T00:00:00Z");
const d2s = d => d.toISOString().slice(0, 10);
const add = (s, n) => { const d = s2d(s); d.setUTCDate(d.getUTCDate() + n); return d2s(d); };
const md = s => `${+s.slice(5, 7)}월 ${+s.slice(8, 10)}일`;
const num = n => Number(n || 0).toLocaleString("ko-KR");
const today = () => d2s(new Date(Date.now() + 9 * 36e5));

/* 오르골 상자: 상자와 띠 색은 창작자, 원통의 핀 무늬는 곡마다 다르다 (장르는 2026-12-01에 없앰) */
const CASES = [["#7b4a29","#9c6439","#5b351c"],["#9b3b2a","#b85340","#6e271b"],["#2f2724","#4a3d38","#1c1715"],["#c08a4f","#d6a56b","#946634"],["#1f6f6b","#2f8a85","#144a47"],["#3d5a80","#56769e","#2a3f5c"],["#b5577a","#cc7393","#87405b"],["#6b7a3a","#869652","#4c5729"]];
const CYLS = [["#c99638","#f4d47c","#86601d"],["#a9b0b8","#e8ebee","#6f767e"]];
const TEETH = Array.from({length: 18}, (_, i) => `<rect x="${31 + i * 8}" y="80" width="5" height="21" rx="1.5" fill="#dde1e6"/>`).join("");
const seed = id => { let h = 7; for (const c of String(id)) h = (h * 31 + c.charCodeAt(0)) >>> 0; let x = h % 2147483646 + 1; return {h, r: () => (x = x * 16807 % 2147483647) / 2147483647}; };
/* 커버: 투고 때 창작자가 사용에 동의하고 보낸 이미지만 쓴다(유튜브 썸네일 등 남의 이미지는 쓰지 않음).
   data/covers.json {"<곡 id>": "<파일 이름>"} — scripts/add_cover.py가 만든다. 커버가 있는 곡은 오르골 그림 대신 커버를 보여 준다 */
let COV = {}, covBase = "/covers/";
const setCovers = (m, base) => { COV = m && typeof m === "object" ? m : {}; if (base) covBase = base; };
const coverOf = s => { const f = s && COV[s.id]; return typeof f === "string" && /^[\w.-]+\.(jpe?g|png|webp)$/i.test(f) ? covBase + f : ""; };
function disc(s, cls, extra = "") {
  const cv = coverOf(s);
  if (cv) return `<img class="${cls} cov" ${extra} src="${esc(cv)}" alt="" decoding="async">`;
  const id = s.id, g = seed(id), k = "c" + g.h + Math.random().toString(36).slice(2, 6), cg = seed(s.creator || s.artist || "");
  cg.r();
  const cs = CASES[Math.floor(cg.r() * CASES.length)], cy = CYLS[cg.r() < .5 ? 0 : 1], pts = [];
  for (let y = 0; y < 4; y++) for (let c = 0; c < 12; c++) if (g.r() < .3) pts.push([34 + c * 12, 110 + y * 12]);
  const pins = [0, 48].map(o => pts.map(([x, y]) => `<circle cx="${x}" cy="${y + o}" r="4.2" fill="#fff6dc"/>`).join("")).join("");
  return `<svg class="${cls}" ${extra} viewBox="0 0 200 200" aria-hidden="true" xmlns="http://www.w3.org/2000/svg"><ellipse cx="100" cy="188" rx="84" ry="7" fill="#000" opacity=".22"/><rect x="12" y="44" width="176" height="140" rx="14" fill="${cs[0]}"/><rect x="12" y="44" width="176" height="18" rx="9" fill="${cs[1]}"/><rect x="12" y="160" width="176" height="24" rx="10" fill="${cs[2]}"/><rect x="26" y="68" width="148" height="14" rx="3" fill="#aeb5be"/>${TEETH}<clipPath id="${k}"><rect x="24" y="100" width="152" height="58" rx="10"/></clipPath><rect x="24" y="100" width="152" height="58" rx="10" fill="${cy[0]}"/><rect x="24" y="103" width="152" height="11" fill="${cy[1]}" opacity=".55"/><rect x="24" y="146" width="152" height="12" fill="${cy[2]}" opacity=".55"/><g clip-path="url(#${k})"><g class="${/spin/.test(cls) ? "roll" : ""}">${pins}</g></g></svg>`;
}

async function getJSON(url) {
  const r = await fetch(url, {cache: "no-cache"});
  if (!r.ok) throw new Error(url + " " + r.status);
  return r.json();
}

let siteP = null;
const site = () => siteP || (siteP = getJSON("/data/site.json").catch(() => ({})));

/* 꼬리말과 안내 화면의 연락처: data/site.json 한 곳만 고치면 바뀐다 */
async function fillContact() {
  const s = await site();
  const m = okMail(s.contact), ig = okUrl(s.instagram);
  for (const el of document.querySelectorAll("[data-contact]")) {
    if (m) el.innerHTML = (el.dataset.contact ? esc(el.dataset.contact) : "") + `<a href="mailto:${esc(m)}">${esc(m)}</a>`;
    else if (el.dataset.empty) el.textContent = el.dataset.empty;
    else el.hidden = true;
  }
  for (const el of document.querySelectorAll("[data-instagram]")) {
    if (ig) el.innerHTML = (el.dataset.instagram ? esc(el.dataset.instagram) : "") + `<a href="${esc(ig)}" target="_blank" rel="noopener">인스타그램 ${esc(s.instagramName || "")}</a>`;
    else if (el.dataset.empty) el.textContent = el.dataset.empty;
    else el.hidden = true;
  }
  return s;
}

let tt;
function toast(msg) {
  let t = document.getElementById("toast");
  if (!t) { t = document.createElement("p"); t.id = "toast"; t.setAttribute("role", "status"); t.setAttribute("aria-live", "polite"); document.body.append(t); }
  t.textContent = msg; t.classList.add("show"); clearTimeout(tt); tt = setTimeout(() => t.classList.remove("show"), 2600);
}

window.Orgel = {esc, okUrl, okMail, isDay, add, md, num, today, disc, setCovers, coverOf, getJSON, site, fillContact, toast};
document.addEventListener("DOMContentLoaded", () => { fillContact(); });
})();
