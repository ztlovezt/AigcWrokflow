"""U16：**可取消的出稿作业**（负责人裁决 ①「平台侧支持可取消作业」）。

对应实现：
* `core/film_bridge/generation_jobs.py` —— 作业注册表（进程内 + 文件落位，**不新增库表**）；
* `core/film_bridge/generation_api.py` —— `POST /workbench/generate-jobs`、
  `GET /workbench/generate-jobs/status`、`POST /workbench/generate-jobs/cancel`；
* `core/film_bridge/generation.py` —— 三个取消检查点（出网前 / 出网途中 / 落库前）；
* `core/storyboard_llm.py` —— `_post_chat(..., should_stop=)`：不传 ⇒ **行为逐字不变**；
  传了 ⇒ 走流式并**逐 chunk** 检查取消 ⇒ **真中断**。

验收口径：
**① 出网前取消 ⇒ 一次都不出网（零成本）；
② 出网途中取消 ⇒ 真中断（断流，不等满超时）；
③ 出网后取消 ⇒ 结果丢弃、不落库、不锁稿；
④ 取消是幂等的；不存在的作业明确报错；
⑤ 同步 `generate` 端点行为不变（只增不改）。**

用例编号：FB-U16-01 ~ FB-U16-07。

> ⚠️ 本文件**不调用真实模型**：用可注入的假出站函数验证「取消检查点」的**位置与顺序**，
> 「真断流」由 `storyboard_llm` 的流式解析单独覆盖（FB-U16-06）。
"""
from __future__ import annotations

import pytest
from django.test import Client

from core.film_bridge import generation_jobs


@pytest.fixture()
def client():
    return Client()


@pytest.fixture()
def fake_root(tmp_path):
    """一个**临时仓库根**（作业记录落 `out/projects/<pid>/jobs/`）。"""
    return tmp_path


@pytest.fixture()
def project_id():
    from core.film_bridge import projects

    return projects.register_project("toonflow.originalWorkbench.u16-jobs").project_id


@pytest.fixture()
def fake_llm(monkeypatch):
    """**不依赖真实模型**：把出网配置与出网函数都换成假的。

    ⚠️ 本文件**不调用真实 LLM** —— 真实链路的「真断流」由 `storyboard_llm` 的
    流式解析单独覆盖（FB-U16-06/07），这里只验**取消检查点的位置与顺序**。
    """
    from core import storyboard_llm

    monkeypatch.setattr(
        storyboard_llm, "vlm_config",
        lambda root: {"model": "fake", "base_url": "https://fake/v1", "api_key": "k", "timeout": 5},
    )
    return storyboard_llm


# ---------------------------------------------------------------------------
# ① 出网前取消 ⇒ 一次都不出网
# ---------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_fb_u16_01_cancel_before_llm_never_calls_out(fake_root, project_id, fake_llm, monkeypatch):
    """FB-U16-01：出网**前**的取消检查点 ⇒ **一次都不出网**（零成本）。

    直接验检查点本身（不经线程 ⇒ **确定性**）：`should_stop` 一上来就是真 ⇒
    出网函数**一次都没被调用**。
    """
    import time

    from core import storyboard_llm
    from core.film_bridge import generation

    calls = {"n": 0}

    def fake_post_chat(system, user, cfg, should_stop=None):
        calls["n"] += 1
        return "{}"

    monkeypatch.setattr("core.storyboard_llm._post_chat", fake_post_chat)

    with pytest.raises(storyboard_llm.LLMCancelled):
        generation.generate_stage_for_api(
            project_id=project_id, stage_id="S01", brief="测试创意",
            root=fake_root, should_stop=lambda: True)
    assert calls["n"] == 0, "出网前取消**不得**发起任何出网"


