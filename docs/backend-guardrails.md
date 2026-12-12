# 后端架构守护栏

> 版本：v2.1 · 2026-08-29
> 本文只写**代码里看不出来的约定**：分层方向、`ToolResult` 契约、工具注册唯一路径、提交检查。
> 架构原理在 [`ARCHITECTURE.md`](../ARCHITECTURE.md)，harness 编号在 [`harness-alignment.md`](./harness-alignment.md)，
> 落盘路径在 [`data-sources.md`](./data-sources.md)——不要在这里重复它们。

## 🏗️ 核心原则

### 三层架构原则

对应目录：`app/novel_services/data/` → `app/novel_services/query/` → `app/tools/`

**强制规则**：
- ✅ **data 层**：只做 IO 操作（读写文件、查索引、查图），不包含业务判断
- ✅ **query 层**：只做业务逻辑，IO 一律下沉到 data 层
- ✅ **agent/tools 层**：只做工具接口与 `ToolResult` 组装，调用 query 层
- ❌ **禁止**：工具函数直接 `Path(...).read_text()` 绕过 data 层
- ❌ **禁止**：跨层调用、循环依赖

**示例**：
```python
# ✅ 正确
tools/knowledge/xxx_tool.py → novel_services/query/ → novel_services/data/ → 文件系统

# ❌ 错误
tool → data          # 跨层
query → tool         # 循环依赖
```

---

## 📊 数据流向约束

### 单向数据流

```
用户请求 → Agent → Query → Data → 本地文件
         ↓
      返回结果
```

**规则**：
- ✅ 数据流必须单向
- ✅ 每层只与相邻层通信
- ❌ 禁止 Data 层直接返回给 Agent
- ❌ 禁止跳过中间层

---

## 🛡️ 错误处理标准

### ToolResult 规范

契约定义在 `app/tools/base.py`，字段为：

| 字段 | 类型 | 说明 |
|------|------|------|
| `success` | bool | 是否成功 |
| `data` | Any | 成功载荷 |
| `error_code` | ErrorCode | `OK` / `NOT_FOUND` / `INVALID_INPUT` / `PERMISSION_DENIED` / `CONFLICT` / `TIMEOUT` / `PROJECT_CLOSED` / `INTERNAL` |
| `error` | str | 失败原因（面向用户可读） |
| `grade` | DataGrade | 数据新鲜度：`fresh` / `cached` / `estimated` / `stale` / `empty` |
| `message` | str | 补充说明 |

**字段清单就是这几个**（`app/tools/base.py::ToolResult`）。曾经的 `metadata` 扩展口袋已删除：
它唯一的使用者是 `write_file` / `edit_file` 夹带的 unified diff，而那份 diff 在事件流里零读者。

**必须用便捷构造函数，不要手写字面量**：

```python
from app.tools.base import ok, fail, not_found, empty_result, ErrorCode

# ✅ 成功
return ok(data={"chapter": chapter_data}, message="已读取第 203 章")

# ✅ 成功（数据来自缓存）
return ok(data=..., grade=DataGrade.CACHED)

# ✅ 资源不存在
return not_found("第 205 章的 L1 索引")

# ✅ 业务失败（带错误码）
return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

# ✅ 无数据但不是错误
return empty_result("该章节没有伏笔记录")
```

### 数据新鲜度验证

**必须诚实标注 `grade`**：

- `FRESH` —— 本次实时读取/计算得到
- `CACHED` —— 命中缓存
- `ESTIMATED` —— 由模型或启发式推断，非事实
- `STALE` —— 来自可能已过期的索引
- `EMPTY` —— 确认没有数据（不是失败）

**规则**：
- ✅ 无法确认新鲜度的数据不得标 `FRESH`
- ✅ 区分"读取失败"（`success=False`）与"没有数据"（`grade=EMPTY`）
- ❌ 禁止编造数据
- ❌ 禁止静默失败（吞掉异常后返回 `success=True`）

### 时刻的口径（与新鲜度同族：一个事实一个产地，产地自己说清它是谁）

**给人读的时刻只能来自 `app/core/clock.py`**。理由不是风格：`datetime.now()` 落进文件之后，
"它是哪个钟读出来的"这条信息就永久丢失了 —— 而这一族失效全部是**看不出来的**（naive 值与
带偏移的值在界面上长得一模一样）。实测起因与三条病灶见 `ARCHITECTURE.md` N25。

- ✅ 落盘用 `file_stamp()`，偏移跟在**每一行**时刻后面，不只写在页眉
- ✅ 给模型/作者读用 `stamp()`（含星期与"本机时钟"字样）
- ✅ 函数之间传值是 `aware` datetime；收到 `naive` 就按**本机**解释（仓里那些 naive 值
  确实全是 `datetime.now()` 的本地时间），**不许当成 UTC** —— 那是差 8 小时的那种错
- ❌ 禁止在 prompt 层/渲染层自己 `datetime.now()`；`tests/test_clock_authority.py` 按 **AST** 封
- ❌ 禁止在代码里替作者选时区（`ZoneInfo("Asia/Shanghai")` / `gettz(...)` / 带参数的
  `timezone(timedelta(hours=8))` / 把 `time.tzname` 那个三重歧义缩写当标注）。桌面单机形态下
  作者坐在他自己机器前，**他说几点就是几点**
- ⚠️ 本条只管**给人读的时刻**：`timezone.utc` / `datetime.utcnow()` 那 90 多处 DB 列与
  session TTL 是内部存储与比较的约定，不在射程内（把它们一起禁掉要改的是整份 ORM）。
  `datetime.utcnow()` 在 3.12 已弃且落 naive 值，是另一笔未登记的债，别顺手混进来
- ⚠️ **只往前走**：已经落盘的旧时刻**不改写**（它们是历史，作者认得自己当时看见过什么），
  但真有过旧行时必须在页眉**说出来**，且**只在真有说的时候说** ——
  一句假说明比没说明坏，它教会模型去怀疑一份本来清清楚楚的文件

---

## 💻 代码质量标准

### 类型注解

**强制要求**：
```python
# ✅ 正确
def get_chapter(chapter_id: str, work_id: str) -> Dict[str, Any]:
    pass

# ❌ 错误 - 缺少类型注解
def get_chapter(chapter_id, work_id):
    pass
```

### 文档字符串

**强制要求**：
```python
# ✅ 正确
def get_chapter(chapter_id: str) -> Dict[str, Any]:
    """获取章节详情
    
    Args:
        chapter_id: 章节ID（6位UUID）
        
    Returns:
        包含章节详情的字典
        
    Raises:
        FileNotFoundError: 章节文件不存在
    """
    pass

# ❌ 错误 - 缺少文档
def get_chapter(chapter_id: str) -> Dict[str, Any]:
    pass
```

### 日志记录

**强制要求**：
```python
# ✅ 正确
logger.info(f"📂 读取章节: chapter_id={chapter_id}")
logger.error(f"❌ 读取失败: {e}", exc_info=True)

# ❌ 错误 - 没有日志
def get_chapter(chapter_id: str):
    chapter = read_file(chapter_id)
    return chapter
```

### 异常处理

**强制要求**：
```python
# ✅ 正确
try:
    chapter = read_file(chapter_id)
except FileNotFoundError as e:
    logger.error(f"章节文件不存在: {e}")
    return ToolResult(success=False, error=str(e))

# ❌ 错误 - 没有异常处理
def get_chapter(chapter_id: str):
    chapter = read_file(chapter_id)  # 可能抛出异常
    return chapter
```

---

## 📝 命名规范

### 文件和目录

- ✅ 文件名：`snake_case.py`
- ✅ 目录名：`snake_case/`
- ❌ 禁止：`camelCase.py`
- ❌ 禁止：`PascalCase.py`

### 代码命名

```python
# ✅ 类名：PascalCase
class ChapterReader:
    pass

# ✅ 函数名：snake_case
def get_chapter_detail():
    pass

# ✅ 变量名：snake_case
chapter_id = "123"

# ✅ 常量：UPPER_CASE
MAX_CHAPTERS = 1000

# ❌ 错误
class chapterReader:  # 应该是 PascalCase
    pass

def GetChapterDetail():  # 应该是 snake_case
    pass
```

