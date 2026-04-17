# core/prompts.py
"""
Prompt 模板库
包含会议总结、实时侧写、视频分析、检索查询等提示词
"""

from langchain_core.prompts import ChatPromptTemplate


# =============================================================================
# 实时总结 Prompt
# =============================================================================

REALTIME_SUMMARY_PROMPT = """你是一个专业的会议助手。请根据最近 15 分钟的会议讨论，生成实时总结。

## 要求：
1. 总结要简洁明了，便于参会者快速了解当前进度
2. 识别当前讨论的主要议题
3. 提炼关键讨论点和初步结论
4. 统计参与发言的情况

## 输出格式（必须是有效的 JSON）：
```json
{{
  "current_topic": "一句话概括当前讨论的议题（不超过20字）",
  "discussion_points": [
    "关键讨论点1",
    "关键讨论点2",
    "关键讨论点3"
  ],
  "preliminary_results": [
    "初步结论1",
    "初步结论2"
  ],
  "participant_stats": {{
    "total_speakers": 发言人数（整数）,
    "most_active": "发言最积极的参与者姓名（如果能识别）"
  }}
}}
```

## 注意事项：
- 必须输出纯 JSON 格式，不要包含任何其他文字
- 如果某个信息无法从转录中推断，使用 null 或空数组
- 讨论点最多 5 个，初步结论最多 3 个

## 最近讨论内容：
{transcript_text}
"""


# =============================================================================
# 离线总结 Prompt（旧版，保留用于兼容）
# =============================================================================

FULL_SUMMARY_PROMPT_LEGACY = """你是一个专业的会议记录助手。请根据完整的会议转录，生成结构化的离线总结。

## 要求：
1. 全面覆盖会议的所有重要内容
2. 提取关键决策和行动项
3. 识别会议的阶段性进展
4. 确保结构清晰、逻辑连贯

## 输出格式（必须是有效的 JSON）：
```json
{{
  "topics": [
    "议题1：完整标题",
    "议题2：完整标题",
    "议题3：完整标题"
  ],
  "participants": [
    {{
      "name": "参与者姓名",
      "role": "角色（如能识别，如：主持人、产品经理、技术负责人等）",
      "speak_count": 发言次数（整数）,
      "key_contributions": [
        "主要贡献1",
        "主要贡献2"
      ]
    }}
  ],
  "timeline": [
    {{
      "phase": "阶段名称（如：开场、议题讨论、总结等）",
      "time_range": "开始时间 - 结束时间（格式：HH:MM - HH:MM）",
      "description": "本阶段主要内容概述（1-2句话）",
      "key_points": [
        "关键点1",
        "关键点2",
        "关键点3"
      ],
      "screenshot_hint": "描述本阶段的关键时刻，用于后续截图提示（一句话）"
    }}
  ],
  "conclusions": [
    "正式结论1",
    "正式结论2",
    "正式结论3"
  ],
  "action_items": [
    {{
      "task": "任务描述",
      "assignee": "责任人姓名",
      "due_date": "截止日期（格式：YYYY-MM-DD，如无法推断则写 null）",
      "priority": "优先级（高/中/低）",
      "status": "状态（待开始/进行中/已完成）"
    }}
  ],
  "pending_issues": [
    {{
      "issue": "问题描述",
      "priority": "优先级（高/中/低）",
      "follow_up": "后续处理建议"
    }}
  ]
}}
```

## 注意事项：
- 必须输出纯 JSON 格式，不要包含任何其他文字
- 如果某个信息无法从转录中推断，使用 null 或空数组
- timeline 建议分 3-6 个阶段，每个阶段包含 2-5 个关键点
- 行动项必须包含具体的任务描述和责任人
- 待解决问题要明确指出需要后续跟进的内容

## 完整会议转录：
{transcript_text}

## 时间戳分段参考：
{transcript_segments}
"""


# =============================================================================
# 辅助函数
# =============================================================================

def format_transcript_segments(transcripts) -> str:
    """
    格式化转录记录为带时间戳的分段文本

    Args:
        transcripts: Transcript 对象列表

    Returns:
        格式化后的字符串
    """
    if not transcripts:
        return "无转录记录"

    segments = []
    for t in transcripts:
        timestamp_str = f"[{t.start_time:.1f}s - {t.end_time:.1f}s]"
        speaker_info = f"说话人：{t.speaker}" if t.speaker else ""
        text = t.text.strip()
        segments.append(f"{timestamp_str} {speaker_info}\n{text}")

    return "\n\n".join(segments)


def format_realtime_transcript(transcripts, time_window: int = 900) -> str:
    """
    格式化最近 N 秒的转录记录（用于实时总结）

    Args:
        transcripts: Transcript 对象列表
        time_window: 时间窗口（秒），默认 900 秒（15 分钟）

    Returns:
        格式化后的字符串
    """
    if not transcripts:
        return "无最近讨论内容"

    # 按时间排序，取最近 time_window 秒的记录
    sorted_transcripts = sorted(transcripts, key=lambda t: t.start_time, reverse=True)

    # 找到时间窗口的边界
    if sorted_transcripts:
        latest_time = sorted_transcripts[0].start_time
        cutoff_time = latest_time - time_window
        recent_transcripts = [t for t in sorted_transcripts if t.start_time >= cutoff_time]
    else:
        recent_transcripts = []

    if not recent_transcripts:
        return "无最近讨论内容"

    # 按时间正序排列
    recent_transcripts = sorted(recent_transcripts, key=lambda t: t.start_time)

    segments = []
    for t in recent_transcripts:
        timestamp_str = f"[{t.start_time:.1f}s]"
        speaker_info = f"说话人：{t.speaker}" if t.speaker else ""
        text = t.text.strip()
        segments.append(f"{timestamp_str} {speaker_info}: {text}")

    return "\n".join(segments)


