"""阶段 4 全链 E2E 单一入口（L-6 / P2-L4 / P3-L3）。

串起完整回归链，任一环节失败均以非 0 退出码结束，可直接被外部流水线接管：

  1. 前端生产构建（npm run build，落正式产物目录）
  2. 前端 Vitest 单测（npm run test）
  3. 后端 Django 测试（platform/.venv python manage.py test core）
  4. 启动临时 Django runserver
  5. legacy 基线 78 条（对照组：单 HTML 备份入口 workbench-legacy，清理后自动跳过）
  6. SPA 等价回归 81 条（**正式入口** /static/workbench/index.html）
  7. 阶段 1/2/3 三层专项验收（全部打正式入口；阶段 1 的产物断言默认校验正式产物目录）
  8. 正式入口 smoke 检查（正式入口必须是 SPA；并存副本只作记录）
  9. 汇总机器可读 JSON；任一失败 -> exit 1

阶段 4 审计（A1/A3）：受测基准**统一到正式入口**，不再以并存目录 workbench-vue/ 为基准；
遗留的 workbench-legacy/ 仅作 legacy 对照，缺失时该步跳过（不判失败）。

用法（在仓库任意目录均可）：
    python platform/frontend/tests/e2e/run_all.py

可选：
    --keep-server-log     保留临时 runserver 日志路径输出
    --out-dir PATH        自定义结果目录（默认 output/baseline/e2e-<timestamp>/）
"""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2]
WORKSPACE = FRONTEND.parent.parent
PLATFORM = FRONTEND.parent
VENV_PY = PLATFORM / ".venv" / "Scripts" / "python.exe"
MANAGE_PY = PLATFORM / "manage.py"
SYSTEM_PY = Path(sys.executable)
RUN_BASELINE = FRONTEND / "tests" / "baseline" / "run_baseline.py"
CHECK_PHASE1 = FRONTEND / "tests" / "acceptance" / "check_phase1.py"
CHECK_PHASE2 = FRONTEND / "tests" / "acceptance" / "check_phase2.py"
CHECK_PHASE3 = FRONTEND / "tests" / "acceptance" / "check_phase3.py"
LEGACY_INDEX = PLATFORM / "core" / "static" / "workbench-legacy" / "index.html"
OFFICIAL_INDEX = PLATFORM / "core" / "static" / "workbench" / "index.html"
SPA_INDEX = PLATFORM / "core" / "static" / "workbench-vue" / "index.html"


