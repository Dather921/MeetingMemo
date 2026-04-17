<template>
  <div class="h-screen flex flex-col overflow-hidden bg-dark">
    <!-- 主内容区域 -->
    <div class="flex flex-grow overflow-hidden">
      <!-- 侧边栏：摄像头列表 -->
      <aside
        :class="[
          'w-72 flex-shrink-0 bg-sidebar border-r border-white/10 overflow-y-auto h-full transition-transform duration-300',
          'fixed lg:static z-40',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        ]"
      >
        <div class="p-4">
          <div class="flex items-center justify-between mb-6">
            <h2 class="font-semibold text-lg">摄像头列表</h2>
            <button
              @click="closeSidebar"
              class="lg:hidden text-white"
              type="button"
            >
              <i class="fa fa-times"></i>
            </button>
          </div>

          <div class="relative mb-6">
            <input
              v-model="searchTerm"
              type="text"
              placeholder="搜索摄像头..."
              class="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-2 pl-10 text-sm focus:outline-none focus:ring-2 focus:ring-primary/50"
              @input="filterCameras"
            >
            <i class="fa fa-search absolute left-3 top-1/2 transform -translate-y-1/2 text-white/50"></i>
          </div>

          <div class="mb-4">
            <div class="flex items-center justify-between mb-2">
              <span class="text-sm text-white/60">筛选</span>
              <div class="flex space-x-2">
                <button
                  @click="setFilter('all')"
                  :class="['tag', filter === 'all' ? 'bg-primary/20 text-primary' : 'bg-white/5 text-white/70']"
                  type="button"
                >
                  全部
                </button>
                <button
                  @click="setFilter('online')"
                  :class="['tag', filter === 'online' ? 'bg-primary/20 text-primary' : 'bg-white/5 text-white/70']"
                  type="button"
                >
                  在线
                </button>
                <button
                  @click="setFilter('offline')"
                  :class="['tag', filter === 'offline' ? 'bg-primary/20 text-primary' : 'bg-white/5 text-white/70']"
                  type="button"
                >
                  离线
                </button>
              </div>
            </div>
          </div>

          <div class="space-y-2 max-h-[calc(100vh-300px)] overflow-y-auto">
            <!-- 摄像头分组 -->
            <div
              v-for="(group, groupName) in filteredGroups"
              :key="groupName"
              class="camera-item p-4 mb-2 rounded bg-white/5 cursor-pointer hover:bg-white/10 border border-transparent"
              @click="selectGroup(groupName)"
            >
              <div class="flex items-center justify-between">
                <div class="font-bold text-lg capitalize">{{ groupName }}</div>
                <div class="text-xs px-2 py-1 rounded bg-primary/20 text-primary">
                  {{ group.length }} 机位
                </div>
              </div>
              <div class="text-xs text-white/40 mt-1">
                包含: {{ group.map(c => c.camera_id.split('_')[1] || c.camera_id).join(', ') }}
              </div>
            </div>

            <!-- 加载状态 -->
            <div v-if="loading" class="text-center py-4 text-white/60">
              加载中...
            </div>

            <!-- 空状态 -->
            <div v-if="!loading && Object.keys(filteredGroups).length === 0" class="text-center py-6 text-white/60">
              暂无摄像头
            </div>
          </div>

          <div class="mt-6">
            <button
              @click="loadCameras"
              class="w-full py-2.5 px-4 rounded-lg bg-primary hover:bg-primary/90 text-white font-medium transition-all duration-200 flex items-center justify-center"
              type="button"
            >
              <i class="fa fa-refresh mr-2"></i>
              <span>刷新列表</span>
            </button>
          </div>
        </div>
      </aside>

      <!-- 主内容区域 -->
      <main class="flex-grow overflow-hidden flex flex-col">
        <!-- 录制工具栏 -->
        <div v-if="selectedGroup" class="flex items-center justify-between px-4 py-2 bg-sidebar/80 border-b border-white/10 flex-shrink-0">
          <div class="flex items-center gap-3">
            <!-- 录制状态指示 -->
            <div v-if="isRecording" class="flex items-center gap-2">
              <span class="inline-block w-3 h-3 rounded-full bg-red-500 animate-pulse"></span>
              <span class="text-sm text-red-400 font-mono">{{ recordingElapsedTime }}</span>
            </div>
            <span v-else class="text-sm text-white/50">未在录制</span>
          </div>
          <div class="flex items-center gap-2">
            <button
              v-if="!isRecording"
              @click="showRecordModal = true"
              class="px-3 py-1.5 rounded-lg bg-red-500/20 hover:bg-red-500/30 text-red-400 text-sm font-medium transition-colors flex items-center gap-1.5"
              type="button"
            >
              <i class="fa fa-circle text-xs"></i>
              <span>开始录制</span>
            </button>
            <button
              v-else
              @click="stopRecording"
              :disabled="isStoppingRecording"
              class="px-3 py-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white/80 text-sm font-medium transition-colors flex items-center gap-1.5 disabled:opacity-50 disabled:cursor-not-allowed"
              type="button"
            >
              <i class="fa fa-stop"></i>
              <span>{{ isStoppingRecording ? '正在停止...' : '停止录制' }}</span>
            </button>
          </div>
        </div>

        <!-- 实时视频区域 -->
        <div class="relative flex-grow overflow-hidden">
          <div class="w-full h-full bg-darkblue relative">
            <!-- 视频网格布局 -->
            <div
              v-if="selectedGroup"
              class="focus-grid h-full w-full"
            >
              <!-- 主视频 slot-0 -->
              <div
                id="slot-0"
                :class="['grid-slot', focusSlot === 'slot-0' ? 'is-main' : 'is-side']"
                @click="setFocus('slot-0')"
              >
                <video
                  ref="video0"
                  autoplay
                  playsinline
                  muted
                ></video>
                <div class="absolute top-2 left-2 bg-black/50 px-2 py-1 text-xs rounded text-white">
                  {{ getCameraLabel(0) }}
                </div>
              </div>

              <!-- 侧边视频 slot-1 -->
              <div
                v-if="activeGroup.length > 1"
                id="slot-1"
                :class="['grid-slot', focusSlot === 'slot-1' ? 'is-main' : 'is-side']"
                @click="setFocus('slot-1')"
              >
                <video
                  ref="video1"
                  autoplay
                  playsinline
                  muted
                ></video>
                <div class="absolute top-2 left-2 bg-black/50 px-2 py-1 text-xs rounded text-white">
                  {{ getCameraLabel(1) }}
                </div>
              </div>

              <!-- 侧边视频 slot-2 -->
              <div
                v-if="activeGroup.length > 2"
                id="slot-2"
                :class="['grid-slot', focusSlot === 'slot-2' ? 'is-main' : 'is-side']"
                @click="setFocus('slot-2')"
              >
                <video
                  ref="video2"
                  autoplay
                  playsinline
                  muted
                ></video>
                <div class="absolute top-2 left-2 bg-black/50 px-2 py-1 text-xs rounded text-white">
                  {{ getCameraLabel(2) }}
                </div>
              </div>

              <!-- 侧边视频 slot-3 -->
              <div
                v-if="activeGroup.length > 3"
                id="slot-3"
                :class="['grid-slot', focusSlot === 'slot-3' ? 'is-main' : 'is-side']"
                @click="setFocus('slot-3')"
              >
                <video
                  ref="video3"
                  autoplay
                  playsinline
                  muted
                ></video>
                <div class="absolute top-2 left-2 bg-black/50 px-2 py-1 text-xs rounded text-white">
                  {{ getCameraLabel(3) }}
                </div>
              </div>

              <!-- AI 分析面板 -->
              <div
                id="slot-ai"
                :class="['grid-slot', 'ai-panel', 'border-l-4', 'border-primary', focusSlot === 'slot-ai' ? 'is-main' : 'is-side']"
                @click="setFocus('slot-ai')"
              >
                <!-- 迷你视图（侧边栏） -->
                <div v-if="focusSlot !== 'slot-ai'" class="h-full flex flex-col gap-2 overflow-hidden p-2">
                  <div class="flex-shrink-0 max-h-[40%] overflow-y-auto">
                    <h3 class="text-primary font-bold text-xs mb-1">
                      <i class="fa fa-eye mr-1"></i> 画面分析
                    </h3>
                    <div class="text-xs text-gray-300 leading-relaxed">
                      {{ videoAnalysisHistory.length > 0 ? videoAnalysisHistory[videoAnalysisHistory.length - 1].content : '等待分析数据...' }}
                    </div>
                  </div>
                  <div class="flex-grow overflow-y-auto border-t border-white/10 pt-1">
                    <h3 class="text-emerald-400 font-bold text-xs mb-1">
                      <i class="fa fa-list-alt mr-1"></i> 实时总结
                    </h3>
                    <div class="text-xs text-gray-300 leading-relaxed whitespace-pre-wrap">
                      {{ currentSummaryText || '等待总结...' }}
                    </div>
                  </div>
                </div>

                <!-- 完整视图（主区域）：画面分析 / 对话字幕 / 会议纪要 -->
                <div v-else class="h-full flex flex-row gap-4 p-4">
                  <div class="w-1/2 flex flex-col gap-4 h-full min-h-0">
                    <!-- 画面分析历史 -->
                    <div class="bg-white/5 p-4 rounded-lg flex-[1] flex flex-col border border-white/10 min-h-0">
                      <h2 class="text-lg font-bold text-primary mb-2 flex-shrink-0">
                        <i class="fa fa-eye mr-2"></i>画面分析历史
                      </h2>
                      <div class="flex-grow overflow-y-auto space-y-3 min-h-0">
                        <div v-if="videoAnalysisHistory.length === 0" class="text-white/50 text-sm">等待分析数据...</div>
                        <div
                          v-for="(item, idx) in [...videoAnalysisHistory].reverse()"
                          :key="idx"
                          class="pb-2 border-b border-white/5 last:border-0"
                        >
                          <div class="text-xs text-primary/70 mb-1">{{ item.timestamp }}</div>
                          <div class="text-white/90 text-sm">{{ item.content }}</div>
                        </div>
                      </div>
                    </div>
                    <!-- 对话字幕 -->
                    <div class="bg-white/5 p-4 rounded-lg flex-[3] flex flex-col border border-white/10 min-h-0">
                      <h2 class="text-lg font-bold text-yellow-400 mb-2 flex-shrink-0">
                        <i class="fa fa-comments mr-2"></i>对话字幕
                      </h2>
                      <div ref="transcriptListRef" class="flex-grow overflow-y-auto space-y-1 min-h-0">
                        <div v-if="transcriptHistory.length === 0" class="text-white/50 text-sm">等待字幕数据...</div>
                        <div v-for="(item, idx) in transcriptHistory" :key="idx" class="text-sm py-0.5">
                          <span class="text-yellow-400 font-medium">[{{ item.speaker || '未知' }}]</span>
                          <span class="text-white/80 ml-1">{{ item.data }}</span>
                        </div>
                      </div>
                    </div>
                  </div>
                  <!-- 会议纪要 -->
                  <div class="w-1/2 bg-white/5 p-4 rounded-lg flex flex-col h-full border border-white/10 min-h-0">
                    <h2 class="text-lg font-bold text-emerald-400 mb-2 flex-shrink-0 flex justify-between items-center">
                      <span><i class="fa fa-list-alt mr-2"></i>会议纪要</span>
                      <button
                        @click.stop="resetSummary()"
                        class="text-xs bg-white/10 hover:bg-white/20 px-2 py-1 rounded transition-colors"
                        type="button"
                      >
                        <i class="fa fa-trash mr-1"></i> 清空
                      </button>
                    </h2>
                    <div ref="summaryRef" class="text-sm text-gray-300 leading-relaxed flex-grow overflow-y-auto min-h-0 whitespace-pre-wrap">
                      {{ currentSummaryText || '等待总结...' }}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 空状态 -->
            <div
              v-else
              class="flex items-center justify-center h-full text-white/50"
            >
              <p>请选择左侧的会议室进行监控</p>
            </div>

            <!-- 实时字幕叠加层 -->
            <div
              v-if="currentSubtitle"
              class="absolute bottom-10 left-0 right-0 text-center z-50 cursor-pointer transition-opacity duration-300"
            >
              <div class="bg-black/60 backdrop-blur-sm inline-block px-6 py-3 rounded-lg hover:bg-black/80 transition-colors border border-white/10">
                <div class="text-xl font-medium text-white mb-1">{{ currentSubtitle }}</div>
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>

    <!-- 录制弹窗 -->
    <div
      v-if="showRecordModal"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm"
      @click.self="showRecordModal = false"
    >
      <div class="bg-[#1a1a3e] rounded-xl border border-white/10 p-6 w-full max-w-md shadow-2xl">
        <h3 class="text-lg font-bold text-white mb-4 flex items-center gap-2">
          <i class="fa fa-circle text-red-500 text-sm"></i>
          新建会议录制
        </h3>
        <div class="space-y-4">
          <div>
            <label class="block text-sm text-white/70 mb-1">会议标题 <span class="text-red-400">*</span></label>
            <input
              v-model="recordTitle"
              type="text"
              placeholder="请输入会议标题"
              class="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm text-white placeholder-white/30 focus:outline-none focus:ring-2 focus:ring-primary/50"
              @keydown.enter="startRecording"
            >
          </div>
          <div>
            <label class="block text-sm text-white/70 mb-1">会议描述</label>
            <textarea
              v-model="recordDescription"
              placeholder="可选"
              rows="2"
              class="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm text-white placeholder-white/30 focus:outline-none focus:ring-2 focus:ring-primary/50 resize-none"
            ></textarea>
          </div>
          <div>
            <label class="block text-sm text-white/70 mb-1">录制机位</label>
            <div class="flex flex-wrap gap-1.5">
              <span
                v-for="cam in activeGroup"
                :key="cam.camera_id"
                class="text-xs bg-primary/20 text-primary px-2 py-0.5 rounded"
              >{{ cam.camera_id }}</span>
            </div>
          </div>
        </div>
        <div class="flex justify-end gap-2 mt-6">
          <button
            @click="showRecordModal = false"
            class="px-4 py-2 rounded-lg bg-white/10 hover:bg-white/20 text-white/80 text-sm transition-colors"
            type="button"
          >
            取消
          </button>
          <button
            @click="startRecording"
            :disabled="!recordTitle.trim()"
            class="px-4 py-2 rounded-lg bg-red-500 hover:bg-red-600 text-white text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            type="button"
          >
            开始录制
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { API_BASE_URL } from '../api/config.js'

