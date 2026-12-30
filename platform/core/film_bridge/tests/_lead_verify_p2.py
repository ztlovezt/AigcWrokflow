"""主控核验脚本：P2 阶段交付物一次性体检。只读，不改任何东西。"""
import json
import os
import sqlite3
import subprocess
import sys

ROOT = r"C:\AI\Ai_Agent\AI自媒体赛道"
PY = os.path.join(ROOT, "platform", ".venv", "Scripts", "python.exe")
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

print("=" * 78)
print("A. 数据库状态（P2-06 迁移 0008）")
print("=" * 78)
db = os.path.join(ROOT, "platform", "db.sqlite3")
con = sqlite3.connect(db)
tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
print("  含 lock/creative 的表:", [t for t in tables if "lock" in t.lower() or "creativ" in t.lower()])
dec = [r[1] for r in con.execute("PRAGMA table_info(core_decision)")]
art = [r[1] for r in con.execute("PRAGMA table_info(core_artifact)")]
print("  Decision 列:", dec)
print("  Artifact 含 revision 列:", [c for c in art if "rev" in c.lower()])
for t in ("core_decision", "core_artifact"):
    try:
        n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t} 行数: {n}")
    except Exception as e:
        print(f"  {t} 查询失败: {e}")
con.close()

print()
print("=" * 78)
print("B. 三个契约验证器实跑")
print("=" * 78)
verifiers = [
    ("P2-01/02 契约", os.path.join(ROOT, "docs", "contract", "_verify", "validate_contract.py")),
    ("P2-03 上下文清单", os.path.join(ROOT, "docs", "contract", "_verify", "context_manifest.py")),
    ("P2-04 O0-O3 管线", os.path.join(ROOT, "docs", "contract", "_verify", "p204_pipeline.py")),
]
for label, path in verifiers:
    if not os.path.exists(path):
        print(f"  [MISS] {label}: {path}")
        continue
    r = subprocess.run([PY, path], capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = [ln for ln in (r.stdout or "").splitlines() if ln.strip()][-4:]
    print(f"  {label}: EXIT={r.returncode}")
    for ln in tail:
        print("      " + ln[:150])

print()
print("=" * 78)
print("C. P2-06 并发 / 拒绝验证器实跑")
print("=" * 78)
for name in ("p206_concurrency.py", "p206_rejections.py"):
    path = os.path.join(ROOT, "docs", "contract", "_verify", name)
    if not os.path.exists(path):
        print(f"  [MISS] {name}")
        continue
    r = subprocess.run([PY, path], capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    p = sum(1 for ln in lines if "PASS" in ln)
    f = sum(1 for ln in lines if "FAIL" in ln)
    print(f"  {name}: EXIT={r.returncode}  PASS行={p} FAIL行={f}")
    for ln in lines[-6:]:
        print("      " + ln[:150])

print()
print("=" * 78)
print("D. P2-05 / P2-07 产物搜索")
print("=" * 78)
hits = []
for base, dirs, files in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in (".venv", ".venv_qa", "node_modules", ".git", "__pycache__", "build", "site-packages", ".pytest_cache")]
    for fn in files:
        low = fn.lower()
        if "handoff_t5" in low or "receipt" in low:
            hits.append(os.path.join(base, fn))
if hits:
    for h in hits:
        print("  FOUND", h.replace(ROOT + os.sep, ""))
else:
    print("  [MISS] 未找到 handoff_t5.py 或任何 receipt 产物")
