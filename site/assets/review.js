/* 오르골 차트: 운영자 승인·거절 페이지 (2026-12-14)
   승인 요청 메일의 버튼 주소(?sub=…&d=approve|reject&sig=…&t=곡명&a=아티스트&v=영상 ID)를 읽어 양식을 채운다.
   여기서 '승인하기'·'거절하기'를 눌러야 네티파이 양식 review로 결정이 남는다. 서명(sig)은 깃허브 Actions가 확인한다.
   곡명·아티스트·영상은 보여 주기만 하고(글자로만 넣음), 결정에는 쓰지 않는다. */
(() => {
const q = new URLSearchParams(location.search);
const sub = q.get("sub") || "", d = q.get("d") || "", sig = q.get("sig") || "";
if (!/^[\w-]{1,40}$/.test(sub) || !/^(approve|reject)$/.test(d) || !/^[0-9a-f]{32}$/.test(sig)) return;
const $ = id => document.getElementById(id);
const title = (q.get("t") || "").slice(0, 80), artist = (q.get("a") || "").slice(0, 40), vid = q.get("v") || "";
const yes = d === "approve";

$("rv-head").textContent = yes ? "이 투고를 승인할까요?" : "이 투고를 거절할까요?";
$("rv-lead").textContent = yes
  ? "승인하면 다음 갱신(매일 오전 10시) 때 차트에 들어가고, 투고자에게 진입 메일이 갑니다."
  : "거절하면 아래에서 고른 이유로 투고자에게 메일이 갑니다.";
if (title) $("rv-title").textContent = `「${title}」`;
if (artist) $("rv-artist").textContent = `· ${artist}`;
if (/^[\w-]{11}$/.test(vid)) $("rv-video").href = `https://www.youtube.com/watch?v=${vid}`;
else $("rv-video").parentElement.hidden = true;
$("rv-song").hidden = !title && !/^[\w-]{11}$/.test(vid);

$("rv-sub").value = sub;
$("rv-dec").value = d;
$("rv-sig").value = sig;
$("rv-why").hidden = yes;
$("rv-reason").disabled = yes;           /* 승인할 때는 이유를 보내지 않는다 */
const go = $("rv-go");
go.textContent = yes ? "승인하기" : "거절하기";
const form = $("rv-form");
form.hidden = false;
form.addEventListener("submit", () => { go.disabled = true; go.textContent = "보내는 중…"; });
window.addEventListener("pageshow", () => { go.disabled = false; go.textContent = yes ? "승인하기" : "거절하기"; });
})();
