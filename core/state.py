# core/state.py
"""
核心状态定义
区分 Ephemeral State（GraphState - 运行时）和 Persistent State（数据库 - 持久化）
"""
from typing import TypedDict, List, Dict, Any, Optional, Annotated
from datetime import datetime
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

# =============================================================================
# 1. Ephemeral State（GraphState）- LangGraph 运行时状态
# =============================================================================

class BaseGraphState(TypedDict):
    """基础图状态，所有 GraphState 的父类"""
    # 任务追踪
    task_id: str
    created_at: str


# -----------------------------------------------------------------------------
# 会议相关状态
# -----------------------------------------------------------------------------

class MeetingGraphState(BaseGraphState):
    """
    会议处理流程的运行时状态
    用于实时分析和离线归档
    """
    # 输入
    meeting_id: str
    camera_ids: List[str]
    video_paths: Dict[str, str]  # {camera_id: video_path}

    # 实时分析结果（ephemeral）
    current_transcripts: List[Dict[str, Any]]  # 当前批次的转录文本
    current_visual_summaries: List[Dict[str, Any]]  # 当前批次的视觉摘要
    current_participants: List[Dict[str, Any]]  # 当前检测到的参会人

    # 离线归档结果
    archived_transcripts: List[Dict[str, Any]]  # 已归档的转录
    archived_summaries: List[Dict[str, Any]]  # 已归档的总结
    topics: List[Dict[str, Any]]  # 讨论主题
    timeline_events: List[Dict[str, Any]]  # 时间线事件

    # 控制流
    status: str  # 'processing' | 'completed' | 'failed'
    error_message: Optional[str]

    # 中间产物
    current_segment_start: float  # 当前处理的片段开始时间
    current_segment_end: float  # 当前处理的片段结束时间


# -----------------------------------------------------------------------------
# 检索相关状态
# -----------------------------------------------------------------------------

class RetrievalGraphState(BaseGraphState):
    """
    RAG 检索流程的运行时状态
    用于 Chatbox 问答
    """
    # 对话历史（使用 add_messages reducer，自动合并消息）
    messages: Annotated[List[BaseMessage], add_messages]

    # 检索结果
    retrieved_docs: List[Dict[str, Any]]  # 检索到的文档
    final_sources: List[Dict[str, Any]]  # 最终返回给用户的源

    # 检索参数（从对话中提取）
    query: str  # 原始查询
    meeting_id: Optional[str]  # 会议ID（用于限定检索范围）
    camera_ids: Optional[List[str]]  # 过滤的摄像头
    start_time: Optional[float]  # 开始时间戳
    end_time: Optional[float]  # 结束时间戳
    top_k: int  # 返回结果数量

    # 中间状态
    search_type: str  # 'semantic' | 'keyword' | 'hybrid'
    reranked: bool  # 是否经过重排序

    # ReAct 循环控制
    iteration_count: int  # 当前迭代次数
    max_iterations: int  # 最大迭代次数（默认 3）
    observation_summary: str  # 上一轮的观察摘要


# -----------------------------------------------------------------------------
# 视频分析状态
# -----------------------------------------------------------------------------

class VideoAnalysisGraphState(BaseGraphState):
    """
    视频片段分析的运行时状态
    用于离线分析单个视频片段
    """
    # 输入
    video_path: str
    camera_id: str
    meeting_id: str
    start_time: float
    end_time: float
    task_type: str  # 'transcription' | 'visual_analysis' | 'full_analysis'

    # 媒体分离
    audio_path: Optional[str]
    video_only_path: Optional[str]

    # 音频分析
    transcription: Optional[str]  # 转录文本
    speaker_changes: List[Dict[str, Any]]  # 说话人切换点

    # 视觉分析
    visual_summary: Optional[str]  # 视觉摘要
    face_info: List[Dict[str, Any]]  # 人脸信息
    scene_info: List[Dict[str, Any]]  # 场景信息

    # 融合结果
    final_summary: Optional[str]
    participant_descriptions: List[Dict[str, Any]]

    # 向量化（用于 ChromaDB）
    embedding_text: Optional[str]  # 用于生成嵌入的文本
    metadata: Optional[Dict[str, Any]]  # 用于存储的元数据


# -----------------------------------------------------------------------------
# 实时侧写状态
# -----------------------------------------------------------------------------

