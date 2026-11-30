/* 오르골 차트: 주간 차트 화면
   계산은 scripts/build_charts.py가 미리 해 두고, 여기서는 data/charts/<주>.json을 읽어 보여 주기만 한다. */
(() => {
const {esc, okUrl, add, md, num, disc, GCOL, getJSON} = window.Orgel;
const $ = s => document.querySelector(s);
const NEW1_FROM = "2026-11-30";
const S = {idx: null, chart: null, week: null, view: "all", genre: "", err: false};

const params = new URLSearchParams(location.search);
if (["all", "new", "creators"].includes(params.get("t"))) S.view = params.get("t");

function href(week, view) {
  const p = new URLSearchParams();
  if (week && S.idx && week !== S.idx.latest) p.set("w", week);
  if (view && view !== "all") p.set("t", view);
  const q = p.toString();
  return "/" + (q ? "?" + q : "");
}

const chg = r => {
  if (!S.chart.hasPrev || r.rank == null) return "";
  if (r.prev == null) return '<span class="chg new">NEW</span>';
  const d = r.prev - r.rank;
  return d > 0 ? `<span class="chg up" aria-label="${d}계단 오름">▲${d}</span>` : d < 0 ? `<span class="chg dn" aria-label="${-d}계단 내림">▼${-d}</span>` : '<span class="chg eq" aria-label="변동 없음">–</span>';
};
const exLabel = k => k === "op" ? "운영자 참여 앨범" : k === "corp" ? "기업 홍보곡" : "";
const exTag = k => k ? `<span class="tag op">${exLabel(k)}</span>` : "";
const verTag = v => v ? `<span class="tag ver">${esc(v)}</span>` : "";
const listen = s => { const u = okUrl(s.url); return u ? `<a class="btn" href="${esc(u)}" target="_blank" rel="noopener" aria-label="${esc(s.title)} 유튜브에서 듣기">듣기</a>` : ""; };
const detail = r => `조회 +${num(r.views)}${r.mult > 1 ? ` · 버전 ×${r.mult}` : ""}`;
const rkCell = (r, label) => `<div class="rk"><span class="n" ${r.rank == null ? `aria-label="${esc(label)}, 순위 없음"` : `aria-label="${r.rank}위"`}>${r.rank == null ? "–" : r.rank}</span>${chg(r)}</div>`;

const songRow = r => `<li class="r">${rkCell(r, exLabel(r.kind))}${disc(r, "mini")}<div class="info"><b class="t">${esc(r.title)}</b><span class="a">${esc(r.artist)}</span><span><span class="tag">${esc(r.genre)}</span> ${verTag(r.ver)} ${exTag(r.kind)}</span></div><div class="end"><span class="sc"><b>${num(r.score)}점</b><small>${detail(r)}</small></span>${listen(r)}</div></li>`;

const crRow = e => `<li class="r">${rkCell(e, exLabel(e.kind))}${disc(e.best, "mini")}<div class="info"><b class="t">${esc(e.name)}</b><span class="a">대표곡 ${esc(e.best.title)}</span>${e.kind ? `<span>${exTag(e.kind)}</span>` : ""}</div><div class="end"><span class="sc"><b>${num(e.score)}점</b><small>창작자 합계 ${num(e.total)}점</small></span>${listen(e.best)}</div></li>`;

function renderWeek() {
  const c = S.chart, idx = S.idx, latest = S.week === idx.latest;
  $("#wk").innerHTML = `${latest ? "" : "지난 차트 · "}${esc(c.name)} 차트${c.pilot ? " (시범)" : ""} · <span class="nw">${md(c.week)} – ${md(c.end)}</span>`;
  document.title = `${c.name} 차트${c.pilot ? " (시범)" : ""} — 오르골 차트`;
  /* 지난 차트 메뉴: 정식 운영 주만. 시범 차트(2026년 12월까지)는 목록에 넣지 않는다 */
  const nav = $("#weeknav"), arc = idx.archive || [];
  const i = c.pilot ? -1 : arc.indexOf(S.week);
  const prev = i >= 0 ? arc[i + 1] : null, next = i > 0 ? arc[i - 1] : null;
  const btns = [];
  if (prev) btns.push(`<a class="btn sm" href="${href(prev, S.view)}">◀ 이전 주</a>`);
  if (next) btns.push(next === idx.latest ? `<a class="btn sm" href="${href(null, S.view)}">이번 주 ▶</a>` : `<a class="btn sm" href="${href(next, S.view)}">다음 주 ▶</a>`);
  nav.innerHTML = btns.join("");
  nav.hidden = !btns.length;
}

function renderChart() {
  const c = S.chart, w = c.week;
  for (const b of document.querySelectorAll(".tab")) b.setAttribute("aria-selected", String(b.dataset.v === S.view));
  const part = S.view === "creators" ? null : c[S.view];
  const genres = part ? [...new Set(c.all.map(r => r.genre))].sort((a, b) => a.localeCompare(b, "ko")) : [];
  if (S.genre && !genres.includes(S.genre)) S.genre = "";
  $("#chips").innerHTML = genres.length > 1 ? [["", "전체"], ...genres.map(g => [g, g])].map(([g, l]) => `<button class="chip" data-g="${esc(g)}" aria-pressed="${S.genre === g}">${esc(l)}</button>`).join("") : "";
  const allGenres = [...new Set(c.all.map(r => r.genre))].sort((a, b) => a.localeCompare(b, "ko"));
  $("#legend").innerHTML = "<span>상자 색은 창작자, 아래 띠 색은 장르입니다.</span>" + allGenres.map(g => `<span><i style="background:${GCOL[g] || GCOL["미분류"]}"></i>${esc(g)}</span>`).join("");

  if (S.view === "creators") {
    const rows = c.creators, h = rows.find(e => e.rank === 1);
    if (!rows.length) { $("#hero").innerHTML = '<p class="empty">이 주에는 차트에 오른 창작자가 없습니다.</p>'; $("#list").innerHTML = ""; }
    else {
      $("#hero").innerHTML = h ? `<div class="hero"><div class="big" aria-label="1위">1</div><div class="h-txt">${chg(h)}<h2>${esc(h.name)}</h2><p class="who">대표곡 ${esc(h.best.title)}</p><p class="pts"><b>${num(h.score)}점</b>창작자 합계 ${num(h.total)}점</p><div class="acts">${listen(h.best)}</div></div>${disc(h.best, "disc spin")}</div>` : '<p class="empty">순위를 매길 창작자가 없습니다.</p>';
      $("#list").innerHTML = rows.filter(e => e !== h).map(crRow).join("");
    }
    $("#how").innerHTML = `창작자마다 그 주 점수가 가장 높은 곡(대표곡)의 점수로 순위를 매깁니다. 대표곡 점수가 같으면 종합 차트에 오른 곡들의 점수 합계(창작자 합계)로 순서를 정합니다. 자세한 규칙은 <a href="/about/#g-kinds">차트 안내</a>에 있습니다.`;
  } else {
    const list = part.filter(r => !S.genre || r.genre === S.genre);
    const h = list.find(r => r.rank != null);
    if (!list.length) {
      $("#hero").innerHTML = `<p class="empty">${S.genre ? "이 장르의 곡이 이 주 차트에 없습니다." : S.view === "new" ? "이 주에는 발매 4주 이내 곡이 없습니다." : "이 주에는 차트에 오른 곡이 없습니다."}</p>`;
      $("#list").innerHTML = "";
    } else if (!h) {
      $("#hero").innerHTML = '<p class="empty">이 목록에는 순위를 매길 곡이 없습니다.</p>';
      $("#list").innerHTML = list.map(songRow).join("");
    } else {
      $("#hero").innerHTML = `<div class="hero"><div class="big" aria-label="${h.rank}위">${h.rank}</div><div class="h-txt">${chg(h)}<h2>${esc(h.title)}</h2><p class="who">${esc(h.artist)} · ${esc(h.genre)} ${verTag(h.ver)}</p><p class="pts"><b>${num(h.score)}점</b>${detail(h)}</p><div class="acts">${listen(h)}</div></div>${disc(h, "disc spin")}</div>`;
      $("#list").innerHTML = list.filter(r => r !== h).map(songRow).join("");
    }
    $("#how").innerHTML = S.view === "new"
      ? `발매 4주 안의 곡만 모은 차트입니다. ${w >= NEW1_FROM ? "창작자마다 그 주 점수가 가장 높은 신곡 1곡만 오릅니다." : ""} 점수는 종합 차트와 같습니다. 자세한 규칙은 <a href="/about/#g-kinds">차트 안내</a>에 있습니다.`
      : `점수는 그 주에 늘어난 유튜브 조회수의 제곱근에 수노 버전 가산을 곱해 매깁니다. 한 창작자의 곡은 ${c.pilot ? "시범 운영 기간에는 3곡까지" : "투고한 창작자는 3곡, 그 밖의 창작자는 1곡까지"} 오릅니다. 운영자 참여 앨범과 기업 홍보곡은 똑같이 집계하되 순위를 매기지 않습니다(–). 수록 기준과 집계 방법은 <a href="/about/">차트 안내</a>에 있습니다.`;
  }

  const notes = [];
  if (c.pilot) notes.push(`2026년 12월까지는 시범 운영 기간입니다. 정식 차트와 1위 배지는 ${S.idx.officialFrom ? "2027년 1월 첫째 주 차트(1월 11일 발표)" : "정식 운영"}부터 시작합니다.`);
  if (S.week === S.idx.latest && S.idx.collecting) notes.push(`다음 차트는 ${esc(S.idx.collecting.name)} 차트로, ${md(S.idx.collecting.announce)}(월) 오전에 발표합니다.`);
  if (!c.hasPrev) notes.push("지난주 차트가 없어 순위 변동(▲▼)은 표시하지 않았습니다.");
  $("#note").innerHTML = notes.join(" ");
}

function renderHall() {
  const ch = S.idx.champions || [];
  $("#hall").innerHTML = ch.length ? `<h3>역대 1위</h3><ol class="hallist">${ch.map(x => `<li><span><b>${esc(x.name)}</b> ${esc(x.title)} · ${esc(x.artist)}</span><a class="btn" href="${href(x.week, "all")}">그 주 차트</a></li>`).join("")}</ol>` : "";
}

function render() {
  if (S.err) {
    $("#wk").textContent = "오르골 차트";
    $("#hero").innerHTML = '<p class="empty">차트를 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요.</p>';
    return;
  }
  if (!S.chart) {
    const c = S.idx && S.idx.collecting;
    $("#wk").textContent = c ? `${c.name} 집계 중` : "오르골 차트";
    $("#hero").innerHTML = `<p class="empty">아직 발표된 차트가 없습니다.${c ? ` 첫 차트는 ${md(c.announce)}(월) 오전에 나옵니다.` : ""}</p>`;
    return;
  }
  $("#ctl").hidden = false;
  renderWeek();
  renderChart();
  renderHall();
}

document.addEventListener("click", e => {
  const t = e.target.closest(".tab");
  if (t) {
    S.view = t.dataset.v;
    history.replaceState(null, "", href(S.week, S.view));
    renderWeek(); renderChart();
    return;
  }
  const g = e.target.closest(".chip");
  if (g) { S.genre = g.dataset.g; renderChart(); }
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
    S.idx = await getJSON("/data/index.json");
    if (S.idx.latest) {
      const want = params.get("w"), arc = S.idx.archive || [];
      S.week = want && (want === S.idx.latest || arc.includes(want)) ? want : S.idx.latest;
      if (want && S.week !== want) history.replaceState(null, "", href(S.week, S.view));
      S.chart = await getJSON(`/data/charts/${S.week}.json`);
    }
  } catch (e) { S.err = true; }
  render();
})();
})();