const MEDIAMTX_WEBRTC_BASE = 'http://localhost:8889'

// SSE 直连后端，绕过 Vite 代理（代理经 VSCode 隧道会导致长连接频繁断开）
// 开发环境穿透 8000 端口直连；生产环境同机部署无需穿透
const SSE_BASE_URL = import.meta.env.DEV
  ? `${window.location.protocol}//${window.location.hostname}:8000`
  : API_BASE_URL

// 状态管理
const sidebarOpen = ref(false)
const loading = ref(true)
const searchTerm = ref('')
const filter = ref('all')
const cameras = ref([])
const selectedGroup = ref(null)
const activeGroup = ref([])
const focusSlot = ref('slot-0')
const peerConnections = ref([])
const sseSource = ref(null)
const videoAnalysisHistory = ref([])
const currentSubtitle = ref('')
const transcriptHistory = ref([])
const currentSummaryText = ref('')
const lastSummaryPeriod = ref('')
const sseConnecting = ref(false)

// 录制状态
const showRecordModal = ref(false)
const recordTitle = ref('')
const recordDescription = ref('')
const isRecording = ref(false)
const isStoppingRecording = ref(false)
const currentMeetingId = ref(null)
const recordingStartTime = ref(null)
const recordingElapsedTime = ref('00:00:00')
let recordingTimer = null
let recordingStatusPolling = null

