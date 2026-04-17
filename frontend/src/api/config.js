/**
 * API 配置文件
 * 集中管理所有 API 相关的全局配置
 */

// 环境判断
const isDevelopment = import.meta.env.DEV
const isProduction = import.meta.env.PROD

// API 基础 URL
// 开发环境：使用空字符串，通过 Vite 代理转发到 localhost:8000
// 生产环境：需要修改为实际的 API 服务器地址
export const API_BASE_URL = isDevelopment
  ? ''  // 开发环境使用 Vite 代理
  : 'http://localhost:8000'  // 生产环境需要修改为实际地址

// API 超时配置（单位：毫秒）
export const API_TIMEOUT = {
  DEFAULT: 30000,      // 默认 30 秒
  UPLOAD: 120000,      // 上传 120 秒
  VIDEO: 60000,        // 视频 60 秒
  STREAM: 300000       // 流式传输 300 秒（5分钟）
}

// API 重试配置
export const API_RETRY = {
  MAX_RETRIES: 3,           // 最大重试次数
  RETRY_DELAY: 1000,        // 重试延迟（毫秒）
  RETRY_STATUS_CODES: [408, 429, 500, 502, 503, 504]  // 需要重试的状态码
}

// API 端点路径（方便统一管理）
export const API_ENDPOINTS = {
  // 会议相关
  MEETINGS: '/api/meeting/',
  MEETING_DETAIL: (id) => `/api/meeting/${id}`,
  MEETING_SUMMARY: (id) => `/api/meeting/${id}/summary`,
  MEETING_VIDEOS: (id) => `/api/meeting/${id}/videos`,
  MEETING_TRANSCRIPTS: (id) => `/api/meeting/${id}/transcripts`,
  MEETING_TIMELINE: (id) => `/api/meeting/${id}/timeline`,
  MEETING_PLAYBACK: (id) => `/api/meeting/${id}/playback`,

  // 视频相关
  VIDEO_HLS_STREAM: (meetingId, cameraId) =>
    `/videos/recordings/${meetingId}/hls/${cameraId}/stream.m3u8`,

  // 聊天相关
  CHAT_SEARCH: '/api/chat/search',
  CHAT_HISTORY: '/api/chat/history'
}

// WebSocket 配置
export const WS_CONFIG = {
  // WebSocket 基础 URL
  BASE_URL: isDevelopment
    ? 'ws://localhost:8000'
    : 'ws://localhost:8000',  // 生产环境需要修改

  // 重连配置
  RECONNECT: true,
  RECONNECT_INTERVAL: 3000,   // 重连间隔（毫秒）
  MAX_RECONNECT_ATTEMPTS: 5,  // 最大重连次数

  // 心跳配置
  HEARTBEAT_INTERVAL: 30000,  // 心跳间隔（毫秒）
  HEARTBEAT_TIMEOUT: 5000     // 心跳超时（毫秒）
}

// 分页配置
export const PAGINATION = {
  DEFAULT_PAGE: 1,
  DEFAULT_PAGE_SIZE: 20,
  MAX_PAGE_SIZE: 100
}

// 导出配置对象（便于批量导入）
export default {
  API_BASE_URL,
  API_TIMEOUT,
  API_RETRY,
  API_ENDPOINTS,
  WS_CONFIG,
  PAGINATION
}
