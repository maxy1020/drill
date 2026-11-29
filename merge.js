// 作答紀錄的清理與合併：網頁和同步伺服器（sync-worker）共用同一份，兩邊才會算出一樣的結果。
// 規則：同一題取時間 t 比較新的那筆；resetAt 之前的紀錄一律丟掉（清除紀錄會同步到每台裝置）。
(function (g) {
  "use strict";
  const ID = /^[A-Za-z0-9-]{1,32}$/;
  const MAX = 5000;
  const num = (v) => (typeof v === "number" && isFinite(v) && v >= 0 ? Math.floor(v) : 0);

  function clean(s) {
    s = s && typeof s === "object" ? s : {};
    const out = { rec: {}, star: {}, resetAt: num(s.resetAt) };
    let c = 0;
    for (const [id, r] of Object.entries(s.rec && typeof s.rec === "object" ? s.rec : {})) {
      if (!ID.test(id) || !r || typeof r !== "object" || ++c > MAX) continue;
      out.rec[id] = { n: num(r.n), ok: num(r.ok), last: !!r.last, t: num(r.t) };
    }
    c = 0;
    for (const [id, v] of Object.entries(s.star && typeof s.star === "object" ? s.star : {})) {
      if (!ID.test(id) || ++c > MAX) continue;
      if (v === 1 || v === true) out.star[id] = { on: true, t: 0 };          // 舊格式 {id: 1}
      else if (v && typeof v === "object") out.star[id] = { on: !!v.on, t: num(v.t) };
    }
    return out;
  }

  function newer(x, y) {
    if (!x) return y;
    if (y.t !== x.t) return y.t > x.t ? y : x;
    return (y.n || 0) > (x.n || 0) ? y : x;
  }

  function merge(a, b) {
    a = clean(a); b = clean(b);
    const resetAt = Math.max(a.resetAt, b.resetAt);
    const out = { rec: {}, star: {}, resetAt };
    for (const f of ["rec", "star"]) {
      for (const src of [a[f], b[f]]) {
        for (const id of Object.keys(src)) {
          const v = src[id];
          if (resetAt && v.t < resetAt) continue;
          out[f][id] = newer(out[f][id], v);
        }
      }
    }
    return out;
  }

  g.DrillMerge = { clean, merge };
})(typeof globalThis !== "undefined" ? globalThis : this);
