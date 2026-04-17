<template>
  <div class="fixed inset-0 z-0">
    <div class="absolute inset-0 opacity-20"></div>
    <div
      v-for="(particle, index) in particles"
      :key="index"
      class="particle"
      :style="getParticleStyle(particle)"
    ></div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'

const particles = ref([])
const particleCount = 50

onMounted(() => {
  // 生成粒子数据
  for (let i = 0; i < particleCount; i++) {
    particles.value.push({
      size: Math.random() * 5 + 1,
      left: Math.random() * 100,
      top: Math.random() * 100,
      opacity: Math.random() * 0.5 + 0.1,
      delay: Math.random() * 10,
      duration: Math.random() * 20 + 10
    })
  }
})

const getParticleStyle = (particle) => {
  return {
    width: `${particle.size}px`,
    height: `${particle.size}px`,
    left: `${particle.left}%`,
    top: `${particle.top}%`,
    backgroundColor: `rgba(255, 255, 255, ${particle.opacity})`,
    animationDelay: `${particle.delay}s`,
    animationDuration: `${particle.duration}s`,
    boxShadow: `0 0 ${particle.size * 2}px rgba(255, 255, 255, ${particle.opacity * 0.5})`
  }
}
</script>