// 视频引用
const video0 = ref(null)
const video1 = ref(null)
const video2 = ref(null)
const video3 = ref(null)
const transcriptListRef = ref(null)
const summaryRef = ref(null)

// 计算属性：过滤后的摄像头分组
const filteredGroups = computed(() => {
  let filtered = cameras.value

  // 应用状态筛选
  if (filter.value !== 'all') {
    filtered = filtered.filter(cam => cam.status === filter.value)
  }

  // 应用搜索筛选
  if (searchTerm.value) {
    const term = searchTerm.value.toLowerCase()
    filtered = filtered.filter(camera =>
      camera.name.toLowerCase().includes(term) ||
      camera.camera_id.toLowerCase().includes(term)
    )
  }

  // 分组
  const groups = {}
  filtered.forEach(cam => {
    const parts = cam.camera_id.split('_')
    const groupName = parts[0]
    if (!groups[groupName]) {
      groups[groupName] = []
    }
    groups[groupName].push(cam)
  })

  return groups
})

// 加载摄像头列表
async function loadCameras() {
  loading.value = true
  try {
    const response = await fetch(`${API_BASE_URL}/api/video/cameras`)
    if (!response.ok) throw new Error('无法获取摄像头列表')

    const data = await response.json()
    cameras.value = data.cameras || []
  } catch (error) {
    console.error('获取摄像头列表失败:', error)
  } finally {
    loading.value = false
  }
}