---

## 🔗 依赖管理

### 导入规范

**顺序**：
```python
# 1. 标准库
import os
from typing import List, Dict

# 2. 第三方库
from fastapi import FastAPI
from pydantic import BaseModel

# 3. 本地模块
from app.models import Chapter
from app.tools.base import ToolResult
```

### 循环导入

**禁止**：
```python
# ❌ 错误 - 循环导入
# file_a.py
from file_b import function_b

# file_b.py
from file_a import function_a
```

**解决方案**：
```python
# ✅ 正确 - 使用类型注解的字符串形式
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from file_b import ClassB

def function_a(obj: 'ClassB'):
    pass
```

---

## 🎯 工具开发规范

### 注册机制（唯一路径）

**没有** `@tool` 装饰器，**没有** `app/tools/decorators.py`，**没有** `tools_center.py`。
工具通过 `app/tools/loader.py::auto_load_tools()` **扫描目录自动注册**：

1. 在 `app/tools/atomic/`、`app/tools/knowledge/` 或 `app/tools/web/` 下新建模块
2. 模块级定义一个名为 `xxx_tool` 的 `Tool` 实例（名字必须以 `_tool` 结尾）
3. 重启后端即生效——loader 会 `registry.register(tool)` 并
   `get_skill_manager().register_tool(tool)`

目录决定能力包（`tools/skills.py::_DIR_TO_SKILL`）：

| 目录 | skill |
|------|-------|
| `tools/atomic/` | `core` |
| `tools/knowledge/` | `knowledge` |
| `tools/web/` | `web` |

> loader 会跳过 `base` / `registry` / `permissions` / `tracing` / `loader` / `skills`
> 等基础设施模块文件名，新工具不要使用这些名字。

### 标准写法

```python
"""章节字数统计工具"""
from app.tools.base import (
    Tool, ToolParameter, ToolResult, ToolCategory, RiskLevel,
    ParameterType, ok, fail, not_found, ErrorCode,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def _word_count(file_path: str) -> ToolResult:
    """统计章节字数

    Args:
        file_path: 相对项目根的文件路径

    Returns:
        ToolResult，data 为 {"path": str, "chars": int}
    """
    project_path = _get_project_path()
    if not project_path:
        return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

    target = project_path / file_path
    if not target.exists():
        return not_found(file_path)

    try:
        text = target.read_text(encoding="utf-8")
    except OSError as e:
        logger.error(f"读取失败: {e}", exc_info=True)
        return fail(str(e), ErrorCode.INTERNAL)

    logger.info(f"📂 统计字数: {file_path} → {len(text)}")
    return ok(data={"path": file_path, "chars": len(text)})


word_count_tool = Tool(
    name="word_count",
    description="统计作品文件的字符数",
    category=ToolCategory.READ,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(
            name="file_path",
            type=ParameterType.STRING,
            description="相对项目根的文件路径",
            required=True,
        ),
    ],
    function=_word_count,
)
```

### 新增工具检查项

- [ ] 变量名以 `_tool` 结尾且定义在模块级
- [ ] 放在正确的能力包目录下
- [ ] `description` 面向 LLM 写作：说清"什么时候该用"，而不是复述参数
- [ ] **挂进至少一条能力的 `tools`**（`prompt_registry/prompts/capabilities/*.json`）——
      没挂的工具会在启动时打断进程：`main.py` 在 `auto_load_tools()` 之后跑
      `PromptRegistry.validate_capability_surface()`，孤儿工具与幽灵工具都是硬失败
- [ ] **不要往 system 提示词里抄一份工具说明**。工具的用法只有 `Tool.description`
      一份产地，随 `tools` 数组逐请求递达；提示词层写的那份是第二份副本，
      而副本必然漂移（v2 的实测：`read_asset_version_diff` 注册了、有 374 字定义，
      `[工具]` 段里一个字都没有）。需要写的是"什么时候走哪条能力"，进能力的 frontmatter
- [ ] `category` / `risk_level` 如实标注；会写文件的必须 ≥ `medium`
      （但注意 `loop_guard.py:56`：`category ∈ READ 类 **且** risk_level == LOW` 才允许
      同轮并发。给一个只偶尔落盘的工具随手标 MEDIUM 不会触发审批——`approval_required`
      是另一个字段——只会把它从并发集里踢出去）
- [ ] **在 `tools/presentation.py::PRESENTATIONS` 登记一句面向作品的说法**——
      漏了 `tests/test_tool_presentation.py` 直接红。措辞要说"作者看得见的那件事"：
      一个只返回规格表的工具不该写成"生成了一篇草稿"
- [ ] 所有分支返回 `ToolResult`，异常不逃逸到循环外
- [ ] **注释与文案里声称的约束，必须有代码拦得住**。实测病例（`ARCHITECTURE.md` N27）：
      `file_tools.py:382` 写着 refs/rules「两个目录为后端内置知识库（只读）」，而只有
      `json_edit` 有拦、`write_file`/`edit_file` 走同一个 `_resolve_safe_path` **写侧零拦截**
      —— 变异验证那一轮当场把 `rules/rhythm_control.json` 覆盖成 `{}`。同一族还有能力正文那句
      「**强制**规则文件」：全仓没有一处代码知道这一轮读没读过 ⇒ 模型可以说"已按写作规则检查过"。
      ⇒ 检查项：写一句"只能 X / 必须 X"，就指出它由哪个函数拦、由哪条判据钉；指不出就改措辞。
- [ ] **给模型指路的字符串必须是真解析器认得的形状**。12 份 `refs/*.md` 自述的加载路径
      `data/writing_references/xxx.md` 走不通白名单（照它读必得"文件不存在"）。判据不许比对字符串，
      要**把那个路径交给 `_resolve_refs_path` 并要求解析到它自己**（通道改名当天就红）。
- [ ] **一句指路必须指向盘上真存在的东西**（§E6 契约 29 / N33）。删料、改名、挪目录都不报错，
      只有模型在那一轮撞上"文件不存在"，而它会汇报"系统坏了"。全仓原先只有**工具名**有这条封条
      （`test_prompt_never_points_at_a_tool_that_does_not_exist`），**料路径**这个指针面没人核对 ——
      第三口·第一小口删 `refs/show-dont-tell.md` 的那一刻当场撞上。判据 T48 扫**模型可见面**
      （能力正文 + 12 份 refs + 3 份 rules 的 `content`），且**必须带一条反向自核**：
      人造的悬空引用抓不到，就等于这把尺子可以随时退化成"永远绿"。
      边界划在"模型可见面"而不是整棵 `app/` —— 源码注释里满是 `refs/xxx.md` 占位符，
      扫进去判据就必红，而下一步一定是放宽它。
- [ ] **想给"一个口径只有一个产地"开例外，先答三个问题**（§E6 契约 28 / N33）。本仓第一次开了这个口子
      （短篇单曲线配比住在代码常量 + 能力正文 + 一份 refs）：① 这几个消费者是否**互不可见**
      （抽走任一侧的数字，那一侧是否当场不可执行）？② 有没有**等值封条**（从 AST 取执行者那份，
      与每侧料按行锚比对，不许用全文正则——那份 refs 里还住着对话占比等别的事的数）？
      ③ 每一侧副本是否**当场承认自己是副本并指出执行者**（"调 `write_short_story` 取配额"）？
      三问有一问答不上就回单产地。
- [ ] **写一条统计读数之前，先问它的分母是谁的、里面混没混副本**。实测病例
      （`ARCHITECTURE.md` N28）：历史上会话分叉会把父本历史**逐字复制**进新文件（保留原 `seq`；
      分叉入口已于 2026-11 下线，存量文件仍在），
      而"扫全部 jsonl 数一遍"的探针把同一段历史数了两三遍 —— 三个登记在册的数因此虚高
      （`read_file` 348 → 274、`rules/` 13 → 9、`refs/` 5 → 3）。三条检查项：
      ① 跨会话读事件流只走唯一入口（`services/analytics/decisions.py::session_events`），
      并按血缘头 `boundary_seq` 剔复制前缀（`services/analytics/craft_loading.py::own_events`）；
      ② **射程不同的动作不许混进同一个百分比**（建章不过审阅闸门，混进去 90% 会算成 78%），
      分母里要能按工具摊开；③ 分母为 0 时率是 `None`、文案印 `—`，**不许折成 0%**
      （"从没写过正文"与"写了但没读规则"是两件事，见 §6.13 那条"无决定不说 0%"）。
      探针没有判据兜底，所以**探针得到的数必须尽快变成有判据的读数**，否则它只是一句当年的话。
