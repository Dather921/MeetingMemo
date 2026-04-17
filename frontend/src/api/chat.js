import { API_BASE_URL, API_ENDPOINTS } from './config.js'

/**
 * 对话检索（支持多轮对话）
 * @param {Object} params - 请求参数
 * @param {string} params.query - 用户问题
 * @param {string} [params.meeting_id] - 会议ID（可选，限定检索范围）
 * @param {string} [params.session_id] - 会话ID（可选，用于多轮对话）
 * @param {number} [params.top_k] - 返回结果数量（默认 5）
 * @returns {Promise} 对话响应数据
 */
export async function searchChat({ query, meeting_id, session_id, top_k = 5 }) {
  try {
    const response = await fetch(`${API_BASE_URL}${API_ENDPOINTS.CHAT_SEARCH}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        query,
        meeting_id,
        session_id,
        top_k
      })
    })

    if (response.ok) {
      const data = await response.json()
      return {
        success: true,
        query: data.query,
        answer: data.answer,
        sources: data.sources || []
      }
    } else {
      const errorData = await response.json().catch(() => ({}))
      console.error('对话检索失败:', response.status, errorData)
      return {
        success: false,
        error: errorData.detail || `请求失败: ${response.status}`,
        query: query
      }
    }
  } catch (error) {
    console.error('对话检索请求失败:', error)
    return {
      success: false,
      error: error.message || '网络请求失败',
      query: query
    }
  }
}

/**
 * 获取对话历史
 * @param {Object} params - 请求参数
 * @param {string} params.session_id - 会话ID
 * @param {number} [params.limit] - 返回消息数量（默认 20）
 * @returns {Promise} 对话历史数据
 */
export async function getChatHistory({ session_id, limit = 20 }) {
  try {
    const url = new URL(`${API_BASE_URL}${API_ENDPOINTS.CHAT_HISTORY}`)
    url.searchParams.append('session_id', session_id)
    if (limit) {
      url.searchParams.append('limit', limit.toString())
    }

    const response = await fetch(url.toString())

    if (response.ok) {
      const data = await response.json()
      return {
        success: true,
        session_id: data.session_id,
        total: data.total,
        history: data.history || []
      }
    } else {
      const errorData = await response.json().catch(() => ({}))
      console.error('获取对话历史失败:', response.status, errorData)
      return {
        success: false,
        error: errorData.detail || `请求失败: ${response.status}`
      }
    }
  } catch (error) {
    console.error('获取对话历史请求失败:', error)
    return {
      success: false,
      error: error.message || '网络请求失败'
    }
  }
}