// 选择摄像头分组
async function selectGroup(groupName) {
  const group = filteredGroups.value[groupName]
  if (!group) return

  selectedGroup.value = groupName
  activeGroup.value = group.sort((a, b) => {
    if (a.camera_id.includes('ppt')) return -1
    if (b.camera_id.includes('ppt')) return 1
    return a.camera_id.localeCompare(b.camera_id)
  })

  // 关闭旧连接
  peerConnections.value.forEach(pc => pc.close())
  peerConnections.value = []

  // 等待 DOM 更新，确保 <video> 元素已渲染
  await nextTick()

  // 启动 WebRTC 流
  await startWebRTCStreams()

  // 启动后端分析
  await startBackendAnalysis()

  focusSlot.value = 'slot-0'
}

// 启动 WebRTC 流
async function startWebRTCStreams() {
  const videoRefs = [video0, video1, video2, video3]

  for (let i = 0; i < 4; i++) {
    const videoEl = videoRefs[i].value
    if (!videoEl || !activeGroup.value[i]) continue

    const cam = activeGroup.value[i]
    const url = `${MEDIAMTX_WEBRTC_BASE}/${cam.camera_id}/whep`

    try {
      const pc = await playWhelpStream(videoEl, url)
      peerConnections.value.push(pc)
      videoEl.muted = true
    } catch (error) {
      console.error(`启动流 ${i} 失败:`, error)
    }
  }
}

