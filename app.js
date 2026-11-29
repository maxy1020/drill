// gate.js 解密題庫後呼叫 startDrill(題目, {token, url})
window.startDrill = (ALL, cfg) => {
  "use strict";
  const KEY = "drill-v1";
  const SYNC_KEY = "drill-sync-code";
  const store = load();
  const $ = (s) => document.querySelector(s);

  let deck = [], idx = 0, sess = [], picks = new Set();

  function load() {
    try {
      const s = JSON.parse(localStorage.getItem(KEY)) || {};
      return { ...DrillMerge.clean(s), prefs: s.prefs || {} };   // clean() 也把舊格式的標記轉成 {on, t}
    } catch { return { ...DrillMerge.clean({}), prefs: {} }; }
  }
  function save() { localStorage.setItem(KEY, JSON.stringify(store)); }
  const starred = (id) => !!(store.star[id] && store.star[id].on);

  const prefs = store.prefs;
  prefs.subject ||= "生死學";
  prefs.bank ||= "考古";
  prefs.mode ||= "random";
  prefs.lectures ||= {};

  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const rich = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const poolKey = () => `${prefs.subject}|${prefs.bank}`;
  const pool = () => ALL.filter((q) => q.subject === prefs.subject && q.bank === prefs.bank);

  function lectureList() {
    const m = new Map();
    for (const q of pool()) {
      const e = m.get(q.code) || { code: q.code, name: q.lecture, n: 0 };
      e.n++; m.set(q.code, e);
    }
    return [...m.values()].sort((a, b) => a.code.localeCompare(b.code));
  }
  function selected() {
    const all = lectureList().map((l) => l.code);
    const s = prefs.lectures[poolKey()];
    return s ? s.filter((c) => all.includes(c)) : all;
  }

  // ---- 上方切換 ----
  function syncSeg(id, val) {
    document.querySelectorAll(`#${id} button`).forEach((b) => b.setAttribute("aria-checked", String(b.dataset.v === val)));
  }
  function bindSeg(id, field) {
    document.querySelectorAll(`#${id} button`).forEach((b) => b.addEventListener("click", () => {
      prefs[field] = b.dataset.v; save(); refreshAll(); start();
    }));
  }

  function renderChips() {
    const sel = new Set(selected());
    const box = $("#lectureChips");
    box.innerHTML = "";
    for (const l of lectureList()) {
      const b = document.createElement("button");
      b.className = "chip";
      b.setAttribute("aria-pressed", String(sel.has(l.code)));
      b.title = l.name;
      b.innerHTML = `${esc(l.name.replace(/^\S+\s*/, l.code + " "))}<small>${l.n}</small>`;
      b.addEventListener("click", () => {
        sel.has(l.code) ? sel.delete(l.code) : sel.add(l.code);
        prefs.lectures[poolKey()] = [...sel]; save(); renderChips(); renderStats();
      });
      box.appendChild(b);
    }
    if (!box.children.length) box.innerHTML = `<p class="empty">這個題庫還沒有題目。</p>`;
  }

  function renderStats() {
    const codes = new Set(selected());
    const qs = pool().filter((q) => codes.has(q.code));
    let done = 0, right = 0, wrong = 0;
    for (const q of qs) {
      const r = store.rec[q.id];
      if (!r) continue;
      done++; r.last ? right++ : wrong++;
    }
    const pct = qs.length ? Math.round((done / qs.length) * 100) : 0;
    const stars = qs.filter((q) => starred(q.id)).length;
    $("#stats").innerHTML = `
      <div class="meter" aria-hidden="true"><i style="width:${pct}%"></i></div>
      <table>
        <tr><td>選取範圍題數</td><td>${qs.length}</td></tr>
        <tr><td>做過</td><td>${done}（${pct}%）</td></tr>
        <tr><td>最近一次答對</td><td>${right}</td></tr>
        <tr><td>最近一次答錯</td><td>${wrong}</td></tr>
        <tr><td>標記</td><td>${stars}</td></tr>
      </table>`;
  }

  function refreshAll() {
    document.body.dataset.subject = prefs.subject;
    syncSeg("subjectSeg", prefs.subject);
    syncSeg("bankSeg", prefs.bank);
    document.querySelectorAll('input[name="mode"]').forEach((r) => (r.checked = r.value === prefs.mode));
    renderChips(); renderStats();
  }

  function shuffle(a) {
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  }

  function start() {
    const codes = new Set(selected());
    let qs = pool().filter((q) => codes.has(q.code));
    const m = prefs.mode;
    if (m === "wrong") qs = qs.filter((q) => store.rec[q.id] && !store.rec[q.id].last);
    if (m === "star") qs = qs.filter((q) => starred(q.id));
    if (m === "fresh") qs = qs.filter((q) => !store.rec[q.id]);
    deck = m === "order" ? qs : shuffle(qs.slice());
    idx = 0; sess = []; render();
    if (window.matchMedia("(max-width: 860px)").matches) $("#filters").open = false;
  }

  // ---- 題目 ----
  function render() {
    const card = $("#card");
    if (!deck.length) {
      const why = { wrong: "目前沒有答錯的題。", star: "還沒有標記任何題。", fresh: "這個範圍的題都做過了。" }[prefs.mode]
        || "選取的堂次裡沒有題目。";
      card.innerHTML = `<p class="empty">${why}換個範圍或模式，再按「用這個範圍開始」。</p>`;
      $("#progress").textContent = "";
      setNav(false); return;
    }
    if (idx >= deck.length) return renderEnd();
    const q = deck[idx], done = sess[idx];
    picks = new Set(done ? done.pick : []);
    $("#progress").textContent = `第 ${idx + 1} / ${deck.length} 題`;
    const typeLabel = q.type === "多選" ? "多選（可選多個）" : q.type;
    let html = `<div class="meta"><span class="lec">${esc(q.lecture)}</span><span>${esc(q.origin)}</span><span>${typeLabel}</span></div>
      <p class="stem">${rich(q.stem)}</p>`;
    if (q.type === "是非") {
      html += `<div class="tf">${["O", "X"].map((k) => optBtn(k, k === "O" ? "O　對" : "X　錯", true)).join("")}</div>`;
    } else {
      html += `<ul class="opts">${q.options.map((o) => `<li>${optBtn(o.k, o.t)}</li>`).join("")}</ul>`;
      if (q.type === "多選" && !done) html += `<button class="primary submit" id="submitBtn">送出答案</button>`;
    }
    if (done) html += revealHtml(q, done);
    card.innerHTML = html;
    card.querySelectorAll(".opt").forEach((b) => b.addEventListener("click", () => choose(b.dataset.k)));
    const sb = $("#submitBtn"); if (sb) sb.addEventListener("click", submit);
    if (done) paint(q, done);
    setNav(true);
    paintStar();
  }
  function paintStar() {
    const q = deck[idx]; if (!q) return;
    $("#starBtn").setAttribute("aria-pressed", String(starred(q.id)));
    $("#starBtn").textContent = starred(q.id) ? "已標記" : "標記";
  }

  function optBtn(k, t, tf) {
    const on = picks.has(k);
    return `<button class="opt" data-k="${k}" aria-pressed="${on}"${sess[idx] ? " disabled" : ""}>${tf ? esc(t) : `<b>${k}</b><span>${rich(t)}</span>`}</button>`;
  }

  function choose(k) {
    const q = deck[idx];
    if (sess[idx]) return;
    if (q.type === "多選") {
      picks.has(k) ? picks.delete(k) : picks.add(k);
      document.querySelectorAll(".opt").forEach((b) => b.setAttribute("aria-pressed", String(picks.has(b.dataset.k))));
      return;
    }
    picks = new Set([k]); submit();
  }

  function submit() {
    const q = deck[idx];
    if (sess[idx] || !picks.size) return;
    const pick = [...picks].sort().join("");
    const ok = pick === q.answer.split("").sort().join("");
    sess[idx] = { pick: [...picks], ok };
    const r = store.rec[q.id] || { n: 0, ok: 0 };
    r.n++; if (ok) r.ok++; r.last = ok; r.t = Date.now(); store.rec[q.id] = r; save(); Sync.soon();
    render(); renderStats();
    $("#nextBtn").focus();
  }

  function paint(q, done) {
    const ans = new Set(q.answer.split(""));
    document.querySelectorAll(".opt").forEach((b) => {
      const k = b.dataset.k;
      if (ans.has(k)) {
        b.classList.add("is-right");
        if (q.type === "多選" && !done.pick.includes(k)) b.classList.add("is-missed");
      } else if (done.pick.includes(k)) b.classList.add("is-wrong");
    });
  }

  function revealHtml(q, done) {
    const rec = store.rec[q.id];
    let years = "";
    if (q.bank === "考古" && q.repeat > 0) {
      years = `<div class="years" aria-label="考過 ${q.repeat} 屆">${"<span></span>".repeat(Math.min(q.repeat, 12))}<em>這個考點考過 ${q.repeat} 屆</em></div>`;
    } else if (q.direction) {
      years = `<p class="src">考古方向：${esc(q.direction)}</p>`;
    }
    const ansText = q.type === "是非" ? (q.answer === "O" ? "O（對）" : "X（錯）") : q.answer;
    return `<section class="reveal">
      <p class="verdict ${done.ok ? "ok" : "bad"}">${done.ok ? "答對" : `答錯，正確答案是 ${ansText}`}</p>
      ${years}
      <p class="explain">${rich(q.explain)}</p>
      <p class="src">來源：${esc(q.source)}${rec ? `｜這題你做過 ${rec.n} 次、對 ${rec.ok} 次` : ""}</p>
    </section>`;
  }

  function renderEnd() {
    const n = sess.filter(Boolean).length, ok = sess.filter((s) => s && s.ok).length;
    $("#progress").textContent = "";
    $("#card").innerHTML = `<p class="stem">這一輪做完了：${n} 題答對 ${ok} 題。</p>
      <p class="empty">想再刷一次，按「再來一輪」；想專心補洞，左邊選「只刷錯過的題」。</p>
      <button class="primary" id="againBtn">再來一輪</button>`;
    $("#againBtn").addEventListener("click", start);
    setNav(false);
  }

  function setNav(on) {
    ["#prevBtn", "#starBtn", "#nextBtn"].forEach((s) => ($(s).disabled = !on));
    if (on) $("#prevBtn").disabled = idx === 0;
  }
  function go(d) {
    const n = idx + d;
    if (n < 0 || n > deck.length) return;
    idx = n; render(); $("#card").focus({ preventScroll: true });
    if (window.matchMedia("(max-width: 860px)").matches) $(".stage").scrollIntoView({ block: "start" });
  }

  // ---- 綁定 ----
  bindSeg("subjectSeg", "subject");
  bindSeg("bankSeg", "bank");
  document.querySelectorAll('input[name="mode"]').forEach((r) => r.addEventListener("change", () => { prefs.mode = r.value; save(); }));
  $("#startBtn").addEventListener("click", start);
  $("#allLectures").addEventListener("click", () => { prefs.lectures[poolKey()] = lectureList().map((l) => l.code); save(); renderChips(); renderStats(); });
  $("#noLectures").addEventListener("click", () => { prefs.lectures[poolKey()] = []; save(); renderChips(); renderStats(); });
  $("#prevBtn").addEventListener("click", () => go(-1));
  $("#nextBtn").addEventListener("click", () => go(1));
  $("#starBtn").addEventListener("click", () => {
    const q = deck[idx]; if (!q) return;
    store.star[q.id] = { on: !starred(q.id), t: Date.now() };
    save(); paintStar(); renderStats(); Sync.soon();
  });
  $("#resetBtn").addEventListener("click", () => {
    const b = $("#resetBtn");
    if (b.dataset.armed) {
      store.rec = {}; store.star = {}; store.resetAt = Date.now(); save(); Sync.soon(0);
      delete b.dataset.armed; b.textContent = "已清除作答紀錄"; renderStats(); start(); return;
    }
    b.dataset.armed = "1";
    b.textContent = Sync.code ? "再按一次確認清除（同步的裝置也會一起清除，無法復原）" : "再按一次確認清除（無法復原）";
    setTimeout(() => { delete b.dataset.armed; b.textContent = resetLabel(); }, 4000);
  });
  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || /INPUT|TEXTAREA/.test(e.target.tagName)) return;
    const q = deck[idx]; if (!q) return;
    const k = e.key.toUpperCase();
    if (k === "ENTER") {
      if (e.target.tagName === "BUTTON" && e.target.id !== "nextBtn") return; // 讓聚焦的按鈕自己處理
      e.preventDefault();
      if (!sess[idx] && q.type === "多選" && picks.size) submit(); else if (sess[idx]) go(1);
      return;
    }
    if (k === "ARROWLEFT") return go(-1);
    if (k === "ARROWRIGHT" && sess[idx]) return go(1);
    if (k === "S") return $("#starBtn").click();
    if (sess[idx]) return;
    if (q.type === "是非" && (k === "O" || k === "X")) return choose(k);
    if (q.type !== "是非") {
      const i = /^[1-6]$/.test(k) ? +k - 1 : "ABCDEF".indexOf(k);
      if (i >= 0 && q.options[i]) choose(q.options[i].k);
    }
  });

  // ---- 跨裝置同步 ----
  const resetLabel = () => (Sync.code ? "清除作答紀錄（所有同步裝置）" : "清除這台裝置的作答紀錄");
  const Sync = {
    code: localStorage.getItem(SYNC_KEY) || "",
    timer: 0, busy: false, again: false, first: true,
    soon(ms = 1500) {
      if (!this.code) return;
      clearTimeout(this.timer); this.timer = setTimeout(() => this.run(), ms);
    },
    async run(keepalive = false) {
      if (!this.code) return;
      if (!cfg.url) return status("err", "網站還沒設定同步伺服器（config.js）。");
      if (this.busy) { this.again = true; return; }
      this.busy = true; status("busy");
      const body = JSON.stringify({ token: cfg.token, code: this.code, state: { rec: store.rec, star: store.star, resetAt: store.resetAt } });
      try {
        const res = await fetch(cfg.url.replace(/\/$/, "") + "/sync", {
          method: "POST", headers: { "Content-Type": "text/plain" }, body,
          keepalive: keepalive && body.length < 60000,
        });
        if (!res.ok) throw new Error(res.status === 401 ? "同步伺服器拒絕連線：密碼已更換，請重新整理頁面。" : `同步伺服器回應 ${res.status}`);
        const { state } = await res.json();
        Object.assign(store, DrillMerge.merge(store, state)); // 送出後這段期間的新作答也一起保留
        save(); renderStats(); paintStar();
        if (this.first && !sess.some(Boolean) && ["wrong", "star", "fresh"].includes(prefs.mode)) start();
        this.first = false;
        status("ok");
      } catch (e) {
        status("err", e instanceof TypeError ? "連不到同步伺服器，作答先存在這台裝置，恢復連線後會自動補上。" : e.message);
      } finally {
        this.busy = false;
        if (this.again) { this.again = false; this.soon(300); }
      }
    },
  };
  function status(s, msg = "") {
    const t = { off: "未開啟", busy: "同步中…", ok: "已同步", err: "未同步" }[s];
    $("#syncDot").dataset.s = s;
    $("#syncState").textContent = s === "ok" ? `${t} ${new Date().toTimeString().slice(0, 5)}` : t;
    $("#syncMsg").textContent = msg;
  }
  function showSync() {
    $("#syncOffView").hidden = !!Sync.code;
    $("#syncOnView").hidden = !Sync.code;
    $("#syncCode").textContent = Sync.code;
    $("#resetBtn").textContent = resetLabel();
    if (!Sync.code) status("off");
  }
  const normCode = (s) => s.toUpperCase().replace(/\s+/g, "");
  function link(code) {
    code = normCode(code);
    if (!/^[A-Z0-9-]{8,64}$/.test(code)) {
      $("#syncMsg").textContent = "同步碼至少 8 個字，只能用英文字母、數字和「-」。"; return;
    }
    Sync.code = code; localStorage.setItem(SYNC_KEY, code); Sync.first = true;
    showSync(); Sync.run();
  }
  function newCode() {
    const a = "ABCDEFGHJKMNPQRSTUVWXYZ23456789", r = crypto.getRandomValues(new Uint8Array(16));
    return [0, 4, 8, 12].map((i) => [...r.slice(i, i + 4)].map((x) => a[x % a.length]).join("")).join("-");
  }
  $("#syncJoin").addEventListener("click", () => link($("#syncInput").value));
  $("#syncInput").addEventListener("keydown", (e) => { if (e.key === "Enter") link($("#syncInput").value); });
  $("#syncNew").addEventListener("click", () => link(newCode()));
  $("#syncNow").addEventListener("click", () => Sync.run());
  $("#syncOff").addEventListener("click", () => {
    Sync.code = ""; localStorage.removeItem(SYNC_KEY); showSync();
    $("#syncMsg").textContent = "這台裝置已停止同步，紀錄仍保留在這台裝置上。";
  });
  $("#syncCopy").addEventListener("click", async () => {
    const url = location.href.split("#")[0] + "#sync=" + Sync.code;
    try { await navigator.clipboard.writeText(url); $("#syncMsg").textContent = "已複製。在平板打開這個連結、輸入密碼，就會自動連上同一組紀錄。"; }
    catch { $("#syncMsg").textContent = url; }
  });
  document.addEventListener("visibilitychange", () => {
    if (!Sync.code) return;
    if (document.visibilityState === "hidden") { clearTimeout(Sync.timer); Sync.run(true); }
    else Sync.run();   // 回到這個分頁時，抓別台裝置的新紀錄
  });

  const hashCode = (location.hash.match(/sync=([A-Za-z0-9-]+)/) || [])[1];
  if (hashCode) history.replaceState(null, "", location.pathname + location.search);
  refreshAll();
  start();
  showSync();
  if (hashCode && normCode(hashCode) !== Sync.code) link(hashCode); else if (Sync.code) Sync.run();
};