def log_line(msg: str) -> None:
    print(f"[e2e {datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def run_step(name: str, cmd: list[str], cwd: Path, log_file: Path,
             env: dict | None = None, args_out: str = "") -> dict:
    """执行一个步骤；失败时返回 ok=False，由总控决定非 0 退出。

    args_out：该步结果 JSON 的落盘路径（用于把**真实用例数**回填到步骤名）。
    """
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_line(f"开始：{name}")
    with log_file.open("w", encoding="utf-8", errors="replace") as f:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            stdout=f,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    result = {
        "name": name,
        "cmd": cmd,
        "returncode": proc.returncode,
        "log": str(log_file),
        "ok": proc.returncode == 0,
    }
    # 阶段 4 审计（A6 连带修复）：步骤名里**不写死用例数**——
    # 从该步的结果 JSON 读真实 total/passed 附在名字后面，避免标签与实际脱节
    # （曾出现「legacy 基线 78 条」而实际只有 72 条断言在跑）。
    if args_out and Path(args_out).is_file():
        try:
            payload = json.loads(Path(args_out).read_text(encoding="utf-8"))
            if isinstance(payload, dict) and "total" in payload:
                result["cases_total"] = payload["total"]
                result["cases_passed"] = payload.get("passed")
                result["cases_failed"] = payload.get("failed")
                result["name"] = f"{name}（{payload.get('passed')}/{payload['total']} 条）"
        except (ValueError, OSError):
            pass
    if proc.returncode == 0:
        log_line(f"通过：{result['name']}")
    else:
        tail = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-12:]
        log_line(f"失败：{result['name']}（exit={proc.returncode}）")
        for line in tail:
            print(f"    {line}", flush=True)
    return result


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_server(url: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if 200 <= r.status < 500:  # API 可达即可，业务空态也接受
                    return True
        except Exception:
            time.sleep(0.4)
    return False


def http_text(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="阶段 4 全链 E2E")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--keep-server-log", action="store_true")
    args = ap.parse_args()

    if args.out_dir:
        out_dir = Path(args.out_dir).resolve()
    else:
        out_dir = WORKSPACE / "output" / "baseline" / f"e2e-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not VENV_PY.is_file():
        print(f"ERROR: 平台虚拟环境不存在：{VENV_PY}", file=sys.stderr)
        return 2
    # 阶段 4 审计（A1/A3）：legacy 备份是**对照组**，清理后允许缺失（该步跳过，不判失败）。

    npm = shutil.which("npm")
    if not npm:
        print("ERROR: 找不到 npm", file=sys.stderr)
        return 2

    results: list[dict] = []
    server_proc: subprocess.Popen | None = None
    port = free_port()
    base = f"http://127.0.0.1:{port}"

    try:
        # ① 构建与静态测试
        results.append(run_step(
            "前端生产构建", [npm, "run", "build"], FRONTEND, out_dir / "01-build.log"))
        results.append(run_step(
            "前端 Vitest 单测", [npm, "run", "test"], FRONTEND, out_dir / "02-vitest.log"))
        results.append(run_step(
            "后端 Django 测试", [str(VENV_PY), str(MANAGE_PY), "test", "core"],
            PLATFORM, out_dir / "03-django.log"))

        # ② 临时 Django 服务（测试期间专用端口，不影响 8000 常驻服务）
        server_log = out_dir / "runserver.log"
        log_line(f"启动临时 Django：{base}")
        server_log_handle = server_log.open("w", encoding="utf-8", errors="replace")
        server_proc = subprocess.Popen(
            [str(VENV_PY), str(MANAGE_PY), "runserver", f"127.0.0.1:{port}", "--noreload"],
            cwd=str(PLATFORM),
            stdout=server_log_handle,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if not wait_server(f"{base}/api/inbox", timeout=40):
            results.append({
                "name": "临时 Django 启动", "cmd": ["runserver"], "returncode": 999,
                "log": str(server_log), "ok": False,
            })
        else:
            results.append({
                "name": "临时 Django 启动", "cmd": ["runserver"], "returncode": 0,
                "log": str(server_log), "ok": True,
            })

            # ③ 双前端基线：legacy 对照（单 HTML 备份）+ **正式入口**（被测目标）
            # 阶段 4 审计（A1/A3）：SPA 基线与三层专项**统一打正式入口**
            # /static/workbench/index.html；并存目录 workbench-vue 不再是受测基准，
            # 避免「验收的是冻结副本、跑的是另一个入口」的口径分叉。
            # 阶段 5（P4-L1 清理）：legacy 备份已移出服务目录（归档在
            # platform/frontend/_archive/legacy-workbench-20261107/）→ 对照步自动跳过。
            legacy_base = f"{base}/static/workbench-legacy/index.html"
            official_base = f"{base}/static/workbench/index.html"
            spa_base = official_base
            results.append(run_step(
                "legacy 基线（对照：单 HTML 备份）", [str(SYSTEM_PY), str(RUN_BASELINE),
                                     "--variant", "legacy", "--base", legacy_base,
                                     "--out", str(out_dir / "baseline-legacy.json")],
                FRONTEND, out_dir / "04-baseline-legacy.log",
                args_out=str(out_dir / "baseline-legacy.json"))
                if LEGACY_INDEX.is_file() else {
                    "name": "legacy 基线（对照：单 HTML 备份）",
                    "cmd": ["skipped"], "returncode": 0, "log": "skipped",
                    "ok": True, "detail": "legacy 备份已清理（P4-L1 完成后），对照步跳过",
                })
            if not LEGACY_INDEX.is_file():
                log_line("跳过：legacy 基线对照（单 HTML 备份已于 P4-L1 清理，归档在 "
                         "platform/frontend/_archive/legacy-workbench-20261107/）")
            results.append(run_step(
                "SPA 等价回归（正式入口）", [str(SYSTEM_PY), str(RUN_BASELINE),
                                       "--variant", "spa", "--base", spa_base,
                                       "--out", str(out_dir / "baseline-spa.json")],
                FRONTEND, out_dir / "05-baseline-spa.log",
                args_out=str(out_dir / "baseline-spa.json")))

            # ④ 三层专项验收（全部打正式入口；阶段 1 的产物断言默认校验正式产物目录）
            results.append(run_step(
                "阶段 1 专项验收（正式入口 + 正式产物断言）", [str(SYSTEM_PY), str(CHECK_PHASE1),
                                        "--base", spa_base,
                                        "--out", str(out_dir / "phase1.json")],
                FRONTEND, out_dir / "06-phase1.log",
                args_out=str(out_dir / "phase1.json")))
            results.append(run_step(
                "阶段 2 专项验收（正式入口）", [str(SYSTEM_PY), str(CHECK_PHASE2),
                                        "--base", spa_base,
                                        "--out", str(out_dir / "phase2.json")],
                FRONTEND, out_dir / "07-phase2.log",
                args_out=str(out_dir / "phase2.json")))
            results.append(run_step(
                "阶段 3 专项验收（正式入口）", [str(SYSTEM_PY), str(CHECK_PHASE3),
                                        "--base", spa_base,
                                        "--out", str(out_dir / "phase3.json")],
                FRONTEND, out_dir / "08-phase3.log",
                args_out=str(out_dir / "phase3.json")))

            # ⑤ 正式入口 smoke：正式入口必须是 SPA；
            #    并存副本（workbench-vue）若仍在，只作为「待清理副本」记录，不再是受测基准。
            official_html = http_text(official_base)
            official_is_spa = '<div id="app"></div>' in official_html
            fallback_html = http_text(f"{base}/workbench-vue/") if SPA_INDEX.is_file() else ""
            fallback_present = bool(fallback_html)
            smoke = {
                "name": "正式入口 smoke（正式入口必须是 SPA）",
                "cmd": ["HTTP GET"],
                "returncode": 0 if official_is_spa else 1,
                "log": "inline",
                "ok": official_is_spa,
                "detail": {
                    "official_url": official_base,
                    "official_is_spa": official_is_spa,
                    "parallel_copy_present": fallback_present,
                    "parallel_copy_note": "并存副本待 P4-L1 退出条件满足后清理" if fallback_present else "已清理",
                },
            }
            results.append(smoke)
            log_line("通过：正式入口 smoke" if smoke["ok"] else "失败：正式入口 smoke")

    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server_proc.kill()
        try:
            server_log_handle.close()  # type: ignore[name-defined]
        except Exception:
            pass

    failed = [r for r in results if not r.get("ok")]
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "base": base,
        "out_dir": str(out_dir),
        "total_steps": len(results),
        "passed_steps": len(results) - len(failed),
        "failed_steps": len(failed),
        "results": results,
    }
    summary_path = out_dir / "e2e-summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    log_line(f"汇总：{summary['passed_steps']}/{summary['total_steps']} 步通过；结果 {summary_path}")
    if args.keep_server_log:
        log_line(f"runserver 日志：{out_dir / 'runserver.log'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