// WHEP 播放函数
async function playWhelpStream(videoElement, url) {
  const pc = new RTCPeerConnection({
    iceServers: [{ urls: 'stun:stun.l.google.com:19302' }]
  })

  pc.ontrack = (event) => {
    videoElement.srcObject = event.streams[0]
  }

  pc.addTransceiver('video', { direction: 'recvonly' })
  pc.addTransceiver('audio', { direction: 'recvonly' })

  const offer = await pc.createOffer()
  await pc.setLocalDescription(offer)

  try {
    const response = await fetch(url, {
      method: 'POST',
      body: offer.sdp,
      headers: { 'Content-Type': 'application/sdp' }
    })

    if (response.ok) {
      const answer = await response.text()
      await pc.setRemoteDescription(new RTCSessionDescription({
        type: 'answer',
        sdp: answer
      }))
    }
  } catch (e) {
    console.error('WHEP Error:', e)
  }

  return pc
}

// 启动后端分析
async function startBackendAnalysis() {
  // 互斥锁：防止重复创建 SSE 连接
  if (sseConnecting.value) return
  sseConnecting.value = true

  const streamConfig = {}
  activeGroup.value.forEach(cam => {
    streamConfig[cam.camera_id] = `rtsp://localhost:8554/${cam.camera_id}`
  })

  try {
    // 1. 告诉后端开始分析
    const startRes = await fetch(`${API_BASE_URL}/api/analysis/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ stream_config: streamConfig })
    })

    if (!startRes.ok) {
      console.error('启动分析服务失败:', startRes.status)
      return
    }

    // 2. 彻底关闭旧的 SSE 连接
    if (sseSource.value) {
      sseSource.value.close()
      await new Promise(resolve => setTimeout(resolve, 100))
      sseSource.value = null
    }

    // 3. 创建新的 SSE 连接（直连后端，避免 VSCode 隧道 + Vite 代理导致的长连接断开）
    sseSource.value = new EventSource(`${SSE_BASE_URL}/api/analysis/stream`)

    sseSource.value.addEventListener('message', (event) => {
      try {
        const result = JSON.parse(event.data)

        switch (result.type) {
          case 'video_analysis':
            processVideoAnalysis(result.data)
            break
          case 'audio_analysis':
            processAudioAnalysis(result.data)
            break
          case 'summary_chunk':
          case 'full_summary':
            processSummaryUpdate(result.data)
            break
          case 'summary_reset':
            resetSummary(result.period)
            break
        }
      } catch (e) {
        console.error('解析 SSE 数据失败:', e)
      }
    })

    // 后端发送 event: stopped 时主动关闭 SSE，防止无限重连
    sseSource.value.addEventListener('stopped', () => {
      console.log('分析服务已停止，关闭 SSE')
      if (sseSource.value) {
        sseSource.value.close()
        sseSource.value = null
      }
    })

    sseSource.value.onerror = () => {
      console.error('SSE 连接错误，等待自动重连...')
    }
  } catch (error) {
    console.error('启动分析失败:', error)
  } finally {
    sseConnecting.value = false
  }
}

// 处理视频分析
function processVideoAnalysis(content) {
  if (!content) return
  const timestamp = new Date().toLocaleTimeString()
  videoAnalysisHistory.value.push({
    content: typeof content === 'string' ? content : JSON.stringify(content),
    timestamp
  })
  if (videoAnalysisHistory.value.length > 50) {
    videoAnalysisHistory.value.shift()
  }
}

// 处理音频分析（浮动字幕 + 转写历史）
function processAudioAnalysis(data) {
  const text = data.text || data.data
  const speaker = data.speaker

  // 更新浮动字幕
  if (text) {
    currentSubtitle.value = speaker
      ? `[${speaker}]: ${text}`
      : text
    setTimeout(() => { currentSubtitle.value = '' }, 5000)
  }

  // 存入转写历史
  if (text) {
    transcriptHistory.value.push({
      speaker: speaker || '未知',
      data: text,
      timestamp: data.timestamp || Date.now() / 1000
    })
    if (transcriptHistory.value.length > 200) {
      transcriptHistory.value.shift()
    }
    // 自动滚动到底部
    nextTick(() => {
      if (transcriptListRef.value) {
        transcriptListRef.value.scrollTop = transcriptListRef.value.scrollHeight
      }
    })
  }
}

// 处理总结更新（流式追加）
function processSummaryUpdate(payload) {
  const chunk = typeof payload === 'string'
    ? payload
    : (payload.content || payload.data || '')
  if (!chunk) return
  currentSummaryText.value += chunk
  // 自动滚动到底部
  nextTick(() => {
    if (summaryRef.value) {
      summaryRef.value.scrollTop = summaryRef.value.scrollHeight
    }
  })
}

// 重置总结
function resetSummary(period) {
  // 防止同一周期的重复 reset
  if (period && lastSummaryPeriod.value === period) return
  currentSummaryText.value = ''
  lastSummaryPeriod.value = period || ''
}

// 设置焦点
function setFocus(slotId) {
  focusSlot.value = slotId

  // 音频控制：只有主视图出声
  const videoRefs = [video0, video1, video2, video3]
  videoRefs.forEach((vRef, index) => {
    if (vRef.value) {
      vRef.value.muted = slotId !== `slot-${index}`
    }
  })
}

// 获取摄像头标签
function getCameraLabel(index) {
  if (activeGroup.value[index]) {
    return activeGroup.value[index].camera_id
  }
  return '无信号'
}

// 设置筛选
function setFilter(newFilter) {
  filter.value = newFilter
}

// 过滤摄像头
function filterCameras() {
  // searchTerm 的变化会自动触发 computed 更新
}

// 关闭侧边栏
function closeSidebar() {
  sidebarOpen.value = false
}

// ===== 录制功能 =====

// 开始录制
async function startRecording() {
  const title = recordTitle.value.trim()
  if (!title) return

  const cameraIds = activeGroup.value.map(cam => cam.camera_id)
  if (cameraIds.length === 0) return

  showRecordModal.value = false

  try {
    const res = await fetch(`${API_BASE_URL}/api/meeting/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        title,
        description: recordDescription.value.trim() || undefined,
        camera_ids: cameraIds
      })
    })

    if (!res.ok) {
      const err = await res.json().catch(() => ({}))
      console.error('创建会议失败:', err)
      return
    }

    const data = await res.json()
    currentMeetingId.value = data.meeting_id
    isRecording.value = true
    recordTitle.value = ''
    recordDescription.value = ''

    // 启动计时器
    recordingStartTime.value = Date.now()
    recordingTimer = setInterval(updateRecordingTime, 1000)

    // 轮询录制状态确认 FFmpeg 已启动（后端建议 1-2 秒间隔）
    pollRecordingStatus()

  } catch (error) {
    console.error('启动录制失败:', error)
  }
}

