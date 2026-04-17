<template>
  <div class="video-player-container">
    <!-- 视频播放器 -->
    <div class="relative bg-black rounded-lg overflow-hidden" style="aspect-ratio: 16/9;">
      <video
        ref="videoPlayer"
        class="w-full h-full"
        :src="currentSrc"
        @timeupdate="onTimeUpdate"
        @loadedmetadata="onLoadedMetadata"
        @play="isPlaying = true"
        @pause="isPlaying = false"
        @ended="onEnded"
      >
        您的浏览器不支持视频播放
      </video>

      <!-- 播放按钮覆盖层（点击可切换播放/暂停） -->
      <div
        class="absolute inset-0 flex items-center justify-center transition-all duration-300 cursor-pointer"
        :class="{
          'bg-black/40': !isPlaying,
          'bg-black/0': isPlaying
        }"
        @click="togglePlay"
      >
        <!-- 大播放/暂停按钮 -->
        <button
          class="w-20 h-20 rounded-full flex items-center justify-center transition-all duration-300"
          :class="{
            'bg-primary/20 hover:bg-primary/30 text-primary': !isPlaying,
            'bg-black/60 hover:bg-black/70 text-white': isPlaying
          }"
        >
          <i
            :class="[
              isPlaying ? 'fa fa-pause' : 'fa fa-play',
              isPlaying ? 'text-2xl' : 'text-3xl ml-1'
            ]"
          ></i>
        </button>

        <!-- 视频标题（仅在未播放时显示） -->
        <div v-if="!isPlaying" class="absolute bottom-24 left-0 right-0 text-center">
          <p v-if="title" class="text-white/60 text-sm mb-2">{{ title }}</p>
          <p class="text-white/40 text-xs">点击播放视频</p>
        </div>
      </div>

      <!-- 视频控制栏 -->
      <div
        class="absolute bottom-0 left-0 right-0 bg-gradient-to-t from-black/80 to-transparent p-4 transition-opacity duration-300"
        :class="{ 'opacity-0': !showControls, 'opacity-100': showControls || isHoveringControls }"
        @mouseenter="isHoveringControls = true"
        @mouseleave="isHoveringControls = false"
      >
        <!-- 进度条 -->
        <div
          ref="progressBar"
          class="relative h-1 bg-white/20 rounded-full mb-3 cursor-pointer group"
          @click="seekTo"
          @mousemove="onProgressHover"
          @mouseleave="onProgressLeave"
        >
          <!-- 缓冲进度 -->
          <div
            v-if="buffered > 0"
            class="absolute h-full bg-white/30 rounded-full"
            :style="{ width: buffered + '%' }"
          ></div>
          <!-- 播放进度 -->
          <div
            class="absolute h-full bg-primary rounded-full transition-all duration-100"
            :style="{ width: progress + '%' }"
          ></div>
          <!-- 悬浮预览 -->
          <div
            v-if="hoverTime !== null"
            class="absolute h-3 w-3 bg-primary rounded-full top-1/2 transform -translate-y-1/2 shadow-lg transition-opacity"
            :style="{ left: hoverPosition + '%' }"
          ></div>
        </div>

        <!-- 控制按钮 -->
        <div class="flex items-center justify-between">
          <div class="flex items-center gap-3">
            <!-- 后退 -->
            <button
              @click="skipBackward"
              class="text-white/70 hover:text-white transition-colors"
              title="后退10秒"
            >
              <i class="fa fa-backward"></i>
            </button>

            <!-- 播放/暂停 -->
            <button
              @click="togglePlay"
              class="w-10 h-10 rounded-full bg-primary hover:bg-primary/80 text-white flex items-center justify-center transition-colors"
            >
              <i :class="isPlaying ? 'fa fa-pause' : 'fa fa-play'"></i>
            </button>

            <!-- 前进 -->
            <button
              @click="skipForward"
              class="text-white/70 hover:text-white transition-colors"
              title="前进10秒"
            >
              <i class="fa fa-forward"></i>
            </button>

            <!-- 时间显示 -->
            <span class="text-white/70 text-sm ml-2 font-mono">
              {{ formatTime(currentTime) }} / {{ formatTime(duration) }}
            </span>
          </div>

          <div class="flex items-center gap-3">
            <!-- 音量控制 -->
            <div class="flex items-center gap-2 group">
              <button
                @click="toggleMute"
                class="text-white/70 hover:text-white transition-colors"
              >
                <i :class="volumeIcon"></i>
              </button>
              <div
                v-if="!isMuted"
                class="w-20 h-1 bg-white/20 rounded-full cursor-pointer overflow-hidden"
                @click="setVolume"
              >
                <div
                  class="h-full bg-white/70 rounded-full"
                  :style="{ width: (volume * 100) + '%' }"
                ></div>
              </div>
            </div>

            <!-- 全屏按钮 -->
            <button
              @click="toggleFullscreen"
              class="text-white/70 hover:text-white transition-colors"
              title="全屏"
            >
              <i :class="isFullscreen ? 'fa fa-compress' : 'fa fa-expand'"></i>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import Hls from 'hls.js'

