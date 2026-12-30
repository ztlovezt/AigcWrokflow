"""跑 pytest 前后对比生产库行数，验证测试隔离。用法: python _lead_db_guard.py <cmd...>"""
import os
import sqlite3
import subprocess
import sys

ROOT = r"C:\AI\Ai_Agent\AI自媒体赛道"
DB = os.path.join(ROOT, "platform", "db.sqlite3")


def counts():
    con = sqlite3.connect(DB)
    out = {}
    for t in ("core_decision", "core_artifact", "core_creativelock"):
        try:
            out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        except Exception:
            out[t] = None
    con.close()
    return out


before = counts()
print("BEFORE:", before, flush=True)

env = dict(os.environ)
env["PYTHONIOENCODING"] = "utf-8"
env["PYTHONUTF8"] = "1"
r = subprocess.run(sys.argv[1:], cwd=os.path.join(ROOT, "platform"), env=env)

after = counts()
print("AFTER :", after, flush=True)
polluted = {k: (before.get(k), after.get(k)) for k in before if before.get(k) != after.get(k)}
if polluted:
    print("!! 生产库被改动:", polluted, flush=True)
    sys.exit(2)
print("OK 生产库行数未变", flush=True)
sys.exit(r.returncode)