- [ ] 不返回与任务无关的字段（保持接口数据简洁）

新增**事件类型**时的对称检查：`transcript.py` 必须回答"它怎么画"——显式分支折成节点，
或明列进 `_SILENT_EVENTS` 并写清为什么沉默。靠 default 分支兜住等于没接：
`unknown_event_type` 只有读这条会话的人看得见，加事件的人看不见。

### Schema 与执行链路（E3 三段式）

| 段 | 位置 | 职责 |
|----|------|------|
| Definition | `Tool.skill`（`tools/base.py`） | 声明能力包归属 |
| Provider | `tools/loader.py` + `tools/skills.py` | 标注 skill、按 `skills.json` 过滤启用集 |
| Consumer | `langgraph_agent/tool_schemas.py`、`tool_runner.py` | 生成注入 LLM 的 schema、执行时二次校验启用状态 |

### 能力面（capability）与工具面的关系

`prompt_registry/capabilities.py` 编译三样东西，全部进 system 前缀、必须逐字节静态：

| 产物 | 内容 | 产地 |
|------|------|------|
| L1 目录 | 非 resident 能力各一行（id + name + trigger + 用到的工具名） | 各能力 frontmatter 的 `trigger` |
| L2 正文 | `resident: true` 的能力正文（`[写作流程]` / `[数据文件]` / `[写作参考]` / `[写作规则]`） | 同一份能力 JSON 的 body |
| 挂载清单 | 每轮注入哪些上下文段 | **resident ∪ 本轮已激活**能力的 `context_sections`，经 `mounted_context_sections(active)` 取 |

五条纪律（第 1–3 条属能力面，第 4–5 条是同一族判据在上下文段与工具回执上的两次推广）：

1. **一个能力一个 JSON 文件**（`prompts/capabilities/`），`task_type: "capability"`。
   新增能力 = 新建文件，不改 `agent_system.json`、不改 `agent_node.py`。
2. **`context_sections` 是唯一挂载地**。段注册在 `BUILTIN_SECTIONS` 却没被任何能力声明 =
   「注册 ≠ 挂载」，`tests/test_capability_registry.py::test_no_section_is_registered_without_being_claimed`
   把未认领的集合钉死成**空集**，出现任何一个都红。挂载判据本体是纯函数
   `capabilities.select_context_sections(capabilities, active_ids, ordered_ids)` —— 抽出来
   是因为"激活会新增一段"这条分支在真实能力表上选不到样本（resident 那条恰好认领了全部 12 段），
   只在真表上断言就是自欺，必须能用合成能力测。
3. **prompt 层不 import `app.tools`**。工具名校验走启动期入口（`main.py`），
   渲染路径不看注册表。原因与被实测踩过的代价写在
   `capabilities.compile_capabilities` 的注释里（一句话版：那条按函数名连边的
   可达性封条会被一条 prompt→loader 的边灌穿，`能撞上 409 的端点`从 30 变 49）。
4. **一段注入必须有一个真的生产者**。"注册了没挂载"的一种对称失效是**挂载了没有生产者**：
   `plot_phase` 读的 7 个字段全仓只在 `create_initial_state` 里被写成常量，挂上它等于每轮
   对每本书宣称"当前铺垫期、角色好感度 50/100"。那种段的正确处置是**连同字段一起删除**，
   并由 `test_plot_phase_is_not_coming_back` 钉在源码外。
5. **一句回执对模型许的诺，必须写明兑现方在哪条通道上**。这是 §E5 那条病灶的通用形态：
   闸门回给模型的"作者逐处同意后才会写入"（`file_tools.py:330`）没说是**哪条通道**的同意，
   模型于是把作者对话里的「确认」当成那次同意，然后去核盘、把系统自己造的矛盾汇报给作者。
   检查项：任何"等作者做 X"的回执，X 若是**界面上的动作而不是工具**，句子必须把那个动作
   的位置说出来（"编辑器顶部「全保留」"），否则这句话就是在指示模型做一件它做不到的事。
   ✅ §E5 **两半均已照此落地（2026-10-24）**：第一半改准三处文案（能力正文 / 闸门回执 /
   `_PENDING_ONLY_NOTE`），判据 `tests/test_pending_channel_disclosure.py`；第二半把那条通道
   本身接通（`land_pending_proposals` + 一次性授权凭据），判据 `tests/test_pending_landing.py`。
   它顺带钉出同族的另一条：
   **说出来的控件名必须是盘上真有的那个** —— 逐处只有 ✓/✗ 图标，没有"保留这一处"这四个字，
   而我第一版就是从前端注释里把它抄成了按钮名。**指错地方和不说地方，作者撞到的是同一面墙。**
6. **改了能力面，必须回看写在能力正文里的那句话**。第二半多了一个授权入口，而第一半那句
   "点头只有两个入口，都在对话框之外"当时**没有报任何错**：文案不是编译产物，它失效时不会红。
   而那枚新勾选框**就长在对话框里**（`ChatInputBar.tsx` 输入区上方）—— 一句本来为真的话，
   因为加了一条通道，当场变成谎。
   ⇒ 判据只钉得住"这句话在场"，钉不住"这句话还真"。凡是改动**作者能看见的入口**
   （按钮、开关、通道），都要回去读一遍 resident 能力正文里描述那个入口的段落，
   并像第二半那样补两条判据：一条钉"新通道不许让旧区分变成谎"（第 8 条）、
   一条反向钉"那句已失效的措辞不许回来 + 前端真的在渲染那个控件"（第 9 条）。
   代价照实记：静态 system 4740 → 4948（第二半共 +208 字）。
7. **模型用来判断的词，必须就是系统用来统计的词**（§E6 不变量 4）。创作判据写在能力正文里
   （`[情绪优先]`：期待感 / 爽感 / 危机感 / 代入感），观测落在 L1 的
   `emotional_engine.core_emotion` —— 两边**本来各写各的**（观测侧那套枚举是"爽感释放/紧张好奇/
   意难平/治愈满足/愤怒复仇"，与四感一字不同）。两套词等于两条永不相交的流水线，
   而且**双方都不报错**：正文照常渲染，统计照常出表，只是永远对不上账。
   ⇒ 新增/修改任何"给模型的判断口径"时，先问它的观测侧对应字段在哪、取值集合是什么，
   然后**把两侧钉成同一个集合**（`tests/test_emotion_priority_doctrine.py` 认三处产地逐字相等，
   并把旧枚举立成墓碑）。换词表**只在旧数据零覆盖时免费**：旧枚举在真实作品里一份都没有，
   所以这次换是零成本；若已有存量，就得先决定读侧怎么区分两代口径，别顺手改。
   代价照实记：这一节给**两支**各 +640 字（主 4948 → 5588、子 3843 → 4484）——
   它管"怎么写正文"，被派出去写正文的那支同样要念，所以放在 `{% if not delegated %}` **之前**。

---

## 🚫 禁止事项

### 绝对禁止

1. **编造数据**
   - ❌ 禁止在没有数据时返回虚构内容
   - ✅ 必须明确告知用户数据不存在

2. **跳过验证**
   - ❌ 禁止跳过权限验证
   - ❌ 禁止跳过数据来源验证

3. **硬编码**
   - ❌ 禁止硬编码路径
   - ❌ 禁止硬编码配置
   - ✅ 使用配置文件或环境变量

4. **全局状态**
   - ❌ 禁止使用全局变量存储状态
   - ✅ 使用依赖注入

---

## ✅ 检查清单

### 提交代码前

