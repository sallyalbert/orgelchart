/* 오르골 차트: 차트 화면 (2026-12 API 전환판)
   순위와 숫자는 scripts/build_charts.py가 매일 오전 10시에 만든 data/chart.json을 그대로 보여 준다.
   조회수는 YouTube API 서비스로 받은 YouTube의 누적 조회수이고, 순위는 오르골 차트가 정한다. */
(() => {
const {esc, okUrl, md, num, disc, setCovers, getJSON} = window.Orgel;
const $ = s => document.querySelector(s);
/* 첫 화면에 먼저 보일 차트. 신곡 차트에 곡이 충분히 쌓이면 "new"로 바꾼다 (2026-12-04 결정) */
const FIRST = "all";
const S = {c: null, view: FIRST, err: false};

const params = new URLSearchParams(location.search);
if (["all", "new"].includes(params.get("t"))) S.view = params.get("t");
const href = view => "/" + (view === FIRST ? "" : "?t=" + view);

const when = iso => {
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(String(iso || ""));
  if (!m) return "";
  const h = +m[4], ap = h < 12 ? "오전" : "오후", h12 = h === 12 ? 12 : h % 12;
  return `${+m[2]}월 ${+m[3]}일 ${ap} ${h12}시${+m[5] ? ` ${+m[5]}분` : ""}`;
};
const exLabel = k => k === "op" ? "운영자 참여 앨범" : k === "corp" ? "기업 홍보곡" : "";
const exShort = k => k === "op" ? "운영자<br>참여" : k === "corp" ? "기업<br>홍보곡" : "";
const newTag = r => r.isNew ? '<span class="chg new" title="최근 7일 안에 차트에 새로 진입한 곡">NEW</span>' : "";
const ytBtn = s => { const u = okUrl(s.url); return u ? `<a class="btn" href="${esc(u)}" target="_blank" rel="noopener" aria-label="${esc(s.title)} 유튜브에서 보기">유튜브 보기</a>` : ""; };
/* 음원 듣기: 투고 때 받은 음원 주소가 있는 곡에만 (2026-12-04). 글자는 build_charts.py가 정한 '음원 듣기 · 멜론' */
const musicBtn = s => {
  const m = s.music, u = m && okUrl(m.url);
  if (!u || !/^https:/i.test(u)) return "";
  const [main, plat] = String(m.label || "음원 듣기").split(" · ");
  return `<a class="btn mu" href="${esc(u)}" target="_blank" rel="noopener" aria-label="${esc(s.title)} ${esc(main)}${plat ? `, ${esc(plat)}` : ""}">${esc(main)}${plat ? `<span class="pf">· ${esc(plat)}</span>` : ""}</a>`;
};
const listen = s => ytBtn(s) + musicBtn(s);
const views = r => `<b>${num(r.views)}회</b><small>${md(r.released)} 발매</small>`;
const rkCell = r => `<div class="rk">${r.rank == null ? (r.kind ? `<span class="exk ${r.kind}" aria-label="${esc(exLabel(r.kind))}, 순위 없음">${exShort(r.kind)}</span>` : '<span class="n" aria-label="순위 없음">–</span>') : `<span class="n" aria-label="${r.rank}위">${r.rank}</span>`}${newTag(r)}</div>`;
const songRow = r => `<li class="r">${rkCell(r)}${disc(r, "mini")}<div class="info"><b class="t">${esc(r.title)}</b><span class="a">${esc(r.artist)}</span></div><div class="end"><span class="sc" aria-label="유튜브 조회수 ${num(r.views)}회">${views(r)}</span>${listen(r)}</div></li>`;

function renderChart() {
  const c = S.c;
  for (const b of document.querySelectorAll(".tab")) b.setAttribute("aria-selected", String(b.dataset.v === S.view));
  $("#wk").innerHTML = `${S.view === "new" ? "신곡 차트" : "누적 차트"}${c.pilot ? " (시범)" : ""} · <span class="nw">${esc(when(c.asOf))} 기준</span>`;
  const list = c[S.view] || [], h = list.find(r => r.rank != null);
  if (!list.length) {
    $("#hero").innerHTML = `<p class="empty">${S.view === "new" ? `지금은 발매 ${Math.round(c.newDays / 7)}주 이내 곡이 없습니다.` : "차트에 오른 곡이 없습니다."}</p>`;
    $("#list").innerHTML = "";
  } else if (!h) {
    $("#hero").innerHTML = '<p class="empty">이 목록에는 순위를 매길 곡이 없습니다.</p>';
    $("#list").innerHTML = list.map(songRow).join("");
  } else {
    $("#hero").innerHTML = `<div class="hero"><div class="big" aria-label="${h.rank}위">${h.rank}</div><div class="h-txt">${newTag(h)}<h2>${esc(h.title)}</h2><p class="who">${esc(h.artist)}</p><p class="pts"><b>${num(h.views)}회</b>유튜브 조회수 · ${md(h.released)} 발매</p><div class="acts">${listen(h)}</div></div>${disc(h, "disc spin")}</div>`;
    $("#list").innerHTML = list.filter(r => r !== h).map(songRow).join("");
  }
  const weeks = Math.round(c.newDays / 7);
  $("#how").innerHTML = S.view === "new"
    ? `발매 ${weeks}주 안의 곡을 유튜브 조회수 순으로 놓았습니다. 창작자마다 1곡씩 오릅니다. <a href="/about/">차트 안내</a>`
    : `2026년 6월 23일 이후 나온 곡을 유튜브 조회수 순으로 놓았습니다. 창작자마다 3곡까지 오릅니다. <a href="/about/">차트 안내</a>`;
  const notes = ["순위는 매일 오전 10시에 바뀝니다. 매주 월요일 오전 10시 기준 신곡 차트 1위가 그 주의 신곡 1위입니다."];
  if (c.pilot) notes.push("2026년 12월까지는 시범 운영 기간입니다.");
  $("#note").innerHTML = notes.join(" ");
}

function renderHall() {
  const ch = S.c.champions || [];
  $("#hall").innerHTML = ch.length ? `<h3>역대 신곡 1위</h3><ol class="hallist">${ch.map(x => `<li><span><b>${esc(x.name)}</b> ${esc(x.title)} · ${esc(x.artist)}</span>${listen(x)}</li>`).join("")}</ol>` : "";
}

function render() {
  if (S.err) {
    $("#wk").textContent = "오르골 차트";
    $("#hero").innerHTML = '<p class="empty">차트를 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요.</p>';
    return;
  }
  $("#ctl").hidden = false;
  renderChart();
  renderHall();
}

document.addEventListener("click", e => {
  const t = e.target.closest(".tab");
  if (!t || !S.c) return;
  S.view = t.dataset.v;
  history.replaceState(null, "", href(S.view));
  renderChart();
});
document.querySelector(".tabs").addEventListener("keydown", e => {
  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
  const tabs = [...document.querySelectorAll(".tab")], i = tabs.indexOf(document.activeElement);
  if (i < 0) return;
  const n = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
  n.focus(); n.click();
});

(async () => {
  try {
    const [c, cov] = await Promise.all([getJSON("/data/chart.json"), getJSON("/data/covers.json").catch(() => ({}))]);
    S.c = c;
    setCovers(cov);
  } catch (e) { S.err = true; }
  render();
})();
})();