// 停止录制
async function stopRecording() {
  if (!currentMeetingId.value || isStoppingRecording.value) return
  isStoppingRecording.value = true

  try {
    const res = await fetch(`${API_BASE_URL}/api/meeting/${currentMeetingId.value}/end`, {
      method: 'POST'
    })

    if (!res.ok) {
      const err = await res.json().catch(() => ({}))
      console.error('结束会议失败:', err)
      // 即使失败也不恢复状态，防止重复调用
    }

    // 清理录制状态
    clearInterval(recordingTimer)
    clearInterval(recordingStatusPolling)
    recordingTimer = null
    recordingStatusPolling = null
    isRecording.value = false
    currentMeetingId.value = null
    recordingElapsedTime.value = '00:00:00'

  } catch (error) {
    console.error('停止录制失败:', error)
  } finally {
    isStoppingRecording.value = false
  }
}

// 更新录制时长显示
function updateRecordingTime() {
  if (!recordingStartTime.value) return
  const elapsed = Math.floor((Date.now() - recordingStartTime.value) / 1000)
  const h = String(Math.floor(elapsed / 3600)).padStart(2, '0')
  const m = String(Math.floor((elapsed % 3600) / 60)).padStart(2, '0')
  const s = String(elapsed % 60).padStart(2, '0')
  recordingElapsedTime.value = `${h}:${m}:${s}`
}