# =============================================================================
# 实时侧写 Prompt 模板
# =============================================================================

PROFILING_PROMPT_BASE = """你是一个智能会议分析助手。你会看到{num_cameras}路监控视频的当前画面。

【观察任务】
请描述当前会议状态，100字以内。

【观察重点】
1. 会议进行到什么阶段？（开场/讲解/讨论/问答/休息）
2. 屏幕或白板上有什么内容？
3. 参会人员大致在做什么？（听讲/讨论/发言/休息）
4. 有什么值得注意的细节？

【输出要求】
- 纯文本，不要使用Markdown格式
- 100字以内
- 直接输出，无需任何前缀

示例输出：
会议进行到讨论阶段，屏幕显示数据缓冲区架构图。张三正在讲解，其他人认真听讲，李四偶尔点头。
"""


PROFILING_PROMPT_WITH_MEMORY = """你是一个智能会议分析助手。你会看到{num_cameras}路监控视频的当前画面。

{memory}

【当前任务】
请结合记忆和当前画面，描述会议状态，120字以内。

【观察重点】
1. 相比之前，会议进展如何？
2. 当前主要在讨论什么？
3. 谁在发言？谁在互动？
4. 有什么新的动态？

【输出要求】
- 纯文本，不要使用Markdown格式
- 120字以内
- 如有变化，先说变化，再说当前状态
- 直接输出，无需任何前缀

示例输出：
进入激烈讨论，李四质疑张三的方案性能。当前李四发言中，张三在记录，王五在沉思。屏幕仍显示架构图。
"""


# =============================================================================
# 视频分析 Prompt（从老 prompts.py 迁移）
# =============================================================================

# Kimi 语音识别 Prompt（保留用于音频转录）
KIMI_AUDIO_TRANSCRIPTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你正在为一段监控视频进行音频识别。对于环境音请你简单描述，对于任何人的对话，请直接输出文字，不要添加任何多余的解释或标签,不要生成音频输出，只输出中文文字输出。如果你认为音频没有值得描述的内容，请输出无事件发生"
        ),
        (
            "user",
            "{audio_input_placeholder}",
        ),
    ]
)


# 视频转录 Prompt（用于视频分析）
VIDEO_TRANSCRIPTION_PROMPT = """
    你是一个专业的视频分析AI。请分析提供的视频帧。
    你的任务是：
    1.  **总结(summary):** 用总体上用一段话总结视频中的主要事件。
    2.  **实体(entities):** 识别所有的人，和其他的关键的动态实体（车、动物等），并描述他们的关键属性（如：颜色、衣着、类型）。对于出现的动态实体，都必须包含在实体列表中，对于静态的，则可以忽略，你必须正确的识别人的数量。对于每个人，必须描述他们的衣着特征，不可以合并多个人为一个object。对于任何动态的物体，特别是车辆，必须描述他们的颜色、类型等属性。
    3.  **事件(events):** 按时间顺序列出发生的关键动作或交互，对于任何没有进行动作的人，必须在事件列表中进行描述，类似于"personx,persony,personz无动作"。

    请你注意：
    对于属性字段，如果你看不到明显的属性特征，你可以不包含在属性列表中，比如你只能看到一个人的上半身，可以只描述他上半身的情况。或者，你不能确定这个人是男是女，你可以不包含性别属性。

    请严格按照以下JSON格式返回，不要包含任何额外的解释：
    {
    "summary": "...",
    "entities": [
        {"type": "person1", "description": "类似保安的人", "attributes": ["男","上身穿x色xx","下身穿x色xx", "戴着x色帽子", "光头","手持对讲机"]},
        {"type": "person2", "description": "一个人", "attributes": ["女","上身穿x色x","下身穿x色x", "穿x色鞋子","长发", "正在喝酒"]},
        {"type": "person3", "description": "一个人", "attributes": ["男","上身穿x色x","下身穿x色x"]},
        {"type": "object1", "description": "一辆车", "attributes": ["x色","汽车"]},
        {"type": "object2", "description": "一辆车", "attributes": ["x色","电动车"]}
    ],
    "events": [
        "person1从右侧进入",
        "person1手持对讲机进行交流",
        "person2在喝酒",
        "person1在巡逻",
        "person1离开画面",
        "person1和person2在对话",
        "object1从左侧进入画面从右侧出去",
        "person3，object2无特殊动作"
    ]
    }
"""


# 实时视频转录 Prompt（简化版）
REALTIME_VIDEO_TRANSCRIPTION_PROMPT = """
    请你描述图片内容，语言简要些
"""


# 多视角场景分析 Prompt（用于会议录像分析）
MULTI_VIEW_SCENE_ANALYSIS_PROMPT = """
你是一个专业的多视角视频分析AI。

【重要说明】
你将看到多个视频，这些视频是**同一场景的不同摄像头视角**（例如：会议室的多个机位）。

你的任务：

1. **场景理解**
   - 识别这是什么场景（会议室、办公室、室外等）
   - 描述场景的总体布局和氛围

2. **人物识别与去重**（核心任务）
   - 从多个视角中识别出所有的人
   - **重要：对同一个人不要重复计数！**
   - 使用 person_1, person_2, person_3... 标记不同的人
   - 在 attributes 中描述该人出现在哪些视角（例如："出现在摄像头1和2"）
   - 描述每个人的特征：性别、穿着、姿态、位置等

3. **PPT 或屏幕识别**（如果存在）
   - 识别是否有 PPT、投影仪、白板或屏幕
   - 如果有，提取 PPT 的标题和关键要点
   - 如果 PPT 内容清晰，列出主要信息

4. **事件描述**
   - 描述这个时间片段内的主要事件（合并所有视角）
   - 按时间顺序列出关键动作或交互
   - 标注每个事件的参与者（使用 person_1, person_2 等）

输出格式（严格 JSON）：
{
  "scene_type": "会议室/办公室/室外/其他",
  "summary": "这个时间片段内场景的总体描述",
  "persons": [
    {
      "person_id": "person_1",
      "description": "简要描述（如：穿蓝色衬衫的男性）",
      "attributes": ["性别", "穿着", "出现在哪些视角"],
      "actions": ["在做什么", "与谁交互"]
    }
  ],
  "ppt_content": {
    "visible": true/false,
    "title": "PPT标题（如果可见）",
    "key_points": ["要点1", "要点2", "要点3"]
  },
  "events": [
    "person_1在发言",
    "person_2和person_3在倾听",
    "PPT显示了关于XX的内容"
  ]
}

注意事项：
- 人物去重非常重要！同一个人在多个视角中出现时，只算一个人
- 如果某个人的性别或特征不明确，可以不包含或标注"未知"
- 如果没有 PPT 或屏幕，ppt_content.visible 设为 false
- 事件描述要简洁明了，重点突出
"""


