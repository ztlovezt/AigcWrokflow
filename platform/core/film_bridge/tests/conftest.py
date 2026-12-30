"""P2-08 平台侧契约测试集的 pytest 装配层。

职责（只做装配，不含任何被测逻辑）：

1. **路径装配** —— 让 `config.settings`（Django）与 `core.*`（平台包）可导入，
   并让 `docs/contract/_verify/` 下的契约校验模块可导入。
2. **测试库隔离守卫** —— 断言「本套件绝不读写生产库 `platform/db.sqlite3`」，
   并在会话结束时比对生产库文件哈希，把「不污染」从口头承诺变成**可执行断言**。
3. **公共 fixture** —— 契约装载、副作用快照、测试库名。

设计约束（来自 P2-08 任务书）：

* **不改业务代码让测试变绿**：本文件只装配，不触碰 `platform/core/models.py`
  与任何业务实现。
* **不双写（D2）**：本套件只断言「映射与证据态」，不断言 Toonflow 内部对象；
  因此**不 import 任何 toonflow 模块**。
* **真负向**：负向用例断言「被拒绝」+「无副作用」，不接受「返回了错误码就算过」。
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# 路径装配
# ---------------------------------------------------------------------------
TESTS_DIR = Path(__file__).resolve().parent          # platform/core/film_bridge/tests
PLATFORM_DIR = TESTS_DIR.parents[2]                   # platform/
REPO_ROOT = PLATFORM_DIR.parent                      # 仓库根
CONTRACT_DIR = REPO_ROOT / "docs" / "contract"
CONTRACT_SCHEMA_DIR = CONTRACT_DIR / "schemas"
CONTRACT_SAMPLES_DIR = CONTRACT_DIR / "_verify" / "samples"
CONTRACT_VERIFY_DIR = CONTRACT_DIR / "_verify"

#: 生产库（**只读**用于比对哈希，测试绝不写它）
PRODUCTION_DB = PLATFORM_DIR / "db.sqlite3"

for _p in (str(TESTS_DIR), str(PLATFORM_DIR), str(REPO_ROOT), str(CONTRACT_VERIFY_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def sha256_of_file(path: Path) -> str | None:
    """整文件 SHA256；文件不存在返回 None。"""
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# 测试库隔离守卫
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session", autouse=True)
def explicit_file_test_database():
    """把测试库**显式**指向一个临时 SQLite 文件（而不是默认的内存库）。

    做法（与集成 owner 的做法一致）
    ------------------------------
    1. 在系统临时目录造一个 ``p208-test-<pid>-<rand>.sqlite3``；
    2. 写进 ``settings.DATABASES['default']['TEST']['NAME']`` ——
       Django 的 sqlite 测试库默认落在内存库（``file:memorydb_default?...``），
       进程退出即消失、事后无从自证；指定 ``TEST['NAME']`` 才会真的建**文件库**；
    3. pytest-django 在本 fixture 之后创建该库并 ``migrate``；
    4. 会话结束时 pytest-django 销毁该库，随后本 fixture **删掉文件**。

    为什么不用 ``django.test.TestCase`` 的默认库
    --------------------------------------------
    默认库是内存库，隔离没问题但**不留痕**。文件库可自证「跑在哪个库上」，
    需要复盘时保留文件即可；用完即删，同样不留污染。

    ⚠️ 本 fixture 是 **session 级、autouse**，且**不依赖** ``django_db_setup`` ——
    因此一定在 pytest-django 建库**之前**执行，改写才生效。
    """
    import tempfile

    from django.conf import settings

    handle, raw_path = tempfile.mkstemp(prefix="p208-test-%d-" % os.getpid(), suffix=".sqlite3")
    os.close(handle)
    path = Path(raw_path)
    options = settings.DATABASES["default"].setdefault("TEST", {})
    saved = options.get("NAME")
    options["NAME"] = str(path)
    try:
        yield str(path)
    finally:
        if saved is None:
            options.pop("NAME", None)
        else:
            options["NAME"] = saved
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(path) + suffix)
            if candidate.exists():
                try:
                    candidate.unlink()
                except OSError:
                    pass


@pytest.fixture(scope="session", autouse=True)
def guard_production_db_untouched():
    """会话级守卫：整个 pytest 运行期间生产库文件哈希必须逐字节不变。

    这是「不得污染既有 db.sqlite3」的**可执行证据**，不是声明。
    任何一次对生产库的写入都会让本守卫失败（会话 teardown 时报）。
    """
    before = sha256_of_file(PRODUCTION_DB)
    yield
    after = sha256_of_file(PRODUCTION_DB)
    assert before == after, (
        "生产库 %s 在测试期间被修改（sha256 %s -> %s）——测试库隔离失效"
        % (PRODUCTION_DB, before, after)
    )


@pytest.fixture(scope="session")
def test_database_name(django_db_setup):
    """返回**生效的测试库名**，并断言它绝不是生产库。

    本套件把测试库显式指向**临时 SQLite 文件**（见 `explicit_file_test_database`），
    因此断言是「**是文件、且不是生产库**」。
    """
    from django.conf import settings

    name = str(settings.DATABASES["default"]["NAME"])
    assert name != str(PRODUCTION_DB), "生效的数据库就是生产库，拒绝运行"
    assert "memory" not in name.lower(), "生效的测试库不是显式临时文件库（%s）" % name
    assert Path(name).exists(), "生效的测试库文件不存在：%s" % name
    return name


@pytest.fixture(scope="session")
def isolated_test_db(django_db_setup) -> "object":
    """**独立测试库句柄** —— 隔离的「可调用断言」而非口头纪律。

    集成 owner 提供的接口约定，本套件落地：
    ``name`` / ``production_path`` / ``production_sha256_before`` /
    ``assert_isolated()`` / ``assert_production_untouched()``。

    任何一条用例都可以 `isolated_test_db.assert_production_untouched()` 自证
    没污染 `platform/db.sqlite3`。
    """
    from _fixtures.dbstate import IsolatedTestDb, file_sha256

    from django.conf import settings

    return IsolatedTestDb(
        name=str(settings.DATABASES["default"]["NAME"]),
        production_path=PRODUCTION_DB,
        production_sha256_before=file_sha256(PRODUCTION_DB),
    )


# ---------------------------------------------------------------------------
# 公共 fixture
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def contract_paths():
    """契约目录位置（供用例定位 docs/contract/**）。"""
    return {
        "root": CONTRACT_DIR,
        "schemas": CONTRACT_SCHEMA_DIR,
        "samples": CONTRACT_SAMPLES_DIR,
        "verify": CONTRACT_VERIFY_DIR,
    }


@pytest.fixture(scope="session")
def production_db_path():
    return PRODUCTION_DB