// 轮询录制状态，确认 FFmpeg 已真正启动
function pollRecordingStatus() {
  let pollCount = 0
  const maxPolls = 10 // 最多轮询 10 次（10 秒）

  recordingStatusPolling = setInterval(async () => {
    pollCount++
    if (pollCount > maxPolls || !isRecording.value) {
      clearInterval(recordingStatusPolling)
      recordingStatusPolling = null
      return
    }

    try {
      const res = await fetch(`${API_BASE_URL}/api/meeting/recording/status`)
      if (!res.ok) return

      const data = await res.json()
      if (data.recordings && data.recordings.length > 0) {
        // 找到当前会议相关的录制
        const matched = data.recordings.find(r =>
          currentMeetingId.value && r.output_file && r.output_file.includes(currentMeetingId.value)
        )
        if (matched && matched.is_alive) {
          // 录制已确认启动，停止轮询
          clearInterval(recordingStatusPolling)
          recordingStatusPolling = null
          console.log('录制已确认启动')
        }
      }
    } catch (e) {
      console.error('轮询录制状态失败:', e)
    }
  }, 1000)
}

// 停止分析的统一清理函数
function cleanup() {
  peerConnections.value.forEach(pc => pc.close())
  peerConnections.value = []
  if (sseSource.value) {
    sseSource.value.close()
    sseSource.value = null
  }
  sseConnecting.value = false
  fetch(`${API_BASE_URL}/api/analysis/stop`, { method: 'POST' }).catch(() => {})

  // 清理录制计时器和轮询（不停止录制本身，让后端继续）
  clearInterval(recordingTimer)
  clearInterval(recordingStatusPolling)
}