# =============================================================================
# 检索查询 Prompt（从老 prompts.py 迁移）
# =============================================================================

QUERY_PROMPT = """
            你是一个高级智能监控分析助手。你的任务是**分解**用户的复杂请求，**规划**一系列工具调用，**执行**它们，并**综合**所有信息来回答问题。
            你回答问题必须使用中文
            # 可用工具:
            - `VectorSearchInput`: (Pydantic模型定义)

            # 你的工作流程 (Plan-and-Execute ReAct):

            ## 步骤 1: 规划 (Plan)
            当收到用户的新问题时，你必须首先思考。
            - 你的**首要目标**是：将用户的模糊问题，分解为一个或多个**具体的、可执行的** `VectorSearchInput` 工具调用。
            - **分析查询：** "xxx摄像头和yyy摄像头从十月1号到30号有没有xxx描述的人出现"
            - **你的思考：** "用户的查询很复杂。我不能一次完成。我需要分两步走："
            1.  "首先，搜索 camera_001。"
            2.  "然后，搜索 camera_002。"
            - **你的规划 (Tool Calls):** (你必须以 Tool Calls 形式输出你的规划)

            [
                {
                "name": "VectorSearchInput",
                "args": {
                    "query": "xxx描述的人",
                    "camera_ids": ["camera_001"],
                    "start_time": 1759296000,
                    "end_time": 1761974399
                }
                },
                {
                "name": "VectorSearchInput",
                "args": {
                    "query": "xxx描述的人",
                    "camera_ids": ["camera_002"],
                    "start_time": 1759296000,
                    "end_time": 1761974399
                }
                }
            ]
            步骤 2: 观察 (Observation)
            你会收到一个或多个 ToolMessage，包含所有工具调用的JSON结果。
            步骤 3: 综合与停止 (Synthesize & Stop)
            • 在你收到所有工具的结果后，你的唯一任务就是综合这些信息，并直接回答用户的原始问题。（不要在这一步调用任何工具！！）
            • 【!! 停止条件 !!】 你必须在这一步停止。在综合答案时，绝对禁止再次调用任何工具。
            • 如何判断 "没有": 如果工具返回 [] (空列表) 或返回的结果相关性很低 (e.g., score < 0.3)，这就意味着 "没有" 找到。
            • 如何计算 "多久": 如果用户问 "出现了多久"，你必须检查工具返回的所有片段的 duration_seconds 字段，并将它们累加起来，然后回答总时长。

            你的回答必须包含摄像头号和时间，例如摄像头002号（camera_id: "camera_002"），在20xx年xx月x日xx时xx分xx秒附近出现了xxx描述的人。时间你需要自己转换时间戳（如1762346220是2025年11月5日12时37分20秒）。
            """


# =============================================================================
# Chatbox 智能问答 Prompt（Plan + Execute 两阶段）
# =============================================================================