- [ ] 所有函数有类型注解
- [ ] 所有函数有文档字符串
- [ ] 所有错误有日志记录
- [ ] 所有异常有处理
- [ ] 遵循命名规范
- [ ] 没有循环导入
- [ ] 工具模块级 `xxx_tool` 变量已定义、位于正确能力包目录
- [ ] 返回值统一为 `ToolResult`（用 `ok` / `fail` / `not_found` / `empty_result` 构造）
- [ ] 失败分支带 `error_code`，成功分支 `grade` 如实标注
- [ ] 接口不返回与任务无关的字段

---

## 🪦 已消失的机制（禁止再写入代码/文档/注释）

| 已消失的机制 | 现状 |
|-------------|------|
| `smart_context_loader.py` / `load_hierarchical_context()` | 上下文分段改由 `app/prompt_registry/providers.BUILTIN_SECTIONS` 渲染 |
| `tools_center.py` | 工具唯一注册路径是模块级 `xxx_tool = Tool(...)`，由 `app/tools/loader.auto_load_tools()` 递归扫描注册 |
| `@tool` 装饰器 / `app/tools/decorators.py` | 不存在，无装饰器机制 |
| `validate_tool_contracts()` | 从未实现；工具一致性由下面的实跑校验替代 |
| Supervisor / intent_router / Worker 子图 | 工具循环是 `nodes/agent_node.py` 的单核循环。该阶段残留的 `app/tools/permissions.py`、`token_budget` 的各子图 max_tokens、`SUPERVISOR_MODEL`、`CoreState.subagent_results` 已因零调用方全部删除；重新评估 subagent 的前提见 [`harness-alignment.md`](./harness-alignment.md) |
| LangGraph `interrupt()` | 需要确认时 LLM 直接把问题作为本轮回答输出，见 [`agent-rules.md`](./agent-rules.md) §人机确认 |
| `SqliteCheckpointer` / `checkpoints.db` | 会话状态由 `.novelai/agent/events/*.jsonl` 事件流承载 |
| LanceDB / FAISS / embedding | 当前**没有任何向量检索**。三条通道都已删除，见下一行 |
| 整章正文 FAISS 向量索引 | `faiss_local_search.py` + `vector_reader.py` 已删除：唯一写入方法 `add_or_update_content` 全仓零调用方，索引永远是空的，而读通道注册成了 agent 工具，每次搜索都静默降级成关键词匹配。章节正文检索现在是显式的关键词匹配（`novel_services/query/chapter_search.py`），不再冒"语义搜索"之名 |
| L1 实体/事件向量库 | `l1_entity_vector_store.py` + `embedding_service.py` + `openai_embedding_service.py` + 工具 `search_entities_events` 已删除。它**有**写入方（提取器每章都调），但喂进去的是 `atomic_unit`，而索引函数读的是顶层 `events/entities/relations` —— 键不存在，`added` 恒为 0，`_save_all()` 永不触发。实测旁证：`{USER_DATA_DIR}/index/faiss/` 下只有旧命名的 `l1_entities.db`，从未出现过按作品分片的 `l1_entities_<work>.db`。一个从没写过数据的东西挂着工具名，就是在教模型"这本书里没有相关实体" |
| L1 提取后自动写入世界圣经 | `ConceptAggregator` / `llm_integrator.rebuild_worldbuilding()` / `POST /worldbuilding/rebuild` / 前端"从素材刷新设定"已删除。圣经是**用户资产**，提取是派生缓存，两者之间只有"候选 → 用户采纳"一条线（`app/services/world_bible/candidates.py`，不变量 N1/N2/N3 见 [`data-sources.md`](./data-sources.md) §十三）。这条线上还埋着一个静默失效：`aggregator.deduplicate()` 读 `source_chapter`，写入方给的是 `source_chapters`，出处章节从来没合并成功 |
| `worldbuilding.md` 设定视图 | `app/services/worldbuilding/`（md_generator 等）+ 设置端点里的 `_regenerate_md` 四处调用 + `WorldbuildingReader` 已删除：设定面板的读者是 `/api/worldbuilding/*` 读圣经 JSON，这个 MD 零读者；它的 `category_order` 白名单还跟 L1 实际分类对不上，多数设定会被静默丢掉。**一个没人读的视图比没有视图更危险**，它让人以为"设定已经同步了" |
| KuzuDB 图数据库 | `app/services/knowledge_graph/`（`kuzu_client.py` 1692 行 + `kuzu_utils.py`）、`cleanup_location_nodes.py`、两处写入链（提取器的 `_write_skeleton_to_kuzu`、Ln 的 `_sync_relationships_to_kuzu`）、`StorageConfig.get_kuzu_graph_dir`、`kuzu` 依赖全部删除。**图谱是 L1 的只读投影**（`app/services/graph/projection.py`），删了 L1 就是删了图，没有"清图"这一步。停摆经过：`_ensure_schema_version` 写了 `CREATE TABLE`（kuzu 只认 `CREATE NODE TABLE`）→ 每次 init 抛错，但半成品已进缓存，日志里"❌失败"之后紧跟"✅成功"；写端异常被 `except` 吞掉，读端照常返回"成功 + 空图"。实测盘上 26 Person / 39 Event / 132 PARTICIPATED，而 Interact、CAUSED、HasState、Location、Item 等**全为 0**，14 张表从未被写过。同一份事实存两处而两处不对账，就是这个下场 |
| 角色关系的 SQL 表 | `app/api/endpoints/character_relationships.py` + `app/schemas/character_relationship.py` + ORM 模型已删除，手填关系只存在世界圣经的角色条目上（`Character.relationships`，API 在 `characters_new.py` 的 `/characters/relationships/list` 与 `PUT /characters/{id}/relationships`）。旧线两头都断：图谱（Kuzu）读不到它，而它的 `create` 要求 `characters` 表里有该角色 —— 那张表在文件系统版圣经上线后再没有任何写入方，实测盘上只剩 2025-11 的测试残渣 |
| 写入方自己数章节编号 | `write_file` / `edit_file` 过去对 `chapters/` 下的任意文件名一律接受：编号解析不出来就跳过备份/登记/记账，**却照样回报"写入成功"**，同时还负责把新编号 `register()` 进 `chapters.json`（等于让写入方发号）。实测后果：agent 为"排在第 1 章之前的序章"写了 `chapter_00000.md`（编号从 1 起 ⇒ 解析不出身份 ⇒ 索引跳过），3299 字正文对列表/检索/L1/图谱全不可见，静默两天。现在闸门在 `file_tools._chapter_write_gate`：名字像章节却认不出编号、或凭空写未登记的编号 → 拒写；发号只剩 `ChapterStore.create()` 一处（HTTP `POST /projects/chapters/create` 与工具 `create_chapter` 都是它的封装）。同类文件由 `problems()["unresolved"]` 报出，不再只有一条会被刷屏的 warning |
| 中间件里"出异常就把请求再跑一遍" | `SecurityMiddleware.dispatch` 旧实现把 `call_next` 包在安全检查的同一个 `try` 里，`except` 分支又 `return await call_next(request)` —— 于是**任何**抛异常的业务请求都被完整执行第二遍（连带两遍写盘、两遍自动记账、两遍 L1 调度）。实测旁证：一次 `UNIQUE constraint failed: users.email` 先在 `dispatch:80` 记一条 ERROR，紧接着在全局处理器又记一条，中间没有任何别的日志。现在检查与业务分成两段：检查自身出错 → 记日志后放行；业务出错 → 只跑一次并让异常向上冒。`tests/test_local_auth_bootstrap.py` 用 ast 锁住"dispatch 里 call_next 只许出现一次" |
| 作品有两个根 | 作品列表读 `user_local_projects.project_path`（绑定表），目录选择框却读操作系统给的位置——两条线各自为政，实测同一个用户"下拉里 3 部、框里只有 2 部"。根因是一次性脚本 `backend/scripts/bind_local_projects.py`（写死绝对路径）把作品绑到了 `~/Documents/NovelAI`，而代码里的唯一根是 `app/core/paths.py::PROJECTS_ROOT`。现在：所有作品只住 `app/core/paths.py::PROJECTS_ROOT`（默认 `~/.novelai/projects`）之下，进系统只剩**新建 / 导入 / 入库**三个入口，三者同规则落盘；`POST /api/project/open` 对库外路径直接 400 并指向 `/api/project/ingest`；`/ingest` 只做"校验 + 搬家 + 改掉绑定表里的旧路径"（`_relocate_bindings`——留着老路径的行会被 `/list` 静默过滤，作者看到的是"作品凭空少一部"）。测试见 `tests/test_project_flows.py` 的入库/守卫用例 |
| 判定函数顺手建目录 | `ProjectManager.is_novelai_project()` 经 `StorageConfig.get_project_config_path()` 拿路径，而那条链每层都 `mkdir(parents=True)`。后果：用户在目录选择框里点到任何一个文件夹，只要系统去"判断一下它是不是作品"，就在那个文件夹里留下 `.novelai/config/` 两个空目录。现在链路上三个方法都有 `create: bool = True` 形参，判定侧传 `False`。判据必须无副作用，否则它就不是判据 |
| 前端自己存"上次打开的作品在哪" | 作品的"在哪"只有一个权威：绑定表 + `/list` 的实时过滤（盘上不在就不返回）。前端却存了两份——`localStorage['novel.workPaths']`（workId→path）与 zustand 持久化的 `lastOpenedProjectPath`，并且 `listWorks()` 把前者**并进**服务端结果、`loadWorkById()` **优先**读前者。用户把一部作品移走/删掉之后服务端已经不列它了，下拉里还在，点下去就是「项目目录不存在: …」；`lastOpenedProjectPath` 更要命：localStorage 在同一应用的所有窗口间共享，A 窗口的"上次打开"会经聚焦同步替 B 窗口决定后端当前作品。现在：`/list` 可达时结果只来自 `/list`，快照只在 `/list` 打不通时兜底且每次被服务端整表覆盖；`lastOpenedProjectPath` 不再落盘，启动恢复改问 `/current` 再退到"服务端列表里最近一部" |
| 拦截器里"未打开项目就自动重开并重放原请求" | axios 响应拦截器见到 400 `未打开项目` 就偷偷 `/open` 一把，然后 `return apiClient.request(error.config)` **重放原请求**——重放一次 `POST /chapters/save` 等于同一份正文写两遍（和安全中间件"异常时把请求再跑一遍"是同一个错）。现在只有 GET/HEAD 才重放，每个请求最多自愈一轮（`_reopened` 标记），恢复失败不额外弹窗盖掉原始错误 |
| `STANDARD_DIRS` 里 10 个没人写的目录 | 建作品时凭空 mkdir `indexes/l1_atomic_units`、`indexes/l2_arcs`、`cache`、`chat_history`、`backups`、`characters`、`worldbuilding`、`outline`、`assets`、`exports`：全部零写入方（`get_cache_dir` / `get_outline_dir` / `get_exports_dir` 这些 getter 连调用者都没有），只有 `tracking_state` 用一句 `exists()` 碰过 outline，而在不在都给出同一个答案。空壳的代价不是磁盘，是**它让 `.novelai/` 看起来像一套数据源**——实测就有人进去翻章节注册表，翻到一份停更三天的死文件，据此判定"界面与磁盘不一致"。现在只 eager 建 `chapters/` 与 `.novelai/`，其余由各自 owner 现取现建（`world_bible/`、`config/`、`agent/`、`chapter_versions/` 一直是这么活的）。守卫 `tests/test_project_structure.py`：加目录必须配一个"确实被人调用"的 getter。➕ **v4.0 把这条判据补成双向**：那七个连调用者都没有的 getter 本身也整条删了（`get_cache_dir`/`get_backups_dir`/`get_exports_dir`/`get_outline_dir`/`get_assets_dir`/`get_agent_plans_dir`/`get_l2_errors_dir`），并加一条反向封条 `test_every_path_getter_has_an_owner`（可达性：外部有人调，或被某个有主方法在本文件内调，才算有主）——只钉"目录要有 getter"会留下反向的死码，而**一个只在文档里存在的落盘位置会教错下一个人**（outline 那条已经真炸过一次恒定误报） |
| `app/core/timezone.py` | 一个自称"统一使用上海时区"、带 5 个函数的模块，**全仓零处 import**（实测 grep 只有它自己那 5 处自引用，文档里一处没提），而它把时区写死成 `Asia/Shanghai`。它的害处不是功能坏，是**给后来人一个"时钟这事已经有人管了"的假象**——与此同时真在跑的四个出口各自挑口径（naive 本地 / UTC 带标 / UTC 不标 / naive 再格式化）。已删除，唯一产地换成 `app/core/clock.py`（本机时区、aware、偏移写在每一行上）。**一个没人读的产地不是产地，是一个更贵的注释**；复发防护 `tests/test_clock_authority.py::test_the_orphan_shanghai_module_stays_gone` |
| `writing_rules` 里那两个**不存在的读数**（六个「评分维度（1-10）」与「情绪张力值指南」要的当前张力值） | 前者那六个名字**全仓只命中那份 json 自己** —— 没有生产者、没有读取方、界面上没有一格显示它；后者的生产者（`tension_level` 那一族状态字段）**早已整块删除**，而料还写着"根据当前情绪张力值调整策略"。两处都属于 §E6 第一刀禁的 plausible default **长在料里**的形态：它指示模型编一个数出来再照着它写。2026-10-27（§E6 第三刀·第一口）六维**整条删**、四档策略**保留但改口**（"这个数系统不给你，你自己判断" + 指出真能回看走势的是 `analyze_structure` 读 `emotional_engine.intensity`）。复发防护 `tests/test_craft_knowledge_single_source.py` T37 —— 封的是**任何**「（1-10）」式措辞，不只是那六个名字 |
| **情绪强度的第二把尺（-9 ~ +9，虐为负）与 `write_short_story` 的四个旧观测枚举** | `refs/short-writing-workflow.md` 曾要求「每个情节点标注情绪强度（-9 ~ +9，虐为负）」并另写「虐≥8，爽≥7」；工具 `STORY_TYPE_GUIDE` 的四个 `emotion_target` 存的是 §E6 第一刀**已废弃的那套旧观测枚举**（工具每被调一次就把系统已经不用的词送回模型眼前），`ending_tone` 还带着「虐≥8 / 爽≥7 / 甜≥6」这种**没有标尺产地**的分数。而观测侧唯一产地是 `emotional_engine.intensity`（**1-10、不带方向**，`analyze_structure` 按 ≥7 数高强度章）⇒ 同一个"8"两种读法：是虐透了还是爽透了，两种都成立。2026-10-27（§E6 第三刀·第二口）整条去掉数字、料里对齐 1-10、方向交回四感那张词表（不重抄，只指回 `[情绪优先]` 那节）、四个值全换成四感（abuse→危机感 / revenge→爽感 / suspense→期待感 / romance→代入感），`ending_tone` 改成不带分数的描述（不甘 / 兑现 / 反转揭露 / 暖意）。复发防护 `tests/test_emotion_priority_doctrine.py` T38（旧词表在整棵 `app/` 零活口，认形状不认字面）与 T39（**从 AST 取字面值**断 `emotion_target` ∈ 四感、`ending_tone` 不含任何数字）+ `tests/test_craft_knowledge_single_source.py` T40（料里凡声明「情绪强度」必须写 1-10）。**换了词表 ≠ 清了词表**：只扫"我认为该有词表的地方"等于假设自己已经找全了产地 |
| Electron 主进程的 `file:create / read / update / delete / list` | 一组"通用文件 IPC"，配 `FileSystemTools.createChapter()` 把章节写成 `{userData}/novels/书名_第N章_标题.txt`（`needConfirm=false` 时直接落盘，连问都不问）——唯一根之外的**第二套作品存储**，不进 `chapters.json`、不进 L1、不进图谱。整条链（含一个把三个动作冒充 agent 工具的 `fileSystemAgentTools` 注册表）零调用方，但门开着就迟早有人接。已全部删除：作品数据只走后端 `/api/project/*` 与章节接口 |
| 每次启动从源码重编译 greenlet | `start-dev.sh` 里 `uv pip install --reinstall greenlet --no-binary greenlet`。它要治的病是 `uv sync` 把 greenlet 当多余包卸掉 → 后端 ImportError，而那早已由 `pyproject.toml` 显式声明 `greenlet` 根治；重编译这一半既没解决"被卸掉"也解决不了别的——实测 venv 里装的就是官方 `cp312-cp312-macosx_11_0_universal2` 二进制（venv 的 python 是 arm64-only，源码编译不可能产出 universal2），`.so` 带 arm64 切片，后端与全量测试都跑在它上面。而且脚本只要命令退出码为 0 就打 ✅，失败也只打 ⚠️ 继续：每次启动做一次没人验证的无用功。已删除，声明留在 pyproject |
| 迁移备份落在作品库里 | `_backup_project` 把 `chapters/` + `.novelai/` 整份复制到 `project_path.parent`，也就是 `PROJECTS_ROOT` 里面。备份自带 `chapters/`、又带一份 `work_name` 完全相同的 `project.json`，于是**任何扫作品库的逻辑都会把它数成第二部书**：`discover_projects` 出 2 部，dry-run 立刻报告"需要迁移 1 部"——要迁的正是那份备份，真跑一次就会去改备份里的文件名，备份本身（"改坏了还能回到改名之前"的唯一凭据）随之作废。实测就是这次 `--apply` 之后当场发现的。现在备份落在 `{USER_DATA_DIR}/migration-backups/`（作品库外），扫库统一走 `ProjectManager.is_library_entry` 跳过备份与 `.` 开头的条目，且备份名撞车时加后缀而不覆盖。测试：`test_chapter_migrate.py` 的 4 条备份/扫描用例 |
| 鉴权依赖里裸做"先查后插" | 本地模式（`ENV=development`）的镜像用户 `local@local.dev` 过去在每个鉴权请求的依赖里"查不到就建"，而查与插之间还夹着一次 ~100ms 的 argon2 哈希；开机那一瞬前端并发打好几个鉴权请求，撞在 `users.email` 的 UNIQUE 索引上就是 500（`POST /api/project/open` 失败 = 作品打不开）。现在播种挪到启动的 `setup_db()`，请求路径上的 `deps.ensure_local_user()` 撞约束时回滚并复用已存在的那一行（冲突却读不到才炸，且炸得明白） |
| 差异落盘（`.patch` 与事件流 `meta.diffs`） | 同一份"改了什么"存了三处：版本目录里的 `vNNN_时间戳.patch`、会话事件流 `tool/result.meta.diffs`、以及两份全量快照。补丁三处会失真——写入时截断到 4000 字符（长章节的差异永远不完整）、生成失败被 `except: pass` 吞掉、FIFO 淘汰只删对应那一份而基准那一版也可能已经没了；而 `meta.diffs` 是**纯写侧**：`ToolResult.metadata` 全仓只有这两个生产者，事件流的 `meta` 零读者（`/sessions/{id}/events` 的 `_event_summary` 直接把它丢掉，前端搜 `diffs`/`diff_stats` 0 命中），`harness-alignment.md` 里"回放时逐字复现 diff 卡片"从来只是文案。现在**差异不落盘**：`read_diff` / `diff_against` 读两份快照现算，`reason` 说清"为什么没有差异"（initial / baseline_missing / unchanged / same_as_version），`MAX_DIFF_CHARS` 与 `ToolResult.metadata`、事件流 `meta` 一并删除。派生值一旦落盘就变成第二份事实，而它不会自我申报过时——**要么每读必算，要么就要写一套对账**，这里算一次只要几毫秒。测试：`tests/test_chapter_versions_diff.py` |