class ProfilingGraphState(BaseGraphState):
    """
    实时侧写流程的运行时状态
    用于生成参会人描述和会议状态
    """
    # 输入
    meeting_id: str
    camera_id: str
    video_frame_path: str
    timestamp: float

    # 视觉分析
    frame_description: Optional[str]  # 帧描述
    detected_faces: List[Dict[str, Any]]  # 检测到的人脸
    participant_descriptions: List[Dict[str, Any]]  # 参会人描述

    # 会议状态
    meeting_status: Optional[str]  # 'active' | 'pause' | 'discussion'
    current_topic: Optional[str]  # 当前讨论主题

    # 输出
    final_description: Optional[str]  # 最终描述


# =============================================================================
# 2. Persistent State（数据库模型）- 持久化状态
# =============================================================================
# 注意：这些状态对应数据库表结构，定义在 models/meeting.py 中
# 这里只做注释说明，不在运行时使用
#
# 持久化状态包括：
# - Meeting（会议）
# - Participant（参会人员）
# - Transcript（转录文本）
# - VideoSegment（视频片段）
# - Topic（讨论主题）
# - TimelineEvent（时间线事件）
# - Summary（总结）
# - SyncQueue（同步队列）
#
# 详细字段定义见 models/meeting.py
# =============================================================================


# =============================================================================
# 3. State 转换工具
# =============================================================================

def graph_state_to_persistent(
    graph_state: MeetingGraphState,
    state_type: str
) -> Dict[str, Any]:
    """
    将 GraphState 转换为持久化数据

    Args:
        graph_state: 运行时状态
        state_type: 要转换的数据类型 ('transcript' | 'video_segment' | 'topic')

    Returns:
        持久化数据的字典
    """
    if state_type == 'transcript':
        return {
            'meeting_id': graph_state['meeting_id'],
            'text': graph_state.get('current_transcripts', [{}])[0].get('text', ''),
            'start_time': graph_state.get('current_segment_start', 0),
            'end_time': graph_state.get('current_segment_end', 0),
        }
    elif state_type == 'video_segment':
        return {
            'meeting_id': graph_state['meeting_id'],
            'camera_id': graph_state.get('camera_ids', [''])[0],
            'file_path': graph_state.get('video_paths', {}).get(graph_state.get('camera_ids', [''])[0], ''),
            'start_time': graph_state.get('current_segment_start', 0),
            'duration': graph_state.get('current_segment_end', 0) - graph_state.get('current_segment_start', 0),
        }
    else:
        raise ValueError(f"未知的状态类型: {state_type}")


def create_initial_meeting_state(
    meeting_id: str,
    camera_ids: List[str],
    video_paths: Dict[str, str]
) -> MeetingGraphState:
    """
    创建初始会议状态

    Args:
        meeting_id: 会议 ID
        camera_ids: 摄像头 ID 列表
        video_paths: 视频路径字典

    Returns:
        初始化的 MeetingGraphState
    """
    return {
        'task_id': f"meeting_{meeting_id}",
        'created_at': datetime.now().isoformat(),
        'meeting_id': meeting_id,
        'camera_ids': camera_ids,
        'video_paths': video_paths,
        'current_transcripts': [],
        'current_visual_summaries': [],
        'current_participants': [],
        'archived_transcripts': [],
        'archived_summaries': [],
        'topics': [],
        'timeline_events': [],
        'status': 'processing',
        'error_message': None,
        'current_segment_start': 0.0,
        'current_segment_end': 0.0,
    }


def create_initial_retrieval_state(
    query: str,
    meeting_id: Optional[str] = None,
    max_iterations: int = 3
) -> RetrievalGraphState:
    """
    创建初始检索状态

    Args:
        query: 用户查询
        meeting_id: 会议ID（可选，用于限定检索范围）
        max_iterations: 最大迭代次数

    Returns:
        初始化的 RetrievalGraphState
    """
    return {
        'task_id': f"retrieval_{datetime.now().timestamp()}",
        'created_at': datetime.now().isoformat(),
        'messages': [],  # 初始为空，add_messages 会自动处理
        'retrieved_docs': [],
        'final_sources': [],
        'query': query,
        'meeting_id': meeting_id,  # 添加 meeting_id
        'camera_ids': None,
        'start_time': None,
        'end_time': None,
        'top_k': 5,
        'search_type': 'semantic',
        'reranked': False,
        'iteration_count': 0,
        'max_iterations': max_iterations,
        'observation_summary': '',
    }
