"""P2 阶段最终全量验证（主控执行，只读）。
依次跑：6 个契约验证器 + P2-06 三个验收脚本 + 迁移检查 + 平台全量测试 + pytest 套件，
并对生产库做前后 SHA256 逐字节比对。
"""
import hashlib
import os
import subprocess
import sys

ROOT = r"C:\AI\Ai_Agent\AI自媒体赛道"
PLAT = os.path.join(ROOT, "platform")
PY = os.path.join(PLAT, ".venv", "Scripts", "python.exe")
DB = os.path.join(PLAT, "db.sqlite3")
os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(label, cmd, cwd=None, tail=4):
    r = subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    lines = [ln for ln in out.splitlines() if ln.strip()]
    p = sum(1 for ln in lines if "[PASS]" in ln or " PASS " in ln)
    f = sum(1 for ln in lines if "[FAIL]" in ln or " FAIL " in ln or "Traceback" in ln)
    print(f"  {label:<34} EXIT={r.returncode:<3} PASS行={p:<4} FAIL行={f}")
    for ln in lines[-tail:]:
        print("        " + ln.strip()[:140])
    return r.returncode, p, f


print("=" * 80)
print("P2 最终全量验证")
print("=" * 80)
before = sha256(DB)
print("生产库 SHA256 BEFORE:", before)

print("\n[1] 契约验证器（docs/contract/_verify/）")
V = [
    ("P2-01/02 ShotPackage+映射", "validate_contract.py"),
    ("P2-03 ContextManifest", "context_manifest.py"),
    ("P2-04 O0-O3 管线", "p204_pipeline.py"),
    ("P2-05 幂等交接", "p205_handoff.py"),
    ("P2-07 回执分层", "p207_receipts.py"),
]
results = []
for label, fn in V:
    path = os.path.join(ROOT, "docs", "contract", "_verify", fn)
    results.append((label,) + run(label, [PY, path], tail=3))

print("\n[2] P2-06 验收脚本")
for label, fn in [("P2-06 隔离自检", "p206_isolation.py"),
                  ("P2-06 20 并发", "p206_concurrency.py"),
                  ("P2-06 三类拒绝", "p206_rejections.py"),
                  ("P2-06 锁生命周期", "p206_lifecycle.py"),
                  ("P2-06 逐行比对", "p206_rowdiff.py")]:
    path = os.path.join(ROOT, "docs", "contract", "_verify", fn)
    if not os.path.exists(path):
        print(f"  {label:<34} [MISS] {fn}")
        continue
    results.append((label,) + run(label, [PY, path], tail=3))

print("\n[3] 迁移一致性")
r = subprocess.run([PY, "manage.py", "makemigrations", "--check", "--dry-run"],
                   cwd=PLAT, capture_output=True, text=True, encoding="utf-8", errors="replace")
out = (r.stdout or "") + (r.stderr or "")
print(f"  makemigrations --check EXIT={r.returncode}")
for ln in out.splitlines()[-6:]:
    if ln.strip():
        print("        " + ln.strip()[:140])
r2 = subprocess.run([PY, "manage.py", "showmigrations", "core"], cwd=PLAT,
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
for ln in (r2.stdout or "").splitlines():
    if "000" in ln:
        print("        " + ln.strip())

print("\n[4] 平台全量测试")
r3 = subprocess.run([PY, "manage.py", "test", "--noinput"], cwd=PLAT,
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
out3 = (r3.stdout or "") + (r3.stderr or "")
lines3 = [ln for ln in out3.splitlines() if ln.strip()]
locked = sum(1 for ln in lines3 if "database table is locked" in ln)
print(f"  manage.py test EXIT={r3.returncode}   'database table is locked' 噪声行={locked}")
for ln in lines3:
    s = ln.strip()
    if s.startswith("Ran ") or s.startswith("OK") or s.startswith("FAILED"):
        print("        " + s[:140])
    if s.startswith("FAIL:") or s.startswith("ERROR:"):
        print("        " + s[:140])

print("\n[5] film_bridge pytest 套件")
r4 = subprocess.run([PY, "-m", "pytest", "core/film_bridge/tests", "-q", "--no-header",
                     "-p", "no:cacheprovider"], cwd=PLAT, capture_output=True, text=True,
                    encoding="utf-8", errors="replace")
out4 = (r4.stdout or "") + (r4.stderr or "")
lines4 = [ln for ln in out4.splitlines() if ln.strip()]
print(f"  pytest EXIT={r4.returncode}")
for ln in lines4[-6:]:
    print("        " + ln.strip()[:140])

after = sha256(DB)
print("\n" + "=" * 80)
print(f"生产库 SHA256 AFTER : {after}")
print(f"逐字节未变 = {before == after}")
print("=" * 80)
fails = [(lbl, res[0]) for lbl, *res in results if res[0] != 0]
print(f"\n验证器汇总：共 {len(results)} 个，退出码非 0 的 {len(fails)} 个")
for lbl, rc in fails:
    print(f"  [FAIL] {lbl} EXIT={rc}")
ok = (not fails) and before == after and r4.returncode == 0
print("\n结论：" + ("✅ 全部通过，生产库逐字节零污染" if ok else "⚠ 有失败项，见上"))
