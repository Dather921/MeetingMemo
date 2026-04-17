<template>
  <div class="min-h-screen bg-gradient-dark py-8 px-4">
    <div class="max-w-7xl mx-auto">
      <!-- 页面标题 -->
      <div class="mb-8">
        <h1 class="text-3xl md:text-4xl font-bold text-white mb-2">
          <span class="text-gradient">会议列表</span>
        </h1>
        <p class="text-white/60">查看和管理所有会议记录</p>
      </div>

      <!-- 搜索和筛选区域 -->
      <div class="glass-effect rounded-xl p-6 mb-8">
        <div class="flex flex-col md:flex-row gap-4 items-center justify-between">
          <!-- 搜索框 -->
          <div class="relative w-full md:w-96">
            <input
              v-model="searchQuery"
              type="text"
              placeholder="搜索会议名称、主题..."
              class="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-3 pl-12 text-white placeholder-white/40 focus:outline-none focus:ring-2 focus:ring-primary/50 focus:border-transparent transition-all"
            >
            <i class="fa fa-search absolute left-4 top-1/2 transform -translate-y-1/2 text-white/50"></i>
          </div>

          <!-- 筛选按钮组 -->
          <div class="flex items-center gap-2 flex-wrap justify-center md:justify-end">
            <button
              v-for="filter in filters"
              :key="filter.value"
              @click="selectedFilter = filter.value"
              :class="[
                'px-4 py-2 rounded-lg text-sm font-medium transition-all duration-200',
                selectedFilter === filter.value
                  ? 'bg-primary/20 text-primary border border-primary/30'
                  : 'bg-white/5 text-white/70 border border-white/10 hover:bg-white/10'
              ]"
            >
              <i :class="[filter.icon, 'mr-2']"></i>
              {{ filter.label }}
              <span v-if="filter.count !== undefined" class="ml-2 px-2 py-0.5 rounded-full text-xs" :class="selectedFilter === filter.value ? 'bg-primary/30' : 'bg-white/10'">
                {{ filter.count }}
              </span>
            </button>
          </div>
        </div>

        <!-- 时间范围选择 -->
        <div class="mt-4 flex items-center gap-4 text-sm">
          <!-- 时间范围 -->
          <div class="relative">
            <select
              v-model="timeRange"
              class="appearance-none bg-white/5 border border-white/10 rounded-lg px-4 py-2 pr-10 text-white/70 focus:outline-none focus:ring-2 focus:ring-primary/50 focus:border-primary/30 cursor-pointer hover:bg-white/10 transition-colors"
            >
              <option value="all">全部时间</option>
              <option value="today">今天</option>
              <option value="week">本周</option>
              <option value="month">本月</option>
            </select>
            <i class="fa fa-chevron-down absolute right-3 top-1/2 transform -translate-y-1/2 text-white/50 pointer-events-none text-xs"></i>
          </div>

          <!-- 排序方式 -->
          <div class="relative">
            <select
              v-model="sortBy"
              class="appearance-none bg-white/5 border border-white/10 rounded-lg px-4 py-2 pr-10 text-white/70 focus:outline-none focus:ring-2 focus:ring-primary/50 focus:border-primary/30 cursor-pointer hover:bg-white/10 transition-colors"
            >
              <option value="date-desc">最新优先</option>
              <option value="date-asc">最早优先</option>
              <option value="duration">时长排序</option>
            </select>
            <i class="fa fa-chevron-down absolute right-3 top-1/2 transform -translate-y-1/2 text-white/50 pointer-events-none text-xs"></i>
          </div>
        </div>
      </div>

      <!-- 会议列表 -->
      <div v-if="loading" class="flex items-center justify-center py-20">
        <div class="text-center">
          <i class="fa fa-spinner fa-spin text-4xl text-primary mb-4"></i>
          <p class="text-white/60">加载中...</p>
        </div>
      </div>

      <div v-else-if="filteredMeetings.length === 0" class="glass-effect rounded-xl p-12 text-center">
        <i class="fa fa-inbox text-5xl text-white/20 mb-4"></i>
        <p class="text-white/60 text-lg">暂无会议记录</p>
        <p class="text-white/40 text-sm mt-2">调整筛选条件或搜索关键词以查找会议</p>
      </div>

      <div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        <div
          v-for="meeting in filteredMeetings"
          :key="meeting.id"
          class="meeting-card glass-effect rounded-xl p-6 cursor-pointer hover:border-primary/50 transition-all duration-300 card-hover"
          @click="viewMeeting(meeting.id)"
        >
          <!-- 会议标题和状态 -->
          <div class="flex items-start justify-between mb-4">
            <div class="flex-1 min-w-0">
              <h3 class="text-lg font-semibold text-white mb-1 truncate">
                {{ meeting.title }}
              </h3>
              <p class="text-white/50 text-sm truncate">
                {{ meeting.topic }}
              </p>
            </div>
            <span
              class="px-3 py-1 rounded-full text-xs font-medium ml-3 flex-shrink-0"
              :class="getStatusClass(meeting.status)"
            >
              {{ getStatusLabel(meeting.status) }}
            </span>
          </div>

          <!-- 会议信息 -->
          <div class="space-y-3 mb-4">
            <div class="flex items-center text-white/60 text-sm">
              <i class="fa fa-calendar-alt w-5 text-primary/70"></i>
              <span class="ml-2">{{ formatDate(meeting.startTime) }}</span>
            </div>
            <div class="flex items-center text-white/60 text-sm">
              <i class="fa fa-clock w-5 text-accent/70"></i>
              <span class="ml-2">{{ meeting.duration }}</span>
            </div>
            <div class="flex items-center text-white/60 text-sm">
              <i class="fa fa-users w-5 text-warning/70"></i>
              <span class="ml-2">{{ meeting.participants }} 位参与者</span>
            </div>
            <div class="flex items-center text-white/60 text-sm">
              <i class="fa fa-video w-5 text-danger/70"></i>
              <span class="ml-2">{{ meeting.cameras }} 个机位</span>
            </div>
          </div>

          <!-- 会议摘要 -->
          <div class="bg-white/5 rounded-lg p-3 mb-4">
            <p class="text-white/70 text-sm line-clamp-2">
              {{ meeting.summary }}
            </p>
          </div>

          <!-- 操作按钮 -->
          <div class="flex items-center gap-2">
            <button
              @click.stop="viewMeeting(meeting.id)"
              class="flex-1 btn-primary text-sm py-2 px-4"
            >
              <i class="fa fa-play-circle"></i>
              <span>回看</span>
            </button>
            <!-- 暂时注释掉下载和更多按钮
            <button
              @click.stop
              class="px-4 py-2 rounded-lg bg-white/5 text-white/70 hover:bg-white/10 transition-colors border border-white/10"
              title="下载"
            >
              <i class="fa fa-download"></i>
            </button>
            <button
              @click.stop
              class="px-4 py-2 rounded-lg bg-white/5 text-white/70 hover:bg-white/10 transition-colors border border-white/10"
              title="更多"
            >
              <i class="fa fa-ellipsis-v"></i>
            </button>
            -->
          </div>

          <!-- 标签 -->
          <div class="mt-4 flex items-center gap-2 flex-wrap">
            <span
              v-for="tag in meeting.tags"
              :key="tag"
              class="text-xs px-2 py-1 rounded-full bg-white/10 text-white/70"
            >
              {{ tag }}
            </span>
          </div>
        </div>
      </div>

      <!-- 分页 -->
      <div v-if="filteredMeetings.length > 0" class="mt-8 flex items-center justify-center gap-2">
        <button
          class="px-4 py-2 rounded-lg bg-white/5 text-white/70 hover:bg-white/10 transition-colors border border-white/10 disabled:opacity-50 disabled:cursor-not-allowed"
          disabled
        >
          <i class="fa fa-chevron-left"></i>
        </button>
        <span class="text-white/60 px-4">第 1 页，共 1 页</span>
        <button
          class="px-4 py-2 rounded-lg bg-white/5 text-white/70 hover:bg-white/10 transition-colors border border-white/10 disabled:opacity-50 disabled:cursor-not-allowed"
          disabled
        >
          <i class="fa fa-chevron-right"></i>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { fetchMeetings } from '../api/meeting'

