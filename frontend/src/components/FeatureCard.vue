<template>
  <div class="feature-card">
    <div class="flex items-center mb-3">
      <div
        class="w-14 h-14 rounded-xl flex items-center justify-center mr-4"
        :class="iconBg"
      >
        <i :class="[icon, titleColor, 'text-2xl']"></i>
      </div>
      <h3
        class="text-xl font-semibold"
        :class="titleColor"
      >
        {{ title }}
      </h3>
    </div>
    <p class="text-gray-400 flex-grow">{{ description }}</p>
    <div class="mt-6">
      <span
        v-for="(tag, index) in tags"
        :key="index"
        class="text-xs font-medium px-3 py-1 rounded-full mr-2"
        :class="`${iconBg} ${titleColor}`"
      >
        {{ tag }}
      </span>
    </div>
  </div>
</template>

<script setup>
defineProps({
  title: {
    type: String,
    required: true
  },
  description: {
    type: String,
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
  titleColor: {
    type: String,
    required: true
  },
  tags: {
    type: Array,
    required: true
  }
})
</script>