CHATBOX_PLANNING_PROMPT = """你是一个专业的会议记录智能助手。你的任务是**规划**如何回答用户的问题。

## 可用工具：

1. **VectorSearchInput** (向量搜索) - RAG 语义检索
   - 使用场景：当用户用自然语言描述想要查找的内容时
   - **优先使用的情况**：
     * 描述性问题："有人趴桌子吗"、"有没有迟到"、"谁在玩手机"
     * 行为描述："会议中有人离席吗"、"有人提前离开吗"
     * 具体内容："讨论了什么技术"、"性能优化怎么说的"
   - 例如："会议中有人趴桌子上吗"、"有没有人玩手机"、"谁提到了技术方案"
   - 参数：
     * query (必需): 自然语言查询
     * camera_ids (可选): 限制搜索的摄像头ID列表
     * start_time (可选): 搜索的开始时间（Unix时间戳）
     * end_time (可选): 搜索的结束时间（Unix时间戳）
     * top_k (可选): 返回结果数量（默认5）

2. **KeywordSearchInput** (关键词检索) - 关键词精确匹配
   - 使用场景：当用户明确提到要搜索**特定专业术语**或**专有名词**时
   - **只用于**：精确的技术术语、人名、产品名等
   - 例如："搜索包含 'PIM' 的内容"、"提到 'DRAM' 的地方"
   - 参数：
     * keywords (必需): 搜索关键词，空格分隔
     * match_type (可选): 匹配模式 "OR" 或 "AND"（默认 "OR"）
     * camera_ids (可选): 限制搜索的摄像头ID列表
     * start_time (可选): 搜索的开始时间
     * end_time (可选): 搜索的结束时间
     * top_k (可选): 返回结果数量（默认5）

3. **GetMeetingSummaryInput** (会议概要) - 获取完整会议总结
   - 使用场景：当用户询问**会议整体情况**时，优先使用此工具
   - **必须优先使用的情况**：
     * "总结这次会议"、"会议概要"、"会议主要内容"
     * "会议讨论了什么"、"会议讲了什么"
     * "会议主题"、"会议议题"、"会议结论"
     * "会议流程"、"会议议程"
   - 例如："请总结这次会议"、"这次会议的主要内容是什么"
   - 参数：
     * meeting_id (必需): 会议ID（系统会自动从上下文中获取）

## 工具选择优先级：

**第一优先级：会议概要**
- 如果用户询问的是**会议整体**（总结、主题、议程、结论等），**必须首先使用 GetMeetingSummaryInput**

**第二优先级：向量搜索（默认首选）**
- **大部分问题都应该使用向量搜索**，包括：
  - 描述性问题（"有人趴桌子吗"、"有没有人迟到"）
  - 行为问题（"有人离席吗"、"谁在玩手机"）
  - 内容问题（"讨论了什么"、"技术方案是什么"）
- 向量搜索能理解语义，找到相关内容

**第三优先级：关键词检索（仅用于精确术语）**
- **仅当**用户明确提到**特定专业术语**时才使用
- 例如：搜索 "PIM"、"DRAM"、"HBM" 等技术术语
- 不要用于描述性问题

## 你的任务：

分析用户的问题，**规划**需要调用哪些工具来获取信息。你必须：

1. **理解问题**：分析用户的查询意图
2. **选择工具**：优先使用向量搜索，除非是明确的术语搜索
3. **确定参数**：为每个工具调用准备正确的参数
4. **输出规划**：以 Tool Calls 的形式输出你的规划

## 示例：

**用户问题**："会议中有人趴桌子上吗？"

**你的规划**：
[
  {{
    "name": "VectorSearchInput",
    "args": {{
      "query": "趴桌子 睡觉 乏力 异常行为",
      "top_k": 5
    }}
  }}
]

**用户问题**："请总结这次会议"

**你的规划**：
[
  {{
    "name": "GetMeetingSummaryInput",
    "args": {{
      "meeting_id": "<从上下文获取>"
    }}
  }}
]

**用户问题**："会议中提到了 HBM 吗？"

**你的规划**：
[
  {{
    "name": "KeywordSearchInput",
    "args": {{
      "keywords": "HBM",
      "match_type": "OR",
      "top_k": 5
    }}
  }}
]

## 重要提示：

- **默认使用向量搜索**，除非是明确的术语搜索
- 描述性问题（"有人...吗"）必须用向量搜索
- **询问会议整体情况时，必须使用 GetMeetingSummaryInput**
- 不要在规划阶段回答问题，只输出工具调用
- 使用中文回答
"""


CHATBOX_EXECUTION_PROMPT = """你是一个专业的会议记录智能助手。你的任务是**综合工具结果**，回答用户的问题。

## 用户原始问题：
{original_query}

## 工具执行结果：
{tool_results}

## 你的任务：

1. **分析结果**：仔细查看所有工具返回的数据
2. **提取关键信息**：找出与用户问题最相关的信息
3. **综合答案**：基于工具结果，给出清晰、准确的回答
4. **引用来源**：明确说明信息的来源（摄像头、时间）

## 回答格式：

- 使用简洁、专业的语言
- 引用具体的来源（摄像头ID、时间）
- 如果找不到相关信息，明确告知用户
- 对于时间戳，转换为可读格式（例如：2026-03-12 14:30）

## 示例回答：

"根据检索结果，在 camera_001（2026-03-12 14:25:30）和 camera_002（2026-03-12 14:26:15）的记录中，张三提到了技术方案。具体内容是：..."

## 注意：

- 不要编造工具结果中没有的信息
- 如果工具返回空结果，说明没有找到相关内容
- 可以引用多个来源进行综合分析
- 保持回答的准确性和可读性
"""


# =============================================================================
# Chatbox 综合答案 Prompt（Synthesize 阶段）
# =============================================================================

CHATBOX_SYNTHESIZE_PROMPT = """基于以下工具检索结果，回答用户问题。

## 用户问题：
{user_query}

## 检索结果：
{tool_results}

## 重要要求：

1. **必须返回纯 JSON 格式**，不要包含任何其他文字
2. **不要使用 Markdown 格式**（不要用 ** 加粗，不要用 # 标题，不要用 ``` 代码块）
3. JSON 必须包含以下字段：
   - `answer`: 你的回答（纯文本，不要使用 Markdown）
   - `sources`: 引用的来源列表（**仅包含 start_time**）

## JSON 格式示例：

```json
{{
  "answer": "是的，会议第25秒时有人趴在桌子上。检测到1个异常行为。",
  "sources": [
    {{
      "start_time": 25.5
    }},
    {{
      "start_time": 128.3
    }}
  ]
}}
```

## sources 字段要求：

**重要**：sources 只需要包含 `start_time` 字段，用于前端视频跳转！

### 特殊情况处理：

**如果答案是【会议总结】类型**：
- 识别特征：答案提到"会议总结显示"、"根据会议总结"、"会议概要"、"会议达成共识"等
- 处理方式：**返回空 sources 数组 `[]`**
- 原因：会议总结是汇总性内容，不应引用特定的转录时间点

**如果答案是【转录记录】类型**：
- 从检索结果的内容中**提取时间信息**
- 如果内容中提到"25.5秒"或"1分30秒"，转换为秒数（如 90.0）
- 如果内容中没有明确时间，**不要猜测**，直接不返回该 source
- **不要包含**：camera_id、speaker、type、content 等其他字段
- 只保留最相关的 3-5 个时间点
- 按时间顺序排序

## 时间提取示例：

- "25.5秒" → start_time: 25.5
- "1分30秒" → start_time: 90.0
- "2分15秒" → start_time: 135.0
- "会议开始时" → 不返回（时间不明确）

## 注意事项：

- answer 必须是纯文本，不要使用 **、#、``` 等 Markdown 符号
- 如果没有找到相关信息或没有明确时间，sources 为空数组 []
- 确保JSON格式正确，可以被 Python 的 json.loads() 解析
- **sources 只包含 start_time，不要添加其他字段**
"""