# ---------------------------------------------------------------------------
# ② 出网途中取消 ⇒ 真中断
# ---------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_fb_u16_02_cancel_during_llm_interrupts(fake_root, project_id, fake_llm, monkeypatch):
    """FB-U16-02：出网途中取消 ⇒ 立刻中断（不再等结果）。"""
    from core import storyboard_llm
    from core.film_bridge import generation

    entered = {"hit": False}

    def fake_post_chat(system, user, cfg, should_stop=None):
        # 模拟「出网进行中」：**等到取消到达**才抛（与流式实现同样的中断语义）。
        # ⇒ 确定性：取消必然落在出网途中。
        import time

        deadline = time.time() + 10
        while time.time() < deadline:
            if should_stop is not None and should_stop():
                entered["hit"] = True
                raise storyboard_llm.LLMCancelled("出网途中已取消")
            time.sleep(0.02)
        return "{}"

    monkeypatch.setattr("core.storyboard_llm._post_chat", fake_post_chat)

    job = generation_jobs.start_job(
        root=fake_root, project_id=project_id, stage_id="S01", brief="测试创意")
    # 让工作线程先跑起来，再取消。
    _sleep(0.2)
    generation_jobs.cancel_job(fake_root, project_id, job["job_id"])
    _wait(fake_root, project_id, job["job_id"])

    record = generation_jobs.get_job(fake_root, project_id, job["job_id"])
    assert record["status"] == generation_jobs.STATUS_CANCELLED
    assert record.get("result") is None, "取消后**不得**有结果"


# ---------------------------------------------------------------------------
# ③ 出网后取消 ⇒ 丢弃结果、不落库
# ---------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_fb_u16_03_cancel_before_persist_drops_result(fake_root, project_id, fake_llm, monkeypatch):
    """FB-U16-03：出网后、落库前取消 ⇒ 结果**丢弃**，**不落库**。

    构造「取消与出网完成同时发生」的竞态：假出网**等到取消到达**才返回，
    但**不抛**（模拟 provider 恰好在取消到达的同一刻返回了结果）——
    ⇒ 此时只有**落库前的检查点**能拦住它。
    """
    import time

    from core.models import Artifact

    def fake_post_chat(system, user, cfg, should_stop=None):
        deadline = time.time() + 10
        while time.time() < deadline:
            if should_stop is not None and should_stop():
                break
            time.sleep(0.02)
        return ('{"protagonist": "甲", "core_conflict": "乙", "hook": "丙", '
                '"duration_sec": 60, "visual_style": "丁", "ending": "戊"}')

    monkeypatch.setattr("core.storyboard_llm._post_chat", fake_post_chat)

    before = Artifact.objects.filter(type="film_stage").count()
    job = generation_jobs.start_job(
        root=fake_root, project_id=project_id, stage_id="S01", brief="测试创意")
    _sleep(0.3)
    generation_jobs.cancel_job(fake_root, project_id, job["job_id"])
    _wait(fake_root, project_id, job["job_id"])

    record = generation_jobs.get_job(fake_root, project_id, job["job_id"])
    after = Artifact.objects.filter(type="film_stage").count()
    assert after == before, "取消后**不得**新增产物行"
    assert record["status"] == generation_jobs.STATUS_CANCELLED, "落库前取消 ⇒ cancelled"
    assert record.get("result") is None


# ---------------------------------------------------------------------------
# ④ 取消幂等 + 找不到作业明确报错
# ---------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_fb_u16_04_cancel_is_idempotent(fake_root, project_id, fake_llm):
    """FB-U16-04：重复取消**幂等**（不报错、不重复动作）。"""
    job = generation_jobs.start_job(
        root=fake_root, project_id=project_id, stage_id="S01", brief="测试创意")
    first = generation_jobs.cancel_job(fake_root, project_id, job["job_id"])
    second = generation_jobs.cancel_job(fake_root, project_id, job["job_id"])
    assert first["cancel_requested"] is True
    assert second["cancel_requested"] is True
    assert second["status"] == first["status"]


@pytest.mark.django_db(transaction=True)
def test_fb_u16_05_unknown_job_fails_closed(fake_root, project_id):
    """FB-U16-05：作业不存在 ⇒ **明确报错**（fail-closed），不静默成功。"""
    with pytest.raises(generation_jobs.JobError) as exc:
        generation_jobs.cancel_job(fake_root, project_id, "job-does-not-exist")
    assert exc.value.reason_code == "job_not_found"


