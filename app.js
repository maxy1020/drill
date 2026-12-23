// gate.js 解密題庫後呼叫 startDrill(題目, {token, url})
window.startDrill = (ALL, cfg) => {
  "use strict";
  const KEY = "drill-v1";
  const store = load();
  const $ = (s) => document.querySelector(s);

  let deck = [], idx = 0, sess = [], flips = [], picks = new Set();
  let only = null;        // 按「刷」只練某一堂時的堂次代碼（不改上面的範圍設定）
  let ovPicks = [];       // 總覽模式：多選題還沒送出的選項

  function load() {
    try {
      const s = JSON.parse(localStorage.getItem(KEY)) || {};
      return { ...DrillMerge.clean(s), prefs: s.prefs || {} };   // clean() 也把舊格式的標記轉成 {on, t}
    } catch { return { ...DrillMerge.clean({}), prefs: {} }; }
  }
  function save() { localStorage.setItem(KEY, JSON.stringify(store)); }
  const starred = (id) => !!(store.star[id] && store.star[id].on);

  const prefs = store.prefs;
  // 科目以上方按鈕為準：已下架的科目（生死學、眼科、麻醉、放射、Anki）或沒設定過 → 急診考古
  if (![...document.querySelectorAll("#subjectSeg button")].some((b) => b.dataset.v === prefs.subject)) prefs.subject = "急診";
  prefs.bank ||= "考古";
  // 舊版只有一個 mode（隨機／順序／錯題／標記／沒做過）→ 拆成「狀態」和「出題順序」
  if (!prefs.status) prefs.status = ["wrong", "star", "fresh"].includes(prefs.mode) ? prefs.mode : "all";
  if (!prefs.order) prefs.order = prefs.mode === "order" ? "order" : "random";
  delete prefs.mode;
  prefs.qtype ||= "all";
  prefs.view ||= "one";   // one＝一題一題、all＝總覽
  prefs.lectures ||= {};

  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const rich = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const isAnki = () => prefs.subject === "Anki";
  const oneBank = () => isAnki() || ["眼科", "內科", "麻醉", "急診", "CPC"].includes(prefs.subject);   // 只有一個題庫：不分考古／共筆，堂次依群組（科目／學年）分
  // 麻醉考古可以「依堂次」「依考卷」或只看「舊考古」（各老師舊題，不含 B 屆考卷）分；各記各的選取範圍，作答紀錄跟著題號所以共用
  // 放射的舊考古是另一個題庫（bank「舊考古」），用上方的題庫切換
  const aneOld = () => prefs.subject === "麻醉" && prefs.aneBy === "舊考古";
  const byUnit = () => prefs.subject === "麻醉" && prefs.aneBy !== "考卷" && !aneOld();
  const codeOf = (q) => (byUnit() ? q.unit : q.code);
  const nameOf = (q) => (byUnit() ? q.unitName : q.lecture);
  // 急診考古：同一題在好幾屆出現過只收一次，q.papers 記下每一屆的題號（[{code, name, num}]），選到任何一屆都會出
  const inPapers = (q) => (q.papers ? q.papers : [{ code: codeOf(q), name: nameOf(q) }]);
  const picked = (q, codes) => inPapers(q).some((p) => codes.has(p.code));
  const lecOf = (q) => (q.papers ? q.papers.map((p) => `${p.code} 第 ${p.num} 題`).join("・") : nameOf(q));
  const erRank = (c) => +c.replace(/\D/g, "") + (c.startsWith("B") ? 100 : 0);   // 新的屆在前：B11 … B02、MED99、MED98
  const groupOf = (q) => (byUnit() || aneOld() || q.subject === "CPC" ? "" : q.origin);   // CPC：堂次不分組，出題者顯示在題目上方
  const poolKey = () => (byUnit() ? "麻醉|堂次" : aneOld() ? "麻醉|舊考古" : oneBank() ? prefs.subject : `${prefs.subject}|${prefs.bank}`);
  const pool = () => ALL.filter((q) => (isAnki() ? q.bank === "字卡" : q.subject === prefs.subject && (oneBank() || q.bank === prefs.bank)
    && (!aneOld() || q.origin === "各老師舊題")));
  // Anki 字卡內容是 HTML（<b>、<br>、<small>）：先全部跳脫，再只放回這幾個標籤
  const unent = (s) => s.replace(/&(lt|gt|amp|quot);/g, (m, k) => ({ lt: "<", gt: ">", amp: "&", quot: '"' }[k]));
  const safe = (s) => esc(unent(s)).replace(/&lt;(\/?)(b|strong|i|em|u|br|small|sub|sup)\s*\/?&gt;/gi, "<$1$2>");
  const SUBJ_ORDER = ["生死學", "放射線學上", "麻醉學"];

  function lectureList() {
    const m = new Map();
    for (const q of pool()) {
      for (const p of inPapers(q)) {
        const e = m.get(p.code) || { code: p.code, name: p.name, group: groupOf(q), n: 0 };
        e.n++; m.set(p.code, e);
      }
    }
    const g = (l) => (isAnki() ? SUBJ_ORDER.indexOf(l.group) : 0);
    return [...m.values()].sort((a, b) => g(a) - g(b) || (prefs.subject === "急診" ? erRank(b.code) - erRank(a.code) : a.code.localeCompare(b.code)));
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
    let group = "";
    for (const l of lectureList()) {
      if (oneBank() && l.group && l.group !== group) {
        group = l.group;
        const h = document.createElement("span");
        h.className = "chip-group"; h.textContent = group.replace("線學上", "線學");
        box.appendChild(h);
      }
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
    const sa = $("#subjActions");
    sa.innerHTML = "";
    if (oneBank() && !byUnit() && !aneOld() && !["急診", "CPC"].includes(prefs.subject)) {
      for (const subj of [...new Set(lectureList().map((l) => l.group))]) {
        const b = document.createElement("button");
        b.className = "link"; b.textContent = "只選" + (/^\d/.test(subj) ? " " : "") + subj.replace("線學上", "線學");
        b.addEventListener("click", () => {
          prefs.lectures[poolKey()] = lectureList().filter((l) => l.group === subj).map((l) => l.code);
          save(); renderChips(); renderStats();
        });
        sa.appendChild(b);
      }
    }
    if (!box.children.length) box.innerHTML = `<p class="empty">這個題庫還沒有題目。</p>`;
  }

  function renderStats() {
    const codes = new Set(selected());
    const qs = pool().filter((q) => picked(q, codes) && typeOk(q));
    let done = 0, right = 0, wrong = 0;
    for (const q of qs) {
      const r = store.rec[q.id];
      if (!r) continue;
      done++; r.last ? right++ : wrong++;
    }
    const stars = qs.filter((q) => starred(q.id)).length;
    const cell = (n, t) => `<div><b>${n}</b><span>${t}</span></div>`;
    $("#stats").innerHTML = cell(qs.length, "範圍題數") + cell(done, "做過")
      + cell(done ? Math.round((right / done) * 100) + "%" : "–", isAnki() ? "最近記得率" : "最近答對率") + cell(wrong, "錯題") + cell(stars, "標記");
    const n = qs.filter(statusOk).length;
    $("#startBtn").textContent = `開始練習（${n} 題）`;
    $("#startBtn").disabled = !n;
    renderLecs();
  }

  // ---- 按堂次練習：每一堂做到哪裡，按「刷」只練那一堂 ----
  function renderLecs() {
    const by = new Map();
    for (const q of pool()) if (typeOk(q)) for (const p of inPapers(q)) {
      const e = by.get(p.code) || { n: 0, done: 0, go: 0 };
      e.n++; if (store.rec[q.id]) e.done++; if (statusOk(q)) e.go++;
      by.set(p.code, e);
    }
    $("#lecRows").innerHTML = lectureList().map((l) => {
      const e = by.get(l.code) || { n: 0, done: 0, go: 0 };
      return `<li><span class="lec-name">${esc(l.name.replace(/^\S+\s*/, l.code + " "))}</span>
        <span class="lec-bar"><i style="width:${e.n ? (e.done / e.n) * 100 : 0}%"></i></span><small>${e.done}/${e.n}</small>
        <button class="brush" data-code="${esc(l.code)}"${e.go ? "" : " disabled"}>刷 ${e.go}</button></li>`;
    }).join("");
  }

  function refreshAll() {
    document.body.dataset.subject = prefs.subject;
    $("#bankSeg").hidden = oneBank();
    $("#aneSeg").hidden = prefs.subject !== "麻醉";
    syncSeg("aneSeg", byUnit() ? "堂次" : aneOld() ? "舊考古" : "考卷");
    $("#chipLegend").textContent = aneOld() || (!oneBank() && prefs.bank === "舊考古") ? "各老師舊題（不含 B 屆考卷，依老師／主題分）"
      : ["眼科", "內科", "麻醉", "急診"].includes(prefs.subject) && !byUnit() ? "考卷（可複選，全選就全部混在一起）" : "堂次";
    $("#aiNote").hidden = !isAnki();
    syncSeg("subjectSeg", prefs.subject);
    syncSeg("bankSeg", prefs.bank);
    for (const f of ["qtype", "status", "order"]) document.querySelectorAll(`input[name="${f}"]`).forEach((r) => (r.checked = r.value === prefs[f]));
    $("#lecTitle").textContent = $("#chipLegend").textContent.startsWith("考卷") ? "按考卷練習" : "按堂次練習";
    renderChips(); renderStats();
  }

  function shuffle(a) {
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  }

  const typeOk = (q) => prefs.qtype === "all" || (prefs.qtype === "card") === (q.type === "字卡");
  const statusOk = (q) => {
    const r = store.rec[q.id];
    return { wrong: !!r && !r.last, star: starred(q.id), fresh: !r }[prefs.status] ?? true;
  };

  function start(code = null) {
    only = code;
    const codes = new Set(only ? [only] : selected());
    let qs = pool().filter((q) => picked(q, codes) && typeOk(q) && statusOk(q));
    const m = prefs.order;
    if (m === "order" && byUnit()) qs.sort((a, b) => a.unit.localeCompare(b.unit));   // 同一堂內維持考卷順序
    if (m === "order" && qs.some((q) => q.papers)) {   // 急診：照選到的考卷、題號順序（新的屆在前）
      const order = lectureList().map((l) => l.code).filter((c) => codes.has(c));
      const pos = (q) => Math.min(...q.papers.filter((p) => codes.has(p.code)).map((p) => order.indexOf(p.code) * 1000 + p.num));
      qs.sort((a, b) => pos(a) - pos(b));
    }
    deck = m === "order" ? qs : shuffle(qs.slice());
    if (m === "weak") {   // 弱點優先：上次答錯 → 沒做過 → 上次答對；同一類裡正確率低的在前
      const w = (q) => { const r = store.rec[q.id]; return !r ? 1 : (r.last ? 2 : 0) + r.ok / (r.n || 1) / 2; };
      deck.sort((x, y) => w(x) - w(y));
    }
    idx = 0; sess = []; flips = []; ovPicks = []; show();
    if (narrow()) { $("#filters").open = false; $("#lecBox").open = false; }
  }

  // ---- 加密的題目附圖：data/img/<名稱>.bin = iv(12) + AES-GCM 密文，用解鎖題庫的同一把金鑰 ----
  const imgCache = new Map(), imgUrl = new Map();   // imgUrl：已解密好的圖，重畫卡片時直接帶 src，版面不會跳
  let imgKey = null;
  function imgTags(names, cls = "qimg") {
    return (names || []).filter((n) => /^[A-Za-z0-9-]{1,64}$/.test(n))
      .map((n) => imgUrl.has(n) ? `<img class="${cls}" src="${imgUrl.get(n)}" alt="題目附圖">` : `<img class="${cls}" data-enc="${n}" alt="題目附圖（載入中）">`).join("");
  }
  async function loadImgs(root) {
    for (const el of root.querySelectorAll("img[data-enc]")) {
      const n = el.dataset.enc;
      try {
        if (!imgCache.has(n)) imgCache.set(n, (async () => {
          imgKey ||= await crypto.subtle.importKey("raw", cfg.key, "AES-GCM", false, ["decrypt"]);
          const res = await fetch(`data/img/${n}.bin`);
          if (!res.ok) throw new Error(res.status);
          const buf = new Uint8Array(await res.arrayBuffer());
          const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: buf.slice(0, 12) }, imgKey, buf.slice(12));
          return URL.createObjectURL(new Blob([pt], { type: "image/jpeg" }));
        })());
        el.src = await imgCache.get(n); el.alt = "題目附圖"; imgUrl.set(n, el.src);
      } catch { imgCache.delete(n); el.alt = "圖片載入失敗，請檢查網路後重新整理"; }
    }
  }

  // ---- 總覽：所有題目排成一頁，每題各自作答 ----
  const narrow = () => window.matchMedia("(max-width: 860px)").matches;
  const isAll = () => prefs.view === "all";
  let imgWatch = null;
  function show() {
    document.body.dataset.view = prefs.view;
    syncSeg("viewSeg", prefs.view);
    if (imgWatch) { imgWatch.disconnect(); imgWatch = null; }
    $("#overview").innerHTML = "";
    if (!isAll() || !deck.length) { $("#ovNext").hidden = true; return render(); }
    $("#card").innerHTML = "";
    // 圖片捲到附近才下載解密（內科一次有兩百多張）
    imgWatch = new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { imgWatch.unobserve(e.target); loadImgs(e.target); }
    }), { rootMargin: "1000px 0px" });
    const frag = document.createDocumentFragment();
    deck.forEach((q, i) => {
      const el = document.createElement("article");
      el.className = "card ov"; el.dataset.i = i;
      frag.appendChild(el); ovDraw(el, i); imgWatch.observe(el);
    });
    $("#overview").appendChild(frag);
    ovProgress();
  }
  function ovProgress() {
    const d = sess.filter(Boolean);
    $("#progress").textContent = `共 ${deck.length} 題｜已答 ${d.length}｜對 ${d.filter((s) => s.ok).length}`;
    $("#ovNext").hidden = d.length === deck.length;
  }
  function ovDraw(el, i) {
    const q = deck[i], done = sess[i], fc = q.type === "字卡";
    const sel = done ? new Set(done.pick) : ovPicks[i] || new Set();
    let html = `<div class="meta"><b class="ov-n">${i + 1}</b>${metaHtml(q)}
      <button class="link ov-star" data-act="star" aria-pressed="${starred(q.id)}">${starred(q.id) ? "已標記" : "標記"}</button></div>`;
    html += fc ? `<p class="stem">${safe(q.stem)}</p>${imgTags(q.imgs)}` : stemHtml(q) + optsHtml(q, sel, done);
    if (!done) {
      html += `<div class="ov-acts">${q.type === "多選" ? `<button class="primary" data-act="submit">送出答案</button>` : ""}
        <button class="peek" data-act="peek">看答案（算答錯）</button></div>`;
    } else if (fc) {
      html += `<section class="reveal"><p class="explain fc-back">${safe(q.explain)}</p>${imgTags(q.eimgs, "qimg eimg")}
        <p class="verdict ${done.ok ? "ok" : "bad"}">${done.ok ? "改記為答對" : "看了答案，算答錯"}</p>
        ${done.ok ? "" : `<button class="peek" data-act="fix">我其實有答對</button>`}</section>`;
    } else html += revealHtml(q, done);
    el.innerHTML = html;
    if (done && !fc) paint(q, done, el);
  }
  $("#overview").addEventListener("click", (e) => {
    const b = e.target.closest("button"), el = e.target.closest(".ov");
    if (!b || !el) return;
    const i = +el.dataset.i, q = deck[i], act = b.dataset.act;
    if (act === "star") {
      toggleStar(q);
      b.setAttribute("aria-pressed", String(starred(q.id))); b.textContent = starred(q.id) ? "已標記" : "標記";
      return;
    }
    if (act === "fix") {   // 問答題看完答案後自評答對：改同一次紀錄，不多算一次
      const r = store.rec[q.id];
      if (!sess[i] || sess[i].ok || !r) return;
      sess[i].ok = true; r.ok++; r.last = true; r.t = Date.now(); save(); Sync.soon();
    } else if (sess[i]) return;
    else if (act === "peek") peek(i);
    else if (act === "submit") {
      if (!ovPicks[i] || !ovPicks[i].size) return;
      grade(i, ovPicks[i]);
    } else if (b.dataset.k) {
      if (q.type === "多選") {
        const s = (ovPicks[i] ||= new Set()), k = b.dataset.k;
        s.has(k) ? s.delete(k) : s.add(k);
        b.setAttribute("aria-pressed", String(s.has(k)));
        return;
      }
      grade(i, new Set([b.dataset.k]));
    } else return;
    ovDraw(el, i); loadImgs(el); ovProgress(); renderStats();
  });
  $("#ovNext").addEventListener("click", () => {
    const i = deck.findIndex((_, n) => !sess[n]);
    if (i >= 0) $("#overview").children[i].scrollIntoView({ block: "start" });
  });

  // ---- 判分（一題一題和總覽共用）----
  function grade(i, set) {
    const q = deck[i], pick = [...set].sort().join("");
    const ok = q.accept ? q.accept.includes(pick) : pick === q.answer.split("").sort().join("");
    sess[i] = { pick: [...set], ok };
    record(q, ok);
  }
  function peek(i) {   // 直接看答案：算答錯
    if (sess[i]) return;
    sess[i] = { pick: [], ok: false, peek: true };
    record(deck[i], false);
  }
  function toggleStar(q) {
    store.star[q.id] = { on: !starred(q.id), t: Date.now() };
    save(); renderStats(); Sync.soon();
  }

  // ---- 題目 ----
  const metaHtml = (q) => `<span class="lec">${esc(lecOf(q))}</span><span>${esc(byUnit() ? q.lecture : q.origin.replace("線學上", "線學"))}</span>
    <span>${q.type === "多選" ? "多選（可選多個）" : q.type === "字卡" ? (isAnki() ? "字卡" : "問答") : q.type}</span>`;
  const stemHtml = (q) => `<p class="stem">${rich(q.stem)}</p>`
    + (q.img && /^data:image\/(png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(q.img) ? `<img class="qimg" src="${q.img}" alt="題目附圖">` : "") + imgTags(q.imgs);
  const optsHtml = (q, sel, done) => (q.type === "是非"
    ? `<div class="tf">${["O", "X"].map((k) => optBtn(k, k === "O" ? "O　對" : "X　錯", true, sel, done)).join("")}</div>`
    : `<ul class="opts">${q.options.map((o) => `<li>${optBtn(o.k, o.t, false, sel, done)}</li>`).join("")}</ul>`);

  function render() {
    const card = $("#card");
    if (!deck.length) {
      const why = { wrong: "目前沒有答錯的題。", star: "還沒有標記任何題。", fresh: "這個範圍的題都做過了。" }[prefs.status]
        || "選取的堂次裡沒有題目。";
      card.innerHTML = `<p class="empty">${why}換個範圍或狀態，再按「開始練習」。</p>`;
      $("#progress").textContent = "";
      setNav(false); return;
    }
    if (idx >= deck.length) return renderEnd();
    const q = deck[idx], done = sess[idx];
    picks = new Set(done ? done.pick : []);
    $("#progress").textContent = `第 ${idx + 1} / ${deck.length} ${q.type === "字卡" ? "張" : "題"}`;
    if (q.type === "字卡") return renderCard(q, done);
    let html = `<div class="meta">${metaHtml(q)}</div>` + stemHtml(q) + optsHtml(q, picks, done);
    if (!done) html += `<div class="ov-acts">${q.type === "多選" ? `<button class="primary" id="submitBtn">送出答案</button>` : ""}
      <button class="peek" id="peekBtn">看答案（算答錯）</button></div>`;
    if (done) html += revealHtml(q, done);
    card.innerHTML = html;
    card.querySelectorAll(".opt").forEach((b) => b.addEventListener("click", () => choose(b.dataset.k)));
    const sb = $("#submitBtn"); if (sb) sb.addEventListener("click", submit);
    const pb = $("#peekBtn"); if (pb) pb.addEventListener("click", () => { peek(idx); render(); renderStats(); $("#nextBtn").focus({ preventScroll: true }); });
    if (done) paint(q, done);
    loadImgs(card);
    setNav(true);
    paintStar();
  }
  // ---- Anki 字卡：看正面 → 翻面 → 自評記得／不記得 ----
  function renderCard(q, done) {
    const rec = store.rec[q.id];
    let html = `<div class="meta"><span class="lec">${esc(lecOf(q))}</span><span>${esc(byUnit() ? q.lecture : q.origin.replace("線學上", "線學"))}</span>
      <span>${isAnki() ? "字卡" : "問答（翻面看答案）"}</span>${q.subject === "Anki" ? `<span class="ai-badge">A社生成</span>` : ""}</div>
      <p class="stem">${safe(q.stem)}</p>${imgTags(q.imgs)}`;
    if (!flips[idx] && !done) {
      html += `<button class="primary submit" id="flipBtn">翻面看答案</button>`;
    } else {
      html += `<section class="reveal"><p class="explain fc-back">${safe(q.explain)}</p>${imgTags(q.eimgs, "qimg eimg")}`;
      html += done
        ? `<p class="verdict ${done.ok ? "ok" : "bad"}">${done.ok ? "記得" : "不記得，之後狀態選「錯題」再複習"}</p>
           <p class="src">${esc(q.tags || "")}${rec ? `｜這張你翻過 ${rec.n} 次、記得 ${rec.ok} 次` : ""}</p>`
        : `<div class="rate"><button class="opt rate-next" id="cardNext">下一題</button><button class="opt" id="okBtn">記得</button><button class="opt" id="badBtn">不記得</button></div>
           <p class="src">直接按 Enter 或「下一題」就當作不記得（之後選「錯題」會再出現）；確定記得的才按「記得」。</p>`;
      html += `</section>`;
    }
    $("#card").innerHTML = html;
    loadImgs($("#card"));
    const fb = $("#flipBtn"); if (fb) fb.addEventListener("click", flip);
    const cn = $("#cardNext"); if (cn) cn.addEventListener("click", () => go(1));
    const ob = $("#okBtn"); if (ob) ob.addEventListener("click", () => rate(true));
    const bb = $("#badBtn"); if (bb) bb.addEventListener("click", () => rate(false));
    setNav(true);
    paintStar();
  }
  function flip() {
    if (flips[idx] || sess[idx]) return;
    flips[idx] = true; render();
    $("#cardNext").focus({ preventScroll: true });
  }
  function rate(ok) {
    const q = deck[idx];
    if (sess[idx] || !flips[idx]) return;
    sess[idx] = { pick: [], ok };
    record(q, ok);
    render(); renderStats();
    $("#nextBtn").focus({ preventScroll: true });
  }
  function record(q, ok) {
    const r = store.rec[q.id] || { n: 0, ok: 0 };
    r.n++; if (ok) r.ok++; r.last = ok; r.t = Date.now(); store.rec[q.id] = r; save(); Sync.soon();
  }

  function paintStar() {
    const q = deck[idx]; if (!q) return;
    $("#starBtn").setAttribute("aria-pressed", String(starred(q.id)));
    $("#starBtn").textContent = starred(q.id) ? "已標記" : "標記";
  }

  function optBtn(k, t, tf, sel, done) {
    const on = sel.has(k);
    return `<button class="opt" data-k="${k}" aria-pressed="${on}"${done ? " disabled" : ""}>${tf ? esc(t) : `<b>${k}</b><span>${rich(t)}</span>`}</button>`;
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
    if (sess[idx] || !picks.size) return;
    grade(idx, picks);
    render(); renderStats();
    $("#nextBtn").focus({ preventScroll: true });
  }

  function paint(q, done, root = $("#card")) {
    const ans = new Set(q.accept || q.answer.split(""));
    root.querySelectorAll(".opt").forEach((b) => {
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
    const ansText = q.type === "是非" ? (q.answer === "O" ? "O（對）" : "X（錯）") : q.accept ? q.accept.join(" 或 ") : q.answer;
    return `<section class="reveal">
      <p class="verdict ${done.ok ? "ok" : "bad"}">${done.ok ? "答對" : `${done.peek ? "看了答案，算答錯。" : "答錯，"}正確答案是 ${ansText}`}</p>
      ${years}
      <p class="explain">${rich(q.explain)}</p>${imgTags(q.eimgs, "qimg eimg")}
      <p class="src">來源：${esc(q.source)}${rec ? `｜這題你做過 ${rec.n} 次、對 ${rec.ok} 次` : ""}</p>
    </section>`;
  }

  function renderEnd() {
    const n = sess.filter(Boolean).length, ok = sess.filter((s) => s && s.ok).length;
    $("#progress").textContent = "";
    $("#card").innerHTML = `<p class="stem">${isAnki() ? `這一輪翻完了：${n} 張記得 ${ok} 張。` : `這一輪做完了：${n} 題答對 ${ok} 題。`}</p>
      <p class="empty">想再刷一次，按「再來一輪」；想專心補洞，狀態選「錯題」。</p>
      <button class="primary" id="againBtn">再來一輪</button>`;
    $("#againBtn").addEventListener("click", () => start(only));
    setNav(false);
  }

  function setNav(on) {
    ["#prevBtn", "#starBtn", "#nextBtn"].forEach((s) => ($(s).disabled = !on));
    if (on) $("#prevBtn").disabled = idx === 0;
  }
  function go(d) {
    const n = idx + d;
    if (n < 0 || n > deck.length) return;
    // 字卡翻面後沒有自評就往下 → 當作「不記得」；只有特別按「記得」的才不進錯題
    const q = deck[idx];
    if (d > 0 && q && q.type === "字卡" && flips[idx] && !sess[idx]) {
      sess[idx] = { pick: [], ok: false }; record(q, false); renderStats();
    }
    idx = n; render(); $("#card").focus({ preventScroll: true });
    if (window.matchMedia("(max-width: 860px)").matches) $(".stage").scrollIntoView({ block: "start" });
  }

  // ---- 綁定 ----
  bindSeg("subjectSeg", "subject");
  bindSeg("bankSeg", "bank");
  bindSeg("aneSeg", "aneBy");
  for (const f of ["qtype", "status", "order"]) document.querySelectorAll(`input[name="${f}"]`)
    .forEach((r) => r.addEventListener("change", () => { prefs[f] = r.value; save(); renderStats(); }));
  // 切換一題一題／總覽：同一輪題目和作答都保留
  document.querySelectorAll("#viewSeg button").forEach((b) => b.addEventListener("click", () => {
    if (prefs.view === b.dataset.v) return;
    prefs.view = b.dataset.v; save();
    if (!isAll()) idx = Math.max(0, deck.findIndex((_, n) => !sess[n]));
    show();
  }));
  $("#lecRows").addEventListener("click", (e) => {
    const b = e.target.closest(".brush"); if (!b) return;
    start(b.dataset.code); $(".stage").scrollIntoView({ block: "start" });
  });
  $("#startBtn").addEventListener("click", () => { start(); if (narrow()) $(".stage").scrollIntoView({ block: "start" }); });
  $("#allLectures").addEventListener("click", () => { prefs.lectures[poolKey()] = lectureList().map((l) => l.code); save(); renderChips(); renderStats(); });
  $("#noLectures").addEventListener("click", () => { prefs.lectures[poolKey()] = []; save(); renderChips(); renderStats(); });
  $("#prevBtn").addEventListener("click", () => go(-1));
  $("#nextBtn").addEventListener("click", () => go(1));
  $("#starBtn").addEventListener("click", () => {
    const q = deck[idx]; if (!q) return;
    toggleStar(q); paintStar();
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
    if (e.metaKey || e.ctrlKey || e.altKey || (/INPUT|TEXTAREA/.test(e.target.tagName) && e.target.type !== "radio")) return;
    if (isAll()) return;   // 總覽用點的
    const q = deck[idx]; if (!q) return;
    const k = e.key.toUpperCase();
    if (q.type === "字卡" && !sess[idx] && idx < deck.length) {
      if (k === " " || (k === "ENTER" && (e.target.tagName !== "BUTTON" || e.target.id === "nextBtn" || e.target.id === "cardNext"))) {
        e.preventDefault();
        return flips[idx] ? go(1) : flip();   // Enter：翻面 → 下一張
      }
      if (flips[idx] && (k === "1" || k === "O")) return rate(true);
      if (flips[idx] && (k === "2" || k === "X")) return rate(false);
    }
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
    code: cfg.code || "",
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
      const body = JSON.stringify({ token: cfg.token, code: this.code, state: { rec: store.rec, star: store.star, hide: store.hide, resetAt: store.resetAt } });
      try {
        const res = await fetch(cfg.url.replace(/\/$/, "") + "/sync", {
          method: "POST", headers: { "Content-Type": "text/plain" }, body,
          keepalive: keepalive && body.length < 60000,
        });
        if (!res.ok) throw new Error(res.status === 401 ? "同步伺服器拒絕連線：密碼已更換，請重新整理頁面。" : `同步伺服器回應 ${res.status}`);
        const { state } = await res.json();
        Object.assign(store, DrillMerge.merge(store, state)); // 送出後這段期間的新作答也一起保留
        save(); renderStats(); paintStar();
        // 只在開頁後第一次同步、還沒作答時重排（別台裝置的錯題／標記會影響題目範圍）；之後的同步不換題
        if (this.first && !sess.some(Boolean) && !ovPicks.length && (prefs.status !== "all" || prefs.order === "weak")) start(only);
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
  $("#syncNow").addEventListener("click", () => Sync.run());
  document.addEventListener("visibilitychange", () => {
    if (!Sync.code) return;
    if (document.visibilityState === "hidden") { clearTimeout(Sync.timer); Sync.run(true); }
    else Sync.run();   // 回到這個分頁時，抓別台裝置的新紀錄
  });

  refreshAll();
  start();
  $("#resetBtn").textContent = resetLabel();
  if (Sync.code) Sync.run(); else status("off");
};
