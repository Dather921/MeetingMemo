# core/workflows/retrieval_graph.py
"""
检索图工作流
RAG 检索的 LangGraph 实现，使用 ReAct 模式
包含 Chatbox 智能问答（Plan + Execute 两阶段）

重构要点：
- 使用原生 SqliteSaver checkpointer（移除手动 ChatboxMemory）
- 工具映射表 + 并行执行（asyncio.gather）
- 自动上下文注入（防止 LLM 参数遗漏）
- 使用 add_messages reducer（简化消息管理）
"""
import json
import asyncio
from typing import Literal, Dict, Any, Optional, List
from pathlib import Path
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langchain_core.messages import BaseMessage, HumanMessage, ToolMessage, AIMessage, SystemMessage
from common.logger import get_logger
from common.config import settings

# 使用新的状态定义
from core.state import RetrievalGraphState
from core.tools import VectorSearchInput, KeywordSearchInput, GetMeetingSummaryInput, GetTranscriptsInput, GetSceneAnalysisInput, GetPPTContentInput, ViewVideoInput, RetrievalTools
from core.prompts import QUERY_PROMPT, CHATBOX_SYNTHESIZE_PROMPT, CHATBOX_SYSTEM_MESSAGE

logger = get_logger(__name__)


# =============================================================================
# 1. 原有检索 Agent（保持兼容）
# =============================================================================

class RetrievalAgentNodes:
    """检索 Agent 的节点集合（兼容旧代码）"""

    def __init__(self, llm_with_tools, tools_executor):
        """
        初始化节点

        Args:
            llm_with_tools: 绑定了工具的 LLM
            tools_executor: 工具执行器实例
        """
        self.llm_with_tools = llm_with_tools
        self.tools_executor = tools_executor

        # 工具映射表（优化：O(1) 查找）
        # 统一使用 rag_search，与 ChatboxAgentNodes 保持一致
        self.tool_map = {
            "VectorSearchInput": self.tools_executor.rag_search,
        }

    async def call_model(self, state: RetrievalGraphState) -> dict:
        """
        节点: Agent 大脑（规划步骤）
        """
        logger.info("--- 节点: [Agent 大脑] ---")

        messages = state["messages"]

        # 使用 QUERY_PROMPT 作为系统提示
        system_msg = SystemMessage(content=QUERY_PROMPT)
        messages_with_system = [system_msg] + messages

        # 调用 LLM
        response = await self.llm_with_tools.ainvoke(messages_with_system)
        logger.info(f"  LLM 响应: {response.pretty_repr()}")

        return {"messages": [response]}

    async def call_tool_executor(self, state: RetrievalGraphState) -> dict:
        """
        节点: 工具执行器（执行步骤）
        使用并行执行和错误处理
        """
        logger.info("--- 节点: [工具执行器] ---")

        last_message = state["messages"][-1]
        messages = state["messages"]

        # 确保最后一条消息是带有工具调用的 AI 消息
        if not isinstance(last_message, AIMessage) or not last_message.tool_calls:
            raise ValueError("逻辑错误：进入工具执行节点，但上一条消息不是工具调用")

        # 准备并行任务
        tasks = []
        meeting_id = state.get("meeting_id")  # 从 state 中获取 meeting_id

        for tool_call in last_message.tool_calls:
            if tool_call["name"] in self.tool_map:
                tasks.append(self._run_tool(tool_call, self.tool_map[tool_call["name"]], meeting_id))
            else:
                logger.error(f"未知的工具: {tool_call['name']}")
                # 返回错误消息
                tasks.append(
                    asyncio.sleep(0).then(
                        lambda _: ToolMessage(
                            content=json.dumps({"error": f"未知的工具 '{tool_call['name']}'"}),
                            tool_call_id=tool_call["id"]
                        )
                    )
                )

        # 并行执行所有工具
        tool_outputs = await asyncio.gather(*tasks)

        # 收集结果
        final_sources = []
        for output in tool_outputs:
            try:
                result = json.loads(output.content)
                if isinstance(result, list):
                    final_sources.extend(result)
            except:
                pass

        return {
            "messages": list(tool_outputs),
            "final_sources": final_sources
        }

    async def _run_tool(self, tool_call: dict, tool_fn, meeting_id: Optional[str] = None) -> ToolMessage:
        """
        单个工具执行单元，包含错误处理

        Args:
            tool_call: 工具调用信息
            tool_fn: 工具函数
            meeting_id: 会议ID（从 state 中注入）

        Returns:
            ToolMessage
        """
        try:
            tool_args = tool_call["args"].copy()

            # 过滤参数：只传递工具方法接受的参数
            import inspect
            sig = inspect.signature(tool_fn)
            valid_params = set(sig.parameters.keys()) - {'self'}

            # 如果工具支持 meeting_id 参数，自动注入
            if meeting_id and "meeting_id" in valid_params:
                tool_args["meeting_id"] = meeting_id
                logger.info(f"  自动注入 meeting_id: {meeting_id}")

            # 过滤掉无效参数（如 LLM 生成的 page 参数）
            filtered_args = {k: v for k, v in tool_args.items() if k in valid_params}

            if filtered_args != tool_args:
                filtered = set(tool_args.keys()) - set(filtered_args.keys())
                logger.info(f"  过滤掉无效参数: {filtered}")

            result = await tool_fn(**filtered_args)
            return ToolMessage(
                content=json.dumps(result, ensure_ascii=False),
                tool_call_id=tool_call["id"]
            )
        except Exception as e:
            logger.error(f"工具执行异常: {e}")
            return ToolMessage(
                content=json.dumps({"error": str(e)}, ensure_ascii=False),
                tool_call_id=tool_call["id"]
            )


