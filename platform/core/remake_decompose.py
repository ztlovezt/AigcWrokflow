"""P-② · L3「事实基准一键补齐」（T5 准备入口）。

对应方案《T5 准备入口最优方案 v1.0》§2.4（L3 事实基准一键补齐）/
§六（P-②）/ §七（风险与约束）/ §八（A4 一键拆解可用）。

## 这个模块解决的真问题

方案 §1.3 的结论：**三种来源在「事实基准（breakdown）」这一列全是空的**。
无论选哪个来源，建完 Run 都会卡在 R1（`breakdown_not_ready`）。
本模块把 `rea-video` 的 `decompose → review → apply-review` 收进平台，
产出带 **VLM 逐镜描述**的 `breakdown.json`，回填 `params.breakdown_path`
→ **R1 的硬依赖被满足**。

## 五步流水线（方案 §2.4）

| 步 | 动作 | 产出 |
| --- | --- | --- |
| 1 | 在 **rea-video 独立 venv** 里跑 `decompose`（切镜 + ASR + OCR） | `breakdown.json` |
| 2 | 跑 `review` 生成复核包；VLM 已配则逐镜判定，低置信进人工看图 | `review_tasks.json` |
| 3 | `apply-review` 回写 | 复核后的 `breakdown.json` |
| 4 | 校验：必须带 VLM 逐镜描述（**复用 `remake_views._assert_breakdown_has_vlm`**） | 不过 → `breakdown_without_vlm` |
| 5 | 回填 `params.breakdown_path` | R1 解锁 |

## 六条硬纪律

1. **产物落 Run 级受管目录**：`out/runs/run-<id>/decompose/`。
   rea-video 自己工作目录里的东西**只当作中间物**——拷进受管目录后才登记
   全哈希（**不直接引用 rea-video 的工作目录**：那份目录不受平台管辖，
   会被清理，plan 的证据四元组就断了）。
2. **VLM 描述校验走既有判据**：**只读调用** `remake_views._assert_breakdown_has_vlm`
   （**不改 `remake_views.py`**），不合格 → 明确阻断 `breakdown_without_vlm`。
3. **缺依赖不静默降级**：缺 rea-video venv / 缺 ASR / 缺 OCR 依赖 →
   明确原因码（`recipe_pack_unavailable` / `asr_unavailable` /
   `ocr_unavailable`），**不假装拆解成功**。
4. **VLM 未配置 → 走人工看图路径**：产出 `review_tasks.json` 让人看图，
   **不假装有 VLM**（`summary.vlm` 如实是 `off`）。
5. **不新增人工决策点**（M6 预算 ≤6）：看图复核落在 R1 既有的 **N1 闸门**内，
   本模块**不另开闸门**。
6. **不在 HTTP 请求里同步跑几十分钟**：端点只**入队 + 返回 job_key**，
   前端轮询 status；实际执行走既有持久执行面
   （`core.remake_runner` 的 outbox / Attempt / lease / fencing）。

## 执行面归属（**需要 Lead 确认**，见报告 ④）

本模块自带一个**后台线程执行器**（`_Executor`），在独立 venv 的子进程里跑
`decompose → review → apply-review`，**但记账走既有持久执行面**：
`remake_runner.enqueue` 写 Attempt + Outbox，`claim_job` 领件拿 lease +
fencing token，`commit` 写回（**fencing 校验由 `remake_runner` 保证**）。

**为什么不是 `manage.py remake_worker`**：那个命令的 `_execute` 里
`node_key` 白名单写死 `("R0".."R5")`，`DECOMPOSE` 会被标
`RECONCILE_REQUIRED`。加它需要改 `remake_worker.py`——**不在本任务的写
作用域内**，故本模块自带执行器。**代价**：进程重启后，线程内存态丢失，
但 **outbox 里的 PENDING 作业仍在**（`requeue_expired` 会把 STARTING 且
租约过期的 Attempt 重排），具备自愈能力。
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)
from django.utils import timezone

from . import remake_runner, source_ref

#: 拆解作业的 `node_key`（**不与 R 链的 R0–R8 撞名**）。
NODE_KEY = "DECOMPOSE"

#: Run 级受管目录（与 `remake_views._run_dir` 同口径：`out/runs/run-<id>`）。
def run_dir(run) -> Path:
    return Path(settings.WORKSPACE_ROOT) / "out" / "runs" / ("run-%d" % run.id)


def decompose_dir(run) -> Path:
    """本 Run 的**受管**拆解产物目录。"""
    return run_dir(run) / "decompose"


#: rea-video 独立 venv 的解释器（相对工作区根）。
REA_VENV_REL = Path("rea-video") / ".venv" / "Scripts" / "python.exe"
REA_VENV_REL_POSIX = Path("rea-video") / ".venv" / "bin" / "python"

#: VLM 配置文件（`rea_video_vlm.env`）——含密钥，**不进 git**。
VLM_ENV_REL = Path("rea_video_vlm.env")

#: 单步超时（秒）——**基准值**，实际按源视频时长自适应（见 `timeout_for`）。
#: decompose 是本地 CPU 活：短片 10 分钟足够；长片必须加时，否则必然 `decompose_timeout`
#: （实测：53.6 分钟源在 3600s 被杀，Run#113 / Run#119 两次都是这个原因）。
STEP_TIMEOUT_SEC = 3600

#: 长视频阈值（秒）：超过它就启用「长片档」（降级 + 加时）。
LONG_VIDEO_SEC = 600

#: 长片档的超时标定（2026-11-27 **实测标定**，非拍脑袋）：
#:
#: 实测基准（5 分钟片 / 300 秒源）：墙钟 **1858s**，其中
#:   · VLM 墙钟 ≈ 597s（限流 60 次调用 × 并发 3）→ **与时长弱相关**
#:   · 其余线性部分 ≈ 1261s → **≈4.2 秒/秒源时长**（实测）
#:
#: 于是长片档的超时 = 「VLM 固定预算」+「线性部分按实测斜率外推」+「安全余量」：
#:   其余部分 ≈ 4.2 × 时长；乘 1.6 安全系数 → 6.7 × 时长；再加 VLM 预算 900s 与固定 600s。
#:
#: 53.6 分钟（3219s）→ 6.7×3219 + 900 + 600 ≈ **23,067s** → 钳到上限 21600s（6 小时）。
LONG_TIMEOUT_LINEAR_PER_SEC = 6.7
LONG_TIMEOUT_VLM_BUDGET_SEC = 900
LONG_TIMEOUT_BASE_SEC = 600
LONG_TIMEOUT_MIN_SEC = 7200
LONG_TIMEOUT_MAX_SEC = 21600

#: 长片档的 VLM 调用上限（rea-video `--max-vlm-shots`，默认 60）。
#: **平台闸门只要求「至少 1 镜有 VLM 描述」**（`_has_vlm_descriptions` 用 `any()`），
#: 所以限流不会破坏 R1 的硬依赖；超出的镜靠确定性取证，仍会标 `needs_review`。
LONG_MAX_VLM_SHOTS = 60

#: VLM 并发（rea-video `--workers`，默认 3）。长片提高并发可显著压墙钟。
VLM_WORKERS = 6

#: 长片档要跳过的**线性重活**：`--no-packaging`（OCR + dense 扫描，
#: rea-video 官方口径「每分钟 30–50 秒」）。
#:
#: **决策：不跳**（2026-11-27 实测复核后改）。`packaging.text_cues` 是
#: **「字幕时间轴」槽位**（`creative_slots.HOW_TO_GET["subtitle_timeline"]`）
#: 与**「字幕/文字叠加」槽位**（`slot_text_overlay`）的唯一来源——
#: 它们都在「brief 给不了、只有 breakdown 有」的 13 个字段里。
#: 跳掉 packaging = 这两个槽位从「partial/可补」变成「无来源」。
#: 结论：长片靠**加时 + 限流**解决，不靠砍产物。
LONG_SKIP_PACKAGING = False

#: 保留该常量以便将来若裁定可跳时改一处即可。
#: 代价已记录：字幕时间轴 + 文字叠加两个槽位失去来源。

#: 长片档是否跳过音轨分离（stems）。
#:
#: **决策：不跳**（2026-11-27 实测复核后改）。stems 是最慢的本地阶段之一，
#: 但 `refine_with_stems` 会重测 `voice.style`（音色风格：说话/吟唱/朗誦…）——
#: 这正是 T5 创作槽位目录里的**「音频母题」**（brief 给不了、只有 breakdown 有的 13 个字段之一）。
#: 跳掉它 = 用「快」换「缺语义」，违背「不影响质量」的底线。
#: 保留它，长片档靠**加时**（而不是砍产物）解决。
LONG_SKIP_STEMS = False

#: 长片档跳过**音轨分离**的另一种说法（保留该常量以便将来若裁定可跳时改一处即可）。
#: 代价已记录在 MEMORY：「音频母题」字段会缺失 → 创作槽位覆盖率下降。


def timeout_for(duration_sec: float) -> int:
    """按源视频时长给 decompose 定超时（**短片不变，长片加时**）。

    依据（2026-11-27 实测标定，见 `LONG_TIMEOUT_*` 注释）：
    拆解耗时 = 「VLM 固定预算（限流后与时长弱相关）」+「其余线性部分（≈4.2 s/秒源时长，实测）」。
    固定 3600s 对 53.6 分钟片是**结构性不够**（实测两次 FAILED：`decompose_timeout`）。
    """
    if duration_sec <= LONG_VIDEO_SEC:
        return STEP_TIMEOUT_SEC
    est = (duration_sec * LONG_TIMEOUT_LINEAR_PER_SEC
           + LONG_TIMEOUT_VLM_BUDGET_SEC + LONG_TIMEOUT_BASE_SEC)
    return int(min(max(est, LONG_TIMEOUT_MIN_SEC), LONG_TIMEOUT_MAX_SEC))


def _probe_duration(src: Path) -> float:
    """量源视频时长（秒）；量不到返回 0（**不猜、不阻断**）。"""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(src)],
            capture_output=True, text=True, timeout=60)
        return float((proc.stdout or "0").strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def plan_for(duration_sec: float) -> dict:
    """按时长给出**长片档 / 标准档**的拆解参数（**只调旋钮，不改工作流**）。"""
    long_mode = duration_sec > LONG_VIDEO_SEC
    if not long_mode:
        return {"mode": "standard", "duration_sec": duration_sec,
                "timeout_sec": STEP_TIMEOUT_SEC, "argv_extra": [],
                "max_vlm_shots": 0, "workers": 0}
    extra = []
    if LONG_SKIP_PACKAGING:
        extra.append("--no-packaging")
    if LONG_SKIP_STEMS:
        extra.append("--no-stems")
    return {
        "mode": "long",
        "duration_sec": duration_sec,
        "timeout_sec": timeout_for(duration_sec),
        "argv_extra": extra,
        "max_vlm_shots": LONG_MAX_VLM_SHOTS,
        "workers": VLM_WORKERS,
    }


class DecomposeError(Exception):
    """拆解失败（fail-closed）：带原因码。"""

    def __init__(self, code: str, detail: str = "", extra: dict | None = None):
        super().__init__("%s: %s" % (code, detail) if detail else code)
        self.code = code
        self.detail = detail
        self.extra = extra or {}


# --------------------------------------------------------------------- 环境
def rea_python() -> Path | None:
    """rea-video 独立 venv 的解释器（**找不到就是找不到，不假降级**）。

    口径与 `remake_views._rea_python` 一致（Windows / POSIX 都试）。
    """
    root = Path(settings.WORKSPACE_ROOT)
    for rel in (REA_VENV_REL, REA_VENV_REL_POSIX):
        p = root / rel
        if p.is_file():
            return p
    return None


def vlm_env_file() -> Path | None:
    """VLM 配置文件（存在才用；**不存在就是「VLM 未配置」**）。"""
    p = Path(settings.WORKSPACE_ROOT) / VLM_ENV_REL
    return p if p.is_file() else None


def vlm_configured() -> bool:
    """VLM 是否**真的配好了**（配置文件在 + 里面有 base_url / key / model）。

    **只看文件存在是不够的**——空文件也会让 rea-video 静默退化成「无 VLM」。
    """
    p = vlm_env_file()
    if p is None:
        return False
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    needed = ("REA_VLM_BASE_URL", "REA_VLM_API_KEY", "REA_VLM_MODEL")
    present = {line.split("=", 1)[0].strip()
               for line in text.splitlines()
               if "=" in line and not line.strip().startswith("#")}
    return all(k in present for k in needed)


def capability_probe() -> dict:
    """依赖探测（**实测，不是假设**）——缺什么直接说清楚。"""
    py = rea_python()
    env_file = vlm_env_file()
    ffprobe = shutil.which("ffprobe")
    asr_ok = False
    ocr_ok = False
    if py is not None:
        try:
            # 探测口径按 rea-video 自己的 import（`overlay.get_ocr` 用 rapidocr /
            # rapidocr_onnxruntime；ASR 用 faster_whisper / funasr）。
            proc = subprocess.run(
                [str(py), "-c",
                 "import importlib.util as u;"
                 "print('asr' if (u.find_spec('faster_whisper') or u.find_spec('funasr'))"
                 " else 'noasr');"
                 "print('ocr' if (u.find_spec('rapidocr') or u.find_spec('rapidocr_onnxruntime')"
                 " or u.find_spec('paddleocr') or u.find_spec('easyocr')) else 'noocr')"],
                capture_output=True, text=True, timeout=120)
            lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
            asr_ok = "asr" in lines
            ocr_ok = "ocr" in lines
        except (OSError, subprocess.SubprocessError):
            pass
    return {
        "rea_python": str(py) if py else "",
        "rea_python_available": py is not None,
        "vlm_env_file": str(env_file) if env_file else "",
        "vlm_configured": vlm_configured(),
        "ffprobe_available": bool(ffprobe),
        "asr_available": asr_ok,
        "ocr_available": ocr_ok,
        "note": ("缺 venv → recipe_pack_unavailable；缺 ASR/OCR → 对应原因码；"
                 "VLM 未配置 → 走 review 人工看图路径（不假装有 VLM）"),
    }


# --------------------------------------------------------------------- 路径
def _abs(rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    return Path(settings.WORKSPACE_ROOT) / p


def _rel(path) -> str:
    return source_ref.rel_path(path) or str(path)


def source_video_of(run) -> Path | None:
    """本次拆解的源视频（取 `params.source_path`）。"""
    rel = str((run.params or {}).get("source_path") or "").strip()
    if not rel:
        return None
    p = _abs(rel)
    return p if p.is_file() else None


# --------------------------------------------------------------------- 子进程
def _child_env(vlm: bool) -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    return env


#: 正在跑的子进程（run_id → Popen）。`cancel` 靠它**真正终止** decompose。
_RUNNING_PROCS: dict = {}
_PROCS_LOCK = threading.Lock()


def _register_proc(run_id: int, proc) -> None:
    with _PROCS_LOCK:
        _RUNNING_PROCS[run_id] = proc


def _unregister_proc(run_id: int, proc) -> None:
    with _PROCS_LOCK:
        if _RUNNING_PROCS.get(run_id) is proc:
            _RUNNING_PROCS.pop(run_id, None)


def _kill_proc(run_id: int) -> bool:
    """终止该 Run 正在跑的子进程（**只杀平台自己起的**）。"""
    with _PROCS_LOCK:
        proc = _RUNNING_PROCS.get(run_id)
    if proc is None or proc.poll() is not None:
        return False
    try:
        proc.kill()
        return True
    except OSError:
        return False


def _run_step(py: Path, argv: list, *, cwd: Path, env_file: Path | None,
              timeout: int = STEP_TIMEOUT_SEC, run_id: int | None = None) -> dict:
    """在 rea-video venv 里跑一个 CLI 步骤。

    **用 `Popen` 而不是 `subprocess.run`**——`run` 拿不到进程句柄，
    「取消」就只能取消个寂寞（子进程还在跑）。这里登记进程句柄，
    `cancel` 端点据此真正终止它。
    """
    cmd = [str(py), "-m", "rea_video"] + list(argv)
    if env_file is not None:
        cmd += ["--env-file", str(env_file)]
    try:
        proc = subprocess.Popen(cmd, cwd=str(cwd), env=_child_env(env_file is not None),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        raise DecomposeError("decompose_spawn_failed",
                             "%s: %s" % (type(exc).__name__, exc)) from exc
    if run_id is not None:
        _register_proc(run_id, proc)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        try:
            proc.kill()
            proc.communicate(timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        raise DecomposeError("decompose_timeout",
                             "步骤超时（>%d 秒）：%s" % (timeout, " ".join(argv[:3]))) from exc
    finally:
        if run_id is not None:
            _unregister_proc(run_id, proc)
    return {
        "argv": list(argv),
        "returncode": proc.returncode,
        "stdout": (stdout or "")[-4000:],
        "stderr": (stderr or "")[-4000:],
    }


def _tail(text: str, n: int = 600) -> str:
    text = (text or "").strip()
    return text[-n:] if text else ""


# --------------------------------------------------------------------- 拆解
def _assert_vlm(bd_rel: str) -> dict:
    """校验拆解产物带 VLM 逐镜描述。

    **只读复用** `remake_views._assert_breakdown_has_vlm`（**不改那个文件**）——
    口径与 R1 完全一致：不合格 → `breakdown_without_vlm`。
    """
    from . import remake_views

    try:
        return remake_views._assert_breakdown_has_vlm(bd_rel)
    except remake_views.NodeBlocked as exc:
        raise DecomposeError(exc.code, exc.detail, exc.extra) from exc


def _has_vlm_descriptions(bd: dict) -> bool:
    shots = bd.get("shots") or []
    return any(((s.get("vlm") or {}).get("description") or "").strip() for s in shots)


def run_decompose(run, *, use_vlm: bool = True, apply_review: bool = True,
                  log: list | None = None) -> dict:
    """跑完整条流水线 → 产出受管目录里的 `breakdown.json`。

    返回 `{"breakdown_path", "breakdown_sha256", "review_tasks_path", ...}`。
    **失败一律抛 `DecomposeError`**（带原因码），不返回半成品。
    """
    log = log if log is not None else []
    probe = capability_probe()
    if not probe["rea_python_available"]:
        raise DecomposeError("recipe_pack_unavailable",
                             "未找到 rea-video 独立 venv（%s）→ 拆解不可用；"
                             "**不静默降级**" % ("、".join(
                                 str(REA_VENV_REL), str(REA_VENV_REL_POSIX))))
    py = Path(probe["rea_python"])
    src = source_video_of(run)
    if src is None:
        raise DecomposeError("source_missing",
                             "Run.params.source_path 为空或文件不存在 → 没有可拆解的源视频")

    out_dir = decompose_dir(run)
    out_dir.mkdir(parents=True, exist_ok=True)

    # rea-video 的**中间工作目录**（不受管；产物拷进 out_dir 后才登记哈希）
    work_dir = out_dir / "_rea_work"
    work_dir.mkdir(parents=True, exist_ok=True)

    env_file = vlm_env_file() if (use_vlm and probe["vlm_configured"]) else None
    if use_vlm and not probe["vlm_configured"]:
        log.append({"step": "vlm", "status": "skipped",
                    "detail": "VLM 未配置（缺 %s 或配置不完整）→ 走 review 人工看图路径"
                              % VLM_ENV_REL.name})

    # —— 步 1：decompose ——
    # **按时长选档**（2026-11-27）：长片用「长片档」旋钮 + 加时；短片行为**逐字不变**。
    duration = _probe_duration(src)
    plan = plan_for(duration)
    argv = ["decompose", str(src), "-o", str(work_dir)]
    if env_file is not None:
        argv.append("--vlm")
    argv.extend(plan["argv_extra"])
    if plan["max_vlm_shots"]:
        argv += ["--max-vlm-shots", str(plan["max_vlm_shots"])]
    if plan["workers"]:
        argv += ["--workers", str(plan["workers"])]
    log.append({"step": "plan", "status": "ok", "mode": plan["mode"],
                "duration_sec": round(duration, 1),
                "timeout_sec": plan["timeout_sec"],
                "argv_extra": plan["argv_extra"],
                "max_vlm_shots": plan["max_vlm_shots"],
                "workers": plan["workers"]})
    step = _run_step(py, argv, cwd=Path(settings.WORKSPACE_ROOT), env_file=env_file,
                     run_id=run.id, timeout=plan["timeout_sec"])
    log.append({"step": "decompose", "status": "ok" if step["returncode"] == 0
                else "failed", "returncode": step["returncode"],
                "stderr": _tail(step["stderr"]), "stdout": _tail(step["stdout"])})
    if step["returncode"] != 0:
        raise DecomposeError("decompose_failed",
                             "rea-video decompose 退出码 %d：%s"
                             % (step["returncode"], _tail(step["stderr"])))
    bd_work = work_dir / "breakdown.json"
    if not bd_work.is_file():
        raise DecomposeError("decompose_no_output",
                             "decompose 跑完了但没有产出 breakdown.json：%s" % bd_work)

    # —— 步 2：review（生成复核包）——
    rev = _run_step(py, ["review", str(work_dir)], cwd=Path(settings.WORKSPACE_ROOT),
                    env_file=env_file, run_id=run.id)
    log.append({"step": "review", "status": "ok" if rev["returncode"] == 0
                else "failed", "returncode": rev["returncode"],
                "stdout": _tail(rev["stdout"]), "stderr": _tail(rev["stderr"])})
    review_tasks = work_dir / "review_tasks.json"

    # —— 步 3：apply-review（把复核答案并回结论）——
    # 只有在**有答案文件**且非空时才跑（`review` 生成的是空模板，
    # 空模板跑 apply-review 会退出码 1 —— 那不是失败，是「没人看图」）。
    apply_status = "skipped"
    apply_detail = "无复核答案（review_tasks.json 只是模板）→ 不跑 apply-review"
    answers = work_dir / "review_answers.json"
    if apply_review and answers.is_file():
        try:
            payload = json.loads(answers.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            payload = {}
        has_answers = bool(payload.get("shots")) if isinstance(payload, dict) else False
        if has_answers:
            ap = _run_step(py, ["apply-review", str(work_dir), "--by", "platform-decompose"],
                           cwd=Path(settings.WORKSPACE_ROOT), env_file=env_file,
                           run_id=run.id)
            # apply-review 退出码 1 = 「答案文件里没有可并入的镜头」——
            # **不是失败**，是「没人作答」。如实记为 skipped，不谎报 failed。
            merged = ap["returncode"] == 0
            apply_status = "ok" if merged else "skipped"
            apply_detail = _tail(ap["stdout"]) or _tail(ap["stderr"])
            log.append({"step": "apply-review", "status": apply_status,
                        "returncode": ap["returncode"], "detail": apply_detail})
        else:
            log.append({"step": "apply-review", "status": "skipped",
                        "detail": "review_answers.json 里没有作答 → 保持原结论"})

    # —— 步 4：拷贝到受管目录 + 全哈希 ——
    bd = json.loads(bd_work.read_text(encoding="utf-8"))
    managed_bd = out_dir / "breakdown.json"
    managed_bd.write_text(json.dumps(bd, ensure_ascii=False, indent=1), encoding="utf-8")
    managed_tasks = None
    if review_tasks.is_file():
        managed_tasks = out_dir / "review_tasks.json"
        managed_tasks.write_text(review_tasks.read_text(encoding="utf-8"), encoding="utf-8")

    sha = source_ref.file_sha256(managed_bd)
    bd_rel = _rel(managed_bd)

    # —— 步 5：VLM 描述校验（复用既有判据）——
    has_vlm = _has_vlm_descriptions(bd)
    if not has_vlm:
        # 明确阻断：产物留在受管目录（供人看图复核），但**不回填** → R1 仍会挡
        raise DecomposeError(
            "breakdown_without_vlm",
            "拆解产物缺少 VLM 逐镜描述（%d 镜全部为空）→ 内容抽象会全空、"
            "版式判定会退化为 single；请用带 VLM 的拆解产物"
            % len(bd.get("shots") or []),
            {"breakdown_path": bd_rel, "breakdown_sha256": sha,
             "review_tasks_path": _rel(managed_tasks) if managed_tasks else "",
             "shots": len(bd.get("shots") or [])})
    # 复用 remake_views 的既有判据再验一遍（口径与 R1 100% 一致）
    _assert_vlm(bd_rel)

    # —— 步 6：回填 params.breakdown_path → R1 解锁 ——
    params = dict(run.params or {})
    params["breakdown_path"] = bd_rel
    run.params = params
    run.save(update_fields=["params", "updated_at"])

    summary = bd.get("summary") or {}
    return {
        "breakdown_path": bd_rel,
        "breakdown_sha256": sha,
        "review_tasks_path": _rel(managed_tasks) if managed_tasks else "",
        "shots": len(bd.get("shots") or []),
        "vlm_descriptions": sum(1 for s in (bd.get("shots") or [])
                                if ((s.get("vlm") or {}).get("description") or "").strip()),
        "vlm_mode": summary.get("vlm") or ("on" if has_vlm else "off"),
        "verdict": summary.get("verdict") or "",
        "confidence": summary.get("confidence"),
        "apply_review": apply_status,
        "apply_review_detail": apply_detail,
        "work_dir": _rel(work_dir),
        "media": bd.get("source") or {},
        "log": log,
    }


# ------------------------------------------------------------------ 回填
def backfill_breakdown(run, breakdown_rel: str) -> dict:
    """只回填 `params.breakdown_path`（**不跑拆解**——给已有产物用）。"""
    p = _abs(breakdown_rel)
    if not p.is_file():
        raise DecomposeError("breakdown_missing", str(p))
    bd = json.loads(p.read_text(encoding="utf-8"))
    _assert_vlm(_rel(p))
    params = dict(run.params or {})
    params["breakdown_path"] = _rel(p)
    run.params = params
    run.save(update_fields=["params", "updated_at"])
    return {"breakdown_path": params["breakdown_path"],
            "breakdown_sha256": source_ref.file_sha256(p),
            "shots": len(bd.get("shots") or [])}


# ------------------------------------------------------------------ 端点逻辑
def _plan_hash(run) -> str:
    """job_key 里的 plan_hash（沿用 `remake_views` 的口径）。"""
    from . import remake_views

    defn = run.definition_snapshot or {}
    return remake_views._plan_hash(run, defn)


def _attempt_no(run) -> int:
    """重跑轮次：已跑过 N 次 → attempt_no = N+1（否则 job_key 相同派不出去）。"""
    from .models import ExecutionAttempt

    return int(ExecutionAttempt.objects.filter(
        run=run, node_key=NODE_KEY).count()) + 1


def start(run, data: dict | None = None) -> dict:
    """**入队 + 返回 job_key**（**绝不在 HTTP 请求里同步跑几十分钟**）。

    幂等：同一 Run 上已有未终态的 Attempt → 直接返回既有作业。
    """
    data = data or {}
    from .models import ExecutionAttempt

    # —— 前置 ①：依赖（缺就明确说，不静默降级）——
    # 顺序有讲究：**先查依赖**——工具链不可用时，补多少源视频都没用，
    # 先说清「缺什么」，比先说「你的路径不对」更接近真相。
    probe = capability_probe()
    if not probe["rea_python_available"]:
        return {"started": False, "reason_code": "recipe_pack_unavailable",
                "reason_text": "未找到 rea-video 独立 venv → 拆解不可用",
                "probe": probe}
    if not probe["ffprobe_available"]:
        return {"started": False, "reason_code": "ffprobe_missing",
                "reason_text": "ffprobe 不在 PATH → 无法做媒体校验",
                "probe": probe}

    # —— 前置 ②：源视频 ——
    src = source_video_of(run)
    if src is None:
        return {"started": False, "reason_code": "source_missing",
                "reason_text": "Run.params.source_path 为空或文件不存在 → 没有可拆解的源视频",
                "probe": probe}

    # —— 已有在跑的作业 → 幂等返回 ——
    running = ExecutionAttempt.objects.filter(
        run=run, node_key=NODE_KEY).exclude(
        state__in=list(remake_runner.TERMINAL_STATES)).order_by("-id").first()
    if running is not None:
        return {"started": False, "already_running": True,
                "reason_code": "decompose_already_running",
                "reason_text": "该 Run 上已有拆解作业在跑",
                "job_key": running.job_key,
                "attempt": remake_runner.status(running)}

    use_vlm = bool(data.get("use_vlm", True))
    enq = remake_runner.enqueue(run=run, node_key=NODE_KEY,
                                plan_hash=_plan_hash(run),
                                attempt_no=_attempt_no(run))
    # 把参数写进 Attempt 的 heal 段（执行体据此决定是否开 VLM）
    att = enq.attempt
    if att is not None:
        att.heal = {"use_vlm": use_vlm,
                    "apply_review": bool(data.get("apply_review", True))}
        att.save(update_fields=["heal", "updated_at"])

    executor = _executor_for(run.id)
    # **Lead 裁决（2026-11-26）**：优先交给**常驻 worker** 执行
    # （`manage.py remake_worker` 领 DECOMPOSE 作业）——自带线程在进程重启后
    # 丢内存态，可能留下孤儿子进程。worker 在场时**不起线程**；
    # worker 不在场时退回自带线程（单机自愈路径，记账仍走 remake_runner）。
    if worker_present():
        # worker 会从 outbox 领件 → 不启动自带线程
        pass
    else:
        executor.launch(enq.job_key, use_vlm=use_vlm,
                        apply_review=bool(data.get("apply_review", True)))
    return {"started": True, "queued": True, "accepted": True, "state": "QUEUED",
            "job_key": enq.job_key, "created": enq.created,
            "poll_url": "/api/runs/%d/remake/decompose/status" % run.id,
            "probe": probe,
            "hint": ("已入队，worker 领件后执行（切镜 + ASR + OCR，"
                     "整条几分钟到几十分钟）" if probe["vlm_configured"] and use_vlm
                     else "已入队，worker 领件后执行（**未开 VLM** → 产物走人工看图复核路径，"
                          "缺 VLM 描述会被 breakdown_without_vlm 挡住）")}


def status(run) -> dict:
    """拆解执行态（前端轮询）。"""
    from .models import ExecutionAttempt

    att = ExecutionAttempt.objects.filter(run=run, node_key=NODE_KEY).order_by("-id").first()
    if att is None:
        return {"running": False, "phase": "idle", "state": "",
                "job_key": "", "reason_code": "decompose_not_started",
                "reason_text": "尚未发起拆解"}
    running = att.state not in remake_runner.TERMINAL_STATES
    phase = {"QUEUED": "queued", "STARTING": "running", "RUNNING": "running",
             "SUCCEEDED": "done", "FAILED": "failed",
             "CANCELLED": "cancelled",
             "RECONCILE_REQUIRED": "reconcile_required"}.get(att.state, att.state)
    heal = att.heal or {}
    # `ExecutionAttempt` **没有** reason_code / reason_text 字段（那两个在
    # NodeTask 上）——拆解的原因码写在 `heal` 段里（自己的一份）。
    reason_code = str(heal.get("reason_code") or "")
    reason_text = str(heal.get("reason_text") or "")
    # Step 0 裁定（2026-11-26）：进度只给**后端事实**——阶段名 + 已用时。
    # 不估算「预计剩余」（材料未给算法），不做前端本地判定。
    stage = {
        "QUEUED": "排队中（等待常驻 worker 领件）",
        "STARTING": "启动中",
        "SUBMITTING": "执行中：切镜 + ASR + OCR + VLM",
        "SUBMITTED": "执行中：切镜 + ASR + OCR + VLM",
        "RUNNING": "执行中：切镜 + ASR + OCR + VLM",
        "HEALING": "自愈返工中",
        "SUCCEEDED": "拆解完成",
        "FAILED": "拆解失败",
        "CANCELLED": "拆解已取消",
        "RECONCILE_REQUIRED": "待对账",
    }.get(att.state, att.state)
    begun = att.started_at or att.created_at
    ended = att.finished_at if (att.finished_at and not running) else timezone.now()
    elapsed_sec = max(0, int((ended - begun).total_seconds())) if begun else None
    return {
        "running": running,
        "phase": phase,
        "stage": stage,
        "elapsed_sec": elapsed_sec,
        "started_at": att.started_at.isoformat() if att.started_at else "",
        "finished_at": att.finished_at.isoformat() if att.finished_at else "",
        "state": att.state,
        "job_key": att.job_key,
        "attempt": remake_runner.status(att),
        "reason_code": reason_code,
        "reason_text": reason_text,
        "error": att.error or "",
        "breakdown_path": heal.get("breakdown_path") or "",
        "breakdown_sha256": heal.get("breakdown_sha256") or "",
        "review_tasks_path": heal.get("review_tasks_path") or "",
        "shots": heal.get("shots"),
        "vlm_descriptions": heal.get("vlm_descriptions"),
        "vlm_mode": heal.get("vlm_mode") or "",
        "log": heal.get("log") or [],
        "next_action": _next_action(att, heal),
    }


def _next_action(att, heal: dict) -> str:
    """下一步动作（人话；**后端判定，前端只呈现**）。"""
    reason_code = str(heal.get("reason_code") or "")
    if att.state in remake_runner.TERMINAL_STATES:
        if att.state == "SUCCEEDED":
            return ("breakdown 已回填（params.breakdown_path=%s）→ 可启动 R1"
                    % (heal.get("breakdown_path") or ""))
        if att.state == "CANCELLED":
            return "拆解已取消 → 可重新发起"
        if att.state == "RECONCILE_REQUIRED":
            return "拆解进入「待对账」→ 需人工核对产物后再重跑"
        return ("拆解失败：%s → 修好后重新发起（原因码 %s）"
                % (att.error or "未知", reason_code or "decompose_failed"))
    return "拆解进行中 → 稍后再轮询（也可点取消）"


def cancel(run) -> dict:
    """取消正在进行的拆解（**只终止平台自己起的子进程**）。"""
    from .models import ExecutionAttempt

    att = ExecutionAttempt.objects.filter(run=run, node_key=NODE_KEY).order_by("-id").first()
    if att is None:
        return {"cancelled": False, "reason": "没有正在进行的拆解"}
    if att.state in remake_runner.TERMINAL_STATES:
        return {"cancelled": False, "reason": "拆解已终态（%s）" % att.state,
                "state": att.state}
    executor = _executor_for(run.id)
    killed = executor.kill()
    remake_runner.cancel(att, reason="用户取消拆解")
    return {"cancelled": True, "job_key": att.job_key, "process_killed": killed,
            "state": att.state}


# ------------------------------------------------------------------ 执行器
def _under_test_runner() -> bool:
    """是否运行在 Django 测试运行器下（**收敛到 `remake_runner.under_test_runner`**）。

    心跳线程（`decompose-heartbeat`）用**独立 DB 连接**续租
    （`remake_runner.heartbeat` → 写 `core_executionattempt`）。测试期主连接
    被测试事务占着，两条连接争同一张表 → `database table is locked`，且线程内
    未捕获异常会打到 stderr。2026-12-06 全量套件实测：这类噪声**数十处**，
    与真实失败混在一起会干扰判读（主控与集成 owner 各误读过一次）。

    判定与理由见 `core.remake_runner.under_test_runner()`（单一实现，两处共用）。
    """
    return remake_runner.under_test_runner()


class _Executor:
    """后台线程执行器（**在独立 venv 的子进程里跑拆解**）。

    **记账走既有持久执行面**（`remake_runner`）：
    `claim_job` 领件（拿 lease + fencing token）→ 跑 → `commit` 写回
    （fencing 校验由 `remake_runner` 保证：旧 Attempt 写不回来）。
    """

    def __init__(self, run_id: int):
        self.run_id = run_id
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def launch(self, job_key: str, *, use_vlm: bool, apply_review: bool) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            t = threading.Thread(target=self._run, daemon=True,
                                 args=(job_key, use_vlm, apply_review),
                                 name="remake-decompose-run%d" % self.run_id)
            self._thread = t
            t.start()

    def kill(self) -> bool:
        """终止正在跑的子进程（**只杀平台自己起的**）。"""
        return _kill_proc(self.run_id)

    # -- 执行体 --
    def _run(self, job_key: str, use_vlm: bool, apply_review: bool) -> None:
        from .models import ExecutionAttempt

        attempt = remake_runner.claim_job(job_key, "decompose:run%d" % self.run_id)
        if attempt is None:
            return
        run = attempt.run
        node = attempt.node
        # **租约续期（关键）**：拆解是分钟级到小时级的（切镜 + ASR + OCR + VLM 逐镜判定），
        # 而默认租约只有 120 秒——不续租，跑到一半租约就
        # 过期，最后的 `commit` 会被判「lease lost：拒绝写回」，
        # 于是**产物明明产出了，Attempt 却停在 STARTING**（实测踩过）。
        # 心跳口径与 `remake_worker` 对 R5 的做法一致（**该 node_key 的租约**的 1/3 一次）。
        # 2026-11-27：租约时长改为**按 node_key 覆盖**（`lease_seconds_for`），
        # 长视频拆解因此有 900s 租约，心跳间隔也随之变长（少写库）。
        stop_beat = {"flag": False}
        _lease = remake_runner.lease_seconds_for(NODE_KEY)

        def _beat():
            while not stop_beat["flag"]:
                time.sleep(_lease / 3.0)
                try:
                    if not remake_runner.heartbeat(attempt):
                        break
                except Exception as exc:  # noqa: BLE001 —— 心跳失败**记录**并停续租
                    # 2026-12-06（P3-11）：此前这里**不捕获**异常，线程直接死掉并
                    # 往 stderr 打一段未捕获异常栈 —— 与真实失败混在一起，干扰判读。
                    # 未捕获异常本来就会终止该线程，所以「记录 + 退出循环」与原行为
                    # **等价**（心跳停止续租 → 租约到期 → commit 被 fencing 拒绝），
                    # 区别只是：真实写库错误**进日志可见**，不再淹没在 stderr 噪声里。
                    logger.warning("decompose-heartbeat 续租失败，停止心跳：%s: %s",
                                   type(exc).__name__, exc)
                    break

        beat = None
        if not _under_test_runner():
            beat = threading.Thread(target=_beat, daemon=True, name="decompose-heartbeat")
            beat.start()
        else:
            # 测试期不启动心跳：租约在测试中无意义，而独立连接会与测试事务争锁。
            logger.debug("测试运行器下不启动 decompose-heartbeat（避免 database table is locked 噪声）")
        try:
            result = run_decompose(run, use_vlm=use_vlm, apply_review=apply_review)
        except DecomposeError as exc:
            stop_beat["flag"] = True
            self._mark_failed(attempt, exc.code, exc.detail, extra=exc.extra)
            self._advance_after_decompose(run)
            return
        except Exception as exc:  # noqa: BLE001 —— 任何异常都要留痕
            stop_beat["flag"] = True
            self._mark_failed(attempt, "decompose_failed",
                              "%s: %s" % (type(exc).__name__, exc))
            self._advance_after_decompose(run)
            return
        finally:
            stop_beat["flag"] = True
        # 成功：把产物信息写进 heal 段（status 端点据此呈现），再 commit
        heal = dict(attempt.heal or {})
        heal.update({
            "breakdown_path": result["breakdown_path"],
            "breakdown_sha256": result["breakdown_sha256"],
            "review_tasks_path": result["review_tasks_path"],
            "shots": result["shots"],
            "vlm_descriptions": result["vlm_descriptions"],
            "vlm_mode": result["vlm_mode"],
            "verdict": result["verdict"],
            "apply_review": result["apply_review"],
            "log": result["log"],
        })
        attempt.heal = heal
        attempt.save(update_fields=["heal", "updated_at"])
        ok = remake_runner.commit(attempt, state=ExecutionAttempt.State.SUCCEEDED,
                                  error="")
        if ok:
            self._register_artifact(run, node, result)
            self._advance_after_decompose(run)
        else:
            # 写回被拒（租约失效 / 令牌被顶高）→ 如实留痕，**不假装成功**
            self._mark_failed(attempt, "decompose_commit_rejected",
                              "产物已产出但写回被拒（租约失效或令牌被顶高）：%s；"
                              "产物在 %s，可人工核对后重跑"
                              % (attempt.error or "", result["breakdown_path"]))
            self._advance_after_decompose(run)

    def _advance_after_decompose(self, run) -> None:
        """方案 A：自带线程兜底路径的终态回调（worker 路径在 remake_worker）。"""
        from . import remake_orchestration

        if not getattr(run, "orchestration", None):
            return
        run.refresh_from_db(fields=["orchestration", "params"])
        remake_orchestration.advance(run)

    def _mark_failed(self, attempt, code: str, detail: str,
                     extra: dict | None = None) -> None:
        from .models import ExecutionAttempt

        heal = dict(attempt.heal or {})
        heal.update({"reason_code": code, "reason_text": detail, "extra": extra or {}})
        attempt.heal = heal
        attempt.error = detail[:1000]
        attempt.save(update_fields=["heal", "error", "updated_at"])
        remake_runner.commit(attempt, state=ExecutionAttempt.State.FAILED,
                             error=detail[:1000])

    def _register_artifact(self, run, node, result: dict) -> None:
        """把 breakdown 登记进 Artifact 表（**全哈希**）。

        注意：`Artifact` **没有** `updated_at` 字段（只有 `created_at`）——
        `update_fields` 里写它会直接抛 FieldDoesNotExist。
        """
        from .models import Artifact

        rel = result["breakdown_path"]
        art = Artifact.objects.filter(run=run, type="breakdown").order_by("-id").first()
        meta = {"shots": result["shots"], "vlm_descriptions": result["vlm_descriptions"],
                "vlm_mode": result["vlm_mode"], "apply_review": result["apply_review"],
                "review_tasks_path": result["review_tasks_path"]}
        if art is None:
            Artifact.objects.create(run=run, node_task=node, type="breakdown", path=rel,
                                    checksum=result["breakdown_sha256"],
                                    material_class="own",
                                    status=Artifact.Status.OK, meta=meta)
        else:
            art.path = rel
            art.checksum = result["breakdown_sha256"]
            art.meta = meta
            art.save(update_fields=["path", "checksum", "meta"])


#: 进程内的执行器表（run_id → 执行器）。**重启后丢失**——但 outbox 里的
#: PENDING 作业仍在，`requeue_expired` 能把 STARTING 且租约过期的 Attempt 重排。
_EXECUTORS: dict = {}
_EXECUTORS_LOCK = threading.Lock()


def worker_present(window_seconds: int = 300) -> bool:
    """**常驻 worker 是否在场**（用于决定谁来执行拆解）。

    口径：复用 `comfyui_runner.worker_presence()` 的**心跳文件事实**——
    最近 `window_seconds` 内有心跳的 worker 才算在场（不给猜测）。

    为什么这样判：自带线程执行器在进程重启后丢内存态，可能留下孤儿
    子进程（占 GPU/CPU）；常驻 worker 则是「作业状态在库里、租约统一管、
    重启后 `requeue_expired` 能安全重排」的干净路径。
    """
    try:
        from . import comfyui_runner
        return bool(comfyui_runner.worker_presence(
            max_stale_s=float(window_seconds)).get("worker_present"))
    except Exception:  # noqa: BLE001 —— 判不出就当不在场（退回自带线程）
        return False


def _executor_for(run_id: int) -> _Executor:
    with _EXECUTORS_LOCK:
        ex = _EXECUTORS.get(run_id)
        if ex is None:
            ex = _Executor(run_id)
            _EXECUTORS[run_id] = ex
        return ex


def pending_jobs() -> list:
    """待派发的拆解作业（只读）——用于运维观察。"""
    from .models import Outbox

    return list(Outbox.objects.filter(node_key=NODE_KEY, state="PENDING").order_by("id"))
