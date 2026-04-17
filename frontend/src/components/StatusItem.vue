<template>
  <div class="flex items-center justify-between">
    <div class="flex items-center">
      <i :class="[icon, 'text-primary mr-3']"></i>
      <span>{{ name }}</span>
    </div>
    <span
      class="px-3 py-1 rounded-full text-xs font-medium"
      :class="statusClass"
    >
      {{ statusText }}
    </span>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  name: {
    type: String,
    required: true
  },
  icon: {
    type: String,
    required: true
  },
  status: {
    type: String,
    required: true,
    validator: (value) => ['running', 'stopped'].includes(value)
  },
  activeCameras: {
    type: Number,
    default: 0
  }
})

const statusClass = computed(() => {
  return props.status === 'running'
    ? 'bg-green-500/20 text-green-400'
    : 'bg-gray-500/20 text-gray-400'
})

const statusText = computed(() => {
  return props.status === 'running' ? '运行中' : '未启动'
})
</script>