const props = defineProps({
  src: {
    type: String,
    default: ''
  },
  title: {
    type: String,
    default: ''
  },
  poster: {
    type: String,
    default: ''
  },
  autoplay: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['timeupdate', 'ended'])

// Refs
const videoPlayer = ref(null)
const progressBar = ref(null)

// 播放状态
const isPlaying = ref(false)
const hasStarted = ref(false)
const showControls = ref(true)
const isHoveringControls = ref(false)

// 时间相关
const currentTime = ref(0)
const duration = ref(0)
const buffered = ref(0)

// 进度条悬停
const hoverTime = ref(null)
const hoverPosition = ref(0)

// 音量
const volume = ref(1)
const isMuted = ref(false)

// 全屏
const isFullscreen = ref(false)

// HLS 实例
const hls = ref(null)

// 视频加载状态
const isLoaded = ref(false)
const loadPromise = ref(null)

// 当前视频源
const currentSrc = computed(() => props.src)

// 创建加载 Promise
function createLoadPromise() {
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      console.log('视频加载超时，但继续尝试')
      resolve(true) // 超时也 resolve，让播放继续
    }, 5000) // 5秒超时

    const originalResolve = () => {
      clearTimeout(timeout)
      resolve(true)
    }

    // 监听 canplay 事件（表示视频可以播放了）
    const onCanPlay = () => {
      videoPlayer.value?.removeEventListener('canplay', onCanPlay)
      originalResolve()
    }

    videoPlayer.value?.addEventListener('canplay', onCanPlay, { once: true })
  })
}

// 初始化视频源
function initVideoSource() {
  if (!videoPlayer.value) return

  // 重置加载状态
  isLoaded.value = false

  // 清理旧的 HLS 实例
  if (hls.value) {
    hls.value.destroy()
    hls.value = null
  }

  const src = props.src

  // 检查是否是 HLS 流
  if (src && src.includes('.m3u8')) {
    // 使用 HLS.js
    if (Hls.isSupported()) {
      hls.value = new Hls({
        debug: false,
        enableWorker: true,
        lowLatencyMode: true,
        backBufferLength: 90
      })

      hls.value.loadSource(src)
      hls.value.attachMedia(videoPlayer.value)

      hls.value.on(Hls.Events.MANIFEST_PARSED, () => {
        console.log('HLS manifest loaded')
        isLoaded.value = true
        if (props.autoplay) {
          videoPlayer.value.play().catch(err => {
            console.log('自动播放失败:', err)
          })
        }
      })

      hls.value.on(Hls.Events.ERROR, (event, data) => {
        if (data.fatal) {
          switch (data.type) {
            case Hls.ErrorTypes.NETWORK_ERROR:
              console.error('HLS 网络错误:', data)
              hls.value.startLoad()
              break
            case Hls.ErrorTypes.MEDIA_ERROR:
              console.error('HLS 媒体错误:', data)
              hls.value.recoverMediaError()
              break
            default:
              console.error('HLS 致命错误:', data)
              hls.value.destroy()
              break
          }
        }
      })

      // 创建加载 Promise
      loadPromise.value = createLoadPromise()
    } else if (videoPlayer.value.canPlayType('application/vnd.apple.mpegurl')) {
      // Safari 原生支持 HLS
      videoPlayer.value.src = src
      isLoaded.value = true
      if (props.autoplay) {
        videoPlayer.value.play().catch(err => {
          console.log('自动播放失败:', err)
        })
      }
      loadPromise.value = createLoadPromise()
    } else {
      console.error('当前浏览器不支持 HLS 播放')
    }
  } else {
    // 普通视频文件
    videoPlayer.value.src = src
    isLoaded.value = true
    loadPromise.value = createLoadPromise()
  }
}

// 播放进度百分比
const progress = computed(() => {
  if (!duration.value || duration.value === 0) return 0
  return (currentTime.value / duration.value) * 100
})

// 音量图标
const volumeIcon = computed(() => {
  if (isMuted.value || volume.value === 0) return 'fa fa-volume-mute'
  if (volume.value < 0.5) return 'fa fa-volume-off'
  return 'fa fa-volume-up'
})

// 切换播放/暂停
function togglePlay() {
  if (!videoPlayer.value) return

  hasStarted.value = true
  if (isPlaying.value) {
    videoPlayer.value.pause()
  } else {
    videoPlayer.value.play()
  }
}

// 后退10秒
function skipBackward() {
  if (!videoPlayer.value) return
  videoPlayer.value.currentTime = Math.max(0, currentTime.value - 10)
}

// 前进10秒
function skipForward() {
  if (!videoPlayer.value) return
  videoPlayer.value.currentTime = Math.min(duration.value, currentTime.value + 10)
}

// 跳转到指定位置
function seekTo(event) {
  if (!videoPlayer.value || !progressBar.value) return

  const rect = progressBar.value.getBoundingClientRect()
  const pos = (event.clientX - rect.left) / rect.width
  videoPlayer.value.currentTime = pos * duration.value
}

