// 同步伺服器網址（Cloudflare Worker）。部署後由 scripts/deploy_sync.sh 寫入。
window.DRILL_CONFIG = window.DRILL_CONFIG || { syncUrl: "https://drill-sync.camietao.workers.dev" };