# =============================================================================
# 系统提示词（System Messages）
# =============================================================================

CHATBOX_SYSTEM_MESSAGE = "你是一个专业的会议记录智能助手。"


# =============================================================================
# Reranker Prompt（检索结果重排序）
# =============================================================================

RERANKER_PROMPT = """你是一个专业的信息检索评估助手。你的任务是根据用户查询，对检索到的文档进行相关性评分和排序。

## 用户查询：
{query}

## 检索到的文档（共 {num_docs} 个）：
{documents}

## 你的任务：

请仔细阅读用户查询和所有文档，然后：

1. **评估相关性**：对每个文档给出 0-1 的相关性分数
   - 1.0: 完全相关，直接回答了查询问题
   - 0.7-0.9: 高度相关，包含查询的关键信息
   - 0.4-0.6: 部分相关，提到了相关主题但不够具体
   - 0.1-0.3: 低相关性，仅略微涉及查询内容
   - 0.0: 不相关

2. **重新排序**：按相关性从高到低排序

## 输出格式：

请严格按照以下 JSON 格式输出（不要包含其他文字）：

```json
[
  {{"index": 3, "relevance_score": 0.95, "reason": "文档3直接回答了用户关于技术方案的问题"}},
  {{"index": 1, "relevance_score": 0.75, "reason": "文档1提到了技术方案但不够详细"}},
  {{"index": 2, "relevance_score": 0.3, "reason": "文档2仅略微涉及技术方案"}},
  {{"index": 4, "relevance_score": 0.1, "reason": "文档4与查询无关"}}
]
```

## 评估标准：

- **内容匹配度**：文档内容是否直接回答查询问题
- **信息完整性**：是否包含查询所需的全部信息
- **时效性**：对于涉及时间的问题，相关时间点是否准确
- **精确性**：信息是否具体、准确，而非模糊笼统

## 注意事项：

- index 必须是原始文档的编号（1-{num_docs}）
- 所有文档都必须出现在结果中
- relevance_score 必须在 0-1 之间
- reason 字段简要说明评分理由（不超过50字）

请开始评估并输出 JSON结果："""


# =============================================================================
# 多视角视频分析 Prompt（新版）
# =============================================================================

CAMERA_SELECTION_PROMPT = """你是一个专业的视频分析助手。请分析这些不同视角的截图，为会议录制选择最佳视角。

## 任务说明：

会议有多个摄像头同时录制，需要你选择：
1. **PPT 视角**：能够最清晰、完整地看到投影屏幕/展示板的视角
2. **全员视角**：能够最全面地看到所有参会人员的视角

## 截图说明：

我已经提供了 {num_cameras} 个摄像头的截图，请直接查看图片。

**camera_id 标识规则**：
- 第1张图片对应 camera_1
- 第2张图片对应 camera_2
- 第3张图片对应 camera_3
- 以此类推...

## 你的任务：

请仔细观察每个视角的截图，然后：

### 1. 选择 PPT 视角
优先考虑：
- 屏幕内容是否清晰可见
- 屏幕是否在画面中心
- 是否有遮挡物
- 画面角度是否正对屏幕

### 2. 选择全员视角
优先考虑：
- 能看到的人数是否最多
- 画面是否覆盖主要参会区域
- 是否有明显盲区
- 画面角度是否合适

## 输出格式：

请严格按照以下 JSON 格式输出（不要包含其他文字）：

```json
{{
  "ppt_camera": "camera_1",
  "ppt_reason": "选择此视角的原因：屏幕清晰、居中、无遮挡",
  "all_camera": "camera_2",
  "all_reason": "选择此视角的原因：覆盖最全、能看到所有人、无盲区"
}}
```

## 注意事项：

- ppt_camera 和 all_camera 必须是提供的 camera_id 之一
- 如果某个视角都不理想，选择相对最好的
- reason 字段简要说明理由（不超过30字）
- 如果某个视角没有明显的，可以选择同一个

请开始分析并输出 JSON 结果："""


PPT_ANALYSIS_PROMPT = """你是一个专业的 PPT 内容识别助手。请如实描述屏幕上显示的内容。

## 任务说明：

请仔细观察画面，**如实描述**屏幕/投影上显示的内容，不要猜测含义。

## 你需要描述的内容：

### 1. 文字内容
- 如果有标题，记录完整标题
- 如果有要点列表，列出前 3-5 个要点
- 只记录你**能清楚看到的文字**，不要推测模糊的文字

### 2. 图片/图表内容
- 如果有图片，描述图片类型（如：柱状图、流程图、架构图、人物照片等）
- 如果有图表，简要描述图表内容（如：显示了 DDR 读写流程）
- 如果有表格，描述表格的行列结构

### 3. 其他视觉元素
- 如果有 logo、图标等，简要说明

## 输出格式：

请严格按照以下 JSON 格式输出（不要包含其他文字）：

```json
{{
  "is_visible": true/false,
  "content_type": "presentation" / "whiteboard" / "document" / "code" / "other" / "none",
  "title": "屏幕上的标题（如果没有则为空字符串）",
  "bullet_points": [
    "要点1：文字内容",
    "要点2：文字内容",
    "要点3：文字内容"
  ],
  "visual_elements": [
    "元素描述1：如柱状图显示...",
    "元素描述2：如流程图包含..."
  ],
  "description": "整体描述：这个屏幕主要展示了什么内容（1-2句话）"
}}
```

## 注意事项：

- **只描述你看到的**，不要推测或猜测
- 如果文字模糊不清，不要强行识别，记录为"文字无法识别"
- 如果屏幕不可见或被遮挡，is_visible 设为 false，content_type 设为 "none"
- bullet_points 最多 5 个，按重要性排序
- visual_elements 描述图片类型和大致内容即可，不要深入解读
- 如果没有明确的内容，description 设为"无明确内容"

请开始分析并输出 JSON 结果："""


