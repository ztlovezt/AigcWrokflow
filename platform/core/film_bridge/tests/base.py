"""P2-08 测试基类与断言助手。

三条硬规则在这里落成可执行代码：

1. **真负向** —— `assert_rejected()` 要求「抛错」且「无副作用」；
   返回错误码、返回 False、返回 dict 带 error 字段，**都不算通过**。
2. **不改业务代码修绿** —— 基类只读实现；实现不到位就 `skip` 或 `fail`，
   绝不通过修改 `platform/core/**` 的实现让用例变绿。
3. **不双写（D2）** —— 基类不提供任何 Toonflow 内部对象的构造器。
"""
from __future__ import annotations

import json
from typing import Any, Callable, Iterable

from _fixtures.dbstate import DbState, assert_no_side_effects, assert_only_new_rows, snapshot_state


class FilmBridgeContractTest:
    """平台侧契约测试基类。

    继承 `unittest.TestCase` 语义不必要 —— 本套件用 pytest；
    这里只提供**断言助手**与**快照**，故为普通 mixin。
    """

    # -- 副作用断言 ------------------------------------------------------
    def snapshot(self) -> DbState:
        """抓取当前证据态快照（须带 ``pytest.mark.django_db``）。"""
        return snapshot_state()

    def assert_no_side_effects(self, before: DbState) -> None:
        """断言「什么都没变」：行数不变 + 内容摘要不变。"""
        assert_no_side_effects(before)

    def assert_only_new_rows(self, before: DbState, *, expected_new: dict[str, int]) -> None:
        """断言「只允许新增指定行数，既有行一字未改」。"""
        assert_only_new_rows(before, expected_new=expected_new)

    # -- 真负向断言 ------------------------------------------------------
    def assert_rejected(
        self,
        call: Callable[..., Any],
        *args: Any,
        exc_types: Iterable[type[BaseException]] = (ValueError, PermissionError, KeyError),
        before: DbState | None = None,
        **kwargs: Any,
    ) -> BaseException:
        """断言调用**被拒绝**，并断言**没有副作用**。

        「被拒绝」的判定标准是**抛出异常**——返回错误码、返回 False、
        返回带 error 字段的字典都**不算**拒绝（这是任务书的硬约束）。

        返回捕获到的异常，便于断言错误文案/原因码。
        """
        try:
            result = call(*args, **kwargs)
        except exc_types as exc:          # noqa: PERF203 —— 这里就是要区分捕获
            if before is not None:
                self.assert_no_side_effects(before)
            return exc
        raise AssertionError(
            "期望被拒绝（抛 %s），实际却正常返回：%s"
            % (
                ", ".join(t.__name__ for t in exc_types),
                json.dumps(result, ensure_ascii=False, default=str)[:500],
            )
        )

    # -- 契约层断言 ------------------------------------------------------
    def assert_contract_valid(self, schema: dict, instance: Any, *, label: str = "") -> None:
        """断言实例符合契约 schema（fail-closed：错误列表必须为空）。"""
        from _fixtures.contracts import schema_errors

        errors = schema_errors(schema, instance)
        assert not errors, "%s 契约校验失败：\n%s" % (label or "实例", "\n".join(errors))

    def assert_contract_invalid(self, schema: dict, instance: Any, *, label: str = "") -> list[str]:
        """断言实例**被契约拒绝**，并返回错误列表（供进一步断言原因）。"""
        from _fixtures.contracts import schema_errors

        errors = schema_errors(schema, instance)
        assert errors, "%s 应当被契约拒绝，却通过了校验" % (label or "实例")
        return errors
