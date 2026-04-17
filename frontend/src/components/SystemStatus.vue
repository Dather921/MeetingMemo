<template>
  <div class="grid grid-cols-1 gap-8">
    <!-- 服务状态 -->
    <div class="stat-card">
      <h3 class="font-semibold mb-6">服务运行状态</h3>
      <div class="space-y-4">
        <StatusItem
          v-for="service in services"
          :key="service.name"
          :name="service.name"
          :icon="service.icon"
          :status="service.status"
          :activeCameras="activeCameras"
        />
      </div>
      <!-- 时间同步服务图表 -->
      <div class="mt-6 pt-6 border-t border-white/10">
        <h4 class="text-sm font-medium mb-4">时间同步精度</h4>
        <!-- 已移除时间同步精度图表 -->
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import StatusItem from './StatusItem.vue'

const props = defineProps({
  activeCameras: {
    type: Number,
    required: true
  }
})

const services = computed(() => [
  {
    name: 'WebRTC 媒体服务器',
    icon: 'fa-server',
    status: 'running'
  },
  {
    name: '视频分析服务',
    icon: 'fa-eye',
    status: props.activeCameras > 0 ? 'running' : 'stopped'
  },
  {
    name: '音频处理服务',
    icon: 'fa-microphone',
    status: props.activeCameras > 1 ? 'running' : 'stopped'
  },
  {
    name: '时间同步服务',
    icon: 'fa-sync',
    status: 'running'
  },
  {
    name: '存储服务',
    icon: 'fa-database',
    status: 'running'
  }
])
</script>
