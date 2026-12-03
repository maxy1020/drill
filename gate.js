// 密碼鎖：題庫在 data/questions.enc.js 是密文（build.py 產生），這裡用密碼在瀏覽器解密。
// 解密成功後把金鑰存在這台裝置，下次打開不用再輸入。
(() => {
  "use strict";
  const E = window.ENC, LS = "drill-key";
  const $ = (s) => document.querySelector(s);
  const msg = (t) => ($("#gateMsg").textContent = t);
  const fromB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  const toB64 = (u) => btoa(String.fromCharCode(...u));

  async function decrypt(raw) {
    const key = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["decrypt"]);
    const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: fromB64(E.iv) }, key, fromB64(E.ct));
    return JSON.parse(new TextDecoder().decode(pt));
  }
  async function derive(pw) {
    const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(pw), "PBKDF2", false, ["deriveBits"]);
    const bits = await crypto.subtle.deriveBits(
      { name: "PBKDF2", hash: "SHA-256", salt: fromB64(E.salt), iterations: E.iter }, base, 256);
    return new Uint8Array(bits);
  }
  function open(data, raw) {
    window.QUESTIONS = data.questions;
    $("#gate").hidden = true;
    document.body.classList.remove("locked");
    const c = window.DRILL_CONFIG || {};
    window.startDrill(data.questions, { token: data.syncToken, url: c.syncUrl, code: c.syncCode || data.syncCode, key: raw });
  }

  if (!E) return msg("找不到題庫檔（data/questions.enc.js）。");
  if (!(window.crypto && crypto.subtle)) return msg("這個瀏覽器不支援解密，請改用最新版的 Safari 或 Chrome，並用 https 網址打開。");

  (async () => {
    const saved = localStorage.getItem(LS);
    if (saved) {
      try { const raw = fromB64(saved); return open(await decrypt(raw), raw); }
      catch { localStorage.removeItem(LS); msg("題庫密碼已更換，請輸入新密碼。"); }
    }
    $("#gatePw").focus();
  })();

  $("#gateForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("#gateBtn");
    btn.disabled = true; msg("解鎖中…");
    try {
      const raw = await derive($("#gatePw").value);
      const data = await decrypt(raw);
      localStorage.setItem(LS, toB64(raw));
      open(data, raw);
    } catch {
      msg("密碼不對，再試一次。");
      $("#gatePw").select();
    } finally {
      btn.disabled = false;
    }
  });
})();
