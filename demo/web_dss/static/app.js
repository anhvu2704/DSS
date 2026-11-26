// ═══════════════════ tiện ích ═══════════════════
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const COLORS = ["#5b5bf7", "#f97316", "#ec4899", "#14b8a6", "#eab308", "#8b5cf6", "#06b6d4", "#84cc16", "#ef4444"];
const DIM_ICON = ["🌗", "📆", "🍂", "🏮"];
const GCOL = {"mới": "#f59e0b", "ít": "#0ea5e9", "đủ": "#22c55e"};
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const fmt = n => (n ?? 0).toLocaleString("vi-VN");
const pct = x => x == null ? "—" : (100 * x).toFixed(1) + "%";
let META = null, charts = {};

async function api(path, body) {
  const r = await fetch(path, body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 3500); }
async function busy(el, fn) { el?.classList.add("loading"); try { return await fn(); } catch (e) { toast("Lỗi: " + e.message); console.error(e); } finally { el?.classList.remove("loading"); } }
function chart(id, cfg) { charts[id]?.destroy(); charts[id] = new Chart(document.getElementById(id), cfg); }
function seg(el, options, value, onChange) {
  el.innerHTML = options.map(o => `<button data-v="${esc(o.v)}" class="${o.v === value ? "on" : ""}">${esc(o.t)}</button>`).join("");
  el.onclick = e => { const b = e.target.closest("button"); if (!b) return; $$(`#${el.id} button`).forEach(x => x.classList.toggle("on", x === b)); onChange?.(b.dataset.v); };
  el.value = () => el.querySelector("button.on")?.dataset.v;
}
function table(rows, cols) {
  if (!rows || !rows.length) return `<div class="empty">Chưa có dữ liệu</div>`;
  cols = cols || Object.keys(rows[0]).map(k => ({k, t: k}));
  return `<table class="tbl"><thead><tr>${cols.map(c => `<th class="${c.num ? "num" : ""}">${esc(c.t)}</th>`).join("")}</tr></thead><tbody>${
    rows.map(r => `<tr>${cols.map(c => `<td class="${c.num ? "num" : ""}">${c.f ? c.f(r[c.k], r) : esc(r[c.k] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
const thumb = id => `https://i.ytimg.com/vi/${id}/mqdefault.jpg`;
const yt = id => `https://www.youtube.com/watch?v=${id}`;

// ═══════════════════ điều hướng ═══════════════════
const loaded = {};
$$("nav a").forEach(a => a.onclick = () => {
  $$("nav a").forEach(x => x.classList.toggle("active", x === a));
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + a.dataset.page));
  const pg = a.dataset.page;
  if (!loaded[pg]) { loaded[pg] = true; ({me: initMe, edit: initEdit, line: initLine, eval: initEval, how: initHow})[pg]?.(); }
  window.scrollTo({top: 0});
});

// ═══════════════════ GỢI Ý ═══════════════════
const R = {users: [], group: "đủ", uid: null};
const STRAT_SHORT = ["Hiệu chỉnh", "AHP chuyên gia", "Tuỳ chỉnh", "Baseline: nghệ sĩ quen", "Baseline: hot", "🧠 Ngữ cảnh cá nhân (AI)"];
const shortOf = s => STRAT_SHORT[META.strategies.indexOf(s)] || s;

async function initRec() {
  META = await api("/api/meta");
  $("#stats").innerHTML = `<b>${fmt(META.stats.events)}</b> sự kiện<br><b>${fmt(META.stats.users)}</b> người nghe · <b>${fmt(META.stats.songs)}</b> bài<br>${META.n_artists} nghệ sĩ thật`;
  const d = $("#r-date"); d.min = META.date_min; d.max = META.date_max; d.value = "2026-09-25";
  $("#r-hour").value = 19; $("#r-hour-v").textContent = "19:00";
  seg($("#r-strat"), META.strategies.map((s, i) => ({v: s, t: (STRAT_SHORT[i] || s) + (i === 5 && !META.ltr_available ? " · chưa có" : "")})), META.ltr_available ? META.strategies[5] : META.strategies[1], v => {
    if (v === META.strategies[2]) $("#r-wbox").open = true; run();
  });
  $("#r-dp").innerHTML = `<option value="tự động">Tự động theo giờ</option>` + META.dayparts.map(x => `<option value="${x.code}">${x.name}</option>`).join("");
  $("#r-hol").innerHTML = `<option value="tự động">Tự động theo ngày</option><option value="(không)">Không có dịp</option>` +
    META.holidays.map(h => `<option value="${h.code}">${esc(h.name)}</option>`).join("");
  $("#r-weights").innerHTML = META.criteria.map((c, j) => `<div class="wrow"><span><i class="dot" style="background:${COLORS[j]}"></i>${esc(META.criteria_short[j])}</span>
     <input type="range" min="0" max="1" step="0.05" value="${META.w_final[2][j].toFixed(2)}" data-j="${j}"><b>${META.w_final[2][j].toFixed(2)}</b></div>`).join("");
  $$("#r-weights input").forEach(i => i.oninput = () => i.nextElementSibling.textContent = (+i.value).toFixed(2));
  for (const [id, sfx] of [["r-hour", ":00"], ["r-lam", ""], ["r-cap", ""], ["r-k", ""]])
    $("#" + id).oninput = e => $(`#${id}-v`).textContent = e.target.value + sfx;
  ["r-hour", "r-lam", "r-cap", "r-k", "r-dp", "r-we", "r-hol", "r-date"].forEach(id => $("#" + id).onchange = () => id === "r-date" || id === "r-hour" ? loadUsers(true) : run());
  $$("#r-weights input").forEach(i => i.onchange = () => run());
  $("#r-go").onclick = run; $("#r-cmp").onclick = compare; $("#r-reload").onclick = () => loadUsers(true, true);
  $("#r-uid-go").onclick = () => { const v = $("#r-uid").value.trim(); if (v) { R.uid = v; renderUsers(); run(); } };
  await loadUsers(true);
}

let seed = 0;
async function loadUsers(autoRun, newSeed) {
  if (newSeed) seed++;
  R.users = await api(`/api/users?date=${$("#r-date").value}&hour=${$("#r-hour").value}&seed=${seed}`);
  const gs = ["mới", "ít", "đủ"];
  $("#r-gtabs").innerHTML = gs.map(g => `<button data-g="${g}" class="${g === R.group ? "on" : ""}">${g === "mới" ? "🌱 Mới" : g === "ít" ? "🌿 Ít lịch sử" : "🌳 Đủ lịch sử"}</button>`).join("");
  $("#r-gtabs").onclick = e => { const b = e.target.closest("button"); if (!b) return; R.group = b.dataset.g; renderUsers(); };
  const first = R.users.find(u => u.group === R.group && u.id !== "user_moi") || R.users[0];
  R.uid = first?.id; renderUsers();
  if (autoRun) run();
}
function renderUsers() {
  $$("#r-gtabs button").forEach(b => b.classList.toggle("on", b.dataset.g === R.group));
  const list = R.users.filter(u => u.group === R.group);
  $("#r-users").innerHTML = list.map(u => `<div class="urow ${u.id === R.uid ? "on" : ""}" data-id="${esc(u.id)}">
    <div class="av" style="background:${GCOL[u.group]}">${u.id === "user_moi" ? "✨" : esc(u.id.slice(2, 4).toUpperCase())}</div>
    <div><div class="id">${esc(u.label)}</div><div class="meta">${u.id === "user_moi" ? "chưa có lịch sử nào" : `${u.hist} bài đã nghe · ${u.future} bài sắp nghe`}</div></div></div>`).join("")
    || `<div class="empty">Không có người nghe mẫu cho nhánh này ở thời điểm đã chọn</div>`;
  $("#r-users").onclick = e => { const r = e.target.closest(".urow"); if (!r) return; R.uid = r.dataset.id; renderUsers(); run(); };
}
function params() {
  return {user: R.uid, date: $("#r-date").value, hour: +$("#r-hour").value, daypart: $("#r-dp").value, weekend: $("#r-we").value,
    holiday: $("#r-hol").value, strategy: $("#r-strat").value(), lam: +$("#r-lam").value, cap: +$("#r-cap").value, k: +$("#r-k").value,
    weights: $$("#r-weights input").map(i => +i.value)};
}
async function run() {
  if (!R.uid) return;
  $("#r-compare").innerHTML = "";
  await busy($(".col-main"), async () => {
    const d = await api("/api/recommend", params());
    renderProfile(d); renderSongs(d);
  });
}
function renderProfile(d) {
  const gi = ["mới", "ít", "đủ"].indexOf(d.group);
  const w = d.weights;
  const wbar = w ? `<div class="wbar">${w.map((x, j) => x > 0.004 ? `<div title="${esc(META.criteria[j])} ${x.toFixed(2)}" style="width:${100 * x}%;background:${COLORS[j]}"></div>` : "").join("")}</div>
    <div class="wleg">${w.map((x, j) => x > 0.004 ? `<span><i class="dot" style="background:${COLORS[j]}"></i> ${esc(META.criteria_short[j])} ${(100 * x).toFixed(0)}%</span>` : "").join("")}</div>`
    : d.model === "ltr" ? `<div class="wleg">🧠 Mô hình LightGBM học ngữ cảnh cá nhân — mỗi người một cách kết hợp (không có bộ trọng số chung). Thanh màu trên từng bài = đóng góp của từng nhóm tín hiệu.</div>`
    : `<div class="wleg">Luật cố định (baseline) — không dùng trọng số</div>`;
  const li = a => a.length ? `<ol>${a.map(s => `<li title="${esc(s.title)}">${esc(s.title)}</li>`).join("")}</ol>` : `<span style="opacity:.7">—</span>`;
  const branchTxt = {"mới": "Người nghe mới — chưa có lịch sử", "ít": "Ít lịch sử (1–4 bài)", "đủ": "Đủ lịch sử (≥ 5 bài)"}[d.group];
  $("#r-profile").innerHTML = `<div class="profile">
    <div class="ptop">
      <div class="pav">${d.user === "user_moi" ? "✨" : esc(d.user.slice(2, 4).toUpperCase())}</div>
      <div><div class="pid">${esc(d.user === "user_moi" ? "Người nghe mới (giả lập)" : d.user)}</div>
        <span class="badge g${gi}">Nhánh ${d.group}</span><span class="badge">${branchTxt}</span></div>
      <div class="pkpis">
        <div><b>${d.n_hist}</b><span>bài đã nghe</span></div>
        <div><b style="color:#86efac">${d.hits}/${d.k}</b><span>trúng trong 7 ngày sau</span></div>
        <div><b>${d.n_future}</b><span>bài user thật sự nghe*</span></div>
      </div>
    </div>
    <div class="pctx">
      <span>🕒 ${d.time} · ${d.weekday}</span><span>🌗 buổi ${esc(d.ctx.daypart)}</span>
      <span>${d.ctx.weekend ? "🎉 cuối tuần" : "💼 ngày thường"}</span><span>🍂 mùa ${esc(d.ctx.season)}</span>
      <span>${d.ctx.holiday ? "🏮 " + esc(d.ctx.holiday) : "📆 không phải dịp lễ"}</span>
      <span>🧠 ${esc(d.cf_src)}</span>
    </div>
    ${wbar}
    <div class="pmore">
      <div><h4>🎤 Nghệ sĩ quen</h4>${d.top_artists.length ? d.top_artists.map(a => `${esc(a.name)} <b>(${a.n})</b>`).join(" · ") : "<span style='opacity:.7'>—</span>"}</div>
      <div><h4>⏮ Nghe gần đây (trước thời điểm gợi ý)</h4>${li(d.recent)}</div>
      <div><h4>⏭ Thực tế nghe trong 7 ngày sau*</h4>${li(d.future)}</div>
    </div>
    <p style="font-size:11.5px;opacity:.65;margin:10px 0 0">* chỉ tính bài đã phát hành tại thời điểm gợi ý — bài ra sau đó thì không hệ nào gợi ý trước được.</p>
  </div>`;
}
function renderSongs(d) {
  if (!d.items.length) { $("#r-grid").innerHTML = `<div class="empty">Không có gợi ý</div>`; return; }
  $("#r-grid").innerHTML = d.items.map((s, r) => {
    const c = s.contrib, tot = c ? c.reduce((a, b) => a + b, 0) : 0;
    const bar = c ? `<div class="cbar">${c.map((x, j) => x > 0 ? `<div title="${esc((d.crit_short || META.criteria_short)[j])}: ${(100 * x / tot).toFixed(0)}% điểm" style="width:${100 * x / tot}%;background:${COLORS[j]}"></div>` : "").join("")}</div>` : "";
    const wj = c ? c.indexOf(Math.max(...c)) : -1;
    return `<div class="song">
      <span class="rank">#${r + 1}</span>${s.hit ? `<span class="hit">✅ đã nghe sau đó</span>` : ""}
      <a class="thumb" href="${yt(s.id)}" target="_blank" style="background-image:url(${thumb(s.id)})"></a>
      <div class="sb"><div class="st" title="${esc(s.title)}">${esc(s.title)}</div>
        <div class="sm">${esc(s.artist)} · ${esc(s.genre)} · ${s.age_days === 0 ? "ra hôm nay" : s.age_days + " ngày trước"}</div>
        <span class="why" style="${wj >= 0 ? `background:${COLORS[wj]}1a;color:${COLORS[wj]}` : ""}">${esc(s.reason)}</span>
        ${d.model !== "ltr" && s.ctx_lift >= 1.3 ? `<span class="tag" title="Bài này được nghe trong ngữ cảnh hiện tại nhiều gấp ${s.ctx_lift}× bình thường">ngữ cảnh ×${s.ctx_lift}</span>` : ""}
        <div style="margin-top:6px">${(d.model === "ltr" ? (s.ctx_dims || []) : []).map((x, j) => x >= 1.25 ? `<span class="tag" style="background:${COLORS[5 + j]}1f;color:${COLORS[5 + j]}" title="Bài được nghe vào ${esc(META.ctx_dims[j])} hiện tại nhiều gấp ${x}× bình thường">${DIM_ICON[j]} ${esc(META.ctx_dims[j])} ×${x}</span>` : "").join("")}</div>
        ${bar}</div></div>`;
  }).join("");
}
async function compare() {
  await busy($("#r-compare"), async () => {
    const rows = await api("/api/compare", params());
    const best = Math.max(...rows.map(r => r.hits));
    $("#r-compare").innerHTML = `<div class="cmp" style="grid-template-columns:repeat(${rows.length},1fr)">${rows.map(r => `<div class="cmpc ${r.hits === best && best > 0 ? "best" : ""}">
      <h4>${esc(shortOf(r.strategy))}</h4><div class="big">${r.hits}/${r.k}</div><small>trúng trong 7 ngày sau</small>
      <small>${r.artists} nghệ sĩ khác nhau · tuổi bài trung vị ${r.median_age} ngày</small>
      <small style="margin-top:6px;color:#33374a">${r.top3.map(t => "• " + esc(t)).join("<br>")}</small></div>`).join("")}</div>`;
  });
}

// ═══════════════════ NGƯỜI DÙNG DEMO ═══════════════════
const ME = {name: "", genres: [], history: [], prev: []};
const LS_KEY = "melodia_demo_user_v1";
const GENRE_ICON = {"V-Pop": "🎤", "Ballad": "💗", "Bolero/Trữ tình": "🌙", "Rap/Hip-hop": "🧢", "EDM/Vinahouse": "🎧", "Rock/Indie": "🎸",
  "R&B/Soul": "🎷", "Lofi/Chill": "☕", "Dân ca/Cải lương": "🪕", "Nhạc Trịnh/Tiền chiến": "🍂", "Nhạc cách mạng": "🚩", "Nhạc thiếu nhi": "🧸", "Khác": "🎶"};
const meSave = () => { try { localStorage.setItem(LS_KEY, JSON.stringify({name: ME.name, genres: ME.genres, history: ME.history})); } catch (e) {} };
const meLoad = () => { try { return JSON.parse(localStorage.getItem(LS_KEY) || "null"); } catch (e) { return null; } };

async function initMe() {
  if (!META) META = await api("/api/meta");
  const gs = (META.song_genres || []).filter(g => g.n >= 20).sort((a, b) => b.n - a.n);
  $("#me-genres").innerHTML = gs.map(g => `<button class="gchip" data-g="${esc(g.name)}">${GENRE_ICON[g.name] || "🎶"} ${esc(g.name)}<small>${fmt(g.n)} bài</small></button>`).join("");
  $("#me-genres").onclick = e => { const b = e.target.closest(".gchip"); if (b) b.classList.toggle("on"); };
  const d = $("#me-date"); d.min = META.date_min; d.max = META.date_max; d.value = META.date_max;
  $("#me-hour").oninput = e => $("#me-hour-v").textContent = e.target.value + ":00";
  $("#me-hour").onchange = meRun; d.onchange = meRun;
  const opts = [];
  if (META.ltr_available) opts.push({v: META.strategies[5], t: "🧠 Mô hình (04b)"});
  opts.push({v: META.strategies[0], t: "Hiệu chỉnh"}, {v: META.strategies[1], t: "AHP chuyên gia"}, {v: META.strategies[3], t: "Nghệ sĩ quen → bài mới"});
  seg($("#me-strat"), opts, opts[0].v, meRun);
  $("#me-start").onclick = () => {
    ME.name = $("#me-name").value.trim() || "Bạn"; ME.genres = $$("#me-genres .gchip.on").map(b => b.dataset.g);
    if (!ME.history) ME.history = [];
    meSave(); meShow(true); meRun();
  };
  $("#me-edit").onclick = () => meShow(false);
  $("#me-reset").onclick = () => { ME.name = ""; ME.genres = []; ME.history = []; ME.prev = []; meSave(); $("#me-name").value = ""; meShow(false); };
  $("#me-clear").onclick = () => { ME.history = []; meSave(); meRun(); };
  $("#me-qgo").onclick = meSearch;
  $("#me-q").onkeydown = e => { if (e.key === "Enter") meSearch(); };
  let _t; $("#me-q").oninput = () => { clearTimeout(_t); _t = setTimeout(meSearch, 350); };
  const s = meLoad();
  if (s && s.name) { Object.assign(ME, s); meShow(true); meRun(); } else meShow(false);
}
async function meSearch() {
  const q = $("#me-q").value.trim();
  if (q.length < 2) { $("#me-sres").innerHTML = ""; return; }
  const rows = await api(`/api/search?q=${encodeURIComponent(q)}&date=${$("#me-date").value}&hour=${$("#me-hour").value}`);
  $("#me-sres").innerHTML = rows.length ? `<div class="sres">${rows.map(s => `<div class="srow ${ME.history.includes(s.id) ? "seen" : ""}">
      <img src="${thumb(s.id)}" loading="lazy"><div><b title="${esc(s.title)}">${esc(s.title)}</b>
      <span>${esc(s.artist)} · ${esc(s.genre)} · ${fmt(s.n_events)} lượt</span>
      ${ME.history.includes(s.id) ? `<span>✓ đã xem</span>` : `<button class="btn primary" data-w="${esc(s.id)}">▶ Xem</button>`}</div></div>`).join("")}</div>`
    : `<div class="empty" style="padding:16px 0">Không tìm thấy bài phù hợp (chỉ tìm trong ${fmt(META.stats.songs)} bài của dữ liệu, phát hành trước thời điểm đang chọn).</div>`;
  $("#me-sres").onclick = e => { const b = e.target.closest("[data-w]"); if (b) { meWatch(b.dataset.w); setTimeout(meSearch, 400); } };
}
function meShow(app) {
  $("#me-onboard").classList.toggle("hidden", app); $("#me-app").classList.toggle("hidden", !app);
  $("#me-name").value = ME.name || "";
  $$("#me-genres .gchip").forEach(b => b.classList.toggle("on", ME.genres.includes(b.dataset.g)));
}
function meWatch(id) {
  window.open(yt(id), "_blank", "noopener");
  ME.history = ME.history.filter(x => x !== id).concat([id]);
  meSave(); toast("Đã thêm vào lịch sử — đang gợi ý lại…"); meRun();
}
async function meRun() {
  await busy($("#me-app .col-main"), async () => {
    const d = await api("/api/demo/recommend", {date: $("#me-date").value, hour: +$("#me-hour").value, genres: ME.genres,
      history: ME.history, strategy: $("#me-strat").value(), k: 20, cap: 3});
    const ids = d.items.map(s => s.id);
    const fresh = ME.prev.length ? ids.filter(x => !ME.prev.includes(x)) : [];
    $("#me-change").innerHTML = ME.prev.length ? `<div class="change">🔄 Danh sách cập nhật theo lịch sử mới: <b>${fresh.length}</b> bài mới xuất hiện trong top-${ids.length}${fresh.length ? " (đánh dấu <b>MỚI</b>)" : ""}.</div>` : "";
    meProfile(d); meHist(d); meSongs(d, new Set(fresh));
    ME.prev = ids;
  });
}
function meProfile(d) {
  const gi = ["mới", "ít", "đủ"].indexOf(d.group);
  const note = {"mới": "Chưa xem bài nào → gợi ý theo thể loại đã chọn, độ mới, độ hot và thời điểm.",
    "ít": "Đã xem 1–4 bài → “gu” được tính tức thì từ các bài vừa xem (fold-in), không cần train lại.",
    "đủ": "Đã xem ≥ 5 bài → dùng đầy đủ gu, nghệ sĩ quen và thói quen nghe của bạn."}[d.group];
  $("#me-profile").innerHTML = `<div class="profile">
    <div class="ptop"><div class="pav">${esc((ME.name || "B").slice(0, 1).toUpperCase())}</div>
      <div><div class="pid">${esc(ME.name)} <span style="opacity:.6;font-weight:500">· người dùng demo</span></div>
        <span class="badge g${gi}">Nhánh ${d.group}</span><span class="badge">${d.model === "ltr" ? "🧠 mô hình 04b" : esc(d.strategy || "")}</span></div>
      <div class="pkpis"><div><b>${ME.history.length}</b><span>bài đã xem</span></div><div><b>${ME.genres.length}</b><span>thể loại chọn</span></div></div></div>
    <div class="pctx"><span>🕒 ${d.time} · ${d.weekday}</span><span>🌗 buổi ${esc(d.ctx.daypart)}</span>
      <span>${d.ctx.weekend ? "🎉 cuối tuần" : "💼 ngày thường"}</span><span>🍂 mùa ${esc(d.ctx.season)}</span>
      <span>${d.ctx.holiday ? "🏮 " + esc(d.ctx.holiday) : "📆 không phải dịp lễ"}</span><span>🧠 ${esc(d.cf_src)}</span></div>
    <div class="wleg">${esc(note)}</div>
    ${d.top_artists.length ? `<div class="pmore" style="grid-template-columns:1fr"><div><h4>🎤 Nghệ sĩ quen (từ các bài bạn đã xem)</h4>${d.top_artists.map(a => `${esc(a.name)} <b>(${a.n})</b>`).join(" · ")}</div></div>` : ""}
  </div>`;
}
function meHist(d) {
  $("#me-gsel").innerHTML = ME.genres.length ? ME.genres.map(g => `<span class="chip on" style="cursor:default">${GENRE_ICON[g] || "🎶"} ${esc(g)}</span>`).join("") : `<span class="mini">Không chọn thể loại nào</span>`;
  $("#me-hist").innerHTML = (d.history || []).map(s => `<div class="hrow"><img src="${thumb(s.id)}" loading="lazy">
    <div><b title="${esc(s.title)}">${esc(s.title)}</b><span>${esc(s.artist)} · ${esc(s.genre)}</span></div>
    <button data-id="${esc(s.id)}" title="Bỏ khỏi lịch sử">✕</button></div>`).join("") || `<div class="empty" style="padding:20px 0">Chưa xem bài nào.<br>Bấm <b>▶ Xem</b> trên một bài bên phải.</div>`;
  $("#me-hist").onclick = e => { const b = e.target.closest("button[data-id]"); if (!b) return; ME.history = ME.history.filter(x => x !== b.dataset.id); meSave(); meRun(); };
}
function meSongs(d, fresh) {
  const names = d.crit_short || META.criteria_short;
  $("#me-grid").innerHTML = d.items.map((s, r) => {
    const c = s.contrib, tot = c ? c.reduce((a, b) => a + b, 0) : 0, wj = c ? c.indexOf(Math.max(...c)) : -1;
    const bar = c && tot > 0 ? `<div class="cbar">${c.map((x, j) => x > 0 ? `<div title="${esc(names[j])}: ${(100 * x / tot).toFixed(0)}%" style="width:${100 * x / tot}%;background:${COLORS[j]}"></div>` : "").join("")}</div>` : "";
    const ctx = d.model === "ltr" ? (s.ctx_dims || []).map((x, j) => x >= 1.25 ? `<span class="tag" style="background:${COLORS[5 + j]}1f;color:${COLORS[5 + j]}">${DIM_ICON[j]} ${esc(META.ctx_dims[j])} ×${x}</span>` : "").join("") : "";
    return `<div class="song"><span class="rank">#${r + 1}</span>${fresh.has(s.id) ? `<span class="newbadge">MỚI</span>` : ""}
      <a class="thumb" href="javascript:void(0)" data-w="${esc(s.id)}" style="background-image:url(${thumb(s.id)})"></a>
      <div class="sb"><div class="st" title="${esc(s.title)}">${esc(s.title)}</div>
        <div class="sm">${esc(s.artist)} · ${esc(s.genre)} · ${s.age_days === 0 ? "ra hôm nay" : s.age_days + " ngày trước"}</div>
        <span class="why" style="${wj >= 0 ? `background:${COLORS[wj]}1a;color:${COLORS[wj]}` : ""}">${esc(s.reason)}</span>
        <div style="margin-top:6px">${s.genre_match ? `<span class="tag" style="background:#ecfdf5;color:#047857">✓ thể loại bạn chọn</span>` : ""}${ctx}</div>${bar}
        <div class="watch"><button class="btn primary" data-w="${esc(s.id)}">▶ Xem</button></div></div></div>`;
  }).join("") || `<div class="empty">Không có gợi ý</div>`;
  $("#me-grid").onclick = e => { const b = e.target.closest("[data-w]"); if (b) { e.preventDefault(); meWatch(b.dataset.w); } };
}

// ═══════════════════ LỊCH BIÊN TẬP ═══════════════════
async function initEdit() {
  const ov = await api("/api/editorial/overview");
  $("#e-hols").innerHTML = META.holidays.map(h => `<button class="chip" data-c="${h.code}">${esc(h.name)}</button>`).join("");
  $("#e-hols").onclick = e => { const b = e.target.closest(".chip"); if (b) showHoliday(b.dataset.c); };
  const kw = (ov.kw || []).slice().sort((a, b) => b["mức tăng (×)"] - a["mức tăng (×)"]);
  chart("e-kw", {type: "bar", data: {labels: kw.map(r => r["dịp"]), datasets: [{data: kw.map(r => r["mức tăng (×)"]),
    backgroundColor: kw.map(r => r["mức tăng (×)"] >= 2 ? "#ec4899" : "#c7c9f5"), borderRadius: 6}]},
    options: {indexAxis: "y", plugins: {legend: {display: false}, tooltip: {callbacks: {label: c => ` gấp ${c.raw}× ngày thường`}}},
      scales: {x: {title: {display: true, text: "× so với ngày thường"}}}}});
  const g = ov.genre_daypart;
  const cell = v => { const a = Math.min(Math.abs(Math.log(v)) / 0.5, 1); const col = v >= 1 ? `rgba(91,91,247,${0.12 + 0.6 * a})` : `rgba(249,115,22,${0.08 + 0.4 * a})`;
    return `<td style="background:${col};color:${v >= 1 && a > .55 ? "#fff" : "#1f2333"}">${v.toFixed(2)}</td>`; };
  $("#e-heat").innerHTML = `<table class="tbl heat"><thead><tr><th>Thể loại</th>${g.dayparts.map(d => `<th style="text-align:center">${esc(d)}</th>`).join("")}<th>Nên đẩy</th></tr></thead>
    <tbody>${g.genres.map((n, i) => `<tr><td style="text-align:left;font-weight:600">${esc(n)}</td>${g.values[i].map(cell).join("")}<td><span class="pill ok">${esc(g.best[i])}</span></td></tr>`).join("")}</tbody></table>`;
  showHoliday(META.holidays.find(h => h.code === "tet") ? "tet" : META.holidays[0]?.code);
}
async function showHoliday(code) {
  $$("#e-hols .chip").forEach(b => b.classList.toggle("on", b.dataset.c === code));
  await busy($("#page-edit"), async () => {
    const d = await api(`/api/editorial?code=${encodeURIComponent(code)}`);
    const k = d.kw;
    $("#e-hero").innerHTML = `<div class="hero">${k ? `<div class="num">${k["mức tăng (×)"]}×</div>
      <div><b>${esc(d.name)}:</b> ${k["bài có từ khoá"]} bài có từ khoá của dịp trong tiêu đề được comment trong dịp <b>gấp ${k["mức tăng (×)"]} lần</b> ngày thường
      (${fmt(k["lượt trong dịp"])} lượt thực tế so với ${fmt(k["kỳ vọng"])} lượt kỳ vọng).<br><span class="mini">→ Bài mới có chủ đề này nên phát hành / đẩy đúng dịp. Danh sách dưới: bài đã có lịch sử, được nghe trong dịp nhiều hơn hẳn ngày thường.</span></div>`
      : `<div><b>${esc(d.name)}</b>: chưa đủ dữ liệu từ khoá cho dịp này.</div>`}</div>`;
    $("#e-grid").innerHTML = d.songs.map((s, r) => `<div class="song"><span class="rank">#${r + 1}</span>
      <a class="thumb" href="${yt(s.id)}" target="_blank" style="background-image:url(${thumb(s.id)})"></a>
      <div class="sb"><div class="st" title="${esc(s.title)}">${esc(s.title)}</div><div class="sm">${esc(s.artist)} · ${esc(s.genre)}</div>
      <span class="why" style="background:#fdf2f8;color:#db2777">nghe trong dịp ×${s.lift}</span><span class="tag">${fmt(s.n_events)} lượt</span></div></div>`).join("")
      || `<div class="empty">Không có bài đủ dữ liệu</div>`;
    const cv = await api(`/api/editorial/curve?code=${encodeURIComponent(code)}`);
    if (cv.curves && cv.curves.length) {
      const pal = ["#cbd5e1", "#f97316", "#5b5bf7"];
      chart("e-curve", {type: "line", data: {labels: cv.days.map(x => x === 0 ? "ngày lễ" : (x > 0 ? "+" + x : x)), datasets: cv.curves.map((cu, i) => ({
        label: `${esc(d.name)} ${cu.year}`, data: cu.values, borderColor: pal[(pal.length - cv.curves.length + i) % pal.length], backgroundColor: "transparent", tension: .3, pointRadius: 2}))
        .concat([{label: "mức nền", data: cv.days.map(() => 1), borderColor: "#94a3b8", borderDash: [5, 5], pointRadius: 0}])},
        options: {plugins: {legend: {position: "bottom"}, tooltip: {callbacks: {label: c => ` ${c.dataset.label}: ×${(+c.raw).toFixed(2)}`}}}, scales: {y: {title: {display: true, text: "× so với bình thường"}, beginAtZero: true}}}});
      const peak = Math.max(...cv.curves.map(cu => Math.max(...cu.values)));
      const la = (cv.launches || []).filter(x => x.n > 0).map(x => `${x.n} bài (${x.year})`).join(", ");
      $("#e-curve-note").innerHTML = `Chỉ tính các bài có từ khoá của dịp <b>đã phát hành ≥ 60 ngày trước dịp</b> (đo hiệu ứng nghe lại theo mùa). Đỉnh: <b>×${peak.toFixed(1)}</b> so với bình thường → nên đẩy lại nội dung chủ đề này <b>trước dịp vài ngày</b>.`
        + (la ? `<br>Ngoài ra có bài mới ra sát dịp: ${la} — hiệu ứng ra mắt, xem danh sách “kế hoạch” bên dưới.` : "");
    } else { charts["e-curve"]?.destroy(); $("#e-curve-note").textContent = "Không đủ bài cũ có từ khoá của dịp này để vẽ đường cong (cần ≥ 3 bài phát hành trước dịp 60 ngày)."; }
    $("#e-plan").innerHTML = table(d.plan, [{k: "title", t: "Bài"}, {k: "artist", t: "Nghệ sĩ"}, {k: "genre", t: "Thể loại"},
      {k: "uplift_TB", t: "Tăng TB (×)", num: 1, f: v => v == null ? "" : (+v).toFixed(1)}, {k: "năm_tăng", t: "Năm tăng"}, {k: "ngày", t: "Dịp tới"}]);
  });
}

// ═══════════════════ GỢI Ý HỢP TÁC ═══════════════════
function initLine() {
  $("#p-art").innerHTML = META.artists.map(a => `<option>${esc(a)}</option>`).join("");
  seg($("#p-sort"), [{v: "fan_moi", t: "Nhiều fan mới nhất"}, {v: "tong_fan", t: "Nhiều fan nhất"}, {v: "tuong_tac", t: "Nhiều tương tác nhất"}], "fan_moi", runCollab);
  $("#p-art").onchange = runCollab;
  $("#p-min").oninput = e => $("#p-min-v").textContent = e.target.value;
  $("#p-min").onchange = runCollab;
  runCollab();
}
async function runCollab() {
  await busy($("#page-line"), async () => {
    const d = await api(`/api/collab?artist=${encodeURIComponent($("#p-art").value)}&sort=${$("#p-sort").value()}&min_fans=${$("#p-min").value}`);
    const r = d.rows, me = d.me || {};
    if (!r.length) { $("#p-tab").innerHTML = `<div class="empty">Không có đối tác phù hợp</div>`; return; }
    const b = r[0];
    $("#p-kpi").innerHTML = `<div class="kpi"><span>${esc(me.artist)} hiện có</span><b>${fmt(me.fans)}</b><small style="color:var(--muted)">fan · ${fmt(me.interactions)} lượt tương tác</small></div>
      <div class="kpi"><span>Gợi ý số 1</span><b style="font-size:20px">${esc(b.artist)}</b><small style="color:var(--muted)">${esc(b.genre)}</small></div>
      <div class="kpi"><span>Fan mới mang lại</span><b>+${fmt(b.new_fans)}</b><small>+${(100 * b.new_fans / Math.max(me.fans, 1)).toFixed(0)}% so với fan hiện có</small></div>
      <div class="kpi"><span>Tổng khán giả sau hợp tác</span><b>${fmt(b.reach)}</b><small style="color:var(--muted)">${fmt(b.shared)} fan chung</small></div>`;
    const key = {fan_moi: "new_fans", tong_fan: "fans", tuong_tac: "interactions"}[$("#p-sort").value()];
    $("#p-chart-title").textContent = `Top đối tác theo ${d.sort}`;
    chart("p-bar", {type: "bar", data: {labels: r.map(x => x.artist), datasets: [
      {label: d.sort, data: r.map(x => x[key]), backgroundColor: r.map((x, i) => i < 3 ? "#5b5bf7" : "#c7c9f5"), borderRadius: 6}]},
      options: {indexAxis: "y", plugins: {legend: {display: false}}, scales: {x: {beginAtZero: true}}}});
    chart("p-scatter", {type: "bubble", data: {datasets: [{data: r.map(x => ({x: Math.max(1, x.new_fans), y: x.taste, r: 5 + 12 * Math.sqrt(x.fans / Math.max(...r.map(z => z.fans))), name: x.artist})),
      backgroundColor: r.map((x, i) => i < 3 ? "rgba(91,91,247,.75)" : "rgba(148,163,184,.55)")}]},
      options: {plugins: {legend: {display: false}, tooltip: {callbacks: {label: c => ` ${c.raw.name}: +${fmt(c.raw.x)} fan mới · hợp gu ${(+c.raw.y).toFixed(2)}`}}},
        scales: {x: {type: "logarithmic", title: {display: true, text: "fan mới mang lại (log) →"}}, y: {title: {display: true, text: "hợp gu ↑"}}}}});
    $("#p-tab").innerHTML = table(r.map((x, i) => ({...x, rank: i + 1})), [{k: "rank", t: "#", num: 1}, {k: "artist", t: "Đối tác", f: v => `<b>${esc(v)}</b>`}, {k: "genre", t: "Thể loại"},
      {k: "new_fans", t: "Fan mới mang lại", num: 1, f: v => "+" + fmt(v)}, {k: "fans", t: "Tổng fan", num: 1, f: fmt}, {k: "shared", t: "Fan chung", num: 1, f: fmt},
      {k: "interactions", t: "Lượt tương tác", num: 1, f: fmt}, {k: "subscribers", t: "Subscriber", num: 1, f: fmt}, {k: "taste", t: "Hợp gu", num: 1}]);
  });
}

// ═══════════════════ ĐÁNH GIÁ ═══════════════════
async function initEval() {
  const d = await api("/api/eval");
  const tt = d.three_tier.filter(r => r["hệ thống"]);
  const by = n => tt.find(r => r["hệ thống"] === n) || {};
  const fin = by("3 tầng · hiệu chỉnh + ngữ cảnh"), base = by("Nghệ sĩ quen → bài mới"), exp = by("3 tầng · AHP chuyên gia");
  const lg = d.lightgcn, lgd = lg.find(r => r["mô hình"] === "LightGCN + trọng số động") || {}, lgp = lg.find(r => r["mô hình"] === "LightGCN") || {};
  $("#v-kpi").innerHTML = `
    <div class="kpi"><span>Hệ 3 tầng (hiệu chỉnh) · HitRate@20</span><b>${pct(fin["HitRate@20"])}</b><small>${((fin["HitRate@20"] - base["HitRate@20"]) * 100).toFixed(1)} điểm % so với baseline mạnh nhất</small></div>
    <div class="kpi"><span>AHP chuyên gia · trúng bài cũ</span><b>${pct(exp["Hit — bài cũ"])}</b><small>gấp ${(exp["Hit — bài cũ"] / Math.max(fin["Hit — bài cũ"], 1e-9)).toFixed(1)}× bản hiệu chỉnh</small></div>
    <div class="kpi"><span>LightGCN động · Recall@20</span><b>${pct(lgd["Recall@20"])}</b><small>+${((lgd["Recall@20"] / lgp["Recall@20"] - 1) * 100).toFixed(0)}% so với LightGCN thường</small></div>
    <div class="kpi"><span>Người nghe mới · HitRate@20</span><b>${pct(fin["Hit — mới"])}</b><small>baseline ${pct(base["Hit — mới"])}</small></div>`;
  const pal = ["#cbd5e1", "#f97316", "#94a3b8", "#a78bfa", "#5b5bf7", "#22c55e"];
  chart("v-branch", {type: "bar", data: {labels: ["mới", "ít", "đủ"], datasets: tt.map((r, i) => ({label: r["hệ thống"],
    data: ["Hit — mới", "Hit — ít", "Hit — đủ"].map(k => r[k]), backgroundColor: pal[i % pal.length], borderRadius: 5}))},
    options: {plugins: {legend: {position: "bottom", labels: {boxWidth: 12, font: {size: 11}}}}, scales: {y: {beginAtZero: true, ticks: {callback: v => (100 * v).toFixed(0) + "%"}}}}});
  chart("v-newold", {type: "bar", data: {labels: tt.map(r => r["hệ thống"].replace("3 tầng · ", "3T · ")), datasets: [
    {label: "Bài mới ra", data: tt.map(r => r["Hit — bài mới ra"]), backgroundColor: "#5b5bf7", borderRadius: 5},
    {label: "Bài cũ", data: tt.map(r => r["Hit — bài cũ"]), backgroundColor: "#f97316", borderRadius: 5}]},
    options: {plugins: {legend: {position: "bottom"}}, scales: {y: {beginAtZero: true, ticks: {callback: v => (100 * v).toFixed(0) + "%"}}}}});
  chart("v-lg", {type: "bar", data: {labels: lg.map(r => r["mô hình"]), datasets: [{label: "Recall@20", data: lg.map(r => r["Recall@20"]),
    backgroundColor: lg.map(r => r["mô hình"].startsWith("LightGCN") ? "#5b5bf7" : "#cbd5e1"), borderRadius: 6}]},
    options: {indexAxis: "y", plugins: {legend: {display: false}}, scales: {x: {beginAtZero: true, ticks: {callback: v => (100 * v).toFixed(0) + "%"}}}}});

  renderLtrEval(d.ltr);
  $("#v-pairs").innerHTML = table(d.pairs, [{k: "so sánh", t: "So sánh"}, {k: "nhánh", t: "Nhánh"},
    {k: "chênh", t: "Chênh HitRate", num: 1, f: v => `${v > 0 ? "+" : ""}${(100 * v).toFixed(2)} điểm %`}, {k: "KTC95", t: "KTC 95%"},
    {k: "", t: "Kết luận", f: v => v === "✅" ? `<span class="pill ok">tốt hơn có ý nghĩa</span>` : v === "❌" ? `<span class="pill bad">kém hơn có ý nghĩa</span>` : `<span class="pill mid">không khác biệt</span>`}]);
}

function renderLtrEval(L) {
  const box = $("#v-ltr");
  const S = (L?.summary || []).filter(r => r["hệ thống"]);
  if (!S.length) { box.innerHTML = `<div class="empty">Chưa có kết quả notebook 04b — chạy 04b rồi giải nén <code>three_tier_ltr.zip</code> vào <code>processed/</code>.</div>`; return; }
  const by = n => S.find(r => r["hệ thống"] === n) || {};
  const P = by("LTR · ngữ cảnh cá nhân"), G = by("LTR · ngữ cảnh chung"), N = by("LTR · không ngữ cảnh");
  const pr = (L.pairs || []).filter(r => r["nhánh"] === "tất cả");
  const pf = w => pr.find(r => r["ý nghĩa"] === w) || {};
  const sig = r => r[""] === "✅" ? `<span class="pill ok">có ý nghĩa</span>` : r[""] === "❌" ? `<span class="pill bad">kém hơn</span>` : `<span class="pill mid">không khác biệt</span>`;
  const pfx = w => pr.find(r => (r["ý nghĩa"] || "").includes(w)) || {};
  const vb = pfx("(hệ cũ tốt nhất)"), vh = pfx("vs 3 tầng · hiệu chỉnh"), ve = pfx("vs 3 tầng · AHP chuyên gia");
  const dd = r => r["chênh"] != null ? ((r["chênh"] > 0 ? "+" : "") + (100 * r["chênh"]).toFixed(2)) : "—";
  box.innerHTML = `<div class="kpis">
    <div class="kpi"><span>Mô hình ngữ cảnh cá nhân · HitRate@20</span><b>${pct(P["HitRate@20"])}</b></div>
    <div class="kpi"><span>so với hệ cũ tốt nhất</span><b>${dd(vb)}<small style="color:var(--muted)"> điểm %</small></b>${sig(vb)}</div>
    <div class="kpi"><span>so với 3 tầng · hiệu chỉnh</span><b>${dd(vh)}<small style="color:var(--muted)"> điểm %</small></b>${sig(vh)}</div>
    <div class="kpi"><span>so với AHP chuyên gia</span><b>${dd(ve)}<small style="color:var(--muted)"> điểm %</small></b>${sig(ve)}</div></div>
    <div class="two"><div><canvas id="v-ltr-imp" height="260"></canvas></div><div>${table(S, [{k: "hệ thống", t: "Hệ thống"}, {k: "HitRate@20", t: "HitRate@20", num: 1, f: pct},
      {k: "Hit — mới", t: "mới", num: 1, f: pct}, {k: "Hit — ít", t: "ít", num: 1, f: pct}, {k: "Hit — đủ", t: "đủ", num: 1, f: pct}, {k: "Hit — bài cũ", t: "bài cũ", num: 1, f: pct}])}</div></div>
    <h3 style="margin:14px 0 8px">Chênh lệch ghép cặp: mô hình mới − từng chiến lược đang dùng</h3>${table(L.pairs, [{k: "ý nghĩa", t: "Câu hỏi"}, {k: "nhánh", t: "Nhánh"},
      {k: "chênh", t: "Chênh", num: 1, f: v => `${v > 0 ? "+" : ""}${(100 * v).toFixed(2)} điểm %`}, {k: "KTC95", t: "KTC 95%"}, {k: "", t: "", f: (v, r) => sig(r)}])}`;
  const imp = (L.importance || []).map(r => ({f: Object.values(r)[0], g: r.gain})).sort((a, b) => b.g - a.g).slice(0, 16);
  const grpOf = f => f.startsWith("ca_nhan") || f === "user_hoat_dong_buoi_nay" ? "#5b5bf7" : (f.startsWith("ngu_canh") || f.startsWith("q_") || f === "tu_khoa_dip_le") ? "#f97316" : "#94a3b8";
  chart("v-ltr-imp", {type: "bar", data: {labels: imp.map(r => r.f), datasets: [{data: imp.map(r => r.g), backgroundColor: imp.map(r => grpOf(r.f)), borderRadius: 4}]},
    options: {indexAxis: "y", plugins: {legend: {display: false}, title: {display: true, text: "Mức quan trọng đặc trưng (xanh = ngữ cảnh cá nhân, cam = ngữ cảnh chung, xám = nền)"}},
      scales: {x: {ticks: {callback: v => (100 * v).toFixed(0) + "%"}}}}});
}

// ═══════════════════ CÁCH HOẠT ĐỘNG ═══════════════════
function initHow() {
  $("#how").innerHTML = `<div class="how">
  <div class="card"><h2>1. Bức tranh chung</h2>
    <div class="flow"><div><b>Dữ liệu</b>3,78 triệu comment + lượt thêm playlist trên YouTube, 11/2024–10/2026, đã lọc spam.</div><div class="arr">→</div>
    <div><b>Tầng 1 · Phân nhánh</b>Người nghe được xếp vào nhánh <i>mới</i> (0 bài), <i>ít</i> (1–4 bài) hoặc <i>đủ</i> (≥5 bài).</div><div class="arr">→</div>
    <div><b>Tầng 2 · Ứng viên</b>Mọi bài đã phát hành trước thời điểm gợi ý, trừ bài người đó đã nghe.</div><div class="arr">→</div>
    <div><b>Tầng 3 · Xếp hạng</b>Chấm điểm 6 tiêu chí × trọng số AHP, giới hạn tối đa 3 bài/nghệ sĩ để đa dạng.</div></div>
    <div class="callout">Hiểu “nghe” = <b>comment hoặc thêm vào playlist</b>. YouTube không công khai lượt nghe của từng người, nên đây là tín hiệu quan tâm chủ động.</div></div>
  <div class="how-grid">
  <div class="card"><h2>2. Sáu tiêu chí chấm điểm</h2><ul>
    <li><b style="color:${COLORS[0]}">Liên quan (CF)</b> — độ giống gu, từ mô hình đồ thị <b>LightGCN</b> học trên ai nghe cùng bài gì (notebook 03). Cạnh gần đây nặng hơn (half-life 60 ngày).</li>
    <li><b style="color:${COLORS[1]}">Nghệ sĩ quen</b> — người nghe đã nghe nghệ sĩ này bao nhiêu bài.</li>
    <li><b style="color:${COLORS[2]}">Bài mới của nghệ sĩ quen</b> — bài vừa ra của nghệ sĩ người đó theo dõi (hành vi fan).</li>
    <li><b style="color:${COLORS[3]}">Độ mới</b> — bài càng mới điểm càng cao (giảm còn ~37% sau 60 ngày).</li>
    <li><b style="color:${COLORS[4]}">Độ hot</b> — số lượt quan tâm trong 30 ngày ngay trước.</li>
    <li><b style="color:${COLORS[5]}">Hợp ngữ cảnh</b> — bài này được nghe vào buổi / cuối tuần / mùa / dịp lễ hiện tại nhiều hơn bình thường bao nhiêu lần.
      Ở chiến lược <b>🧠 ngữ cảnh cá nhân</b>, phần này được tách theo 4 tiêu chí: 🌗 buổi, 📆 ngày trong tuần, 🍂 mùa, 🏮 dịp lễ.</li></ul>
    <p>Trên thẻ bài hát, <b>thanh màu</b> cho biết mỗi tiêu chí đóng góp bao nhiêu % điểm; nhãn <b>lý do</b> là tiêu chí đóng góp nhiều nhất.</p></div>
  <div class="card"><h2>3. Trọng số: AHP chuyên gia vs hiệu chỉnh</h2>
    <p><b>AHP chuyên gia</b>: người vận hành so sánh từng cặp tiêu chí (“bài mới của nghệ sĩ quen quan trọng gấp 4 lần độ hot”…), AHP chuyển thành trọng số và kiểm tra tính nhất quán (CR &lt; 0,1).</p>
    <p><b>Hiệu chỉnh từ dữ liệu</b>: thử ~157 bộ trọng số trên tháng 01–04/2026, giữ bộ trúng nhiều nhất cho từng nhánh.</p>
    <div class="callout amber"><b>Đánh đổi:</b> bản hiệu chỉnh trúng nhiều nhất tổng thể (49,4%) nhưng gần như chỉ gợi ý bài mới ra; bản chuyên gia trúng ít hơn (40,6%) nhưng khai thác bài cũ gấp ~4 lần. Đây là quyết định của người vận hành — đúng tinh thần DSS.</div></div>
  <div class="card"><h2>4. Người nghe mới xử lý thế nào?</h2>
    <p>Chưa có lịch sử → không có CF, không có nghệ sĩ quen. Hệ thống chuyển sang nhánh <b>mới</b> và chỉ dùng:</p>
    <ul><li><b>Độ mới</b> + <b>độ hot</b> tại đúng thời điểm (bài vừa ra và đang được nhiều người quan tâm),</li>
    <li><b>ngữ cảnh</b>: buổi, cuối tuần, dịp lễ — ví dụ dịp Tết đẩy bài có chủ đề Tết (kéo λ để thấy rõ).</li></ul>
    <p>Ngay khi họ nghe 1–4 bài → nhánh <b>ít</b>: hệ thống tính “gu” bằng <b>fold-in</b> = trung bình vector của các bài đã nghe (bài gần đây nặng hơn), không cần train lại mô hình.</p>
    <div class="callout green">Kết quả thật: với người nghe mới, hệ 3 tầng trúng <b>42%</b> so với 32% của baseline (tháng 05–10/2026).</div></div>
  <div class="card"><h2>5. What-if là gì?</h2>
    <p>What-if = <b>“nếu… thì gợi ý sẽ ra sao?”</b>. Người vận hành giả định một tình huống khác thực tế và xem danh sách thay đổi:</p>
    <ul><li>Nếu bây giờ là <b>khuya</b> thay vì sáng? Nếu là <b>dịp Tết</b>?</li>
    <li>Nếu tăng <b>λ</b> (độ mạnh ngữ cảnh) lên?</li>
    <li>Nếu đổi trọng số — ví dụ ưu tiên <b>khám phá</b> (CF) hơn <b>độ mới</b>?</li>
    <li>Hợp tác: nếu ưu tiên <b>fan mới</b> thay vì <b>tổng fan</b>, đối tác nên chọn đổi thế nào?</li></ul>
    <p>Đây là chức năng cốt lõi của một hệ hỗ trợ quyết định: máy đề xuất, con người thử các phương án và chọn.</p></div>
  </div>
  <div class="card"><h2>🧠 Mô hình ngữ cảnh cá nhân (notebook 04b)</h2>
    <p>Ở hệ 3 tầng, “hợp ngữ cảnh” là <b>một con số chung cho mọi người</b>. Phân tích 18 nghìn người nghe cho thấy ngữ cảnh mang tính <b>cá nhân</b>:
    mỗi người có giờ nghe riêng (lệch gấp 2,3 lần ngẫu nhiên), cùng một người nghe <b>nghệ sĩ khác nhau ở buổi khác nhau</b> (+19–24% so với ngẫu nhiên),
    và “thích bài mới” là đặc điểm ổn định của từng người (tương quan 0,59).</p>
    <div class="flow"><div><b>Ứng viên</b>Top-60 bài từ 3 cách chấm (hiệu chỉnh, chuyên gia, nghệ sĩ quen) → ~100–180 bài.</div><div class="arr">→</div>
    <div><b>29 đặc trưng</b>CF (LightGCN), độ mới, độ hot… + ngữ cảnh chung của bài + <b>ngữ cảnh cá nhân</b>: “người này nghe thể loại / nghệ sĩ này vào buổi này nhiều hơn mức thường của chính họ bao nhiêu”.</div><div class="arr">→</div>
    <div><b>LightGBM LambdaRank</b>Học từ tháng 01–03 cách xếp bài thật lên đầu; cây quyết định tự học tương tác → mỗi người một cách kết hợp.</div></div>
    <p><b>CF và ngữ cảnh train tách 2 tầng:</b> LightGCN học “gu” trên đồ thị người–bài (notebook 03); mô hình xếp hạng nhận điểm CF như một đặc trưng và học ngữ cảnh + cách kết hợp.
    Dữ liệu ngữ cảnh của mỗi người rất thưa nên đưa vào đồ thị sẽ làm loãng tín hiệu CF.</p>
    <p><b>Thí nghiệm loại bỏ:</b> train 3 mô hình giống hệt nhau — không ngữ cảnh / + ngữ cảnh chung / + ngữ cảnh cá nhân — rồi so trên cùng truy vấn tháng 05–10 để đo đúng phần đóng góp của ngữ cảnh cá nhân (trang Kết quả đánh giá).</p>
    <p><b>Lý do gợi ý</b> lấy từ đóng góp SHAP của từng đặc trưng, ví dụ “bạn hay nghe Ballad vào buổi khuya”.</p></div>
  <div class="card"><h2>6. Đánh giá được làm thế nào?</h2>
    <div class="flow"><div><b>① Cắt theo thời gian</b>Với mỗi tháng (ví dụ 08/2026): mô hình chỉ học dữ liệu <b>trước</b> 01/08.</div><div class="arr">→</div>
    <div><b>② Tạo “truy vấn”</b>Mỗi lần một người nghe chạm một bài <b>lần đầu</b> trong tháng = 1 truy vấn, với đúng thời điểm và ngữ cảnh lúc đó.</div><div class="arr">→</div>
    <div><b>③ Gợi ý & chấm</b>Hệ thống gợi ý top-20 tại thời điểm đó. Bài thật nằm trong top-20 → <b>trúng</b>.</div><div class="arr">→</div>
    <div><b>④ Tổng hợp</b><b>HitRate@20</b> = tỉ lệ truy vấn trúng; khoảng tin cậy 95% bằng bootstrap theo người nghe.</div></div>
    <ul><li><b>Chỉnh tham số</b> (trọng số, λ, epoch, half-life) chỉ trên tháng 01–04/2026; <b>báo cáo</b> trên 05–10/2026 → không “nhìn trộm” đáp án.</li>
    <li><b>Chênh lệch ghép cặp</b>: so 2 hệ trên <b>cùng</b> truy vấn; nếu khoảng tin cậy không chứa 0 → khác biệt có ý nghĩa.</li>
    <li><b>Baseline</b> để so: “hot 30 ngày”, “nghệ sĩ quen → bài mới”, “LightGCN một mình”.</li>
    <li>Trong trang Gợi ý, dấu <b>✅</b> là phiên bản trực quan của cách chấm này cho một người: những bài họ <b>thật sự</b> nghe trong 7 ngày sau thời điểm gợi ý (chỉ tính bài đã phát hành lúc gợi ý).</li></ul>
    <div class="callout amber"><b>Giới hạn cần nói rõ:</b> “nghe” là comment/playlist (không phải lượt nghe thật); 72% lượt quan tâm mới là bài vừa đăng nên chỉ số thưởng cho độ mới; buổi/cuối tuần/dịp lễ không cải thiện xếp hạng cá nhân sau khi đã tính đúng độ mới — giá trị của ngữ cảnh nằm ở <b>lịch biên tập</b> (bài có từ khoá Valentine được nghe gấp 15,9×, Vu Lan 9,9×, Tết 3,1× trong dịp).</div></div>
  </div>`;
}

initRec().catch(e => toast("Không kết nối được máy chủ: " + e.message));
