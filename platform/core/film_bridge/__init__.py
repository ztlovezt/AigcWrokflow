"""film_bridge —— T6 创作域 ↔ T5 证据域 的桥接层。

**边界（D2）**：
- 创作态归 Toonflow（fork），证据态归 Django（platform）。
- 本包只做**映射与校验**，不双写任何一侧的事实。

**P2-04 交付范围**：O0–O3 四个原创前置节点。
- O0 来源与权利校验（`rights.py`）
- O1 ShotPackage/上下文校验（`contract.py`）
- O2 GenerationUnit 与成本档（`mapping.py`）
- O3 资产绑定与 manifest（`binding.py`）

**不属于本包**（其他任务负责，勿在此实现）：
- P2-05 幂等交接（`adapter.py` 的 `create_original_run` / `handoff`）
- P2-06/P2-07 锁稿与实现细节（`lock.py`）
"""