def should_continue(state: RetrievalGraphState) -> Literal["call_tool_executor", "END"]:
    """决定是否执行工具"""
    last_message = state["messages"][-1]

    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        logger.info("--- [路由]: 执行工具 ---")
        return "call_tool_executor"
    else:
        logger.info("--- [路由]: 结束流程 ---")
        return END


async def create_retrieval_agent(vector_store, llm, db_session=None, embedding_client=None):
    """
    创建检索 Agent 工作流

    Args:
        vector_store: 向量数据库实例（ChromaDB）
        llm: LLM 实例
        db_session: 数据库会话（可选，用于关键词检索和视频查询）
        embedding_client: Embedding 客户端（可选，用于异步向量检索）

    Returns:
        编译后的 LangGraph 应用
    """
    # 绑定工具到 LLM
    llm_with_tools = llm.bind_tools([VectorSearchInput])

    # 实例化工具执行器（传递 db_session 和 embedding_client）
    tools = RetrievalTools(vector_store, db_session, embedding_client)

    # 实例化节点
    nodes = RetrievalAgentNodes(llm_with_tools, tools)

    # 定义图
    workflow = StateGraph(RetrievalGraphState)

    # 添加节点
    workflow.add_node("agent", nodes.call_model)
    workflow.add_node("call_tool_executor", nodes.call_tool_executor)

    # 定义边
    workflow.set_entry_point("agent")
    workflow.add_conditional_edges(
        "agent",
        should_continue,
        {
            "call_tool_executor": "call_tool_executor",
            END: END
        }
    )
    workflow.add_edge("call_tool_executor", "agent")

    # 创建 checkpointer 用于多轮对话（异步版本）
    import aiosqlite
    checkpoint_dir = Path(settings.BASE_DIR) / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = str(checkpoint_dir / "retrieval_agent.db")

    # 创建异步连接并传递给 AsyncSqliteSaver
    conn = await aiosqlite.connect(checkpoint_path)
    memory = AsyncSqliteSaver(conn)
    logger.info(f"[RetrievalGraph] 使用 checkpoint: {checkpoint_path}")

    # 编译（使用 checkpointer 支持多轮对话）
    logger.info("[RetrievalGraph] 编译 ReAct Agent 图...")
    app = workflow.compile(checkpointer=memory)

    return app


# =============================================================================
# 2. Chatbox 智能问答（Plan + Execute 两阶段 + 并行执行）
# =============================================================================

