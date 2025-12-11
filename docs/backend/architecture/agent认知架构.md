Agent 认知架构（Cognitive Architecture

您感觉 Agent “不够智能”、“不懂拆分”，根本原因是：您目前的 Agent 可能还是一个“直肠子”的执行器（Executor），而不是一个拥有“思考回路”的推理者（Reasoner）。

您希望 Agent 能像人类一样：“听到问题 -> 脑补上下文 -> 拆解步骤 -> 补充缺失信息 -> 执行 -> 综合回答”。

要解决这个问题，我们需要引入 ReAct（Reasoning + Acting） 模式与 DAG（有向无环图）工作流 的结合。以下是一套完整的方法论和落地方案。

一、 核心诊断：为什么现在的 Agent 很“傻”？
目前的逻辑可能是线性的：

用户：“第一章讲了什么？”

Agent：(直接调用检索工具) search("第一章讲了什么")

结果：因为不知道书名，也不知道第一章的 ID，检索结果一塌糊涂，或者 Agent 开始胡编乱造。

智能 Agent 的思考过程（人类逻辑）应该是：

意图识别：用户问的是剧情摘要。

槽位检查 (Slot Filling)：问第一章，是哪本书的第一章？（上下文缺失）

如果有全局上下文：直接提取。

如果无全局上下文：反问用户。

参数转化：将自然语言“第一章”转化为数据库可查的 chapter_id。

执行检索：用 chapter_id 查 KùzuDB/FAISS。

生成回答。

二、 方法论：构建“思考-规划-执行”闭环
我们需要在 Agent 的 System Prompt 中植入一套 “元认知策略” (Metacognitive Strategy)。

1. 引入 ReAct 模式 (思维链)
不要让 Agent 直接回答。强制它输出 Thought（思考） 步骤。

Prompt 示例：

“你不能直接回答用户的问题。在回答之前，你必须先进行【思考】，分析用户的问题缺少什么前提条件（如书名、章节ID）。只有当所有参数都具备时，才能调用工具。”

2. 上下文注入 (Context Injection)
这是解决“哪部作品”的关键。 Agent 必须拥有一个 Global State（全局状态）。在您的 Electron App 中，当用户打开一本小说时，当前的 book_id、book_name 就应该被注入到 Agent 的 System Prompt 或 State 中。

System Prompt: 当前正在编辑的作品是：《射雕英雄传》(book_id: book_123)。用户的所有问题默认都是基于这本书。

3. 规划器-执行器模式 (Planner-Executor)
将任务拆分为两个角色（或者两个步骤）：

Planner：负责把“第一章讲了什么”翻译成 [Get_Book_ID, Get_Chapter_ID_By_Order(1), Get_Chapter_Summary]。

Executor：负责执行这些函数。

三、 实战：基于 LangGraph 的“智能拆分”实现
我们用 LangGraph 来硬编码这个**“符合人类逻辑”**的思考流程。

1. 定义 State (记忆)
Python

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    # 核心上下文
    current_book_id: str | None 
    current_book_name: str | None
    # 中间变量
    target_chapter_id: str | None
    target_chapter_content: str | None
2. 定义工具 (Tools)
Agent 需要知道它能查什么。

tool_get_current_context(): 获取当前打开的书（从 Electron 前端传来的状态）。

tool_get_chapter_id(book_id, order): 根据序号查 ID（查 SQL/Kuzu）。

tool_get_chapter_detail(chapter_id): 根据 ID 查内容（查 Kuzu/FAISS）。

3. 编写核心“思考” Prompt (The Brain)
这是让 Agent 变聪明的关键。不要只给它工具，要教它使用工具的逻辑。

Markdown

# System Prompt

你是一个智能小说助手。你的任务是回答用户关于小说的提问。
为了准确回答，你必须遵循以下 **思维链 (Chain of Thought)**：

1. **Check Context**: 
   - 用户问的是哪本书？
   - 我现在的 Memory 中有 `current_book_id` 吗？
   - 如果没有，我必须先调用 `get_current_context` 或者反问用户。

2. **Resolve Reference (指代消解)**:
   - 用户说 "第一章" (Chapter 1) 或 "最新一章"。
   - 这不是数据库的主键。我必须调用 `get_chapter_id(book_id, order=1)` 来获取真实的 `chapter_id`。
   - **严禁** 直接拿 "第一章" 三个字去向量库搜索，必须转换成 ID。

3. **Retrieve Content**:
   - 拿到 `chapter_id` 后，调用 `get_chapter_detail` 获取实体和摘要。

4. **Synthesize**:
   - 结合检索到的内容回答用户。

# Current Memory
Book ID: {current_book_id}
Book Name: {current_book_name}
四、 执行流程演示
假设用户问：“第一章里郭靖遇到了谁？”

轮次 1 (思考与参数补全)
Input: "第一章里郭靖遇到了谁？"

LLM Thought:

Context Check: 内存里有 book_id="射雕", 很好。

Reference Check: 用户提到 "第一章"。我不知道第一章的 ID。

Plan: 我需要先查第一章的 ID。

LLM Action: Call tool_get_chapter_id(book_id="射雕", order=1)

轮次 2 (工具返回与二次思考)
Tool Output: {"chapter_id": "chap_001", "title": "风雪惊变"}

LLM Thought:

好了，我有 ID 了 (chap_001)。

现在我要回答“遇到了谁”。这需要查询图谱中的 Interact 或 Participate 关系。

LLM Action: Call tool_query_graph(entity="郭靖", chapter_id="chap_001")

轮次 3 (最终回答)
Tool Output: Nodes: [郭靖, 杨铁心, 郭啸天, 丘处机]

LLM Thought: 资料够了。

Final Answer: “在《射雕英雄传》第一章‘风雪惊变’中，郭靖尚未出生（或刚出生），主要登场的是他的父亲郭啸天和杨铁心，他们遇到了全真教道士丘处机...”

五、 总结：如何让 Agent “像人一样拆解”？
方法论总结为 “OODA 循环” (Observe-Orient-Decide-Act) 的变体：

不要急着回答： 在代码中，强制 Agent 必须先输出 Thought。如果用户的问题不完整（比如没说是哪本书），Agent 的第一反应应该是反问或者查环境，而不是去搜库。

显式参数转化 (Explicit Parameter Casting)： 人类逻辑是：“第一章” -> “也就是《射雕》的第一章” -> “也就是数据库里的 ID 1001”。 Agent 需要专门的步骤（工具）来完成这个 自然语言序号 -> 数据库 UUID 的映射。

状态管理： 您觉得 Agent 笨，往往是因为它记不住它现在在哪本书里。请务必在 Electron 和 Python 后端之间同步 current_project_context。

建议行动： 修改您的 LangGraph SystemPrompt，加入我上面写的 思维链 (Chain of Thought) 规则，并提供 get_chapter_metadata 这种“中间层”工具，您会发现 Agent 的智商瞬间提高一个档次。