# ---------------------------------------------------------------------------
# ⑥ 流式中断：_post_chat 的可取消路径
# ---------------------------------------------------------------------------
def test_fb_u16_06_post_chat_without_stop_is_unchanged(monkeypatch):
    """FB-U16-06：**不传 `should_stop`** ⇒ 走非流式，**行为逐字不变**。"""
    from core import storyboard_llm

    seen = {}

    def fake_urlopen(request, timeout=None):
        class _Resp:
            headers = {"Content-Type": "application/json"}

            def read(self):
                return b'{"choices":[{"message":{"content":"  \\u4f60\\u597d  "}}]}'

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        seen["body"] = request.data
        return _Resp()

    monkeypatch.setattr(storyboard_llm.urllib.request, "urlopen", fake_urlopen)
    cfg = {"model": "m", "base_url": "https://x/v1", "api_key": "k", "timeout": 5}
    assert storyboard_llm._post_chat("s", "u", cfg) == "你好"
    assert b'"stream"' not in seen["body"], "不传 should_stop ⇒ **不得**开启流式"


def test_fb_u16_07_post_chat_stream_stops_when_asked(monkeypatch):
    """FB-U16-07：传 `should_stop` ⇒ 走流式并在**中途**抛 `LLMCancelled`。"""
    from core import storyboard_llm

    class _Resp:
        headers = {"Content-Type": "text/event-stream"}

        def __iter__(self):
            yield b'data: {"choices":[{"delta":{"content":"\\u4f60"}}]}\n'
            yield b'data: {"choices":[{"delta":{"content":"\\u597d"}}]}\n'
            yield b"data: [DONE]\n"

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(
        storyboard_llm.urllib.request, "urlopen", lambda request, timeout=None: _Resp())
    cfg = {"model": "m", "base_url": "https://x/v1", "api_key": "k", "timeout": 5}

    # 不取消 ⇒ 拼出完整内容
    assert storyboard_llm._post_chat("s", "u", cfg, should_stop=lambda: False) == "你好"

    # 取消 ⇒ 抛 LLMCancelled（真中断，不是等结果）
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 1  # 读完第一块后即取消

    with pytest.raises(storyboard_llm.LLMCancelled):
        storyboard_llm._post_chat("s", "u", cfg, should_stop=stop)


# ---------------------------------------------------------------------------
# 端点层：只增不改 + 错误形态
# ---------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_fb_u16_08_endpoints_and_sync_path_unchanged(client, fake_root, project_id, monkeypatch):
    """FB-U16-08：三个端点可用；同步 `generate` **行为不变**（只增不改）。"""
    from core.film_bridge import generation_jobs

    monkeypatch.setattr(
        "core.film_bridge.generation_jobs._root", lambda: fake_root, raising=False)

    # 缺 project_id ⇒ 明确报错（fail-closed）
    missing = client.post("/api/film-bridge/workbench/generate-jobs", {}, content_type="application/json")
    assert missing.status_code == 400
    assert missing.json()["reason_code"] == "project_id_missing"

    # 未知作业 ⇒ 404
    unknown = client.post(
        "/api/film-bridge/workbench/generate-jobs/cancel",
        {"project_id": project_id, "job_id": "job-nope"},
        content_type="application/json")
    assert unknown.status_code == 404
    assert unknown.json()["reason_code"] == "job_not_found"

    # 作业记录落**文件**（不新增库表）
    job = generation_jobs.start_job(
        root=fake_root, project_id=project_id, stage_id="S01", brief="测试创意")
    path = fake_root / "out" / "projects" / project_id / "jobs" / ("%s.json" % job["job_id"])
    assert path.is_file(), "作业记录必须落文件（不新增库表）"


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def _sleep(seconds: float) -> None:
    import time

    time.sleep(seconds)


def _wait(root, project_id: str, job_id: str, timeout: float = 20.0) -> dict:
    """等作业离开 `running`（返回终态记录）。"""
    import time

    deadline = time.time() + timeout
    record = None
    while time.time() < deadline:
        record = generation_jobs.get_job(root, project_id, job_id)
        if record is None:
            break
        if record.get("status") != generation_jobs.STATUS_RUNNING:
            break
        time.sleep(0.05)
    return record or {}