class ChatboxAgentNodes:
    """Chatbox 智能问答节点集合（优化版）"""

    def __init__(self, llm_with_tools, llm_synthesize, tools_executor, enable_reranker=True):
        """
        初始化节点

        Args:
            llm_with_tools: 绑定了工具的 LLM（用于 plan 节点）
            llm_synthesize: 不带工具的 LLM（用于 synthesize 节点）
            tools_executor: 工具执行器实例
            enable_reranker: 是否启用 Reranker
        """
        self.llm_with_tools = llm_with_tools
        self.llm_synthesize = llm_synthesize
        self.tools_executor = tools_executor
        self.enable_reranker = enable_reranker

        # 工具映射表（O(1) 查找）
        # 移除 ViewVideoInput，暂时禁用视频查询
        self.tool_map = {
            "VectorSearchInput": self.tools_executor.rag_search,
            "KeywordSearchInput": self.tools_executor.keyword_search,
            "GetMeetingSummaryInput": self.tools_executor.get_meeting_summary,
            "GetTranscriptsInput": self.tools_executor.get_transcripts,
            "GetSceneAnalysisInput": self.tools_executor.get_scene_analysis,
            "GetPPTContentInput": self.tools_executor.get_ppt_content,
        }

        # 延迟加载 Reranker 客户端
        self._reranker_client = None

    @property
    def reranker_client(self):
        """延迟加载 Reranker 客户端"""
        if self._reranker_client is None and self.enable_reranker:
            from services.reranker_client import get_reranker_client
            self._reranker_client = get_reranker_client()
        return self._reranker_client

    async def plan_node(self, state: RetrievalGraphState) -> dict:
        """
        规划节点：分析用户问题和之前的 observation，规划下一步行动

        ReAct 模式：基于观察（observation）进行推理（reasoning）
        """
        logger.info("=" * 80)
        logger.info("--- [plan_node] 开始规划 ---")
        logger.info("=" * 80)

        iteration = state.get("iteration_count", 0) + 1
        logger.info(f"[plan_node] 第 {iteration} 轮规划")

        # 从历史消息中提取最近的用户问题
        user_query = self._extract_user_query(state["messages"])
        logger.info(f"[plan_node] 用户问题: {user_query}")

        # 如果有上一轮的观察，构建增强的 prompt
        observation = state.get("observation_summary", "")
        if observation and iteration > 1:
            logger.info(f"[plan_node] 上一轮观察: {observation[:150]}...")

            # 构建包含 observation 的 prompt
            react_prompt = f"""你是一个专业的会议记录智能助手，正在执行智能检索任务。

## 原始用户问题：
{user_query}

## 上一轮检索观察：
{observation}

## 你的任务：
基于上一轮的检索结果，决定下一步行动。判断以下情况：

### 情况1：需要继续检索
如果上一轮结果满足以下任一条件，应该继续优化检索策略：
- 检索结果与问题相关性较低
- 检索结果数量不足
- 检索结果内容不够具体

**检索策略优化方法**：
1. **直接获取全部内容**：
    - 直接通过GetTranscriptsInput获取所有会议转录
    - 直接通过GetSceneAnalysisInput获取所有会议场景分析
2. **提取关键词**：从用户问题中提取核心实体和概念
   - 例如："谁提前离开会议室？" → 关键词：离开、离席、离场、起身
   - 例如："提到哪些存储厂商？" → 关键词：厂商、公司、海力士、三星、美光

3. **使用同义词**：尝试不同的表达方式
   - 离开 → 离席、离场、走出去、起身、离开座位
   - 公司 → 厂商、企业、机构、组织
   - 讨论 → 谈论、交流、提到、涉及

4. **调整检索范围**：
   - 尝试不同的时间范围
   - 使用不同的检索工具（向量搜索 vs 关键词搜索）
   - 使用 get_meeting_summary 工具查看会议总结

### 情况2：可以停止检索
如果满足以下条件，可以停止检索并开始综合答案：
- 已找到足够相关的信息（相关性 > 0.7）
- 已进行多轮检索（≥3轮）且有部分结果可用

### 情况3：尝试其他工具
- 如果向量检索效果不佳，尝试 get_meeting_summary 查看会议总结
- 会议总结包含：关键讨论、时间轴事件、异常事件、达成的共识等

## 重要提醒：
- **不要偏离用户问题的核心意图**：始终围绕原始问题进行检索
- **避免引入无关概念**：不要把"离开"理解成"剥离"、"分割"等技术词汇
- **优先使用同义词**：在同一语义范围内尝试不同表达
- **充分利用会议总结**：get_meeting_summary 工具可以提供精确的结构化信息

请开始规划：
"""
            messages = [
                SystemMessage(content="你是一个专业的会议记录智能助手。"),
                HumanMessage(content=react_prompt)
            ]

            response = await self.llm_with_tools.ainvoke(messages)
        else:
            # 第一轮：直接调用 LLM
            response = await self.llm_with_tools.ainvoke(state["messages"])

        # 详细记录 LLM 输出
        logger.info(f"[plan_node] LLM 响应类型: {type(response).__name__}")
        logger.info(f"[plan_node] LLM 响应内容长度: {len(response.content) if hasattr(response, 'content') else 0} 字符")

        if hasattr(response, 'tool_calls') and response.tool_calls:
            logger.info(f"[plan_node] LLM 决定调用工具，数量: {len(response.tool_calls)}")
            for i, tool_call in enumerate(response.tool_calls, 1):
                tool_name = tool_call.get("name", "unknown")
                tool_args = tool_call.get("args", {})
                logger.info(f"[plan_node]   工具 {i}: {tool_name}")
                logger.info(f"[plan_node]   参数: {tool_args}")
        else:
            logger.info(f"[plan_node] LLM 直接回答（不调用工具）")
            logger.info(f"[plan_node] 回答预览: {response.content[:150] if hasattr(response, 'content') else 'N/A'}...")

        logger.info("=" * 80)

        return {
            "messages": [response],
            "iteration_count": iteration
        }

    async def execute_node(self, state: RetrievalGraphState) -> dict:
        """
        执行节点：并行执行工具调用

        优化点：
        - 使用 asyncio.gather 并行执行
        - 自动注入上下文参数（如 meeting_id）
        - 统一错误处理
        """
        logger.info("=" * 80)
        logger.info("--- [execute_node] 开始执行工具 ---")
        logger.info("=" * 80)

        last_message = state["messages"][-1]

        if not isinstance(last_message, AIMessage) or not last_message.tool_calls:
            raise ValueError("逻辑错误：进入执行节点，但上一条消息不是工具调用")

        logger.info(f"[execute_node] 待执行工具数量: {len(last_message.tool_calls)}")

        # 准备并行任务
        tasks = []
        for idx, tool_call in enumerate(last_message.tool_calls, 1):
            tool_name = tool_call["name"]
            tool_args = tool_call["args"].copy()  # 避免修改原始参数

            logger.info(f"[execute_node] 工具 {idx}/{len(last_message.tool_calls)}: {tool_name}")
            logger.info(f"[execute_node]   原始参数: {tool_args}")

            # --- 关键改进：自动注入上下文参数 ---
            # 防御性编程：确保检索始终限定在当前会议 ID 下
            # 优先使用 state 中的 meeting_id（覆盖 LLM 提供的值）
            if "meeting_id" in state and state["meeting_id"]:
                # 强制覆盖：即使 LLM 提供了 meeting_id，也使用 state 中的
                # 这是为了防止 LLM 从 checkpoint 记忆中获取错误的 meeting_id
                old_meeting_id = tool_args.get("meeting_id")
                tool_args["meeting_id"] = state["meeting_id"]

                if old_meeting_id != state["meeting_id"]:
                    logger.info(f"[execute_node]   覆盖 LLM 提供的 meeting_id: {old_meeting_id} → {state['meeting_id']}")
                else:
                    logger.info(f"[execute_node]   使用 meeting_id: {state['meeting_id']}")

            if tool_name in self.tool_map:
                tasks.append(self._run_tool(tool_call, tool_args))
            else:
                logger.error(f"[execute_node] 未知工具: {tool_name}")
                tasks.append(
                    asyncio.sleep(0).then(
                        lambda _, tc=tool_call: ToolMessage(
                            content=json.dumps({"error": f"未知的工具 '{tc['name']}'"}),
                            tool_call_id=tc["id"]
                        )
                    )
                )

        # 并行执行所有工具（显著降低延迟）
        logger.info(f"[execute_node] 开始并行执行 {len(tasks)} 个工具...")
        tool_outputs = await asyncio.gather(*tasks)

        # 详细记录每个工具的执行结果
        logger.info(f"[execute_node] 并行执行完成，共 {len(tool_outputs)} 个结果")
        for idx, output in enumerate(tool_outputs, 1):
            try:
                result = json.loads(output.content)
                if isinstance(result, list):
                    logger.info(f"[execute_node] 结果 {idx}: 列表，包含 {len(result)} 条记录")
                    # 显示前2条结果预览
                    for i, item in enumerate(result[:2], 1):
                        if isinstance(item, dict):
                            content_preview = item.get("content", item.get("content_summary", ""))[:60]
                            logger.info(f"[execute_node]   [{i}] {content_preview}...")
                elif isinstance(result, dict):
                    if "error" in result:
                        logger.warning(f"[execute_node] 结果 {idx}: 错误 - {result['error']}")
                    else:
                        content_preview = result.get("content", result.get("content_summary", ""))[:80]
                        logger.info(f"[execute_node] 结果 {idx}: 单条记录 - {content_preview}...")
            except json.JSONDecodeError:
                logger.info(f"[execute_node] 结果 {idx}: 非JSON格式 - {output.content[:80]}...")

        logger.info("=" * 80)

        # 收集所有结果
        all_results = []
        for output in tool_outputs:
            try:
                result = json.loads(output.content)
                if isinstance(result, list):
                    all_results.extend(result)
                elif isinstance(result, dict):
                    all_results.append(result)
            except:
                pass

        return {
            "messages": list(tool_outputs),
            "final_sources": all_results
        }

    async def rerank_node(self, state: RetrievalGraphState) -> dict:
        """
        Reranker 节点：对检索结果进行重排序，并生成 observation

        优化点：
        - 使用 LLM 进行语义级别的重排序
        - 提高最终答案的相关性
        - 生成 observation 供下一轮 plan 使用
        """
        logger.info("=" * 80)
        logger.info("--- [rerank_node] 开始重排序 ---")
        logger.info("=" * 80)

        # 如果未启用 Reranker，直接生成 observation
        retrieved_docs = state.get("final_sources", [])

        logger.info(f"[rerank_node] 输入文档数量: {len(retrieved_docs)}")

        if not retrieved_docs:
            logger.warning("[rerank_node] 没有检索结果")
            logger.info("=" * 80)
            return {
                "observation_summary": "未检索到任何相关结果。"
            }

        # 显示输入文档预览
        logger.info(f"[rerank_node] 输入文档预览（前3条）:")
        for i, doc in enumerate(retrieved_docs[:3], 1):
            content = doc.get("content", doc.get("content_summary", ""))[:60]
            score = doc.get("relevance_score", 0)
            logger.info(f"[rerank_node]   [{i}] 相关性:{score:.2f} | {content}...")

        # 执行重排序（如果启用）
        if self.enable_reranker and self.reranker_client and len(retrieved_docs) > 2:
            user_query = self._extract_user_query(state["messages"])
            logger.info(f"[rerank_node] 用户问题: {user_query}")
            logger.info(f"[rerank_node] Reranker 已启用，开始重排序...")

            try:
                logger.info(f"[rerank_node] 发送 {len(retrieved_docs)} 条文档给 Reranker")
                reranked_docs = await self.reranker_client.rerank(
                    query=user_query,
                    documents=retrieved_docs
                )

                if reranked_docs:
                    logger.info(f"[rerank_node] 重排序完成")
                    # 显示 Top-3 结果
                    for i, doc in enumerate(reranked_docs[:3], 1):
                        content = doc.get("content", doc.get("content_summary", ""))[:60]
                        rerank_score = doc.get("rerank_score", 0)
                        logger.info(f"[rerank_node]   Top-{i} Rerank分数:{rerank_score:.2f} | {content}...")

                    # 更新 final_sources
                    retrieved_docs = reranked_docs
                else:
                    logger.warning("[rerank_node] Reranker 返回空结果，使用原始顺序")

            except Exception as e:
                logger.error(f"[rerank_node] Reranker 执行失败: {e}")
                logger.warning("[rerank_node] 降级：保持原始检索顺序")
        else:
            logger.info(f"[rerank_node] Reranker 未启用或文档数量不足（{len(retrieved_docs)} <= 2），跳过重排序")

        # 生成 observation 摘要
        logger.info("[rerank_node] 生成 observation 摘要...")
        observation = self._generate_observation(retrieved_docs)

        logger.info(f"[rerank_node] Observation: {observation[:200]}...")
        logger.info(f"[rerank_node] 最终文档数量: {len(retrieved_docs)}")

        result = {
            "final_sources": retrieved_docs,
            "observation_summary": observation
        }

        logger.info("=" * 80)
        logger.info("[rerank_node] 返回状态完成")
        logger.info("=" * 80)

        return result

    def _generate_observation(self, docs: List[Dict[str, Any]]) -> str:
        """
        生成 observation 摘要，用于下一轮 plan

        Args:
            docs: 检索结果文档列表

        Returns:
            observation 文本
        """
        if not docs:
            return "未检索到任何结果。"

        num_results = len(docs)

        # 提取关键信息
        summaries = []
        for i, doc in enumerate(docs[:8], 1):  # 最多总结 8 条（原 5 条）
            content = doc.get("content_summary", doc.get("content", ""))[:200]  # 200 字符（原 100）
            metadata = doc.get("metadata", {})
            camera_id = metadata.get("camera_id", "unknown")
            time = metadata.get("start_time_iso", metadata.get("absolute_start_time", ""))
            score = doc.get("rerank_score", 0.0)

            summaries.append(
                f"{i}. [相关性: {score:.2f}] 摄像头 {camera_id} ({time}): {content}..."
            )

        observation = f"""检索到 {num_results} 条结果：

{chr(10).join(summaries)}

相关信息摘要：{docs[0].get("content_summary", "")[:400]}...
"""

        return observation

    async def synthesize_node(self, state: RetrievalGraphState) -> dict:
        """
        综合节点：基于工具结果生成最终答案

        直接使用 state["messages"]，包含完整历史和工具结果
        """
        logger.info("=" * 80)
        logger.info("--- [synthesize_node] 开始生成最终答案 ---")
        logger.info("=" * 80)

        # state["messages"] 已包含：
        # 1. 所有历史对话
        # 2. Plan 阶段的输出
        # 3. 工具执行结果（ToolMessage）

        # 直接生成最终答案（使用不带工具的 LLM）
        from langchain_core.messages import SystemMessage
        import json
        import re

        # 构建综合提示词
        user_query = self._extract_user_query(state["messages"])
        tool_results = self._extract_tool_results(state["messages"])

        logger.info(f"[synthesize_node] 用户问题: {user_query}")
        logger.info(f"[synthesize_node] 工具结果长度: {len(tool_results)} 字符")
        logger.info(f"[synthesize_node] 工具结果预览（前200字）: {tool_results[:200]}...")

        # 使用 prompts.py 中的提示词
        synthesize_prompt = CHATBOX_SYNTHESIZE_PROMPT.format(
            user_query=user_query,
            tool_results=tool_results
        )

        messages_to_send = [
            SystemMessage(content=CHATBOX_SYSTEM_MESSAGE),
            HumanMessage(content=synthesize_prompt)
        ]

        logger.info(f"[synthesize_node] 发送请求给 LLM 生成最终答案...")

        # 使用不带工具的 LLM 生成最终答案（避免不必要的工具调用开销）
        final_response = await self.llm_synthesize.ainvoke(messages_to_send)

        logger.info(f"[synthesize_node] LLM 原始响应长度: {len(final_response.content)} 字符")
        logger.info(f"[synthesize_node] LLM 原始响应前300字: {final_response.content[:300]}...")

        # 尝试解析 JSON
        parsed_answer = None
        parsed_sources = []

        try:
            # 尝试直接解析
            response_text = final_response.content.strip()

            # 提取 JSON（处理可能的前后缀文字）
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group(0)
                parsed = json.loads(json_str)

                parsed_answer = parsed.get("answer", response_text)
                parsed_sources = parsed.get("sources", [])

                logger.info(f"[synthesize_node] ✓ 成功解析 JSON")
                logger.info(f"[synthesize_node] 提取的答案长度: {len(parsed_answer)} 字符")
                logger.info(f"[synthesize_node] 提取的 sources 数量: {len(parsed_sources)}")

                # 显示 sources 详情
                if parsed_sources:
                    logger.info(f"[synthesize_node] Sources 详情:")
                    for i, source in enumerate(parsed_sources[:5], 1):
                        if isinstance(source, dict):
                            logger.info(f"[synthesize_node]   [{i}] {source}")
                        else:
                            logger.info(f"[synthesize_node]   [{i}] {type(source)}: {source}")
            else:
                logger.warning(f"[synthesize_node] ⚠ 未找到 JSON 格式，使用原始文本")
                logger.warning(f"[synthesize_node] 原始响应: {response_text[:200]}...")
                parsed_answer = response_text

        except json.JSONDecodeError as e:
            logger.warning(f"[synthesize_node] ⚠ JSON 解析失败: {e}")
            logger.warning(f"[synthesize_node] 使用原始文本作为答案")
            parsed_answer = final_response.content
        except Exception as e:
            logger.error(f"[synthesize_node] ✗ 解析过程出错: {e}")
            logger.error(f"[synthesize_node] 异常详情: {str(e)}")
            parsed_answer = final_response.content

        # 后处理：检测会议总结类型的答案，清空不匹配的 sources
        if parsed_sources:
            parsed_sources = self._post_process_summary_sources(parsed_answer, parsed_sources)

        # 如果 LLM 没有返回 sources，尝试从工具结果中提取
        if not parsed_sources:
            logger.info(f"[synthesize_node] LLM 未返回 sources，从工具结果中提取...")
            parsed_sources = self._extract_sources_from_tool_results(state["messages"])
            logger.info(f"[synthesize_node] 从工具结果提取了 {len(parsed_sources)} 条 sources")
            if parsed_sources:
                for i, source in enumerate(parsed_sources, 1):
                    logger.info(f"[synthesize_node]   [{i}] start_time: {source.get('start_time')}")

        # 构建最终响应（使用解析后的纯文本答案）
        final_message = AIMessage(content=parsed_answer)

        result = {
            "messages": [final_message],
            "final_sources": parsed_sources  # 添加 sources 字段
        }

        logger.info("=" * 80)
        logger.info(f"[synthesize_node] 返回结果总结:")
        logger.info(f"[synthesize_node]   答案长度: {len(parsed_answer)} 字符")
        logger.info(f"[synthesize_node]   Sources 数量: {len(parsed_sources)}")
        logger.info(f"[synthesize_node]   答案预览: {parsed_answer[:150]}...")
        logger.info("=" * 80)

        return result

    def _post_process_summary_sources(self, answer: str, sources: list) -> list:
        """
        后处理：检测会议总结类型的答案，清空不匹配的 sources

        如果答案是会议总结类型（汇总性内容），应该返回空 sources，
        而不是引用特定转录时间点。

        Args:
            answer: LLM 生成的答案
            sources: LLM 返回的 sources

        Returns:
            处理后的 sources（如果检测到会议总结类型，返回空列表）
        """
        # 会议总结类型的关键词
        summary_keywords = [
            "会议总结显示",
            "根据会议总结",
            "会议概要",
            "会议达成共识",
            "会议形成的",
            "会议结论",
            "会议讨论结果",
            "从会议总结中"
        ]

        # 检查答案是否包含会议总结关键词
        is_summary_answer = any(keyword in answer for keyword in summary_keywords)

        if is_summary_answer and sources:
            logger.info(f"[synthesize_node] 检测到会议总结类型的答案，清空 sources")
            logger.info(f"[synthesize_node]   原始 sources 数量: {len(sources)}")
            logger.info(f"[synthesize_node]   答案预览: {answer[:100]}...")
            return []

        return sources

    def _extract_sources_from_tool_results(self, messages: list) -> list:
        """从工具结果中提取 sources（仅提取 start_time）"""
        import json
        import re
        sources = []

        for msg in messages:
            if isinstance(msg, ToolMessage):
                try:
                    result_data = json.loads(msg.content)

                    if isinstance(result_data, list):
                        for item in result_data:
                            # 优先提取 start_time
                            start_time = None

                            # 从 metadata 中获取 start_time
                            if "start_time" in item:
                                start_time = item["start_time"]

                            # 如果找到了时间，添加到 sources
                            if start_time is not None:
                                sources.append({
                                    "start_time": float(start_time)
                                })

                except (json.JSONDecodeError, TypeError):
                    pass

        # 去重并排序
        unique_sources = []
        seen = set()
        for s in sources:
            if s["start_time"] not in seen:
                seen.add(s["start_time"])
                unique_sources.append(s)

        # 按时间排序
        unique_sources.sort(key=lambda x: x["start_time"])

        return unique_sources[:5]  # 最多返回 5 个

    def _extract_user_query(self, messages: list) -> str:
        """从消息历史中提取最近的用户问题"""
        for msg in reversed(messages):
            if isinstance(msg, HumanMessage):
                return msg.content
        return ""

    def _extract_tool_results(self, messages: list) -> str:
        """从消息历史中提取工具结果并格式化为易读文本"""
        tool_results = []
        import json

        for msg in messages:
            if isinstance(msg, ToolMessage):
                try:
                    # 尝试解析 JSON（工具返回的是 JSON 字符串）
                    result_data = json.loads(msg.content)

                    # 根据结果类型格式化
                    if isinstance(result_data, list):
                        # 列表结果（检索结果）
                        formatted_items = []
                        for item in result_data[:10]:  # 最多显示 10 条（原 5 条）
                            if item.get("type") == "meeting_summary":
                                # 会议总结
                                content = item.get("content", "")
                                summary_type = item.get("summary_type", "unknown")
                                formatted_items.append(f"[会议总结({summary_type})] {content[:500]}...")
                            elif item.get("type") == "transcript":
                                # 转录记录（新格式）
                                content = item.get("content", "")
                                start_time = item.get("start_time", "N/A")
                                speaker = item.get("speaker", "N/A")
                                score = item.get("relevance_score", 0)
                                formatted_items.append(
                                    f"[转录] 时间:{start_time}s 演讲者:{speaker} 相关性:{score:.2f}\n内容: {content[:300]}..."
                                )
                            else:
                                # 兼容旧格式
                                content = item.get("content_summary", item.get("content", ""))
                                start_time = item.get("start_time", item.get("start_time_iso", "N/A"))
                                speaker = item.get("speaker", item.get("speaker_id", "N/A"))
                                score = item.get("relevance_score", 0)
                                formatted_items.append(
                                    f"[记录] 时间:{start_time} 演讲者:{speaker} 相关性:{score:.2f}\n内容: {content[:300]}..."
                                )
                        tool_results.append("\n".join(formatted_items))

                    elif isinstance(result_data, dict):
                        # 单个字典结果
                        if result_data.get("type") == "meeting_summary":
                            content = result_data.get("content", "")
                            tool_results.append(f"[会议总结] {content[:300]}...")
                        else:
                            tool_results.append(json.dumps(result_data, ensure_ascii=False, indent=2))
                    else:
                        # 其他情况，直接使用原始内容
                        tool_results.append(msg.content)

                except (json.JSONDecodeError, TypeError):
                    # 解析失败，使用原始内容
                    tool_results.append(msg.content)

        return "\n\n---\n\n".join(tool_results) if tool_results else "无检索结果"

    async def _run_tool(self, tool_call: dict, tool_args: dict) -> ToolMessage:
        """
        单个工具执行单元，包含错误处理

        Args:
            tool_call: 工具调用信息
            tool_args: 工具参数（已注入上下文）

        Returns:
            ToolMessage
        """
        try:
            tool_name = tool_call["name"]
            tool_fn = self.tool_map[tool_name]

            logger.info(f"  执行工具: {tool_name}")
            logger.info(f"  原始参数: {tool_args}")

            # 过滤参数：只传递工具方法接受的参数
            import inspect
            sig = inspect.signature(tool_fn)
            valid_params = set(sig.parameters.keys()) - {'self'}  # 排除 self

            # 过滤掉无效参数（如 LLM 生成的 page 参数）
            filtered_args = {k: v for k, v in tool_args.items() if k in valid_params}

            if filtered_args != tool_args:
                filtered = set(tool_args.keys()) - set(filtered_args.keys())
                logger.info(f"  过滤掉无效参数: {filtered}")

            logger.info(f"  实际传递参数: {filtered_args}")

            result = await tool_fn(**filtered_args)
            return ToolMessage(
                content=json.dumps(result, ensure_ascii=False),
                tool_call_id=tool_call["id"]
            )
        except Exception as e:
            logger.error(f"工具执行异常: {e}")
            # 返回错误给 LLM，让它决定是否修正参数重试
            return ToolMessage(
                content=json.dumps({"error": str(e)}, ensure_ascii=False),
                tool_call_id=tool_call["id"]
            )


