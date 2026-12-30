"""作品路线（Y7）的**单一受控词表**。

== 为什么要有这个模块 ==

B4：页面下拉用的是 `vertical-fast` / `feature-film` / `anime-drama`，
而出稿默认走 `short-drama` —— **两套词表，无法对账**，路线选择对生成内容没有作用。

本模块把词表收敛成**一份**：`config/film/routes.json`（仓库根 `config/film/`，
与 `config/film/stages/` 同层 —— 平台与前端**共用的配置层**）。

== 口径 ==

* `id` 是**稳定标识**（进产物、进 payload、进锁稿上下文）；
  `label` 只是展示用中文 —— 改文案不动 id；
* 每条路线带 `aspect_ratio` 与 `target_duration_sec`
  —— S01 的 `S01-DURATION-MATCH-ROUTE` 与 S04 的
  `S04-TOTAL-DURATION-WITHIN-ROUTE` 都按**路线目标**判定时长，不做默认值兜底；
* 读不到 / 词表非法 ⇒ **fail-closed**（`RouteError`），不做「兜底默认值」。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "RouteError",
    "RouteDefinition",
    "ROUTES_FILE",
    "ROUTE_VERSION",
    "load_all",
    "load_route",
    "default_route_id",
    "route_ids",
    "route_catalog",
]


#: 仓库根（platform/core/film_bridge/ → 上三级）
_REPO_ROOT = Path(__file__).resolve().parents[3]
ROUTES_FILE = _REPO_ROOT / "config" / "film" / "routes.json"

#: 路线词表版本（改词表结构时递增）
ROUTE_VERSION = "film/routes/1"


class RouteError(Exception):
    """路线词表不可读或非法 —— **fail-closed**。"""


@dataclass(frozen=True)
class RouteDefinition:
    """一条受控路线。"""

    id: str
    label: str
    aspect_ratio: str
    target_duration_sec: int
    description: str = ""

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "aspect_ratio": self.aspect_ratio,
            "target_duration_sec": self.target_duration_sec,
            "description": self.description,
        }


def load_all() -> dict[str, RouteDefinition]:
    """载入全部受控路线（按 id 索引）。

    * 词表不可读 ⇒ 抛 `RouteError`（**不兜底**返回空表或默认值）；
    * 词表结构非法（缺 id / 重复 id / 画幅或时长不合法）⇒ 抛 `RouteError`。
    """
    try:
        raw = json.loads(ROUTES_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RouteError("路线词表不存在：%s" % ROUTES_FILE) from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise RouteError("路线词表不可读：%s（%s）" % (ROUTES_FILE, exc)) from exc

    rows = raw.get("routes")
    if not isinstance(rows, list) or not rows:
        raise RouteError("路线词表缺 routes 或为空：%s" % ROUTES_FILE)

    out: dict[str, RouteDefinition] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise RouteError("路线词表含非法条目：%r" % (row,))
        route_id = str(row.get("id") or "").strip()
        if not route_id:
            raise RouteError("路线词表有条目缺 id：%r" % (row,))
        if route_id in out:
            raise RouteError("路线词表有重复 id：%r" % route_id)
        label = str(row.get("label") or "").strip()
        if not label:
            raise RouteError("路线 %s 缺 label" % route_id)
        aspect_ratio = str(row.get("aspect_ratio") or "").strip()
        if not aspect_ratio:
            raise RouteError("路线 %s 缺 aspect_ratio" % route_id)
        duration = row.get("target_duration_sec")
        if not isinstance(duration, int) or isinstance(duration, bool) or duration <= 0:
            raise RouteError("路线 %s 的 target_duration_sec 必须是正整数：%r" % (route_id, duration))
        out[route_id] = RouteDefinition(
            id=route_id,
            label=label,
            aspect_ratio=aspect_ratio,
            target_duration_sec=duration,
            description=str(row.get("description") or "").strip(),
        )
    return out


def load_route(route_id: str) -> RouteDefinition:
    """取一条受控路线（未知 ⇒ `RouteError`，**不兜底**）。"""
    routes = load_all()
    route = routes.get(str(route_id or "").strip())
    if route is None:
        raise RouteError("未知路线 %r（合法：%s）" % (route_id, "、".join(sorted(routes))))
    return route


def default_route_id() -> str:
    """词表声明的默认路线。"""
    try:
        raw = json.loads(ROUTES_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RouteError("路线词表不可读：%s（%s）" % (ROUTES_FILE, exc)) from exc
    route_id = str(raw.get("default_route_id") or "").strip()
    if not route_id:
        raise RouteError("路线词表缺 default_route_id：%s" % ROUTES_FILE)
    load_route(route_id)  # 校验默认项确实在词表内
    return route_id


def route_ids() -> list[str]:
    """全部受控路线 id（按词表顺序）。"""
    return list(load_all().keys())


def route_catalog() -> dict:
    """给页面用的词表投影（含默认项）。"""
    routes = load_all()
    return {
        "version": ROUTE_VERSION,
        "default_route_id": default_route_id(),
        "routes": [route.as_dict() for route in routes.values()],
    }