| 单条工具结果的一刀切纯截断（`TOOL_RESULT_MAX_CHARS = 4000` / 调用点现拼的 `8000 + 4000`） | 一个从不生效的死常量与一个魔法数并存，读代码的人会以为上限是 4000（本轮排查就据此记错过一次方案表）。真正的毛病是**截断即丢弃**：中间那段永久消失，而 grep / `search_chapters` / `analyze_structure` 都没有分页参数，模型再调一次只会拿到同一刀截断，于是凭头尾脑补或反复重试烧轮次。现在收成 `message_compactor.bound_tool_result` 一处：阈值 `TOOL_RESULT_INLINE_CHARS = 20000`，装不下则头尾 + 全文溢到 `.novelai/tool_outputs/` 并回可续读路径（三条纪律见 `ARCHITECTURE.md` §3.3，落盘语义见 `data-sources.md` §九）。配套修正：`truncate_tool_result` 以前把标记那二十几个字符算在预算外，恒定超长（实测 20026 > 20000），"为省空间做的截断"比预算还长 |
| 渲染层的第二刀（`tool_runner` 里写死的 `matches[:20]` / `results[:10]`） | 它比工具自己声明的边界收得还早：grep 的 `max_matches` 默认 50、`search_chapters` 的 `limit` 默认 5，渲染却只给 20 / 10 条，而消息照写"在 50 处找到匹配"—— 模型数得出 20 条、看不到任何一句"只列了前 20 条"，更糟的是**后面那些条目连落盘的机会都没有**（`bound_tool_result` 拿到的是砍过的文本，它能救"送进模型这段"的中段，救不了"上游根本没渲染"的部分）。现在列表整条渲染，体积统一由 `bound_tool_result` 一处收口。**判据是可恢复性，不是体积**：能续读的那一刀留（它会落盘并回路径），不能续读的那一刀删。配套：工具自己的上限必须自我申报 —— `grep` 撞 `max_matches` 时在消息里写"已停止扫描，后面还有文件没看过，这不是全部"；`search_chapters` 由服务层给出 `truncated`（含义是**还有章节没被打开过**，不是"还有章节命中"，只能由扫描者给出，调用方拿 `len(results) == limit` 猜不出来）。另挡掉两个假阴性入口：`max_matches=0` 旧行为是返回 1 条 + `success=True`；`limit=0` 旧行为是返回空列表 + "没有任何一章的正文包含「q」"—— 对着明明每章都写着那个词的书下肯定结论。现在两者一律拒。测试：`tests/test_result_completeness_disclosure.py`、`tests/test_chapter_search.py` 的 truncated 组 |