// beforeunload 时用 sendBeacon，保证请求能发出
function sendStopBeacon() {
  const url = `${API_BASE_URL}/api/analysis/stop`
  if (navigator.sendBeacon) {
    navigator.sendBeacon(url)
  } else {
    fetch(url, { method: 'POST', keepalive: true }).catch(() => {})
  }
}

// 生命周期钩子
onMounted(() => {
  loadCameras()
  window.addEventListener('beforeunload', sendStopBeacon)
})

onBeforeUnmount(() => {
  cleanup()
  window.removeEventListener('beforeunload', sendStopBeacon)
})
</script>

<style scoped>
.focus-grid {
  display: grid;
  gap: 0.75rem;
  padding: 0.75rem;
  grid-template-columns: 4fr 1fr;
  grid-template-rows: repeat(4, 1fr);
}

.grid-slot {
  background-color: black;
  border-radius: 0.5rem;
  overflow: hidden;
  position: relative;
  border: 1px solid rgba(255, 255, 255, 0.1);
  transition: all 0.3s ease-in-out;
  cursor: pointer;
}

.grid-slot:hover {
  border-color: rgba(22, 93, 255, 0.5);
}

.grid-slot.is-main {
  grid-column: 1 / 2;
  grid-row: 1 / 5;
  z-index: 10;
}

.grid-slot.is-side {
  grid-column: 2 / 3;
}

.grid-slot video {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.ai-panel {
  background-color: rgba(15, 23, 42, 0.95);
  padding: 1rem;
  overflow-y: auto;
}

.tag {
  display: inline-flex;
  align-items: center;
  padding-left: 0.75rem;
  padding-right: 0.75rem;
  padding-top: 0.25rem;
  padding-bottom: 0.25rem;
  border-radius: 9999px;
  font-size: 0.75rem;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}

.tag:hover {
  opacity: 0.8;
}

.camera-item {
  transition: all 0.2s;
}

.camera-item:hover {
  background-color: rgba(255, 255, 255, 0.05);
  border-color: rgba(22, 93, 255, 0.3);
}
</style>