const router = useRouter()

// 状态
const loading = ref(true)
const searchQuery = ref('')
const selectedFilter = ref('all')
const timeRange = ref('all')
const sortBy = ref('date-desc')

// 会议数据
const meetings = ref([])

// 筛选选项
const filters = ref([
  { label: '全部', value: 'all', icon: 'fa fa-list', count: 0 },
  { label: '已完成', value: 'completed', icon: 'fa fa-check-circle', count: 0 },
  { label: '进行中', value: 'in-progress', icon: 'fa fa-circle', count: 0 },
  { label: '已归档', value: 'archived', icon: 'fa fa-archive', count: 0 }
])

// 过滤后的会议列表
const filteredMeetings = computed(() => {
  let filtered = meetings.value

  // 应用状态筛选
  if (selectedFilter.value !== 'all') {
    filtered = filtered.filter(m => m.status === selectedFilter.value)
  }

  // 应用搜索筛选
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    filtered = filtered.filter(m =>
      m.title.toLowerCase().includes(query) ||
      m.topic.toLowerCase().includes(query) ||
      m.summary.toLowerCase().includes(query) ||
      m.tags.some(tag => tag.toLowerCase().includes(query))
    )
  }

  // 应用排序
  if (sortBy.value === 'date-desc') {
    filtered.sort((a, b) => new Date(b.startTime) - new Date(a.startTime))
  } else if (sortBy.value === 'date-asc') {
    filtered.sort((a, b) => new Date(a.startTime) - new Date(b.startTime))
  } else if (sortBy.value === 'duration') {
    filtered.sort((a, b) => (b.durationSeconds || 0) - (a.durationSeconds || 0))
  }

  return filtered
})