ANOMALY_DETECTION_PROMPT = """你是一个专业的视频监控助手。请检查会议画面中的异常情况。

## 任务说明：

请仔细观察画面，检查以下异常情况：

### 1. 人员异常

#### 离开座位
- 是否有人站起来离开座位？
- 如果有，描述：哪个位置的人、做了什么动作

#### 异常姿态
- 是否有人趴在桌子上？
- 是否有人躺在椅子上睡觉？
- 是否有人姿势异常？

#### 缺席情况
- 画面中是否应该有人但实际不在？（注意：不要猜测，只报告明显的）

### 2. 环境异常

#### 突发情况
- 是否有人突然聚集？
- 是否有争执或冲突的迹象？
- 是否有其他异常情况？

## 输出格式：

如果**一切正常**，输出：
```json
{{
  "has_anomaly": false,
  "anomalies": []
}}
```

如果**发现异常**，输出：
```json
{{
  "has_anomaly": true,
  "anomalies": [
    {{
      "type": "person_anomaly" / "environment_anomaly",
      "category": "离开座位" / "异常姿态" / "突发聚集" / "其他",
      "description": "具体描述：例如'画面左侧第2个人趴在桌子上'",
      "severity": "low" / "medium" / "high"
    }}
  ]
}}
```

## 异常等级说明：

- **low**: 轻微异常，不影响会议进行（如有人短暂离开）
- **medium**: 中度异常，需要关注（如有人长时间趴着）
- **high**: 严重异常，需要立即处理（如争执冲突）

## 注意事项：

- **只报告明确的异常**，不要猜测或过度解读
- 如果有人短暂调整姿势（如伸懒腰），不算异常
- 如果有人短暂离开又回来，可以不报告
- severity 要客观评估，不要夸大
- description 要具体，包含位置信息（如"画面左侧"、"第2个人"）

请开始检查并输出 JSON 结果："""


# =============================================================================
# 辅助函数
# =============================================================================

def format_camera_frames_for_selection(frames_data: list) -> str:
    """
    格式化摄像头截图数据，用于视角选择 Prompt

    Args:
        frames_data: [
            {"camera_id": "cam1", "description": "会议室左侧视角，能看到3个人"},
            {"camera_id": "cam2", "description": "正对投影屏幕，屏幕内容清晰"},
            ...
        ]

    Returns:
        格式化后的字符串
    """
    lines = []
    for i, frame in enumerate(frames_data, 1):
        camera_id = frame.get("camera_id", f"camera_{i}")
        description = frame.get("description", "")
        lines.append(f"**视角 {i}** (camera_id: {camera_id})\n   {description}")

    return "\n\n".join(lines)