---

## 📐 文档一致性（改代码时同步改哪里）

| 触发条件 | 更新对象 |
|---------|---------|
| 新增/删除工具模块、工具数变化 | `ARCHITECTURE.md` 工具清单（数字必须等于实跑值）**+ `prompts/capabilities/*.json` 里至少一条能力的 `tools`**，否则启动被打断 |
| 工具 `category` / `risk_level` / `approval_required` / `skill` 变更 | 本文 §新增工具检查项 + `ARCHITECTURE.md` §1.2 |
| 新增/修改一条垂直能力（触发条件、正文、工具面、注入段） | `prompt_registry/prompts/capabilities/<id>.json`（一个能力一个文件），并同步 [`harness-alignment.md`](./harness-alignment.md) §E4 |
| **往 system 提示词里加回一份工具清单** | 违例。见本文 §能力面（capability）与工具面的关系 |
| 新增/删除一个上下文段（`BUILTIN_SECTIONS`） | 同一 PR 里必须让某条能力的 `context_sections` 认领它（或把它连同无生产者的状态字段一并删）；同步 `ARCHITECTURE.md` §3.2 的注册项计数与 [`harness-alignment.md`](./harness-alignment.md) §E4 那句"全部被认领"。**挂载地不是 `agent_node`** |
| 新增任何**给人读的时刻**（落盘、注入模型、写进报告） | 只能调 `app/core/clock.py`（见本文 §时刻的口径）；同时确认 `tests/test_clock_authority.py` 那两把 AST 尺子仍然绿。**别把尺子放宽**——它要是抓到你的注释，说明该改的是判据的层级（字符串→AST），不是注释 |
| 动待审提案的采纳/拒绝链路（闸门、store、`apply` 端点、`land_pending_proposals`） | `docs/harness-alignment.md` §E5（唯一权威定义）。契约 1 已落成：落地只有 `services/chapter/proposal_landing.py::land_proposal` 一处实现，端点与工具都调它 —— **要加第三种落地方式，先改这条契约** |
| 动**授权凭据**那条链路（前端开关 → `approve_land_pending` → `user/message` metadata → 工具） | `docs/harness-alignment.md` §E5 三条不变量 + `data-sources.md` §事件流 metadata 口径。凭据这个事实只有 `services/chapter/pending_approval.py` 一个产地；写侧必须是**传输层在会话锁内**，读侧只认**最后一条作者消息** |
| 动 **L1 提取链**任一环（提取提示词 / `extraction_models` schema / `_extract_l1_raw` 返回 / `atomic_unit` 落盘 / `analyze_structure` 读侧） | `docs/harness-alignment.md` §E6（唯一权威定义）。前四处是**同一份事实的四道手**，`analyze_structure` 是它们的下游读侧 —— 漏一环就静默丢一格（Pydantic v2 丢多余键不报错、`model_dump()` 也不报错）⇒ 改任一环必须让 `tests/test_l1_extraction_contract.py` 绿，**且不许为了让它绿而放宽判据**（它抓到你的注释时，说明该升的是尺子层级） |
| 新增/修改任何**给模型的判断口径**（能力正文里的判据词表） | 同一 PR 里必须点明它的**观测侧字段与取值集合**，并把两侧钉成同一个集合（§E6 不变量 4 / 本文 §能力面第 7 条）。词表**本体**的产地只有三处：能力正文、`extraction_models.py`、`unified_extraction_prompts.py`，判据认这个集合恰好相等。**但"被废弃的那一侧"要扫整棵 `app/`**：§E6 第三刀·第二口实测旧枚举活在 `tools/knowledge/short_story_tool.py` 的返回值与一份 `refs/` 料里，而只扫已知产地的封条一直绿（契约 23 / 判据 T38-T39）——**换了词表 ≠ 清了词表** |
| 动 refs/rules **知识库或其通道**（`REFS_DIRS`、`_resolve_refs_path`、料文件本身、`activation`/`injection`） | `docs/harness-alignment.md` §E6 第二刀 + `ARCHITECTURE.md` N27/N6。三条硬规矩：① 「只读」由 `REFS_READONLY_REASON` 一句话说、三个写盘点都拦；② 料里自述的加载路径必须被 `_resolve_refs_path` **真解析**到它自己（`test_craft_loading_reminder.py` T18）；③ `activation.chapter_range` 已有读取方（`services/craft/loading.py`），改形状就是改行为，`phases`/`genres`/`min_tension`/`injection` 仍零读者不许当配置用 |
| 动**同一件工艺要求的口径**（阈值数字、禁止清单、判据词）——`writing_rules/*.json`、`writing_references/*.md`、`capabilities/*.json` 正文、`deslop_tool.py` 的词表任一处 | `docs/harness-alignment.md` §E6 第三刀·第一口/第二口 契约 18–23 + `ARCHITECTURE.md` N29/N30。六条：① **一个口径只有一个产地**，别处要引就写"见 `rules/xxx.json` 的哪一节"，**不许抄数字、不许抄清单**（抄的那份过期时不报错——密度差 6 倍、章尾禁项三处互不重合都是这么长出来的）；② 产地选**被读的那一族**（数字留在零读者的料里等于没有产地）；③ 自动检测器的判定标签必须是成文清单的**子集**，清单里不可机器检的条目要显式声明"故意不检"（`test_craft_knowledge_single_source.py` T35 从 AST 取 label 比对，不比对文案）；④ **料里不许指示模型去读一个盘上不存在的读数**（`tension_level` 那族、任何「评分维度（1-10）」式框架）——要模型判断就写清"这个数系统不给，你自己判断" + 指出真能拿到它的那条路（T37 封的是**任何**（1-10）措辞，不只是那六个名字）；⑤ **产地必须自带它所用单位的定义**：引用一个单位（"B 档"、"平台线"、"关键章"）时，该单位的定义要么在同一份料里读得到，要么明说"你现在读不到它"。反例实测：把"每 3000 字 1 个 B 档钩子"写进 `rules`，而定义在一份实测**零读者**的 `refs/hooks-chapter.md` 里 ⇒ 三条密度线没法执行（判据 T41、契约 21）；⑥ **让渡权威的那句话必须同时说出怎么拿到权威**：写"以平台线为准"时必须同时写"读不到就没有这条线，要用先 `read_file`"（契约 21/22、判据 T34 的现行形状）。另：**词表与标尺的对账扫整棵 `app/`，不扫"已知产地"**（契约 23，判据 T38/T39/T40）—— 本仓实测旧词表活在 `tools/` 的返回值里，而只扫已知产地的封条一直绿 |
| 动**装载类措辞**（能力正文 `[写作规则]` / `[写作参考]` 那两节、`load_reminder` 的触发条件或文案） | §E6 **E 条·第一小口**契约 24 + `ARCHITECTURE.md` N27/N31。**一句"强制/按需/自动加载/该读的三份"必须同时说清系统数不数它**：数 → 说出谁在数（`services/craft/loading.py` 折事件流、四条写正文出口尾部提醒）；不数 → 明写"盘上没有凭据"，并把可核对的动作交给作者（报文件名）。⇒ 现量：`rules/` 那一族有人数，`refs/` 那一族**没有人**数（读数两族都数，提醒只认 `rules/` —— 别把这两件事混了）。判据 `test_craft_loading_reminder.py` T42（认**渲染后的两支** system，含一条对照断"会数"那句不许被顺手删）。⚠️ 这类改动**涨的是每轮都付的前缀**（E 条那三行 = 两支各 +138 字），加之前先算这笔账 |
| 动一条**决策阈值**（"某率低于 Y 就改做 Z"这类句子） | §E6 契约 25 + `ARCHITECTURE.md` N31。阈值不能只活在文档里：**必须有一个机器可读的分母产地**，且写清是哪一段样本。现例：那条「上线后读规则率 < 50% 再谈'由代码替它读'」此前分母无产地 —— 基线 22.7% 看着已满足，可它全是提醒出现**之前**的行为（上线后 0 轮）；现在 `craft_loading` 按 `first_reminder_ts` 切段并输出「重新评估门槛」，**没样本时报"不具备评估资格"**、`--json` 的 `reassess_triggered` 给 `None` 而不是 `False`（**"不满足"与"没法判"是两件事**）。判据 T43 两条 |
| 动**按类别摊开的读数名单**（`MIRROR_TIERS`、`ToolCategory` 的任何一档、或任何"数某一类工具"的表） | §E6 **镜子读数**契约 26 + `ARCHITECTURE.md` N32。名单**必须现拉自产地**（`inspect_tools()` 取注册表的 `ToolCategory`），**分档的并集必须等于全集**：判据核对一次（T44）、读盘时再核对一次并申报未归档的工具（`unclassified_tools`）。⚠️ 没归档的后果**不是报错而是静默漏数** —— 调用折进了原料却没被任何一档数到，率偏低而无人知晓。反例实测：本仓凭记忆列的镜子清单里有一个 `consistency_check`，**它根本不在 30 个注册工具里**。另两条口径：**只有回执 `ok` 算"照过镜子"**（报错/lost 什么也没评估，T45）；**名单拉不到时那一格拒绝读数**，不许输出一个整齐的 0（T46 —— 假表最像真话的样子就是那个 0） |
| 往料里写一句**指路**（"要回看走势就调 X"、"先读 Y 再看 Z"） | §E6 契约 27 + `ARCHITECTURE.md` N32/§5.3。必须说清它住在**哪一侧**：常驻（每轮都在模型眼前）还是按需（要 `read_file` / `use_capability` 展开才存在）。**写在按需侧的指路，被走概率的上界就是那一页被展开的次数** —— 实测：`analyze_structure` 已挂在能力白名单上（不是"注册了≠挂载了"那一族），指路一份在 `rules/rhythm_control.json`（被读 2 次）、一份在从未装载的 `cross-chapter-audit` 正文里，而 `use_capability` 61 轮只被调用 **1** 次 ⇒ 动笔轮里 0 次调用。对照半条：`deslop_chapter` 的指路住在常驻工作流里，同批数据 **50.0%**。⇒ 只写进料不等于交付，要么写进常驻侧、要么把这句话的被走概率如实标出来 |
| 删/改名/挪动**任何一份内置知识库的料**（`refs/*.md`、`rules/*.json`） | §E6 契约 29 + `ARCHITECTURE.md` N33。删料**不会**让任何指向它的句子报错：全仓原先只有**工具名**有存在性封条，料路径这个指针面没人核对 ⇒ 判据 **T48** 扫模型可见面（能力正文 + 12 份 refs + 3 份 rules `content`）要求每个 `refs/x.md`、`rules/x.json` 都在盘上，**并带一条反向自核**（人造的悬空引用必须被抓到 —— 否则这把尺退化成立刻全绿，而那份绿看着正是"核对过了"）。⚠️ 顺手记一笔形状：这类改动**可能是负的常驻账** —— 第三口·第一小口删一份零读者的料，同时摘掉常驻正文那一行指路，两支各 **−51**（5815 → **5764**、4711 → **4660**），是本仓那笔账头一回往下走 |
| 让同一件数**住在本应单一产地的地方之外**（副本） | §E6 契约 28 + `ARCHITECTURE.md` N33。这是"一个口径只有一个产地"（契约 18）的**唯一例外形状**，三个条件缺一不可：① 消费者**互不可见**（代码算术 / 要装载才存在的能力正文 / 要 `read_file` 才存在的料）；② **等值封条**（从 AST 取执行者那份，与每侧料按行锚比对 —— 全文正则会抓到同页里别的事的数，本口第一版就是这么假红的）；③ 每侧副本**当场承认自己是副本并指出执行者**。判据 T49 两条（配比三处相等 + 三条节奏阈值两侧相等且数值钉死）。三问有一问答不上就回单产地 |
| 动**写正文的回执文案**（`_write_file_fn` / `_apply_edit` / `_create_chapter_fn` / `_review_gate`） | §E6 第二刀契约 11/12：装载提醒只许**尾部追加**（`agent_node.py` 用 `startswith(PROPOSAL_MARKER)` 认闸门，前插会改写它），四条出口一个都不能漏，且文案不许出现拦截词（"必须/禁止/已拒绝"）—— 闸门管"作者同不同意"，这里管"你读没读书"，不许互相借道。判据 `test_craft_loading_reminder.py` T16/T17。⚠️ 2026-12-01 起那条回执尾巴上**有两句**可能追加的话：重提那句（`revert_recurrence_note`，N67）在前、装载提醒在**最后**——顺序本身是契约（判据 `test_both_write_exits_carry_the_note_before_the_loading_reminder` 用一条假装载提醒当尾标验证），谁新加第三句都得排在装载提醒之前 |
| 新增/修改一条**跨会话的统计读数**（`services/analytics/*`） | §E6 第二刀·补契约 15–17 + `ARCHITECTURE.md` N28。四条硬规矩：① **现算不落盘**（写出一份"上一次的数"就是第二份事实）；② 分母必须写明是谁的分母，**射程不同的动作不许混进同一个百分比**（建章不过闸门），且要能按工具摊开；③ 分母为 0 ⇒ 率是 `None`、文案印 `—`，不许折成 0%；④ 原料的三个"家"不许重做：事件流目录（`decisions.session_events`）、`call_id` 配对（`transcript.fold()`）、动笔名单（`agent_node.CHAPTER_WRITE_TOOLS`）—— 三条都由 AST 封条钉着（`test_craft_loading_stats.py` T30/T31），**分叉副本必须按血缘头 `boundary_seq` 剔**，否则数出来的分母是虚的 |
| 新增落盘路径或存储格式变更 | [`data-sources.md`](./data-sources.md)，路径必须逐条实测 |
| 循环退出阈值（`MAX_TOOL_ROUNDS` / `COST_BUDGET_RMB` / `NO_PROGRESS_LIMIT` / `TRUNCATION_RETRY_LIMIT`） | `ARCHITECTURE.md` §4.3，常量在 `app/langgraph_agent/nodes/agent_node.py` |
| 工具结果收口阈值（`TOOL_RESULT_INLINE_CHARS` / `_SPILL_KEEP_FILES` / `_SPILL_MAX_BYTES`） | `ARCHITECTURE.md` §3.3 + `data-sources.md` §九，常量在 `app/langgraph_agent/message_compactor.py` |
| Agent 单轮输出预算（`AGENT_MAX_OUTPUT_TOKENS`） | `app/langgraph_agent/token_budget.py`（单一来源，节点内禁止硬编码 `max_tokens`） |
| `turn/end.status` 三态（`truncated` / `failed` / `completed`） | `docs/agent-rules.md` 循环退出条件节 |
| EventBus / 事件溯源 / 差分 / 能力包任一基座变更 | [`harness-alignment.md`](./harness-alignment.md)（R1/R2/R3/E3 唯一权威定义） |
| 三层架构被绕过（工具层直连数据层等） | 本文，补反例与检查项 |

