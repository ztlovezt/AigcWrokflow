"""artifact-store：产物注册 + schema 校验 + material_class + partial 保留（§5.2 规则 1）。

- 幂等：同 run/type/path 只注册一次（重复注册返回既有记录）。
- schema：JSON schema 文件放 SCHEMA_DIR；未登记的 type 走宽松模式（只验文件存在）。
- 路径：一律存「相对工作区根」路径（§9.2.6 约定 1）。
"""
import hashlib
import json
from pathlib import Path

from django.conf import settings

from .models import Artifact, NodeTask, Run

# type -> (schema 文件名, 描述)。M1 先接 derived 与两份 jsonl（§9.2.5 批 2）
TYPE_SCHEMAS = {
    "brief": ("video_generation_brief.schema.json", "生成输入契约"),
}
# jsonl 行级最低字段要求（P0-05 的 18/11 字段口径的最低子集）
JSONL_MIN_FIELDS = {
    "contents": {"aweme_id", "title", "liked_count"},
    "comments": {"comment_id", "content"},
}


class ArtifactError(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code
        self.text = text


def _abs(rel_path: str):
    p = settings.WORKSPACE_ROOT / rel_path
    return p


def _sha256(path, limit=1 << 20) -> str:
    """文件 sha256；**目录**产物改用「文件名 + 大小」的稳定摘要。

    背景（2026-11-14，N6 产物注册）：N6 的「抽帧目录」是一个目录，
    直接 open() 会抛 IsADirectoryError。目录摘要按「相对路径 + 字节数」
    排序后逐条喂进 sha256——同内容同结果，内容变了摘要就变，
    仍可作为「产物是否被改动」的判据。
    """
    p = Path(path)
    if p.is_dir():
        h = hashlib.sha256()
        for f in sorted(p.rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(p).as_posix()
            try:
                size = f.stat().st_size
            except OSError:
                size = -1
            h.update(f"{rel}:{size}\n".encode("utf-8"))
        return h.hexdigest()
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read(limit))
    return h.hexdigest()


def _validate_jsonl(path, kind: str) -> list:
    """逐行 JSON 解析 + 首行字段子集校验。返回警告列表，硬错误抛 ArtifactError。"""
    warns, first = [], None
    n = 0
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise ArtifactError("bad_jsonl", f"第 {i} 行 JSON 解析失败：{e}")
            if first is None:
                first = obj
            n += 1
    if n == 0:
        raise ArtifactError("empty", "产物为空文件")
    missing = JSONL_MIN_FIELDS.get(kind, set()) - set(first or {})
    if missing:
        warns.append(f"首行缺字段 {sorted(missing)}")
    warns.append(f"共 {n} 行")
    return warns


def _validate_json_schema(path, schema_file: str) -> list:
    import jsonschema
    schema_path = settings.SCHEMA_DIR / schema_file
    if not schema_path.exists():
        return [f"schema 文件缺失 {schema_file}，跳过校验"]
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    data = json.loads(open(path, encoding="utf-8").read())
    jsonschema.validate(data, schema)  # 失败抛 jsonschema.ValidationError
    return []


def register(run: Run, *, type: str, path: str, node_task: NodeTask = None,
             material_class: str = "public", status: str = "ok",
             scoring_path: str = "", meta=None, asset_key: str = "") -> tuple[Artifact, list]:
    """注册产物（幂等）。返回 (artifact, warns)。校验硬失败抛 ArtifactError。

    asset_key（2026-11-14 新增）：稳定业务键，跨 Run 指向「同一个逻辑资产」
    （如 n6:media:dy:<aweme_id>）。它让产物归属不再依赖 Run.params 之类的
    易失索引——索引丢了仍可由本键反查（见《产物与附件存储方案_v1.0.md》）。
    """
    existing = Artifact.objects.filter(run=run, type=type, path=path).first()
    if existing:
        return existing, ["已注册（幂等跳过）"]

    abs_path = _abs(path)
    if not abs_path.exists():
        raise ArtifactError("missing", f"产物文件不存在：{path}")

    warns = []
    try:
        if type in TYPE_SCHEMAS:
            warns += _validate_json_schema(abs_path, TYPE_SCHEMAS[type][0])
        elif type == "contents":
            warns += _validate_jsonl(abs_path, "contents")
        elif type == "comments":
            warns += _validate_jsonl(abs_path, "comments")
        elif type == "derived":
            warns += _validate_jsonl(abs_path, "contents") if str(path).endswith(".jsonl") else []
    except Exception as e:
        if isinstance(e, ArtifactError):
            raise
        raise ArtifactError("schema", f"schema 校验失败：{e}")

    art = Artifact.objects.create(
        run=run, node_task=node_task, type=type, path=path,
        asset_key=(asset_key or "")[:160],
        checksum=_sha256(abs_path), material_class=material_class,
        status=status, scoring_path=scoring_path, meta={"warns": warns, **(meta or {})},
    )
    return art, warns


# ---------------------------------------------------------------- 稳定业务键

# 资产键规范：<阶段>:<种类>:<平台目录>:<业务标识>
#   阶段 n4/n5/n6/n7 · 种类 media/frames/manifest/card/brief/derived/candidates/summary/jsonl
#   平台目录 dy/xhs（与 output/media 下的目录名一致，不是 douyin 这类规范名）
#   业务标识 aweme_id 或 批次名
def asset_key(stage: str, kind: str, platform_dir: str, ident: str) -> str:
    """生成稳定业务键（跨 Run 稳定）。ident 为空时返回空串（不写 asset_key）。"""
    if not (stage and kind and ident):
        return ""
    return f"{stage}:{kind}:{platform_dir or '-'}:{ident}"[:160]


def mark_partial(artifact_ids: list) -> int:
    """失败现场保留（§2.3）：标 partial，资产库带灰标。"""
    return Artifact.objects.filter(id__in=artifact_ids).update(status=Artifact.Status.PARTIAL)


def solidify(run: Run, *, type: str, path: str) -> Artifact:
    """draft → ok（N5 产物固化的落法，M2 用，先在 M1 提供）。"""
    art = Artifact.objects.get(run=run, type=type, path=path)
    art.status = Artifact.Status.OK
    art.save(update_fields=["status"])
    return art