def should_execute_chatbox(state: RetrievalGraphState) -> Literal["execute_tools", "synthesize"]:
    """Chatbox 路由逻辑：规划阶段"""
    last_message = state["messages"][-1]

    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        logger.info("--- [Chatbox 路由]: 执行工具 ---")
        return "execute_tools"
    else:
        logger.info("--- [Chatbox 路由]: 综合答案 ---")
        return "synthesize"


def should_continue_react(state: RetrievalGraphState) -> Literal["plan", "synthesize"]:
    """
    ReAct 循环判断：决定继续检索还是综合答案

    判断逻辑：
    1. 检查迭代次数（防止无限循环）
    2. 检查是否有工具调用
    3. 检查结果质量
    """
    logger.info(">>> [should_continue_react] 函数被调用")
    iteration_count = state.get("iteration_count", 0)
    max_iterations = state.get("max_iterations", 3)

    logger.info(f"--- [ReAct 判断] 第 {iteration_count} 轮，最大 {max_iterations} 轮 ---")

    # 检查是否达到最大迭代次数
    if iteration_count >= max_iterations:
        logger.info("--- [ReAct 路由]: 达到最大迭代次数，综合答案 ---")
        return "synthesize"

    # 检查上一轮是否有工具调用
    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        # 上一轮规划了工具调用，说明需要继续执行
        logger.info("--- [ReAct 路由]: 有工具待执行，继续规划 ---")
        return "plan"

    # 检查检索结果质量
    retrieved_docs = state.get("final_sources", [])

    if not retrieved_docs:
        logger.info("--- [ReAct 路由]: 未检索到结果，重新规划 ---")
        return "plan"

    # 计算平均相关性分数
    has_reranker_score = any("rerank_score" in doc for doc in retrieved_docs)

    if has_reranker_score:
        avg_score = sum(
            d.get("rerank_score", 0.5) for d in retrieved_docs
        ) / len(retrieved_docs)

        logger.info(f"--- [ReAct 路由]: 平均相关性 {avg_score:.2f} ---")

        # 如果平均相关性 >= 0.7，认为信息足够
        if avg_score >= 0.7:
            logger.info("--- [ReAct 路由]: 信息质量足够，综合答案 ---")
            return "synthesize"
        elif iteration_count >= 2 and avg_score >= 0.5:
            # 至少检索了 2 轮，且相关性还行，也综合
            logger.info("--- [ReAct 路由]: 已检索多轮，综合答案 ---")
            return "synthesize"
        else:
            logger.info("--- [ReAct 路由]: 信息质量不足，继续检索 ---")
            return "plan"
    else:
        # 没有 Reranker 分数，基于结果数量判断
        if len(retrieved_docs) >= 3:
            logger.info(f"--- [ReAct 路由]: 检索到 {len(retrieved_docs)} 条结果，综合答案 ---")
            return "synthesize"
        else:
            logger.info(f"--- [ReAct 路由]: 结果较少（{len(retrieved_docs)} 条），继续检索 ---")
            return "plan"