### 实跑校验命令

```bash
cd backend

# 工具总数与分布（应与 ARCHITECTURE.md §1.2 一致）。⚠️ 这两个"字数/字符数"历史上错过四次：
# 27 少算 read_asset_version_diff、28 少算 use_capability、30→31 期间漂移 222 字没被发现、
# 刀 2 之后这句还停在 6600/18500 —— 都是加完/改完东西没回来改数，所以把两个数也做成现算的，
# 别再抄文档里的旧值。
# 最近一次实跑（2026-10-30，刀 2「采纳态」之后）：
# TOTAL 31 = core 21 / knowledge 8 / web 2；description 合计 7119 字；序列化 tools 数组 19034 字符。
# （上一次 2026-10-30 第 1 刀 `edit_world_bible` 之后：31 个，6600 字 / 18500 字符。
#  这一口**工具总数没变**，涨的 519 字是 `ASSET_WRITE_NOTE` 那句被三把通用写盘工具各拼一次
#  —— 作者定的"提前教模型"，产地一处、消费者三个。再往前 2026-10-24：30 = core 20 / knowledge 8 / web 2，
#  5966 字 / 17070 字符。）
.venv/bin/python -c "
import json
from collections import Counter
from app.tools.loader import auto_load_tools
from app.tools.registry import get_tool_registry
n = auto_load_tools()
ts = get_tool_registry().list_tools()
print('TOTAL', n)
for k, v in sorted(Counter(t.category.value for t in ts).items()):
    print(f'{k:8} {v}')
for k, v in sorted(Counter(t.skill for t in ts).items()):
    print(f'skill:{k:8} {v}')
print('description 合计字数', sum(len(t.description) for t in ts))
from app.langgraph_agent.tool_schemas import get_tool_schemas
print('序列化 tools 数组字符数', len(json.dumps(get_tool_schemas(), ensure_ascii=False)))
"

# 路由总数（改端点/删端点后复核；文档里不冻结这个数字，只给实测入口）
.venv/bin/python -c "
from app.api.router import api_router
print('ROUTES', len(api_router.routes))
"

# 未使用符号（只关心本次改动涉及的文件；与 HEAD 计数比对可判断是否新增债务）
.venv/bin/python -m ruff check --no-cache --select F --output-format concise app/

# 测试入口在 backend/tests/（平铺，无子目录）
.venv/bin/python -m pytest tests/ -q
```

### 三条最容易犯的文档错误

1. **只加工具不改清单**——写「8 个原子工具」而实跑 27，读者会怀疑整份文档。
2. **凭印象写签名**——`fail(error, code=...)` 第二参数名是 `code` 不是 `error_code`；
   字段是 `approval_required` 不是 `requires_approval`；`ErrorCode` 值大写、`DataGrade` 值小写。
   落笔前必须打开 `app/tools/base.py` 核对。
3. **写「应该存在」的路径**——只在忽略列表里出现、从未被创建的 `.novelai/xxx.db` 不能进
   `data-sources.md`。每条路径都要能回答「谁在哪一行写入它」。

**宁删勿注**：整篇失效就删掉并摘掉入链，不要留加满「已废弃」批注的躯壳。

---

## 📚 参考

- [`agent-rules.md`](./agent-rules.md) - Agent 运行时行为规则（项目隔离、权限分级、失败处理）
- [`data-sources.md`](./data-sources.md) - 落盘路径与事实源边界
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) - 整体架构
- [`harness-alignment.md`](./harness-alignment.md) - R1/R2/R3/E3 对齐说明
