"""作业准入（admission control）—— 2026-12-01。

**为什么需要（真实事故）**：
worker 本身是**单线程串行**的（一次领一件、执行完再领），但**多实例**同时跑时
就会出现「同一个 32 分钟视频被并发拆解 N 遍」——实测 2026-12-01：
18 个 Run 指向同一源视频 → 18 条 DECOMPOSE 作业 → 两个进程并发跑 →
CPU 100%、内存 +9.8GB、机器温度持续升高。

两个能力：
  ① **单机并发上限**（slot）：CPU 密集作业（DECOMPOSE）在**本机**同时最多
     跑 N 条（默认 1，可配）。用**文件锁**做跨进程互斥——SQLite 里的
     STARTING 状态会因进程被杀而残留（虽有租约回收），文件锁带 pid + 心跳
     时间戳，陈旧锁可自动回收，语义更直接。
  ② **同源互斥 + 复用**：同一源视频（按**内容 sha256** 认同）同时只允许
     一条拆解；并且**若已有同源的成功拆解产物，直接复用**（不拆第二遍）。

**为什么用文件锁而不是数据库计数**：
  · 跨进程原子（`O_CREAT|O_EXCL`），不依赖 SQLite 写锁（写锁本身在满负载时
    就是争用点）；
  · 锁文件里带 pid / 主机 / 时间戳 → **陈旧锁可判定并回收**（进程被杀后
    不会永久占位）；
  · 单机工作区语义（本平台是单机；共享 NFS 时需要换成分布式锁）。

**口径**：准入只决定「**现在能不能开工**」，不改变任何业务事实；
拿不到许可时 worker **把作业退回等待**（不失败、不丢弃），下一轮再试。
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import time
from pathlib import Path

#: 锁目录（工作区内，随工作区走）
LOCK_REL = Path("out") / ".locks"

#: 陈旧锁判定：心跳超过这个秒数就认为持有者已经没了（进程被杀/机器重启）
STALE_AFTER_SEC = 900.0

#: **默认单机并发上限**：CPU 密集作业同时最多跑几条。
#: 1 = 保守（拆解很吃 CPU，串行最稳）；机器核数多可以调大。
DEFAULT_MAX_CONCURRENT_DECOMPOSE = 1

#: 节点 → 是否 CPU 密集（需要 slot 限流）
CPU_INTENSIVE_NODES = ("DECOMPOSE",)


def _lock_dir(root: Path) -> Path:
    d = Path(root) / LOCK_REL
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return d


def _try_create(path: Path, payload: dict) -> bool:
    """原子创建锁文件（已存在 → False）。"""
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    except OSError:
        return False
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
    except OSError:
        pass
    return True


def _read_lock(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _pid_alive(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        # Windows 没有 os.kill(0)；用任务列表判断（轻量、无副作用）
        try:
            out = os.popen('tasklist /FI "PID eq %d" /NH' % pid).read()
            return str(pid) in out
        except Exception:  # noqa: BLE001
            return True
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _reap_if_stale(path: Path) -> bool:
    """锁的持有者已不在（或心跳过旧）→ 回收这个锁文件。"""
    info = _read_lock(path)
    now = time.time()
    hb = float(info.get("heartbeat") or info.get("created_at") or 0)
    holder_alive = _pid_alive(info.get("pid"))
    same_host = (info.get("host") or "") == socket.gethostname()
    if same_host and holder_alive and (now - hb) < STALE_AFTER_SEC:
        return False          # 持有者活着且心跳新鲜 → 不回收
    if (now - hb) < STALE_AFTER_SEC and holder_alive:
        return False          # 别的机器上还活着 → 不回收
    try:
        path.unlink()
        return True
    except OSError:
        return False


def _write_slot(path: Path, payload: dict) -> None:
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _touch(path: Path, payload: dict) -> None:
    payload = dict(payload)
    payload["heartbeat"] = time.time()
    _write_slot(path, payload)


def source_sha(root: Path, source_path: str) -> str:
    """源视频的内容 sha256（认同依据是**内容**，不是路径）。"""
    if not source_path:
        return ""
    p = Path(source_path)
    if not p.is_absolute():
        p = Path(root) / p
    try:
        if not p.is_file():
            return ""
        h = hashlib.sha256()
        with p.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""


class Admission:
    """一次作业的准入许可（拿到了才能开工）。"""

    def __init__(self, root: Path, *, node_key: str, worker_id: str,
                 source_sha: str = ""):
        self.root = Path(root)
        self.node_key = node_key
        self.worker_id = worker_id
        self.source_sha = source_sha
        self._slot_path = None
        self._source_lock = None
        self._payload = {
            "pid": os.getpid(),
            "host": socket.gethostname(),
            "worker_id": worker_id,
            "node_key": node_key,
            "created_at": time.time(),
            "heartbeat": time.time(),
            "source_sha": source_sha,
        }

    # ---------------------------------------------------------------- slot
    def acquire_slot(self, limit: int = DEFAULT_MAX_CONCURRENT_DECOMPOSE) -> bool:
        """拿一个并发名额（CPU 密集作业用）。"""
        if self.node_key not in CPU_INTENSIVE_NODES:
            return True          # 非 CPU 密集作业不受此限流
        limit = max(1, int(limit or DEFAULT_MAX_CONCURRENT_DECOMPOSE))
        d = _lock_dir(self.root)
        for i in range(limit):
            path = d / ("slot_%s_%d.lock" % (self.node_key, i))
            if path.exists():
                _reap_if_stale(path)
                if path.exists():
                    continue          # 这个名额被别人占着
            if _try_create(path, dict(self._payload, slot=i)):
                self._slot_path = path
                return True
        return False

    def heartbeat(self) -> None:
        """刷新心跳（长任务期间调用，否则锁会被当陈旧回收）。"""
        if self._slot_path is not None:
            _touch(self._slot_path, self._payload)
        if self._source_lock is not None:
            _touch(self._source_lock, self._payload)

    # ------------------------------------------------------- 同源互斥
    def acquire_source_lock(self) -> bool:
        """同一源视频的**互斥锁**（同源只允许一条在拆）。"""
        if not self.source_sha:
            return True
        d = _lock_dir(self.root)
        path = d / ("source_%s.lock" % self.source_sha[:16])
        if path.exists():
            _reap_if_stale(path)
            if path.exists():
                return False     # 同源已有在跑
        if _try_create(path, dict(self._payload)):
            self._source_lock = path
            return True
        return False

    def release(self) -> None:
        for path in (self._slot_path, self._source_lock):
            if path is None:
                continue
            try:
                path.unlink()
            except OSError:
                pass
        self._slot_path = None
        self._source_lock = None


def find_reusable_breakdown(root: Path, source_sha_hex: str) -> dict | None:
    """同源视频**已有成功拆解** → 可直接复用（不再拆第二遍）。

    判据严格：文件存在 + JSON 可解析 + **有镜次**。
    """
    if not source_sha_hex:
        return None
    from .models import Run

    def _abs(rel):
        p = Path(rel)
        return p if p.is_absolute() else Path(root) / p

    cands = []
    for r in Run.objects.filter(pipeline_key="remake.h3.local_to_api.v1"):
        params = r.params or {}
        bp = str(params.get("breakdown_path") or "")
        if not bp:
            continue
        src = str(params.get("source_path") or "")
        if not src:
            continue
        sp = _abs(src)
        try:
            if not sp.is_file():
                continue
            h = hashlib.sha256()
            with sp.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != source_sha_hex:
                continue
        except OSError:
            continue
        babs = _abs(bp)
        try:
            if not babs.is_file():
                continue
            data = json.loads(babs.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not (isinstance(data, dict) and (data.get("shots") or [])):
            continue
        cands.append((r.id, bp))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0])
    return {"run_id": cands[0][0], "breakdown_path": cands[0][1]}
