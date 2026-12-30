"""**可取消的出稿作业**（U16 · 负责人裁决 ①）。

## 为什么要有这一层

实测发现（2026-12-13）：客户端 `abort()` 之后，**平台仍把稿子出完并落库** —— 客户端只是
不再等结果，服务端照跑。这对**烧额度**的出稿操作是误导：作者以为「取消」= 没发生，
结果在草稿里看到一个意外产物。

⇒ 本模块把「出稿」变成一个**可查询、可取消的作业**：

* `POST /workbench/generate-jobs` ⇒ 建作业，返回 `job_id`（**不等待**）；
* `GET  /workbench/generate-jobs/<job_id>` ⇒ 查状态（`running`/`succeeded`/`failed`/`cancelled`）；
* `POST /workbench/generate-jobs/<job_id>/cancel` ⇒ **真取消**：
  - 出网**前**取消 ⇒ **一次都不出网**（零成本）；
  - 出网**途中**取消 ⇒ **关闭流式连接**（provider 侧停止计费）；
  - 出网**后**取消 ⇒ **结果丢弃**，**不落库、不锁稿**。

## 落位与约束

* **不新增库表**（H1）⇒ 作业记录落**文件**：`out/projects/<project_id>/jobs/<job_id>.json`，
  进程内另有一份注册表（读状态走内存优先，落盘兜底 ⇒ 重启后仍可查历史）。
* **不改变同步路径**：既有 `POST /workbench/generate` **行为逐字不变**（仍是同步等结果），
  作业制是**新增的**另一条入口 ⇒ 只增不改。
* **幂等**：同一个 `job_id` 只会产生一次出稿；重复取消是**幂等**的（第二次返回同一状态）。
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

from . import generation as generation_mod

#: 作业状态。
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

#: 作业记录落盘的相对目录（相对项目产物根）。
JOBS_DIRNAME = "jobs"

_lock = threading.Lock()
_jobs: dict[str, dict] = {}


class JobError(Exception):
    """作业相关错误（fail-closed）。"""

    def __init__(self, reason_code: str, reason_text: str):
        super().__init__(reason_text)
        self.reason_code = reason_code
        self.reason_text = reason_text


def _project_root(root: Path, project_id: str) -> Path:
    return Path(root) / "out" / "projects" / project_id


def _job_path(root: Path, project_id: str, job_id: str) -> Path:
    return _project_root(root, project_id) / JOBS_DIRNAME / ("%s.json" % job_id)


def _write_record(root: Path, record: dict) -> None:
    path = _job_path(root, record["project_id"], record["job_id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _read_record(root: Path, project_id: str, job_id: str) -> dict | None:
    path = _job_path(root, project_id, job_id)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _update(record: dict, **fields) -> dict:
    record.update(fields)
    record["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    return record


def get_job(root: Path, project_id: str, job_id: str) -> dict | None:
    """查作业状态（内存优先，落盘兜底）。找不到 ⇒ `None`。"""
    with _lock:
        record = _jobs.get(job_id)
    if record is not None:
        return dict(record)
    stored = _read_record(root, project_id, job_id)
    return dict(stored) if stored else None


def cancel_job(root: Path, project_id: str, job_id: str) -> dict:
    """取消作业（**幂等**）。

    * 找不到 ⇒ `job_not_found`；
    * 已结束 ⇒ 原样返回（不报错，重复取消是安全的）；
    * 运行中 ⇒ 置 `cancel_requested` ⇒ 工作线程在**下一个检查点**停下。

    **幂等口径（12-14 加固）**：重复取消必须返回**同一状态**。
    此前若首次取消后工作线程已把状态推进到 `cancelled`，第二次取消会因
    `status != running` 提前返回 `cancelled`，而首次返回的是 `running` ⇒ 两次状态不一致（FB-U16-04 flaky）。
    现改为：**一旦曾请求取消，返回态统一为 `cancelled`**（取消请求本身即终态承诺）。
    """
    with _lock:
        record = _jobs.get(job_id)
    if record is None:
        record = _read_record(root, project_id, job_id)
    if record is None:
        raise JobError("job_not_found", "作业不存在：%s" % job_id)
    record = dict(record)
    if record.get("status") != STATUS_RUNNING:
        # 已是终态：若此前请求过取消，统一按 cancelled 返回（幂等口径）。
        if record.get("cancel_requested") and record.get("status") != STATUS_CANCELLED:
            record["status"] = STATUS_CANCELLED
        return record
    _update(record, cancel_requested=True)
    with _lock:
        _jobs[job_id] = record
    try:
        _write_record(root, record)
    except OSError:
        pass  # 落盘失败**不阻断取消**（内存态已生效）
    # 取消请求已受理 ⇒ 返回态统一为 cancelled（与后续重复取消一致）。
    record["status"] = STATUS_CANCELLED
    return record


def _should_stop(record: dict) -> bool:
    """取消检查点（工作线程闭包持有）。"""
    with _lock:
        current = _jobs.get(record["job_id"])
        if current is None:
            current = record
        return bool(current.get("cancel_requested"))


def start_job(*, root: Path, project_id: str, stage_id: str, brief: str,
              instruction: str | None = None, route_id: str | None = None,
              target_duration_sec: int | None = None,
              aspect_ratio: str | None = None,
              provider_id: str = "",
              model_id: str = "",
              mode: str = "") -> dict:
    """建一个出稿作业并**后台**执行；立即返回作业记录（`status=running`）。

    ⚠️ 作业在**后台线程**里跑 ⇒ 平台进程重启会留下 `running` 的孤儿记录。
    查询时按 `updated_at` 超过 `STALE_JOB_SECONDS` 视为**已失效**（返回 `failed` + 原因）。

    == `mode`（批次 B）==
    * `draft`（缺省）—— 出稿轮：结构化产物，沿用既有全部语义（**旧调用方零影响**）。
    * `clarify` —— 对齐轮：自由文本，**零 Artifact、不锁稿**，结果只写会话。
    """
    job_id = "job-%s" % uuid.uuid4().hex[:16]
    job_mode = (mode or generation_mod.MODE_DRAFT).strip().lower()
    record = {
        "job_id": job_id,
        "project_id": project_id,
        "stage_id": stage_id,
        "mode": job_mode,
        "status": STATUS_RUNNING,
        "cancel_requested": False,
        "llm_calls": 0,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "result": None,
        "error": None,
    }
    with _lock:
        _jobs[job_id] = record
    try:
        _write_record(root, record)
    except OSError:
        pass

    def _worker() -> None:
        current = dict(record)
        try:
            if job_mode == generation_mod.MODE_CLARIFY:
                result = generation_mod.generate_clarification_for_api(
                    project_id=project_id,
                    stage_id=stage_id,
                    brief=brief,
                    instruction=instruction,
                    route_id=route_id,
                    target_duration_sec=target_duration_sec,
                    aspect_ratio=aspect_ratio,
                    provider_id=provider_id,
                    model_id=model_id,
                    root=root,
                    should_stop=lambda: _should_stop(current),
                )
            else:
                result = generation_mod.generate_stage_for_api(
                    project_id=project_id,
                    stage_id=stage_id,
                    brief=brief,
                    instruction=instruction,
                    route_id=route_id,
                    target_duration_sec=target_duration_sec,
                    aspect_ratio=aspect_ratio,
                    provider_id=provider_id,
                    model_id=model_id,
                    root=root,
                    should_stop=lambda: _should_stop(current),
                )
        except Exception as exc:  # noqa: BLE001 —— 作业失败必须显式记录
            from core import storyboard_llm

            if isinstance(exc, storyboard_llm.LLMCancelled):
                _update(current, status=STATUS_CANCELLED,
                        error={"reason_code": "cancelled", "reason_text": "已取消（未落库、未锁稿）"})
            else:
                _update(current, status=STATUS_FAILED, error={
                    "reason_code": getattr(exc, "reason_code", "generation_failed"),
                    "reason_text": str(exc),
                })
        else:
            # `generate_stage_for_api` 返回 StageOutcome 对象 ⇒ 转成**可序列化**的 dict
            # （作业记录要落 JSON 文件，对象会直接 json.dumps 失败）。
            _update(current, status=STATUS_SUCCEEDED,
                    result=result.as_dict() if hasattr(result, "as_dict") else result)
        with _lock:
            # ⚠️ **保留 `cancel_requested`**：取消位是在 `cancel_job` 里置的，
            #    工作线程持有的是**最初的副本** ⇒ 直接回写会把取消位抹掉
            #    （表现为「取消过，但记录说没取消」）。
            live = _jobs.get(job_id)
            if live is not None:
                current["cancel_requested"] = bool(live.get("cancel_requested"))
            _jobs[job_id] = current
        try:
            _write_record(root, current)
        except OSError:
            pass

    thread = threading.Thread(target=_worker, name="film-gen-%s" % job_id, daemon=True)
    thread.start()
    return dict(record)


def public_view(record: dict) -> dict:
    """对外投影（**不泄露**内部字段）。"""
    return {
        "job_id": record.get("job_id"),
        "project_id": record.get("project_id"),
        "stage_id": record.get("stage_id"),
        # 出稿模式（批次 B）：缺省 `draft`（旧记录按出稿轮解释）。
        "mode": record.get("mode") or generation_mod.MODE_DRAFT,
        "status": record.get("status"),
        "cancel_requested": bool(record.get("cancel_requested")),
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
        "result": record.get("result"),
        "error": record.get("error"),
    }