// 进度条悬停
function onProgressHover(event) {
  if (!progressBar.value) return

  const rect = progressBar.value.getBoundingClientRect()
  const pos = (event.clientX - rect.left) / rect.width
  hoverPosition.value = pos * 100
  hoverTime.value = pos * duration.value
}

// 离开进度条
function onProgressLeave() {
  hoverTime.value = null
}

// 静音切换
function toggleMute() {
  if (!videoPlayer.value) return
  isMuted.value = !isMuted.value
  videoPlayer.value.muted = isMuted.value
}

// 设置音量
function setVolume(event) {
  if (!videoPlayer.value) return

  const rect = event.currentTarget.getBoundingClientRect()
  const pos = (event.clientX - rect.left) / rect.width
  volume.value = Math.max(0, Math.min(1, pos))
  videoPlayer.value.volume = volume.value
  isMuted.value = false
  videoPlayer.value.muted = false
}

// 全屏切换
function toggleFullscreen() {
  const container = videoPlayer.value?.parentElement
  if (!container) return

  if (!document.fullscreenElement) {
    container.requestFullscreen().catch(err => {
      console.log('全屏失败:', err)
    })
    isFullscreen.value = true
  } else {
    document.exitFullscreen()
    isFullscreen.value = false
  }
}

// 时间更新
function onTimeUpdate() {
  if (!videoPlayer.value) return
  currentTime.value = videoPlayer.value.currentTime

  // 计算缓冲进度
  if (videoPlayer.value.buffered.length > 0) {
    const bufferedEnd = videoPlayer.value.buffered.end(videoPlayer.value.buffered.length - 1)
    buffered.value = (bufferedEnd / duration.value) * 100
  }

  // 发送时间更新事件
  emit('timeupdate', currentTime.value)
}

// 加载元数据
function onLoadedMetadata() {
  if (!videoPlayer.value) return
  duration.value = videoPlayer.value.duration
}

// 播放结束
function onEnded() {
  isPlaying.value = false
  emit('ended')
}

// 格式化时间
function formatTime(seconds) {
  if (!seconds || isNaN(seconds)) return '00:00'

  const hrs = Math.floor(seconds / 3600)
  const mins = Math.floor((seconds % 3600) / 60)
  const secs = Math.floor(seconds % 60)

  if (hrs > 0) {
    return `${hrs.toString().padStart(2, '0')}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  } else {
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  }
}

// 暴露方法给父组件
function seek(time) {
  if (!videoPlayer.value) return
  videoPlayer.value.currentTime = time
}

// 等待视频加载完成
async function waitForLoad() {
  if (loadPromise.value) {
    await loadPromise.value
  }
  // 确保至少等待一小段时间，让视频准备好
  await new Promise(resolve => setTimeout(resolve, 100))
}

// 加载并播放视频（用于切换视频场景）
async function loadAndPlay(time) {
  // 等待视频加载完成
  await waitForLoad()

  // 设置播放时间
  if (time !== undefined && videoPlayer.value) {
    videoPlayer.value.currentTime = time
  }

  // 开始播放（带重试机制）
  if (videoPlayer.value) {
    const maxRetries = 3
    let lastError = null

    for (let i = 0; i < maxRetries; i++) {
      try {
        // 先暂停，确保之前没有未完成的播放请求
        if (!videoPlayer.value.paused) {
          videoPlayer.value.pause()
        }

        // 等待一小段时间，确保暂停生效
        await new Promise(resolve => setTimeout(resolve, 50))

        // 尝试播放
        await videoPlayer.value.play()
        return // 播放成功，退出
      } catch (err) {
        lastError = err
        console.log(`播放尝试 ${i + 1}/${maxRetries} 失败:`, err.message)

        // 如果是 AbortError，说明被中断，直接抛出
        if (err.name === 'AbortError') {
          throw err
        }

        // 如果不是最后一次尝试，等待一段时间后重试
        if (i < maxRetries - 1) {
          await new Promise(resolve => setTimeout(resolve, 100))
        }
      }
    }

    // 所有尝试都失败，抛出最后的错误
    throw lastError
  }
}

// 监听 src 变化
watch(() => props.src, () => {
  initVideoSource()
})

// 监听全屏变化
onMounted(() => {
  document.addEventListener('fullscreenchange', () => {
    isFullscreen.value = !!document.fullscreenElement
  })

  // 初始化视频源
  initVideoSource()
})

onUnmounted(() => {
  document.removeEventListener('fullscreenchange', () => {})

  // 清理 HLS 实例
  if (hls.value) {
    hls.value.destroy()
    hls.value = null
  }
})

// 暴露方法
defineExpose({
  seek,
  waitForLoad,
  loadAndPlay,
  play: () => videoPlayer.value?.play(),
  pause: () => videoPlayer.value?.pause(),
  video: videoPlayer
})
</script>

<style scoped>
.video-player-container {
  width: 100%;
}

video {
  object-fit: contain;
}

/* 隐藏原生控制条 */
video::-webkit-media-controls-panel {
  display: none;
}
</style>
