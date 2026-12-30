"""仓库事实探针：**可复算**的核查手段。

**为什么重要**：教程里的技术声明要能被核查，就得给出**别人能自己重跑一遍**的
核查方式。本模块提供的每一条核查都落到「文件:行号」，任何人拿同样的命令都能
复现同一条结论。

**三种核查方法**：
- `text_occurrence` —— 某个字面串在某个文件的第几行（最硬，逐字节可对）；
- `yaml_path`      —— 读 YAML 的某个路径的值，并定位它在原文的行号；
- `json_path`      —— 同上（JSON）。

**判定语义**（只有三种，别自创）：
- `corroborates` —— 仓库事实**支持**这条声明；
- `conflicts`    —— 仓库事实**与**这条声明**矛盾**；
- `not_found`    —— 仓库里**找不到**依据（既不支持也不矛盾 → 声明仍是未核实）。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .base import CalibrationError, sha256_file, workspace_root


@dataclass
class RepoCheck:
    """一条可复算的核查结果。"""

    check_id: str
    method: str
    target: str
    expectation: str
    result: str                      # corroborates | conflicts | not_found
    locator: str = ""                # 文件:行号
    excerpt: str = ""
    detail: str = ""
    sha256: str = ""
    #: 这条核查**针对谁**。空串 = 通用；否则只有主体相同的声明才拿它判核验
    #: （例如拿 minimax-h3-max 的档案去佐证 minimax-h3 的声明 = 不成立）。
    applies_to: str = ""

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "method": self.method,
            "target": self.target,
            "expectation": self.expectation,
            "result": self.result,
            "locator": self.locator,
            "excerpt": self.excerpt,
            "detail": self.detail,
            "sha256": self.sha256,
            "applies_to": self.applies_to,
        }


# --------------------------------------------------------------------- 路径
_TOKEN_RE = re.compile(
    r"\."                                              # 分隔点
    r"|([A-Za-z_][A-Za-z0-9_\-]*)"          # key
    r"|\[(\d+)\]"                            # [0]
    r"|\[([A-Za-z0-9_\-]+)=([^\]]*)\]"       # [id=xxx]
)


def _tokens(path: str):
    pos = 0
    for m in _TOKEN_RE.finditer(path):
        if m.start() != pos:
            raise CalibrationError("bad_path", "路径解析失败于 %r" % path)
        pos = m.end()
        if m.group(0) == ".":
            continue
        if m.group(1) is not None:
            yield ("key", m.group(1))
        elif m.group(2) is not None:
            yield ("index", int(m.group(2)))
        else:
            yield ("kv", m.group(3), m.group(4))
    if pos != len(path):
        raise CalibrationError("bad_path", "路径解析失败于 %r" % path)


def resolve_path(data, path: str):
    """按 `a.b[0].c` / `a[id=x].b` 取值；取不到返回 `_MISSING`。"""
    cur = data
    for tok in _tokens(path):
        if cur is _MISSING:
            return _MISSING
        if tok[0] == "key":
            if isinstance(cur, dict) and tok[1] in cur:
                cur = cur[tok[1]]
            else:
                return _MISSING
        elif tok[0] == "index":
            if isinstance(cur, list) and 0 <= tok[1] < len(cur):
                cur = cur[tok[1]]
            else:
                return _MISSING
        else:
            if not isinstance(cur, list):
                return _MISSING
            hit = _MISSING
            for item in cur:
                if isinstance(item, dict) and str(item.get(tok[1])) == str(tok[2]):
                    hit = item
                    break
            cur = hit
    return cur


class _Missing:
    def __repr__(self):  # pragma: no cover - 调试用
        return "<missing>"


_MISSING = _Missing()


def is_missing(value) -> bool:
    """该路径在文件里**不存在**（区别于「存在但值为 None」）。"""
    return value is _MISSING


def _looks_equal(a, b) -> bool:
    if a is _MISSING or b is _MISSING:
        return False
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 1e-9
    return str(a).strip() == str(b).strip()


# --------------------------------------------------------------------- 行号
def find_yaml_line(text: str, path: str) -> tuple:
    """在 YAML 原文里定位该路径的**行号**（1-based）与该行内容。

    只做「够用」的定位：逐行扫 key / `- key: value` / 行内流式映射
    （`duration_s: {min: 5.17}` 这类）。返回的是**路径最深一层**所在的行
    （例如 `…capabilities.duration_s.min` 指的是 `min:` 那一行，而不是
    `capabilities:` 那一行）。定位不到就返回 `(0, "")`，**不编造行号**。
    """
    lines = text.splitlines()
    toks = list(_tokens(path))
    pos = 0
    min_indent = -1
    last_line = ""
    last_no = 0
    for tok in toks:
        if tok[0] == "key":
            name = tok[1]
            # 行内流式映射：`duration_s: {min: 5.17, max: 15.08}`
            if last_line and "{" in last_line and "}" in last_line:
                inner = last_line[last_line.find("{"):]
                if re.search(r"(^|[{,]\s*)%s\s*:" % re.escape(name), inner):
                    last_no, last_line = _line_of(lines, last_line)
                    continue
            hit = None
            for i in range(pos, len(lines)):
                m = re.match(r"^(\s*)(?:-\s+)?([A-Za-z0-9_\-\.]+)\s*:(\s|$)", lines[i])
                if not m or m.group(2) != name:
                    continue
                indent = len(m.group(1))
                if indent <= min_indent:
                    continue
                hit = (i + 1, lines[i], indent)
                break
            if hit is None:
                break
            last_no, last_line = hit[0], hit[1]
            pos = hit[0]
            min_indent = hit[2]
        else:
            k, v = tok[1], tok[2]
            hit = None
            for i in range(pos, len(lines)):
                m = re.match(r"^(\s*)-\s+([A-Za-z0-9_\-]+)\s*:\s*(.*)$", lines[i])
                if m and m.group(2) == k and m.group(3).strip().strip("'\"") == v:
                    hit = (i + 1, lines[i], len(m.group(1)))
                    break
            if hit is None:
                break
            last_no, last_line = hit[0], hit[1]
            pos = hit[0]
            min_indent = hit[2]
    return last_no, last_line.strip()


def _line_of(lines, wanted):
    for i, ln in enumerate(lines):
        if ln.strip() == wanted.strip():
            return i + 1, ln.strip()
    return 0, wanted.strip()


# --------------------------------------------------------------------- 探针
class RepoProbe:
    """仓库事实探针（只读）。"""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else workspace_root()

    def _abs(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.root / p

    def _rel(self, path: Path) -> str:
        try:
            return str(Path(path).resolve().relative_to(self.root.resolve())).replace("\\", "/")
        except ValueError:
            return str(path)

    # -- 方法 1：字面串 -----------------------------------------------------
    def text_occurrence(self, check_id: str, rel: str, needle: str, *,
                        result: str = "corroborates",
                        detail: str = "") -> RepoCheck:
        """在文件里找字面串；找到 → `result`（默认 corroborates），找不到 → not_found。"""
        path = self._abs(rel)
        if not path.is_file():
            return RepoCheck(check_id=check_id, method="text_occurrence",
                             target=rel, expectation="包含 %r" % needle,
                             result="not_found", locator="",
                             excerpt="",
                             detail="文件不存在：%s%s"
                                    % (self._rel(path), ("；" + detail) if detail else ""))
        text = path.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(text.splitlines(), start=1):
            if needle in line:
                return RepoCheck(check_id=check_id, method="text_occurrence",
                                 target=self._rel(path),
                                 expectation="包含 %r" % needle, result=result,
                                 locator="%s:%d" % (self._rel(path), i),
                                 excerpt=line.strip()[:200], detail=detail,
                                 sha256=sha256_file(path))
        return RepoCheck(check_id=check_id, method="text_occurrence",
                         target=self._rel(path), expectation="包含 %r" % needle,
                         result="not_found", locator="", excerpt="",
                         detail=detail or "未在文件中找到该字面串",
                         sha256=sha256_file(path))

    # -- 方法 2：YAML 路径 --------------------------------------------------
    def yaml_path(self, check_id: str, rel: str, path: str, *, expected=_MISSING,
                  result_when_matched: str = "corroborates",
                  result_when_mismatched: str = "conflicts",
                  detail: str = "") -> RepoCheck:
        """读 YAML 路径的值；与 `expected` 比对。"""
        import yaml  # PyYAML 已在平台 venv 里

        path_obj = self._abs(rel)
        if not path_obj.is_file():
            return RepoCheck(check_id=check_id, method="yaml_path", target=rel,
                             expectation=path, result="not_found", locator="",
                             excerpt="",
                             detail="文件不存在：%s%s"
                                    % (self._rel(path_obj), ("；" + detail) if detail else ""))
        text = path_obj.read_text(encoding="utf-8", errors="replace")
        try:
            data = yaml.safe_load(text)
        except Exception as exc:  # noqa: BLE001 - 解析失败要如实报
            return RepoCheck(check_id=check_id, method="yaml_path",
                             target=self._rel(path_obj), expectation=path,
                             result="not_found", locator="", excerpt="",
                             detail="YAML 解析失败：%s" % exc)
        value = resolve_path(data, path)
        line, excerpt = find_yaml_line(text, path)
        locator = "%s:%d" % (self._rel(path_obj), line) if line else ""
        if value is _MISSING:
            return RepoCheck(check_id=check_id, method="yaml_path",
                             target=self._rel(path_obj), expectation=path,
                             result="not_found", locator=locator, excerpt=excerpt,
                             detail=detail or "路径不存在", sha256=sha256_file(path_obj))
        if expected is _MISSING:
            return RepoCheck(check_id=check_id, method="yaml_path",
                             target=self._rel(path_obj), expectation=path,
                             result=result_when_matched, locator=locator,
                             excerpt=excerpt,
                             detail=detail or "实际值：%s" % value,
                             sha256=sha256_file(path_obj))
        if _looks_equal(value, expected):
            return RepoCheck(check_id=check_id, method="yaml_path",
                             target=self._rel(path_obj), expectation=path,
                             result=result_when_matched, locator=locator,
                             excerpt=excerpt,
                             detail=detail or "实际值：%s" % value,
                             sha256=sha256_file(path_obj))
        return RepoCheck(check_id=check_id, method="yaml_path",
                         target=self._rel(path_obj), expectation=path,
                         result=result_when_mismatched, locator=locator,
                         excerpt=excerpt,
                         detail=detail or "实际值：%s（期望 %s）" % (value, expected),
                         sha256=sha256_file(path_obj))

    # -- 方法 4：YAML 列表包含 --------------------------------------------
    def yaml_contains(self, check_id: str, rel: str, path: str, needle: str, *,
                      detail: str = "") -> RepoCheck:
        """路径的值是一个列表/字符串，且**包含** needle → corroborates。

        不包含 → `not_found`（**不是矛盾**：仓库没写 ≠ 仓库说不是）。
        """
        import yaml  # PyYAML 已在平台 venv 里

        path_obj = self._abs(rel)
        if not path_obj.is_file():
            return RepoCheck(check_id=check_id, method="yaml_contains", target=rel,
                             expectation="%s 含 %r" % (path, needle),
                             result="not_found", locator="", excerpt="",
                             detail="文件不存在：%s" % self._rel(path_obj))
        text = path_obj.read_text(encoding="utf-8", errors="replace")
        try:
            data = yaml.safe_load(text)
        except Exception as exc:  # noqa: BLE001
            return RepoCheck(check_id=check_id, method="yaml_contains",
                             target=self._rel(path_obj),
                             expectation="%s 含 %r" % (path, needle),
                             result="not_found", locator="", excerpt="",
                             detail="YAML 解析失败：%s" % exc)
        value = resolve_path(data, path)
        line, excerpt = find_yaml_line(text, path)
        locator = "%s:%d" % (self._rel(path_obj), line) if line else ""
        if value is _MISSING:
            return RepoCheck(check_id=check_id, method="yaml_contains",
                             target=self._rel(path_obj),
                             expectation="%s 含 %r" % (path, needle),
                             result="not_found", locator=locator, excerpt=excerpt,
                             detail="路径不存在")
        if isinstance(value, (list, tuple, set)):
            hit = needle in list(value)
        else:
            hit = needle in str(value)
        return RepoCheck(check_id=check_id, method="yaml_contains",
                         target=self._rel(path_obj),
                         expectation="%s 含 %r" % (path, needle),
                         result="corroborates" if hit else "not_found",
                         locator=locator, excerpt=excerpt,
                         detail=detail or ("实际值：%s" % (list(value) if isinstance(value, (list, tuple, set)) else value)),
                         sha256=sha256_file(path_obj))

    # -- 方法 5：YAML 区间包含 --------------------------------------------
    def yaml_range_contains(self, check_id: str, rel: str, path_min: str,
                            path_max: str, value, *, detail: str = "") -> RepoCheck:
        """`path_min ≤ value ≤ path_max` → corroborates；否则 conflicts。"""
        import yaml  # PyYAML 已在平台 venv 里

        path_obj = self._abs(rel)
        if not path_obj.is_file():
            return RepoCheck(check_id=check_id, method="yaml_range_contains",
                             target=rel, expectation="%s ∈ [%s, %s]"
                             % (value, path_min, path_max),
                             result="not_found", locator="", excerpt="",
                             detail="文件不存在：%s" % self._rel(path_obj))
        text = path_obj.read_text(encoding="utf-8", errors="replace")
        try:
            data = yaml.safe_load(text)
        except Exception as exc:  # noqa: BLE001
            return RepoCheck(check_id=check_id, method="yaml_range_contains",
                             target=self._rel(path_obj),
                             expectation="%s ∈ [%s, %s]" % (value, path_min, path_max),
                             result="not_found", locator="", excerpt="",
                             detail="YAML 解析失败：%s" % exc)
        lo = resolve_path(data, path_min)
        hi = resolve_path(data, path_max)
        line, excerpt = find_yaml_line(text, path_min)
        locator = "%s:%d" % (self._rel(path_obj), line) if line else ""
        if lo is _MISSING or hi is _MISSING:
            return RepoCheck(check_id=check_id, method="yaml_range_contains",
                             target=self._rel(path_obj),
                             expectation="%s ∈ [%s, %s]" % (value, path_min, path_max),
                             result="not_found", locator=locator, excerpt=excerpt,
                             detail="区间端点路径不存在")
        try:
            lo_v, hi_v, val = float(lo), float(hi), float(value)
        except (TypeError, ValueError):
            return RepoCheck(check_id=check_id, method="yaml_range_contains",
                             target=self._rel(path_obj),
                             expectation="%s ∈ [%s, %s]" % (value, path_min, path_max),
                             result="not_found", locator=locator, excerpt=excerpt,
                             detail="端点或取值不是数字")
        ok = lo_v <= val <= hi_v
        return RepoCheck(check_id=check_id, method="yaml_range_contains",
                         target=self._rel(path_obj),
                         expectation="%s ∈ [%s, %s]" % (value, path_min, path_max),
                         result="corroborates" if ok else "conflicts",
                         locator=locator, excerpt=excerpt,
                         detail=detail or ("实际区间 [%s, %s]，取值 %s" % (lo_v, hi_v, val)),
                         sha256=sha256_file(path_obj))

    # -- 方法 3：JSON 路径 --------------------------------------------------
    def json_path(self, check_id: str, rel: str, path: str, *, expected=_MISSING,
                  result_when_matched: str = "corroborates",
                  result_when_mismatched: str = "conflicts",
                  detail: str = "") -> RepoCheck:
        path_obj = self._abs(rel)
        if not path_obj.is_file():
            return RepoCheck(check_id=check_id, method="json_path", target=rel,
                             expectation=path, result="not_found", locator="",
                             excerpt="",
                             detail="文件不存在：%s%s"
                                    % (self._rel(path_obj), ("；" + detail) if detail else ""))
        text = path_obj.read_text(encoding="utf-8", errors="replace")
        try:
            data = json.loads(text)
        except ValueError as exc:
            return RepoCheck(check_id=check_id, method="json_path",
                             target=self._rel(path_obj), expectation=path,
                             result="not_found", locator="", excerpt="",
                             detail="JSON 解析失败：%s" % exc)
        value = resolve_path(data, path)
        locator = "%s:1" % self._rel(path_obj)
        if value is _MISSING:
            return RepoCheck(check_id=check_id, method="json_path",
                             target=self._rel(path_obj), expectation=path,
                             result="not_found", locator=locator, excerpt="",
                             detail=detail or "路径不存在", sha256=sha256_file(path_obj))
        if expected is _MISSING:
            return RepoCheck(check_id=check_id, method="json_path",
                             target=self._rel(path_obj), expectation=path,
                             result=result_when_matched, locator=locator, excerpt="",
                             detail=detail or "实际值：%s" % value,
                             sha256=sha256_file(path_obj))
        if _looks_equal(value, expected):
            return RepoCheck(check_id=check_id, method="json_path",
                             target=self._rel(path_obj), expectation=path,
                             result=result_when_matched, locator=locator, excerpt="",
                             detail=detail or "实际值：%s" % value,
                             sha256=sha256_file(path_obj))
        return RepoCheck(check_id=check_id, method="json_path",
                         target=self._rel(path_obj), expectation=path,
                         result=result_when_mismatched, locator=locator, excerpt="",
                         detail=detail or "实际值：%s（期望 %s）" % (value, expected),
                         sha256=sha256_file(path_obj))