async def create_chatbox_agent(
    vector_store,
    llm,
    db_session=None,
    embedding_client=None,
    checkpoint_path: Optional[str] = None,
    enable_reranker: bool = True,
    max_iterations: int = 5
):
    """
    创建 Chatbox 智能问答 Agent 工作流

    使用完整的 ReAct 模式：Plan → Execute → Rerank → [判断] → Plan/Synthesize

    Args:
        vector_store: 向量数据库实例（ChromaDB）
        llm: LLM 实例（支持原生工具调用）
        db_session: 数据库会话（可选）
        embedding_client: Embedding 客户端（可选，用于异步向量检索）
        checkpoint_path: checkpoint 文件路径（可选，默认使用项目目录）
        enable_reranker: 是否启用 Reranker（默认 True）
        max_iterations: 最大 ReAct 迭代次数（默认 5）

    Returns:
        编译后的 LangGraph 应用
    """
    # 1. 设置 checkpoint 路径
    if checkpoint_path is None:
        checkpoint_dir = Path(settings.BASE_DIR) / "checkpoints"
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        checkpoint_path = str(checkpoint_dir / "chatbox.db")

    # 2. 创建异步 checkpointer
    import aiosqlite
    conn = await aiosqlite.connect(checkpoint_path)
    memory = AsyncSqliteSaver(conn)
    logger.info(f"[ChatboxGraph] 使用 checkpoint: {checkpoint_path}")

    # 3. 绑定工具到 LLM
    tools = [VectorSearchInput, KeywordSearchInput, GetMeetingSummaryInput, GetTranscriptsInput, GetSceneAnalysisInput, GetPPTContentInput]
    llm_with_tools = llm.bind_tools(tools)
    logger.info(f"[ChatboxGraph] 已绑定 {len(tools)} 个工具: {[t.__name__ for t in tools]}")

    # 4. 实例化工具执行器（传递 db_session 和 embedding_client）
    tools_executor = RetrievalTools(vector_store, db_session, embedding_client)

    # 5. 实例化节点（传递原始 LLM 用于 synthesize 节点，避免不必要的工具调用开销）
    nodes = ChatboxAgentNodes(
        llm_with_tools=llm_with_tools,
        llm_synthesize=llm,  # 使用不带工具的原始 LLM
        tools_executor=tools_executor,
        enable_reranker=enable_reranker
    )

    # 6. 定义图
    workflow = StateGraph(RetrievalGraphState)

    # 添加节点
    workflow.add_node("plan", nodes.plan_node)
    workflow.add_node("execute_tools", nodes.execute_node)

    # 添加 Reranker 节点（如果启用）
    if enable_reranker:
        workflow.add_node("rerank", nodes.rerank_node)
        logger.info("[ChatboxGraph] Reranker 节点已启用")

    workflow.add_node("synthesize", nodes.synthesize_node)

    # 7. 定义边（ReAct 循环）
    workflow.set_entry_point("plan")

    # plan → execute 或 synthesize（第一轮）
    workflow.add_conditional_edges(
        "plan",
        should_execute_chatbox,
        {
            "execute_tools": "execute_tools",
            "synthesize": "synthesize"
        }
    )

    # execute_tools → rerank（或直接 synthesize）
    if enable_reranker:
        workflow.add_edge("execute_tools", "rerank")
    else:
        # 没有 rerank，从 execute_tools 直接判断
        # 但 execute_tools 后没有生成 observation，所以需要补充
        # 这里我们简化：execute_tools → synthesize
        workflow.add_edge("execute_tools", "synthesize")
        logger.warning("[ChatboxGraph] 未启用 Reranker，跳过 ReAct 循环")

    # rerank → plan 或 synthesize（ReAct 判断）
    if enable_reranker:
        workflow.add_conditional_edges(
            "rerank",
            should_continue_react,
            {
                "plan": "plan",      # 继续下一轮
                "synthesize": "synthesize"  # 综合答案
            }
        )

    # synthesize → END
    workflow.add_edge("synthesize", END)

    # 8. 编译（注入 checkpointer）
    logger.info("[ChatboxGraph] 编译完整 ReAct Agent 图...")
    logger.info(f"[ChatboxGraph] 最大迭代次数: {max_iterations}")
    app = workflow.compile(checkpointer=memory)

    # 可选：保存可视化图
    try:
        image_data = app.get_graph().draw_mermaid_png()
        with open("chatbox_graph.png", "wb") as f:
            f.write(image_data)
        logger.info("[ChatboxGraph] 图可视化已保存到 chatbox_graph.png")
    except Exception as e:
        logger.warning(f"[ChatboxGraph] 无法保存图可视化: {e}")

    return app
