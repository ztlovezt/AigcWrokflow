"""知识源接入：B 站教程的 **ASR 转写** + **OCR 画面文字**。

**边界（不可越线）**：
- ASR / OCR 是**第三方教程的二手素材**，只能当**声明的证据**，不能直接改能力档案；
- **OCR 缺失就标 `ocr_missing`**——不伪造、不用别处的东西顶替；
- 每段证据都带：来源 BV 号 + 文件路径 + 文件 sha256 + 段索引 + 时间码。

**OCR 产物格式**（两种都吃）：
1. 纯文本：每行 `[MM:SS] 文字`（P0 阶段 `_bili_work/ocr_subs.txt` 就是这个格式）；
2. JSON：`[{"t": 12.5, "text": "..."}]` / `{"items": [...]}` / `{"ocr": [...]}`。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .base import (CalibrationError, TUTORIAL_BVID, asr_path, sha256_file,
                   workspace_root)

#: OCR 产物候选文件名（按优先级）。
OCR_CANDIDATES = ("ocr_subs.txt", "ocr_subs.json", "ocr.json", "ocr_result.json",
                  "ocr_text.json", "ocr_output.json")

#: OCR 产物的候选目录（相对工作区）。
OCR_DIR_CANDIDATES = ("_bili_work", "output", "output/ocr", "out/ocr", "_ocr")

_TS_LINE = re.compile(r"^\[(?:(\d+):)?(\d+(?:\.\d+)?)\]\s*(.*)$")


def fmt_ts(seconds: float) -> str:
    """秒 → `MM:SS.s`（证据里用这个，别用裸秒数）。"""
    seconds = float(seconds)
    m, s = divmod(seconds, 60)
    return "%02d:%04.1f" % (int(m), s)


@dataclass
class AsrSegment:
    """一段 ASR。"""

    index: int
    start: float
    end: float
    text: str

    @property
    def timecode(self) -> str:
        return "%s-%s" % (fmt_ts(self.start), fmt_ts(self.end))

    @property
    def duration(self) -> float:
        return round(self.end - self.start, 3)


@dataclass
class OcrItem:
    """一条 OCR 文字。"""

    t: float
    text: str
    file: str = ""
    line: int = 0

    @property
    def timecode(self) -> str:
        return fmt_ts(self.t)


@dataclass
class KnowledgeSource:
    """一份教程知识源（ASR 必选，OCR 可选）。"""

    bvid: str
    asr_file: str
    asr_sha256: str
    segments: list = field(default_factory=list)
    duration: float = 0.0
    language: str = ""
    ocr_file: str = ""
    ocr_sha256: str = ""
    ocr_items: list = field(default_factory=list)
    ocr_status: str = "ocr_missing"

    # ------------------------------------------------------------- ASR
    def segment(self, index: int) -> AsrSegment | None:
        for s in self.segments:
            if s.index == index:
                return s
        return None

    def segments_between(self, start: float, end: float) -> list:
        """时间上与 [start, end] **真正重叠**的段（首尾相接的不算）。"""
        return [s for s in self.segments if s.end > start and s.start < end]

    # ------------------------------------------------------------- OCR
    def ocr_near(self, start: float, end: float, window: float = 6.0) -> list:
        """取时间上与 [start, end] 相邻（±window 秒）的 OCR 文字。

        **没有 OCR 产物时返回空列表**——调用方据此标 `ocr_missing`。
        """
        if self.ocr_status != "present":
            return []
        lo, hi = start - window, end + window
        return [o for o in self.ocr_items if lo <= o.t <= hi]

    def evidence_for(self, start: float, end: float, *, window: float = 6.0) -> dict:
        """组装一段声明的证据包。"""
        asr = [{"index": s.index, "start": s.start, "end": s.end,
                "timecode": s.timecode, "quote": s.text}
               for s in self.segments_between(start, end)]
        ocr = [{"t": o.t, "timecode": o.timecode, "text": o.text,
                "file": o.file, "line": o.line}
               for o in self.ocr_near(start, end, window)]
        return {
            "source_bvid": self.bvid,
            "source_type": "asr+ocr" if ocr else "asr",
            "asr_file": self.asr_file,
            "source_sha256": self.asr_sha256,
            "asr": asr,
            "ocr": ocr,
            "ocr_status": self.ocr_status,
        }

    # ------------------------------------------------------------- 载入
    @classmethod
    def load(cls, *, asr_file: str | Path | None = None,
             ocr_file: str | Path | None = None,
             bvid: str = TUTORIAL_BVID,
             ocr_dirs: list | None = None) -> "KnowledgeSource":
        """载入一份教程知识源。

        - `asr_file` 缺省 → `_bili_work/transcript.json`；不存在 → `asr_missing`；
        - `ocr_file` 缺省 → 在 `ocr_dirs`（缺省 `_bili_work` / `output` …）里找
          `OCR_CANDIDATES`；找不到 → `ocr_status="ocr_missing"`（**不报错、不伪造**）。
        """
        ap = Path(asr_file) if asr_file else asr_path()
        if not ap.is_absolute():
            ap = workspace_root() / ap
        if not ap.is_file():
            raise CalibrationError("asr_missing", str(ap))
        try:
            data = json.loads(ap.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise CalibrationError("asr_invalid", "%s: %s" % (ap, exc))
        raw_segments = data.get("segments")
        if not isinstance(raw_segments, list) or not raw_segments:
            raise CalibrationError("asr_invalid", "%s: 没有 segments" % ap)
        segments = []
        for i, seg in enumerate(raw_segments):
            segments.append(AsrSegment(
                index=int(seg.get("index", i)),
                start=float(seg.get("start", 0.0)),
                end=float(seg.get("end", 0.0)),
                text=str(seg.get("text", "")),
            ))

        op, items = _discover_ocr(ocr_file, ocr_dirs)
        if op is None:
            ocr_path_rel, ocr_sha, ocr_items, ocr_status = "", "", [], "ocr_missing"
        else:
            ocr_path_rel = _rel(op)
            ocr_sha = sha256_file(op)
            ocr_items = items
            ocr_status = "present"

        return cls(
            bvid=bvid,
            asr_file=_rel(ap),
            asr_sha256=sha256_file(ap),
            segments=segments,
            duration=float(data.get("duration") or 0.0),
            language=str(data.get("language") or ""),
            ocr_file=ocr_path_rel,
            ocr_sha256=ocr_sha,
            ocr_items=ocr_items,
            ocr_status=ocr_status,
        )


# --------------------------------------------------------------------- 内部
def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(workspace_root().resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _discover_ocr(ocr_file, ocr_dirs) -> tuple[Path | None, list]:
    """找 OCR 产物。返回 `(路径, 条目)`；找不到 → `(None, [])`。"""
    if ocr_file:
        op = Path(ocr_file)
        if not op.is_absolute():
            op = workspace_root() / op
        if not op.is_file():
            raise CalibrationError("ocr_missing", "指定的 OCR 产物不存在：%s" % op)
        return op, _read_ocr(op)

    dirs = []
    if ocr_dirs is not None:
        # 显式给了目录 → **只看这些目录**（不再回落到默认目录）
        for d in ocr_dirs:
            p = Path(d)
            if not p.is_absolute():
                p = workspace_root() / p
            dirs.append(p)
    else:
        dirs += [workspace_root() / d for d in OCR_DIR_CANDIDATES]

    for d in dirs:
        if not d.is_dir():
            continue
        for name in OCR_CANDIDATES:
            cand = d / name
            if cand.is_file():
                return cand, _read_ocr(cand)
        # 目录里任意 *ocr*.json 也认
        for cand in sorted(d.glob("*ocr*.json")):
            if cand.is_file():
                return cand, _read_ocr(cand)
    return None, []


def _read_ocr(path: Path) -> list:
    """读 OCR 产物（纯文本 `[MM:SS] 文字` 或 JSON）。"""
    if path.suffix.lower() == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            return []
        items = data
        if isinstance(data, dict):
            for key in ("items", "ocr", "results", "lines", "frames"):
                if isinstance(data.get(key), list):
                    items = data[key]
                    break
            else:
                items = []
        out = []
        for i, it in enumerate(items or []):
            if isinstance(it, dict):
                t = it.get("t", it.get("time", it.get("timestamp", it.get("start", 0))))
                text = it.get("text", it.get("content", ""))
            else:
                t, text = i, str(it)
            try:
                t = float(t)
            except (TypeError, ValueError):
                continue
            text = str(text).strip()
            if text:
                out.append(OcrItem(t=t, text=text, file=_rel(path), line=i + 1))
        return out

    out = []
    for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines()):
        m = _TS_LINE.match(line.strip())
        if not m:
            continue
        mm, ss, text = m.group(1), m.group(2), m.group(3)
        t = (int(mm) * 60 if mm else 0) + float(ss)
        text = text.strip()
        if text:
            out.append(OcrItem(t=t, text=text, file=_rel(path), line=i + 1))
    return out
