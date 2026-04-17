<template>
  <div class="stat-card">
    <div class="flex justify-between items-start mb-4">
      <div>
        <p class="text-white/60 text-sm">{{ title }}</p>
        <h3 class="text-3xl font-bold">{{ value }}</h3>
      </div>
      <div
        class="w-10 h-10 rounded-full flex items-center justify-center"
        :class="iconBg"
      >
        <i :class="[icon, iconColor]"></i>
      </div>
    </div>
    <div class="flex items-center text-sm">
      <span class="text-white/60">{{ description }}</span>
    </div>
  </div>
</template>

<script setup>
defineProps({
  title: {
    type: String,
    required: true
  },
  value: {
    type: [String, Number],
    required: true
  },
  icon: {
    type: String,
    required: true
  },
  iconBg: {
    type: String,
    required: true
  },
  iconColor: {
    type: String,
    required: true
  },
  description: {
    type: String,
    required: true
  }
})
</script>