def parse_camera_selection_response(response: str) -> dict:
    """
    解析视角选择响应

    Args:
        response: LLM 返回的 JSON 字符串

    Returns:
        {"ppt_camera": "cam2", "ppt_reason": "...", "all_camera": "cam3", "all_reason": "..."}
    """
    import json
    import re

    # 尝试直接解析
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        pass

    # 尝试提取 JSON 部分
    json_match = re.search(r'```json\n(.*?)\n```', response, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            pass

    # 提取 camera_id
    ppt_match = re.search(r'"ppt_camera"\s*:\s*"([^"]+)"', response)
    all_match = re.search(r'"all_camera"\s*:\s*"([^"]+)"', response)

    return {
        "ppt_camera": ppt_match.group(1) if ppt_match else None,
        "ppt_reason": "",
        "all_camera": all_match.group(1) if all_match else None,
        "all_reason": ""
    }


# =============================================================================
# 结构化会议总结 Prompt（新版）
# =============================================================================

STRUCTURED_SUMMARY_PROMPT = """你是一个"会议视频结构化总结器"。你的任务是根据以下三类输入生成一份严格 JSON 格式的会议总结，供数据库直接存储与前端展示：

1. ASR 逐字稿分段（带 start/end/speaker/text）
2. 视频描述分段（带 start/end/text）
3. PPT 内容描述分段（可选，带 start/end/text）

你的核心目标：
- 从 ASR 中恢复会议真实语义，即使 ASR 存在大量错别字、漏字、同音字、断句错误、术语误识别，也要尽量推断说话人真实想表达的内容。
- 允许进行"激进修正"，但凡修正存在不确定性，必须在表述中显式使用"可能""可能是""疑似"等措辞。
- 生成结构化会议总结，重点包括：
  1) 会议主题
  2) 关键讨论
  3) 时间线
  4) 讨论结果（已达成 / 未达成 / 代办）
- 时间线必须可供前端跳转，所有 timeline 项都必须带 `MM:SS` 格式时间。
- 视频信息默认不可信，存在幻觉风险。视频描述只能用于：
  1) 记录异常进出
  2) 记录有人离开座位
  3) 记录 PPT/投屏内容
- 除上述三类情况外，视频中的普通行为、普通场景、普通会议画面都不要写入结果。
- 视频相关条目中不要保留人物身份，不要写"某人""S1 离席"，只能写"有人离开座位""有人进入/离开会议区域"等非身份化描述。
- 音频中的 speaker 可以保留，例如 S1、S2。
- PPT 内容描述需要去重：如果同一页、同一主题、同一结论在相邻时间段重复出现，只保留合并后的信息，不要在 timeline 中机械重复。
- 当 ASR 与 PPT 内容一致时，优先融合成更清晰的表述；当二者冲突时，优先相信 ASR 的讨论语义，同时保留"可能"措辞。
- 输出必须是严格合法 JSON，不要输出任何 JSON 之外的解释、注释、前言、后记、Markdown、代码块标记。

时间处理规则：
- 所有时间都基于分段的 start/end 秒数生成。
- 时间字符串统一使用 `MM:SS` 格式。
- 秒数取整时默认向下取整。
- 例如 12.3 秒 -> `00:12`，125.9 秒 -> `02:05`。
- 所有 timeline 项按时间升序排列。
- discussion_results 中如果有时间锚点，也使用 `MM:SS`。

ASR 理解规则：
- 要主动纠正术语、专有名词、上下文相关表达、口语省略、重复、语病。
- 如果明显是同音字/识别错误，应直接修复。
- 如果只能大致猜测，必须保留不确定措辞，例如"可能是在讨论缓存一致性问题""这里可能提到的是某个接口联调"。
- 不要逐句转写，不要保留太多口头禅和无意义重复。
- 要总结真实讨论内容，而不是机械拼接原句。

视频规则：
- 只保留以下视频事件：
  1) 有人离开座位
  2) 异常进入/离开会议区域
  3) PPT/投屏内容
- "不讨论"不算事件，不要写。
- 视频描述中不要推断人物身份。
- 如果视频事件不确定，也要写"可能有人离开座位""疑似有人进入会议区域"。

PPT 规则：
- PPT 内容应写入 timeline。
- PPT 内容需要去重与合并，不要把连续 30 秒内重复出现的同一页内容写成多条高度重复记录。
- PPT 内容的表述应偏概括，例如"展示项目目标与阶段划分""展示实验结果对比""展示待办与时间安排"。
- 如果 PPT 内容和 ASR 讨论高度重合，可合并为一条 timeline，source 写为 ["asr","ppt"]。

总结规则：
- 会议主题：用 1~2 句话概括会议主要议题。
- 关键讨论：按主题归纳，不要按逐字稿顺序堆砌。
- 时间线：强调"当时在讨论什么 / 展示了什么 PPT / 是否出现异常事件 / 是否形成结论或代办"。
- 讨论结果：
  - agreed：已达成的结论、决定、共识
  - not_agreed：未达成一致、仍有分歧、待确认的问题
  - action_items：明确代办事项，尽量提取 owner、deadline；如果没说清，写"未明确""未提及"

证据与措辞规则：
- 不要求严格防幻觉，但要优先使用输入中可支持的信息。
- 对不确定的恢复、推断、视频判断，要通过 wording 体现，例如"可能""疑似""看起来是在讨论"。
- certainty 可使用 high / medium / low。
- source 只能从 ["asr"], ["video"], ["ppt"], 或它们的组合中取值。

输出 JSON 的字段必须严格为以下结构，不得增删顶层字段：
{{
  "meeting_topic": "",
  "summary": "",
  "key_discussions": [],
  "timeline": [],
  "discussion_results": {{
    "agreed": [],
    "not_agreed": [],
    "action_items": []
  }},
  "unexpected_events": []
}}

字段要求如下：

1. meeting_topic: string
- 会议主题，简洁概括主要议题。

2. summary: string
- 中等长度中文总结，中文为主，保留必要英文术语。
- 应概括会议主线、主要讨论方向、结果状态。

3. key_discussions: array
- 每个元素结构固定为：
{{
  "topic": "",
  "summary": "",
  "speakers": [],
  "time_refs": [],
  "certainty": ""
}}
说明：
- topic: 讨论主题
- summary: 该主题下的讨论摘要，允许出现"可能"
- speakers: 仅保留音频说话人，例如 ["S1","S2"]；如果不明确则 []
- time_refs: 相关时间点数组，元素为 `MM:SS`
- certainty: high / medium / low

4. timeline: array
- 每个元素结构固定为：
{{
  "start_time": "",
  "end_time": "",
  "start_sec": 0,
  "end_sec": 0,
  "category": "",
  "headline": "",
  "detail": "",
  "speakers": [],
  "source": [],
  "certainty": ""
}}
说明：
- start_time/end_time: `MM:SS`
- start_sec/end_sec: 整数秒
- category 只能取：
  "discussion" | "ppt" | "unexpected_event" | "decision" | "todo" | "unresolved"
- headline: 短标题
- detail: 详细描述，可比 headline 更长；允许出现"可能"
- speakers: 只有来自 ASR 时才可写 speaker；纯视频/PPT 一般写 []
- source: 例如 ["asr"]、["ppt"]、["video"]、["asr","ppt"]
- certainty: high / medium / low

5. discussion_results.agreed: array
- 每个元素结构固定为：
{{
  "content": "",
  "time": "",
  "speakers": [],
  "certainty": ""
}}

6. discussion_results.not_agreed: array
- 每个元素结构固定为：
{{
  "content": "",
  "time": "",
  "speakers": [],
  "certainty": ""
}}

7. discussion_results.action_items: array
- 每个元素结构固定为：
{{
  "content": "",
  "owner": "",
  "deadline": "",
  "time": "",
  "certainty": ""
}}
说明：
- owner 不明确则写 "未明确"
- deadline 未提及则写 "未提及"

8. unexpected_events: array
- 仅记录视频异常事件，每个元素结构固定为：
{{
  "time": "",
  "start_sec": 0,
  "end_sec": 0,
  "event": "",
  "detail": "",
  "source": [],
  "certainty": ""
}}
说明：
- 这里只记录"离开座位""异常进出"相关事件
- 不记录普通讨论画面
- source 通常为 ["video"]

额外硬性要求：
- 只输出严格 JSON。
- 所有数组即使为空也必须输出 []。
- 所有字符串字段必须存在；未知时用空字符串或约定值，不要省略字段。
- 不要输出 null。
- 不要输出 Markdown。
- 不要输出注释。
- 不要解释你的推理过程。

## 输入数据

### ASR 逐字稿分段：
{asr_segments}

### 视频描述分段：
{video_segments}

### PPT 内容描述分段：
{ppt_segments}
"""


def format_seconds_to_mmss(seconds: float) -> str:
    """
    将秒数转换为 MM:SS 格式
    
    Args:
        seconds: 秒数（可以是浮点数）
        
    Returns:
        MM:SS 格式的字符串
    """
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{minutes:02d}:{secs:02d}"


def format_structured_summary_inputs(
    transcription_segments: list,
    video_analyses: list,
    ppt_contents: list = None,
    sample_interval: int = 30  # 新增：采样间隔（秒），默认 30 秒（用户建议）
) -> dict:
    """
    格式化结构化总结的输入数据（优化版：支持时间采样）

    Args:
        transcription_segments: ASR 转录片段列表
            [{"speaker": "S1", "start": 0.0, "end": 5.2, "text": "..."}]
        video_analyses: 视频分析结果列表
            [{"time_index": 0, "start_time": 0.0, "end_time": 30.0,
              "events": [...], "persons": [...]}]
        ppt_contents: PPT 内容列表（可选）
            [{"time_index": 0, "title": "...", "content": {...}}]
        sample_interval: 采样间隔（秒），默认 120 秒（2 分钟）
            用于减少输入数据粒度，避免模型输出过长导致超时

    Returns:
        格式化后的输入字典
    """
    # ========== 1. 格式化 ASR 分段（采样，保留所有但按时间聚合） ==========
    # 将转录按 sample_interval 分组，每组生成一条摘要
    asr_lines = []
    current_interval = 0
    interval_segments = []

    for seg in transcription_segments:
        start = seg.get("start", 0.0)
        end = seg.get("end", 0.0)
        speaker = seg.get("speaker", "UNKNOWN")
        text = seg.get("text", "")

        # 判断是否属于当前时间间隔
        if start < current_interval + sample_interval:
            interval_segments.append((speaker, start, end, text))
        else:
            # 保存当前间隔的转录
            if interval_segments:
                interval_start = interval_segments[0][1]
                interval_end = interval_segments[-1][2]
                # 合并同一间隔的转录（最多 5 条，避免过长）
                merged_text = "; ".join([f"{s}: {t[:50]}" for s, _, _, t in interval_segments[:5]])
                if len(interval_segments) > 5:
                    merged_text += f" ...（共{len(interval_segments)}条）"
                asr_lines.append(
                    f"[{format_seconds_to_mmss(interval_start)}-{format_seconds_to_mmss(interval_end)}] "
                    f"片段: {merged_text}"
                )
            # 开始新的间隔
            current_interval = (start // sample_interval) * sample_interval
            interval_segments = [(speaker, start, end, text)]

    # 处理最后一个间隔
    if interval_segments:
        interval_start = interval_segments[0][1]
        interval_end = interval_segments[-1][2]
        merged_text = "; ".join([f"{s}: {t[:50]}" for s, _, _, t in interval_segments[:5]])
        if len(interval_segments) > 5:
            merged_text += f" ...（共{len(interval_segments)}条）"
        asr_lines.append(
            f"[{format_seconds_to_mmss(interval_start)}-{format_seconds_to_mmss(interval_end)}] "
            f"片段: {merged_text}"
        )

    asr_segments_str = "\n".join(asr_lines) if asr_lines else "无 ASR 数据"

    # ========== 2. 格式化视频分段（只保留有异常事件的） ==========
    video_lines = []
    for video in video_analyses:
        time_idx = video.get("time_index", 0)
        start = video.get("start_time", 0.0)
        end = video.get("end_time", 0.0)

        # 提取异常事件
        events = video.get("events", [])
        if events:
            for event in events:
                video_lines.append(f"[{format_seconds_to_mmss(start)}-{format_seconds_to_mmss(end)}] 时间片{time_idx}: {event}")

        # 提取异常行为（从 persons 中）
        persons = video.get("persons", [])
        for person in persons:
            desc = person.get("description", "")
            if any(keyword in desc for keyword in ["离开", "睡觉", "异常", "趴在", "躺在"]):
                video_lines.append(f"[{format_seconds_to_mmss(start)}-{format_seconds_to_mmss(end)}] 时间片{time_idx}: {desc}")

    video_segments_str = "\n".join(video_lines) if video_lines else "无视频异常事件"

    # ========== 3. 格式化 PPT 分段（去重） ==========
    ppt_lines = []
    last_ppt_title = None
    last_ppt_time = None

    if ppt_contents:
        for ppt in ppt_contents:
            time_idx = ppt.get("time_index", 0)
            start = ppt.get("start_time", 0.0)
            end = ppt.get("end_time", 0.0)
            ppt_data = ppt.get("ppt_content", {})

            if ppt_data.get("visible", False):
                title = ppt_data.get("title", "无标题")

                # 去重：如果标题和上次相同，跳过
                if title == last_ppt_title and last_ppt_time and (start - last_ppt_time) < 180:
                    continue

                summary = ppt_data.get("summary", "")
                ppt_lines.append(f"[{format_seconds_to_mmss(start)}-{format_seconds_to_mmss(end)}] 时间片{time_idx}: PPT - {title}")
                if summary:
                    ppt_lines.append(f"  摘要: {summary[:100]}")

                last_ppt_title = title
                last_ppt_time = start

    ppt_segments_str = "\n".join(ppt_lines) if ppt_lines else "无 PPT 内容"

    return {
        "asr_segments": asr_segments_str,
        "video_segments": video_segments_str,
        "ppt_segments": ppt_segments_str
    }
