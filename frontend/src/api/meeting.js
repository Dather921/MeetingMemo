import { API_BASE_URL, API_TIMEOUT, API_ENDPOINTS } from './config.js'

/**
 * 获取会议列表
 * @returns {Promise} 会议列表数据
 */
export async function fetchMeetings() {
  try {
    const response = await fetch(`${API_BASE_URL}/api/meeting/`)

    if (response.ok) {
      const data = await response.json()

      // 转换数据格式以匹配前端组件需求
      const meetings = data.meetings || []

      return meetings.map(meeting => ({
        id: meeting.meeting_id,
        title: meeting.title,
        topic: meeting.description || '',
        status: mapStatus(meeting.status),
        startTime: meeting.start_time,
        duration: formatDurationText(meeting.duration_seconds),
        durationSeconds: meeting.duration_seconds,
        participants: meeting.participants_count || 0,
        cameras: meeting.cameras_count || 0,
        summary: meeting.description || '',
        tags: generateTags(meeting.title, meeting.description)
      }))
    }

    console.log('API调用失败，返回空数组')
    return []
  } catch (error) {
    console.error('获取会议列表失败:', error)
    return []
  }
}

/**
 * 映射状态值
 * @param {string} status - API 返回的状态
 * @returns {string} 前端使用的状态值
 */
function mapStatus(status) {
  const statusMap = {
    'completed': 'completed',
    'in_progress': 'in-progress',
    'archived': 'archived',
    'pending': 'in-progress',
    'active': 'in-progress',
    'live': 'in-progress',
    'processing': 'in-progress'
  }
  return statusMap[status] || 'completed'
}

/**
 * 格式化时长文本
 * @param {number} seconds - 秒数
 * @returns {string} 格式化后的时长文本
 */
function formatDurationText(seconds) {
  if (!seconds) return '0分钟'

  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)

  if (hours > 0) {
    return `${hours}小时${minutes}分`
  } else {
    return `${minutes}分钟`
  }
}

/**
 * 生成标签
 * @param {string} title - 会议标题
 * @param {string} description - 会议描述
 * @returns {Array} 标签数组
 */
function generateTags(title, description) {
  const tags = []

  // 根据标题和描述生成简单标签
  const text = (title + ' ' + (description || '')).toLowerCase()

  if (text.includes('pm') || text.includes('产品')) tags.push('产品')
  if (text.includes('技术') || text.includes('开发')) tags.push('技术')
  if (text.includes('需求') || text.includes('讨论')) tags.push('讨论')
  if (text.includes('设计')) tags.push('设计')
  if (text.includes('测试')) tags.push('测试')
  if (text.includes('review') || text.includes('评审')) tags.push('评审')

  return tags.length > 0 ? tags : ['会议']
}

/**
 * 获取会议转录文本
 * @param {string} meetingId - 会议ID
 * @returns {Promise} 转录文本数据
 */
export async function fetchTranscripts(meetingId) {
  try {
    const response = await fetch(`${API_BASE_URL}/api/meeting/${meetingId}/transcripts`)

    if (response.ok) {
      const data = await response.json()
      return data // 直接返回数组
    }

    console.log('获取转录文本失败，返回空数组')
    return []
  } catch (error) {
    console.error('获取转录文本失败:', error)
    return []
  }
}

/**
 * 获取单个会议详情
 * @param {string} meetingId - 会议ID
 * @returns {Promise} 会议详情数据
 */
export async function fetchMeetingDetail(meetingId) {
  try {
    const response = await fetch(`${API_BASE_URL}/api/meeting/${meetingId}`)

    if (response.ok) {
      const data = await response.json()
      return data
    }

    console.log('获取会议详情失败')
    return null
  } catch (error) {
    console.error('获取会议详情失败:', error)
    return null
  }
}

/**
 * 获取会议回看元数据
 * @param {string} meetingId - 会议ID
 * @returns {Promise} 会议元数据
 */
export async function fetchPlaybackMetadata(meetingId) {
  try {
    const response = await fetch(`${API_BASE_URL}/api/meeting/${meetingId}/playback`)

    if (response.ok) {
      const data = await response.json()
      return data
    }

    console.log('获取回看元数据失败')
    return null
  } catch (error) {
    console.error('获取回看元数据失败:', error)
    return null
  }
}

/**
 * 获取会议总结
 * @param {string} meetingId - 会议ID
 * @returns {Promise} 会议总结数据
 */
export async function fetchMeetingSummary(meetingId) {
  try {
    const response = await fetch(`${API_BASE_URL}/api/meeting/${meetingId}/summary`)

    if (response.ok) {
      const data = await response.json()
      return data
    }

    console.log('获取会议总结失败')
    return null
  } catch (error) {
    console.error('获取会议总结失败:', error)
    return null
  }
}

/**
 * 获取会议视频流
 * @param {string} meetingId - 会议ID
 * @returns {Promise} 视频流数据
 */
export async function fetchMeetingVideos(meetingId) {
  try {
    const response = await fetch(`${API_BASE_URL}/api/meeting/${meetingId}/videos`)

    if (response.ok) {
      const data = await response.json()
      return data
    }

    console.log('获取视频流失败')
    return []
  } catch (error) {
    console.error('获取视频流失败:', error)
    return []
  }
}
