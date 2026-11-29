#!/usr/bin/env python3
"""從題庫檔隨機抽題 ID（固定種子，可重現）。用法：python3 scripts/sample_ids.py 每檔題數 檔案…"""
import random, re, sys
n = int(sys.argv[1])
for f in sys.argv[2:]:
    ids = re.findall(r"^## (\S+)", open(f, encoding="utf-8").read(), re.M)
    print(f, " ".join(sorted(random.Random(f"verify-{f}").sample(ids, min(n, len(ids))))))
