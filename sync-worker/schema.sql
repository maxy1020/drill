CREATE TABLE IF NOT EXISTS progress (
  k TEXT PRIMARY KEY,          -- sha256(同步碼)，伺服器不存同步碼本身
  data TEXT NOT NULL,          -- 合併後的 {rec, star, resetAt}
  updated INTEGER NOT NULL
);
