"""能力档案变更四段式：**提案 → diff → 批准 → 新版本**。

**为什么这么拆**：能力档案是**生产真相源**，教程只是二手素材。让「读教程」直接
改档案，等于让噪声直接改真相。所以拆成四段，每段都有**独立的闸门**：

| 段 | 产出 | 闸门 |
|---|---|---|
| `propose` | 候选变更（字段级） | 只写 `config/calibration/candidates/`，**不碰生产档案** |
| `diff`    | 可审 diff（字段级 + 依据） | diff 必须落盘并算出 `diff_hash` |
| `approve` | 人工批准记录 | **必须**有人名 + 时间 + 理由；没有记录一律不许应用 |
| `apply`   | **新版本文件** | 只在 `config/calibration/versions/` 下新建 `*.vN.yaml` |

**三条硬纪律**：
1. **生产档案不被原地改写**：`apply` 只写版本目录；目标路径若不在版本目录内 →
   `production_profile_read_only`。
2. **旧 Run 不被静默改变**：能力档案按**版本**引用，每个产出物记录它用的
   **版本号 + 哈希**；新版本只是**新文件**，老 Run 记的引用照旧有效。
3. **fail-closed**：未批准 / diff 未生成 / 证据缺失 / 变更被闸门挡住 → 一律拒绝。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .base import (CalibrationError, TUTORIAL_BVID, calibration_dir, hash_obj,
                   sha256_file, workspace_root)
from .capability_candidate import (CAPABILITY_PROFILE_DIR, GATE_OPEN,
                                   CandidateChange, set_value)
from .knowledge_source import KnowledgeSource
from .tech_claims import extract_claims

# --------------------------------------------------------------------- 目录
CANDIDATES_DIR = "candidates"
DIFFS_DIR = "diffs"
APPROVALS_DIR = "approvals"
VERSIONS_DIR = "versions"
RUNS_DIR = "runs"

#: 批准时允许的结论（Decision.Verdict 口径）。
APPROVAL_VERDICTS = ("approve", "partial", "revise", "reject")

#: 可被 `apply` 执行的结论。
APPLYABLE_VERDICTS = ("approve", "partial")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _dir(name: str) -> Path:
    p = calibration_dir() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(workspace_root().resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n",
                    encoding="utf-8")
    return path


def _read_json(path: Path) -> dict:
    if not path.is_file():
        raise CalibrationError("record_missing", str(path))
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise CalibrationError("record_invalid_json", "%s: %s" % (path, exc))


# --------------------------------------------------------------------- 1 提案
def propose(*, asr_file: str | None = None, ocr_file: str | None = None,
            bvid: str | None = None, ocr_dirs: list | None = None,
            pipeline_id: str | None = None) -> dict:
    """跑一遍知识校准，产出**候选变更**（不碰生产档案）。

    落盘：`config/calibration/candidates/<pipeline_id>.json`。
    """
    src = KnowledgeSource.load(asr_file=asr_file, ocr_file=ocr_file,
                               bvid=bvid or TUTORIAL_BVID, ocr_dirs=ocr_dirs)
    claims = extract_claims(src)
    changes = propose_changes(claims)
    pid = pipeline_id or ("cal-%s" % src.asr_sha256[:12])
    record = {
        "pipeline_id": pid,
        "created_at": _now(),
        "source": {
            "bvid": src.bvid,
            "asr_file": src.asr_file,
            "asr_sha256": src.asr_sha256,
            "segments": len(src.segments),
            "duration_s": src.duration,
            "language": src.language,
            "ocr_file": src.ocr_file,
            "ocr_sha256": src.ocr_sha256,
            "ocr_status": src.ocr_status,
            "ocr_items": len(src.ocr_items),
        },
        "claims": [c.to_dict() for c in claims],
        "candidates": [c.to_dict() for c in changes],
        "counts": {
            "claims": len(claims),
            "candidates": len(changes),
            "open": sum(1 for c in changes if c.gate == GATE_OPEN),
            "blocked": sum(1 for c in changes if c.gate != GATE_OPEN),
        },
    }
    path = _write_json(_dir(CANDIDATES_DIR) / ("%s.json" % pid), record)
    record["_path"] = _rel(path)
    return record


def propose_changes(claims: list) -> list:
    """（薄封装，便于测试时直接喂 claims。）"""
    from .capability_candidate import propose as _propose
    return _propose(claims)


# --------------------------------------------------------------------- 2 diff
def build_diff(candidate_record: dict, *, diff_id: str | None = None) -> dict:
    """由候选记录生成**字段级可审 diff**。"""
    changes = candidate_record.get("candidates") or []
    claims = {c["claim_id"]: c for c in (candidate_record.get("claims") or [])}
    rows = []
    for c in changes:
        basis = []
        for cid in c.get("basis_claims") or []:
            claim = claims.get(cid)
            if not claim:
                continue
            locators = [k.get("locator") for k in (claim.get("repo_checks") or [])
                        if k.get("locator")]
            basis.append({
                "claim_id": cid,
                "statement": claim.get("statement"),
                "source_type": claim.get("source_type"),
                "verification": claim.get("verification"),
                "asr_segments": claim.get("segment_indexes"),
                "asr_timecode": [a.get("timecode") for a in (claim.get("evidence") or {}).get("asr") or []],
                "ocr_status": (claim.get("evidence") or {}).get("ocr_status"),
                "repo_locators": locators,
                "official_ref": claim.get("official_ref") or [],
            })
        rows.append({
            "change_id": c.get("change_id"),
            "file": c.get("file"),
            "field_path": c.get("display_path"),
            "op": c.get("op"),
            "old_value": c.get("old_value"),
            "new_value": c.get("new_value"),
            "verification": c.get("verification"),
            "gate": c.get("gate"),
            "blocked_reason": c.get("blocked_reason"),
            "in_scope": c.get("in_scope"),
            "rationale": c.get("rationale"),
            "basis": basis,
        })
    src = candidate_record.get("source") or {}
    body = {
        "diff_id": diff_id or ("diff-%s" % candidate_record.get("pipeline_id")),
        "pipeline_id": candidate_record.get("pipeline_id"),
        "created_at": _now(),
        "source": src,
        "changes": rows,
        "counts": {
            "total": len(rows),
            "open": sum(1 for r in rows if r.get("gate") == GATE_OPEN),
            "blocked": sum(1 for r in rows if r.get("gate") != GATE_OPEN),
        },
    }
    body["diff_hash"] = compute_diff_hash(body["diff_id"], body["pipeline_id"], rows)
    return body


def compute_diff_hash(diff_id: str, pipeline_id: str, rows: list) -> str:
    """diff 的**内容哈希**（可重算）。

    校验时**重新算一遍**再比，而不是直接信文件里存的 `diff_hash`——
    否则有人改了 changes 却留着旧 hash，篡改就查不出来。
    """
    return hash_obj({"diff_id": diff_id, "pipeline_id": pipeline_id, "changes": rows})


def diff(pipeline_id: str, *, diff_id: str | None = None) -> dict:
    """生成并落盘可审 diff（JSON + Markdown）。"""
    path = _dir(CANDIDATES_DIR) / ("%s.json" % pipeline_id)
    if not path.is_file():
        raise CalibrationError("candidate_missing", str(path))
    record = _read_json(path)
    body = build_diff(record, diff_id=diff_id)
    out = _write_json(_dir(DIFFS_DIR) / ("%s.json" % body["diff_id"]), body)
    md = _dir(DIFFS_DIR) / ("%s.md" % body["diff_id"])
    md.write_text(render_diff_markdown(body), encoding="utf-8")
    body["_path"] = _rel(out)
    body["_md_path"] = _rel(md)
    return body


def render_diff_markdown(body: dict) -> str:
    """把 diff 渲染成人能审的 Markdown。"""
    src = body.get("source") or {}
    lines = ["# 能力档案变更 diff（待人工审）", ""]
    lines.append("- diff_id：`%s`" % body.get("diff_id"))
    lines.append("- pipeline_id：`%s`" % body.get("pipeline_id"))
    lines.append("- 生成时间：%s" % body.get("created_at"))
    lines.append("- 来源：B 站 `%s` / `%s`（sha256 `%s`）"
                 % (src.get("bvid"), src.get("asr_file"), (src.get("asr_sha256") or "")[:16]))
    lines.append("- OCR：%s（%s）" % (src.get("ocr_status"), src.get("ocr_file") or "-"))
    lines.append("- 变更条目：%d（可应用 %d / 被闸门挡住 %d）"
                 % (body["counts"]["total"], body["counts"]["open"], body["counts"]["blocked"]))
    lines.append("")
    lines.append("| change_id | 目标文件 | 字段 | 旧值 | 新值 | 依据 | 核验 | 闸门 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in body.get("changes") or []:
        basis = "<br>".join(
            "%s（%s）%s" % (b["claim_id"], b.get("verification"),
                            "；".join(b.get("repo_locators") or []) or "无仓库定位")
            for b in (r.get("basis") or [])) or "-"
        lines.append("| %s | %s | `%s` | `%s` | `%s` | %s | %s | %s |" % (
            r.get("change_id"), r.get("file"), r.get("field_path"),
            _short(r.get("old_value")), _short(r.get("new_value")),
            basis, r.get("verification"), r.get("gate")))
    lines.append("")
    lines.append("## 每条变更的依据与理由")
    for r in body.get("changes") or []:
        lines.append("")
        lines.append("### %s · `%s`" % (r.get("change_id"), r.get("field_path")))
        lines.append("")
        lines.append("- 操作：`%s`；旧值 `%s` → 新值 `%s`"
                     % (r.get("op"), _short(r.get("old_value")), _short(r.get("new_value"))))
        lines.append("- 理由：%s" % (r.get("rationale") or "-"))
        if r.get("blocked_reason"):
            lines.append("- **闸门**：%s（%s）" % (r.get("gate"), r.get("blocked_reason")))
        for b in (r.get("basis") or []):
            lines.append("- 依据 %s：%s" % (b.get("claim_id"), b.get("statement")))
            lines.append("  - ASR 段：%s；时间码：%s；OCR：%s"
                         % (b.get("asr_segments"), b.get("asr_timecode"), b.get("ocr_status")))
            lines.append("  - 仓库可复算位置：%s"
                         % ("；".join(b.get("repo_locators") or []) or "（无）"))
            if b.get("official_ref"):
                lines.append("  - 官方文档（**仅登记，待人工核**）：%s"
                             % "；".join(str(o) if isinstance(o, str) else o.get("url", "")
                                         for o in b["official_ref"]))
    lines.append("")
    return "\n".join(lines)


def _short(v) -> str:
    if v is None:
        return "(不存在)"
    s = str(v)
    return s if len(s) <= 80 else (s[:77] + "...")


# --------------------------------------------------------------------- 3 批准
def approve(diff_id: str, *, operator: str, reason: str, verdict: str = "approve",
            approved_change_ids: list | None = None, at: str | None = None) -> dict:
    """登记**人工批准记录**。

    没有这条记录，`apply` 一律拒绝（`approval_missing`）。
    """
    dpath = _dir(DIFFS_DIR) / ("%s.json" % diff_id)
    if not dpath.is_file():
        raise CalibrationError("diff_missing", str(dpath))
    body = _read_json(dpath)
    if not operator or not str(operator).strip():
        raise CalibrationError("approval_operator_missing", "批准必须留人名")
    if not reason or not str(reason).strip():
        raise CalibrationError("approval_reason_missing", "批准必须写理由")
    if verdict not in APPROVAL_VERDICTS:
        raise CalibrationError("approval_verdict_invalid", str(verdict))
    all_ids = [c["change_id"] for c in (body.get("changes") or [])]
    if verdict in ("revise", "reject") and approved_change_ids is None:
        scope = []                      # 驳回/要求修改：没有「通过的集合」
    else:
        scope = list(approved_change_ids) if approved_change_ids is not None else list(all_ids)
    unknown = [i for i in scope if i not in all_ids]
    if unknown:
        raise CalibrationError("approval_unknown_change", ",".join(unknown))
    if verdict in APPLYABLE_VERDICTS and not scope:
        raise CalibrationError("approval_empty_scope", "通过的变更集合为空")
    if verdict in ("revise", "reject") and scope:
        raise CalibrationError("approval_scope_not_allowed",
                               "%s 的结论不应带通过集合" % verdict)
    stamp = at or _now()
    seq = len(list(_dir(APPROVALS_DIR).glob("apr-%s-*.json" % diff_id))) + 1
    approval_id = "apr-%s-%02d" % (diff_id, seq)
    record = {
        "approval_id": approval_id,
        "diff_id": diff_id,
        "diff_hash": body.get("diff_hash"),
        "pipeline_id": body.get("pipeline_id"),
        "verdict": verdict,
        "operator": str(operator).strip(),
        "at": stamp,
        "reason": str(reason).strip(),
        "approved_change_ids": scope,
        "decision_gate": "CAL",
    }
    path = _write_json(_dir(APPROVALS_DIR) / ("%s.json" % approval_id), record)
    record["_path"] = _rel(path)
    record["_hash"] = hash_obj({k: v for k, v in record.items() if not k.startswith("_")})
    return record


def list_approvals(diff_id: str | None = None) -> list:
    out = []
    for p in sorted(_dir(APPROVALS_DIR).glob("*.json")):
        rec = _read_json(p)
        if diff_id and rec.get("diff_id") != diff_id:
            continue
        out.append(rec)
    return out


# --------------------------------------------------------------------- 4 应用
def apply(approval_id: str, *, profile: str = "video") -> dict:
    """应用已批准的变更 → **新建版本文件**（生产档案原地不动）。

    拒绝条件（全部 fail-closed）：
    - 没有批准记录 → `approval_missing`
    - 结论不是通过 → `approval_not_approve`
    - diff 不存在 / 被改动 → `diff_missing` / `diff_hash_mismatch`
    - 变更被闸门挡住（证据不足 / 与仓库矛盾 / 目标是生产约束）→ `change_blocked`
    - 依据声明缺证据 → `evidence_missing`
    - 目标不在版本目录内 → `production_profile_read_only`
    """
    apath = _dir(APPROVALS_DIR) / ("%s.json" % approval_id)
    if not apath.is_file():
        raise CalibrationError("approval_missing", str(apath))
    approval = _read_json(apath)
    if approval.get("verdict") not in APPLYABLE_VERDICTS:
        raise CalibrationError("approval_not_approve",
                               "结论为 %s，不允许应用" % approval.get("verdict"))

    dpath = _dir(DIFFS_DIR) / ("%s.json" % approval.get("diff_id"))
    if not dpath.is_file():
        raise CalibrationError("diff_missing", str(dpath))
    body = _read_json(dpath)
    recomputed = compute_diff_hash(body.get("diff_id"), body.get("pipeline_id"),
                                    body.get("changes") or [])
    if recomputed != body.get("diff_hash") or recomputed != approval.get("diff_hash"):
        raise CalibrationError("diff_hash_mismatch",
                               "diff 已被改动（重算 %s ≠ 记录 %s）"
                               % (recomputed, approval.get("diff_hash")))

    scope = list(approval.get("approved_change_ids") or [])
    rows = {c["change_id"]: c for c in (body.get("changes") or [])}
    missing = [i for i in scope if i not in rows]
    if missing:
        raise CalibrationError("approval_unknown_change", ",".join(missing))

    # 闸门 + 证据
    for cid in scope:
        row = rows[cid]
        if row.get("gate") != GATE_OPEN:
            raise CalibrationError(
                "change_blocked",
                "%s 被闸门挡住：%s" % (cid, row.get("blocked_reason") or row.get("gate")))
        if not row.get("basis"):
            raise CalibrationError("evidence_missing", "%s 没有依据声明" % cid)
        for b in row["basis"]:
            if not b.get("statement") or not (b.get("asr_segments") or b.get("repo_locators")
                                              or b.get("source_type") == "repo_fact"):
                raise CalibrationError("evidence_missing",
                                       "%s 的依据 %s 证据不全" % (cid, b.get("claim_id")))

    # 目标必须是能力档案
    target_files = {rows[cid].get("file") for cid in scope}
    if len(target_files) > 1:
        raise CalibrationError("change_blocked",
                               "一次应用只允许一个目标档案：%s" % "；".join(
                                   sorted(f or "?" for f in target_files)))
    target_file = rows[scope[0]].get("file") if scope else None
    if not target_file or not target_file.startswith(CAPABILITY_PROFILE_DIR + "/"):
        raise CalibrationError("production_profile_read_only",
                               "只允许版本化能力档案：%s" % target_file)

    # 从**生产档案**出发重建（可复现：生产档案 + 本次批准）
    src_path = workspace_root() / target_file
    data = _read_yaml(src_path)
    applied = []
    for cid in scope:
        row = rows[cid]
        model_id = _model_id_of(row["field_path"])
        change = CandidateChange(
            change_id=cid, file=row["file"], model_id=model_id,
            field_path=_field_path_of(row["field_path"], model_id),
            op=row["op"], old_value=row.get("old_value"),
            new_value=row.get("new_value"))
        set_value(data, change)
        applied.append(cid)

    version = _next_version(profile)
    out_path = _dir(VERSIONS_DIR) / ("%s.v%d.yaml" % (profile, version))
    header = (
        "# 能力档案版本 %d（**新增文件**，生产档案 %s 未被改写）\n"
        "# 来源：pipeline=%s diff=%s approval=%s（%s，%s）\n"
        "# 基准：生产档案 sha256=%s\n"
        "# 本文件由 platform/core/calibration/capability_review.py 生成，请勿手改。\n"
        % (version, target_file, body.get("pipeline_id"), body.get("diff_id"),
           approval_id, approval.get("operator"), approval.get("at"),
           sha256_file(src_path)))
    out_path.write_text(header + _dump_yaml(data), encoding="utf-8")

    ref = {
        "profile": profile,
        "version": version,
        "path": _rel(out_path),
        "sha256": sha256_file(out_path),
        "source": target_file,
        "source_sha256": sha256_file(src_path),
        "applied_at": _now(),
        "approval_id": approval_id,
        "diff_id": body.get("diff_id"),
        "pipeline_id": body.get("pipeline_id"),
        "change_ids": applied,
    }
    _register_version(ref)
    return ref


def _model_id_of(display_path: str) -> str:
    if display_path.startswith("models[id="):
        return display_path[len("models[id="):display_path.index("]")]
    return ""


def _field_path_of(display_path: str, model_id: str) -> str:
    prefix = "models[id=%s]." % model_id
    if display_path.startswith(prefix):
        return display_path[len(prefix):]
    return display_path


def _read_yaml(path: Path) -> dict:
    import yaml

    if not path.is_file():
        raise CalibrationError("profile_missing", str(path))
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        raise CalibrationError("profile_invalid", "%s: %s" % (path, exc))


def _dump_yaml(data: dict) -> str:
    import yaml

    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False,
                          default_flow_style=False, width=100)


def _next_version(profile: str) -> int:
    best = 0
    for p in _dir(VERSIONS_DIR).glob("%s.v*.yaml" % profile):
        try:
            n = int(p.name.split(".v")[1].split(".")[0])
        except (IndexError, ValueError):
            continue
        best = max(best, n)
    return best + 1


def _index_path() -> Path:
    return _dir(VERSIONS_DIR) / "index.json"


def _register_version(ref: dict) -> None:
    path = _index_path()
    data = _read_json(path) if path.is_file() else {"profiles": {}}
    data.setdefault("profiles", {}).setdefault(ref["profile"], []).append(ref)
    _write_json(path, data)


def list_versions(profile: str = "video") -> list:
    path = _index_path()
    if not path.is_file():
        return []
    data = _read_json(path)
    return list((data.get("profiles") or {}).get(profile) or [])


def version_ref(profile: str = "video", version: int | None = None) -> dict:
    """产出物该记录的**档案版本引用**（版本号 + 哈希）。

    - 指定 `version` → 取那一版；不指定 → 取最新版；
    - 一版都没有 → 返回空引用（**不编造版本号**）。
    """
    versions = list_versions(profile)
    if not versions:
        return {"profile": profile, "version": None, "path": "", "sha256": "",
                "found": False,
                "note": "尚无已批准的能力档案版本（生产档案仍是唯一真相源）"}
    if version is None:
        ref = versions[-1]
    else:
        matched = [v for v in versions if v.get("version") == version]
        if not matched:
            raise CalibrationError("version_not_found", "%s v%s" % (profile, version))
        ref = matched[0]
    out = dict(ref)
    out["found"] = True
    return out


# --------------------------------------------------------------------- Run 引用
def record_run_capability_version(run_id: str, profile: str = "video",
                                  version: int | None = None) -> dict:
    """把某个 Run 用的**档案版本 + 哈希**记下来。

    **旧 Run 不会被静默改变**：记的是**具体版本文件 + 哈希**，后来的新版本是
    新文件，不会回头改这份记录。
    """
    ref = version_ref(profile, version)
    if not ref.get("found"):
        raise CalibrationError("version_not_found",
                               "档案 %s 还没有已批准的版本" % profile)
    path = _dir(RUNS_DIR) / str(run_id) / "capability_version.json"
    record = {"run_id": str(run_id), "recorded_at": _now(), "capability_versions": {
        profile: ref}}
    _write_json(path, record)
    return record


def get_run_capability_version(run_id: str, profile: str = "video") -> dict:
    path = calibration_dir() / RUNS_DIR / str(run_id) / "capability_version.json"
    if not path.is_file():
        return {"run_id": str(run_id), "found": False,
                "note": "该 Run 尚未记录能力档案版本"}
    rec = _read_json(path)
    ref = (rec.get("capability_versions") or {}).get(profile)
    out = dict(rec)
    out["found"] = ref is not None
    out["ref"] = ref
    return out


def attach_version_ref(meta: dict, profile: str = "video",
                        version: int | None = None) -> dict:
    """给**产出物 meta** 挂上「本次用的档案版本 + 哈希」。

    产出物（Artifact.meta / plan）据此就能回答「这条是按哪版档案做的」。
    """
    out = dict(meta or {})
    ref = version_ref(profile, version)
    versions = dict(out.get("capability_versions") or {})
    versions[profile] = ref
    out["capability_versions"] = versions
    return out


# --------------------------------------------------------------------- Decision
def decision_compatibility() -> dict:
    """检查 `Decision` 表**能不能容纳**这条批准（gate=`CAL`）。

    **本模块不改 `models.py` 与 `migrations/`**（由 Lead 统一管）——所以这里
    只做**体检 + 报告**，不自动写库。
    """
    report = {
        "gate": "CAL",
        "gate_supported": False,
        "target_type": "capability",
        "target_type_supported": False,
        "schema_gate_supported": False,
        "schema_target_type_supported": False,
        "model_ref": "platform/core/models.py:160（Decision.Gate）",
        "schema_ref": "config/schemas/decision.schema.json:10-11",
        "notes": [],
    }
    try:
        from core.models import Decision
        gates = [g.value for g in Decision.Gate]
        types = [t.value for t in Decision.TargetType]
        report["gate_supported"] = "CAL" in gates
        report["target_type_supported"] = "capability" in types
        report["current_gates"] = gates
        report["current_target_types"] = types
        report["model_ref"] = "platform/core/models.py:160-169（Decision.Gate）"
    except Exception as exc:  # noqa: BLE001
        report["notes"].append("读取 Decision 失败：%s" % exc)
    schema_path = workspace_root() / "config" / "schemas" / "decision.schema.json"
    if schema_path.is_file():
        try:
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            gates = (schema.get("properties") or {}).get("gate", {}).get("enum") or []
            types = (schema.get("properties") or {}).get("target_type", {}).get("enum") or []
            report["schema_gate_supported"] = "CAL" in gates
            report["schema_target_type_supported"] = "capability" in types
            report["current_schema_gates"] = gates
            report["current_schema_target_types"] = types
        except ValueError as exc:
            report["notes"].append("decision.schema.json 解析失败：%s" % exc)
    ready = (report["gate_supported"] and report["target_type_supported"]
             and report["schema_gate_supported"]
             and report["schema_target_type_supported"])
    report["decision_ready"] = ready
    if not ready:
        report["notes"].append(
            "Decision 表当前**装不下** gate=CAL 的批准记录：需要 Lead 在 "
            "models.py 的 Decision.Gate 增加 CAL、在 Decision.TargetType 增加 "
            "capability、同步 config/schemas/decision.schema.json 的两个 enum，"
            "并补一条 AlterField 迁移。在此之前，批准记录只落在 "
            "config/calibration/approvals/（文件留痕），**不写库**。")
    return report


def decision_payload(approval: dict, diff_body: dict) -> dict:
    """把批准记录映射成 `Decision` 表的**行内容**（形状可容纳）。"""
    compat = decision_compatibility()
    scope = list(approval.get("approved_change_ids") or [])
    rows = {c["change_id"]: c for c in (diff_body.get("changes") or [])}
    return {
        "schema": "video/decision/1",
        "gate": "CAL",
        "target_type": "capability",
        "target_id": "%s:%s" % (approval.get("pipeline_id"), approval.get("diff_id")),
        "target_hash": approval.get("diff_hash") or "",
        "verdict": approval.get("verdict"),
        "reason": approval.get("reason"),
        "operator": approval.get("operator"),
        "at": approval.get("at"),
        "review_evidence": {
            "artifacts": {
                "diff": diff_body.get("diff_id"),
                "diff_hash": approval.get("diff_hash"),
                "candidate_pipeline": approval.get("pipeline_id"),
            },
            "reviewed_findings": scope,
            "duration_s": 0,
            "diff_notes": "; ".join(
                "%s: %s → %s" % (cid, _short(rows[cid].get("old_value")),
                                 _short(rows[cid].get("new_value")))
                for cid in scope if cid in rows),
        },
        "_decision_ready": compat.get("decision_ready"),
        "_compat": compat,
    }


# --------------------------------------------------------------------- 视图
def calibration_view(*, pipeline_id: str | None = None) -> dict:
    """对外总览（只读）。"""
    cdir = _dir(CANDIDATES_DIR)
    pipelines = sorted(p.stem for p in cdir.glob("*.json"))
    latest = pipeline_id or (pipelines[-1] if pipelines else None)
    out = {
        "pipelines": pipelines,
        "latest_pipeline": latest,
        "versions": list_versions("video"),
        "approvals": [{k: v for k, v in a.items()} for a in list_approvals()],
        "decision_compatibility": decision_compatibility(),
    }
    if latest:
        p = cdir / ("%s.json" % latest)
        if p.is_file():
            rec = _read_json(p)
            out["source"] = rec.get("source")
            out["counts"] = rec.get("counts")
    return out
