Cursor（以及所有高级 Agent）的任务规划逻辑，本质上是**“两段式生成（Two-Pass Generation）”加上“动态修正（Dynamic Re-planning）”**。

这并不是玄学，而是一套可以复刻的代码逻辑。以下是为您的小说 Agent 设计的硬核任务规划逻辑实现方案。

一、 核心逻辑：Planner-Executor 架构
不要试图让一个 Prompt 同时做“规划”和“执行”。拆分是智能的来源。

1. 第一阶段：Shadow Planning (影子规划)
在用户按下回车后的 1-2 秒内，后台会先运行一个专门的 Planner Agent。它不写代码/小说，只写“To-Do List”。

Prompt 设计逻辑：

Input: 用户指令 + 当前上下文（哪本书、上一章内容）。 Output: 必须是严格的 JSON 列表或 XML 结构，包含依赖关系。

小说 Agent 的 Planner Prompt 示例：

XML

<system>
你是一个小说任务规划师。你不需要写真正的内容，你只需要生成执行步骤。
可用工具：[search_db, get_character, generate_outline, write_scene]

用户指令：写郭靖大闹赵王府。

请输出如下 XML 格式的计划：
<plan>
    <step id="1" tool="search_db">查询"赵王府"的地图结构和当前驻守人员</step>
    <step id="2" tool="get_character">查询"郭靖"当前的武功配置和物品栏</step>
    <step id="3" tool="generate_outline" dependency="1,2">根据地图和人物状态，生成本章的 5 个关键冲突点（大纲）</step>
    <step id="4" tool="write_scene" dependency="3">基于大纲撰写正文</step>
</plan>
</system>
2. 第二阶段：Sequential Execution (顺序执行)
Python 后端解析上述 XML，得到一个任务队列。 然后进入一个 While 循环，依次执行。

二、 动态规划逻辑 (The Re-planning Loop)
Cursor 真正的黑科技在于：计划不是死的。 如果在执行 Step 1 时发现“赵王府”不存在，Agent 必须能够修改后续的计划。

代码逻辑流程图：

Generate Initial Plan: 生成步骤 [A, B, C, D]。

Execute Step A: 执行 A（比如查库）。

Observation (观察):

情况 1 (成功): 查到了，继续执行 B。

情况 2 (失败): 数据库返回 "Null"。

Reflect & Re-plan (反思与重规划):

将错误信息喂回给 Planner LLM。

Prompt: "Step A 失败了，原因是数据库没数据。请修改剩余的计划 [B, C, D]。"

New Plan: [A' (去网上搜), B, C, D]。

三、 具体的“思维链”是如何注入的？
为了让 Agent “显得”有逻辑，您需要在 Planner 环节强制注入**“小说创作的方法论”**。

在您的 System Prompt 中，不要只给工具定义，要给SOP (标准作业程序)：

Planner System Prompt (核心逻辑):

当接到写作任务时，你必须遵循 "ICE" 规划法则：

I (Information): 必须先规划 1-2 个步骤去搜集信息（上一章结尾、人物状态）。严禁直接开始写。

C (Conflict): 必须规划一个步骤来确定本章的核心冲突（是打斗、争吵还是解谜）。

E (Execution): 最后才是写作步骤。

错误示例：直接生成 write_scene。 正确示例：search_context -> define_conflict -> write_scene。

四、 代码实现 Demo (LangGraph)
在 LangGraph 中，这通常通过 Conditional Edges (条件边) 来实现规划逻辑。

Python

from typing import List, TypedDict
from langchain_core.pydantic_v1 import BaseModel, Field

# 1. 定义计划的数据结构
class PlanStep(BaseModel):
    id: int
    tool: str
    args: dict
    description: str

class Plan(BaseModel):
    steps: List[PlanStep]

# 2. Planner 节点：只负责生成计划
def planner_node(state):
    print("--- 正在规划任务 ---")
    # 调用 LLM 生成 JSON
    plan = llm_with_tools.invoke(
        "请根据用户指令生成步骤...", 
        response_format=Plan
    )
    return {"plan": plan.steps, "current_step_index": 0}

# 3. Executor 节点：执行单步
def executor_node(state):
    current_idx = state["current_step_index"]
    steps = state["plan"]
    
    if current_idx >= len(steps):
        return {"is_finished": True}
        
    step = steps[current_idx]
    print(f"--- 执行步骤 {step.id}: {step.description} ---")
    
    # 动态调用工具
    tool_result = execute_tool(step.tool, step.args)
    
    # 【关键逻辑】检查结果，决定是否需要重规划
    if tool_result["status"] == "error":
        return {"error_info": tool_result["message"], "next": "replanner"}
    
    return {
        "results": {step.id: tool_result}, 
        "current_step_index": current_idx + 1,
        "next": "executor" # 继续执行下一步
    }

# 4. Re-Planner 节点：修正计划
def replanner_node(state):
    print("--- 计划受阻，正在修正 ---")
    new_plan = llm.invoke(f"原计划在步骤 {state['current_step_index']} 失败...请生成新计划")
    return {"plan": new_plan.steps}
五、 总结：如何落地？
您觉得 Agent 不够智能，是因为它现在可能是一个 "Direct Response" (直接响应) 系统。 您需要把它改成 "Plan-and-Solve" (规划-求解) 系统。

落地三部曲：

写一个专门的 Prompt：只用来把用户那句“第一章讲了什么”翻译成 JSON 列表 [Get_Book_Info, Get_Chapter_1, Summarize]。

强制先查后写：在 Prompt 里写死规则——“没有 ID 不准查询，没有大纲不准写作”。

允许报错：代码里要捕获工具的空返回，并把这个空返回丢回给 LLM 让它换个法子（重规划）。

这就是 Cursor 所谓的“智能”背后的真实逻辑：它不是一次想对的，它是试出来的。