# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller 配置文件

用于将 FastAPI 后端打包成独立可执行文件
"""

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

#: spec 所在目录（= backend/）。PyInstaller 在 exec 本文件时注入 SPECPATH。
BACKEND_DIR = Path(SPECPATH).resolve()

# ── 本项目自己的数据文件 ───────────────────────────────────────────
# 运行时代码按 `Path(__file__)` 的**相对位置**读这些文件（prompts/、data/、
# writing_references/、assets/bpe/…），冻结态 `__file__` 落在 `_MEIPASS`，
# 于是"随包保持同样的相对目录"是唯一的对应物。
# 实测教训（2026-10-13）：这里原先只收四个第三方库的数据，产物里
#   - 一个 system prompt 都没有——Prompt Registry 打一句 warning、返回 0 个模板就继续跑；
#   - 没有 BPE 词表——token 估算退化成字符数，而按元熔断读的正是这个估算；
#   - refs/ 与 rules/ 两个内置知识库目录是空的——read_file("refs/xxx.md") 全失败。
# 三条都不响亮。清单与 app/ 下真实文件的对拍见 tests/test_frozen_build_inputs.py。
#
# 格式：(源相对 backend/, 包内相对 _MEIPASS/)。
# ⚠️ PyInstaller 把第二元当**目录**：源是文件时写全名会把文件塞进一个同名目录里
# （实测产出 `_internal/app/services/summary/relation_types.json/relation_types.json`
# —— 随包了，但读它的那行代码找不到它）。所以目录源写自身同名，文件源写它的父目录。
# 这条由 tests/test_frozen_build_inputs.py 按"落地位置 == backend/ 下的相对路径"封住。
FIRST_PARTY_DATA = [
    ("app/prompt_registry/prompts", "app/prompt_registry/prompts"),
    ("app/data", "app/data"),
    ("app/langgraph_agent/data", "app/langgraph_agent/data"),
    ("app/services/summary/relation_types.json", "app/services/summary"),
    # tokenizer_utils 的锚点是 parents[2]（= backend/），所以它落 _MEIPASS/assets 而非 _MEIPASS/app/assets
    ("assets/bpe", "assets/bpe"),
]

# 收集所有需要的数据文件
datas = []
datas += collect_data_files('fastapi')
datas += collect_data_files('pydantic')
datas += collect_data_files('sqlalchemy')
datas += collect_data_files('alembic')
datas += [(str(BACKEND_DIR / src), dst) for src, dst in FIRST_PARTY_DATA]


def _collect_app_package(relative: str) -> list[str]:
    """盘上枚举本项目某个包下的全部模块（点分名）。

    不用 `collect_submodules('app.tools')`：那要在**构建机**上真 import 一次本项目，
    而本项目 import 期就读 `.env`、建配置单例——构建环境不该承担这个副作用。这里只读目录。
    """
    names: list[str] = []
    for path in sorted((BACKEND_DIR / relative).rglob("*.py")):
        if path.name.startswith("_"):
            continue
        if {"__pycache__", "deprecated"} & set(path.parts):
            continue
        names.append(".".join(path.relative_to(BACKEND_DIR).with_suffix("").parts))
    return names


# 收集所有隐藏导入
hiddenimports = []
# app/tools 下的模块靠 `importlib.import_module(f"app.tools.{动态名}")` 装载，静态分析看不见；
# 不显式收集，归档里就只有"别处恰好直接 import 过"的那些（实测 30 个里进了 11 个）。
# 也就是说打包出来的后端缺三分之二工具，而源码态永远不会坏成这样。
hiddenimports += _collect_app_package("app/tools")
# passlib 的哈希算法是拿**字符串名字**在运行时 import 的
# （registry.py:352 -> `__import__('passlib.handlers.' + name)`），静态分析看不见。
# contrib 里那份 hook-passlib 的注释写着 "collect all handlers"，实际只列了
# passlib.handlers 和 passlib.handlers.digests 两项 —— argon2 不在里面。
# 后果不是"登录功能坏掉"而是"整个后端起不来"：security.py:19 的
# CryptContext(schemes=["argon2"]) 在 import 期就展开，而这条 import 链
# main.py -> api/router -> payments -> deps -> services/auth 是**模块级**的，
# 于是冻结产物一执行就 ModuleNotFoundError，连端口都不会监听。
# 源码态跑多少条测试全绿都照不出这一条——测试从来没有走过冻结产物。
hiddenimports += collect_submodules('passlib.handlers')
hiddenimports += collect_submodules('uvicorn')
hiddenimports += collect_submodules('fastapi')
hiddenimports += collect_submodules('pydantic')
hiddenimports += collect_submodules('sqlalchemy')
hiddenimports += ['uvicorn.logging', 'uvicorn.loops', 'uvicorn.loops.auto', 
                   'uvicorn.protocols', 'uvicorn.protocols.http', 
                   'uvicorn.protocols.http.auto', 'uvicorn.protocols.websockets',
                   'uvicorn.protocols.websockets.auto', 'uvicorn.lifespan',
                   'uvicorn.lifespan.on']

a = Analysis(
    ['app/main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='novelai-backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='novelai-backend',
)