// 更新筛选计数
function updateFilterCounts() {
  filters.value.forEach(filter => {
    if (filter.value === 'all') {
      filter.count = meetings.value.length
    } else {
      filter.count = meetings.value.filter(m => m.status === filter.value).length
    }
  })
}

// 获取状态样式类
function getStatusClass(status) {
  const classes = {
    'completed': 'bg-accent/20 text-accent',
    'in-progress': 'bg-primary/20 text-primary',
    'archived': 'bg-white/10 text-white/60'
  }
  return classes[status] || 'bg-white/10 text-white/60'
}

// 获取状态标签
function getStatusLabel(status) {
  const labels = {
    'completed': '已完成',
    'in-progress': '进行中',
    'archived': '已归档'
  }
  return labels[status] || status
}

// 格式化日期
function formatDate(dateString) {
  const date = new Date(dateString)
  const now = new Date()
  const diffTime = now - date
  const diffDays = Math.floor(diffTime / (1000 * 60 * 60 * 24))

  if (diffDays === 0) {
    return '今天 ' + date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  } else if (diffDays === 1) {
    return '昨天 ' + date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  } else if (diffDays < 7) {
    const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']
    return weekdays[date.getDay()] + ' ' + date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  } else {
    return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  }
}

// 查看会议详情
function viewMeeting(meetingId) {
  router.push(`/meeting/${meetingId}`)
}

// 生命周期
onMounted(async () => {
  // 从 API 加载会议数据
  try {
    const data = await fetchMeetings()
    meetings.value = data
    updateFilterCounts()
  } catch (error) {
    console.error('加载会议数据失败:', error)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.meeting-card {
  animation: fadeInUp 0.5s ease-out;
}

@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* 自定义滚动条 */
::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}

::-webkit-scrollbar-track {
  background: rgba(255, 255, 255, 0.05);
  border-radius: 3px;
}

::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.2);
  border-radius: 3px;
}

::-webkit-scrollbar-thumb:hover {
  background: rgba(255, 255, 255, 0.3);
}

/* 下拉选项样式 */
select option {
  background-color: #1e293b;
  color: #e2e8f0;
  padding: 8px;
}
</style>
