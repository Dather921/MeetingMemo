<template>
  <div class="min-h-screen flex flex-col bg-gradient-dark">
    <!-- 粒子背景效果 - 仅在首页显示 -->
    <ParticleBackground v-if="$route.name === 'home'" />

    <!-- 顶部导航栏 -->
    <Header />

    <!-- 主页面内容 - 使用路由视图 -->
    <main class="flex-grow">
      <router-view v-slot="{ Component }">
        <transition name="fade" mode="out-in">
          <component :is="Component" :systemData="systemData" />
        </transition>
      </router-view>
    </main>

    <!-- 底部区域 - 仅在首页显示 -->
    <Footer v-if="$route.name === 'home'" />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { fetchSystemStatus } from './api/status'
import Header from './components/Header.vue'
import Footer from './components/Footer.vue'
import Home from './views/Home.vue'
import ParticleBackground from './components/ParticleBackground.vue'

// 系统状态数据
const systemData = ref({
  onlineCameras: 0,
  activeCameras: 0,
  videoClips: 0,
  storageUsed: 0,
  totalDuration: 0
})

// 初始化数据
onMounted(async () => {
  const data = await fetchSystemStatus()
  systemData.value = data
})
</script>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.3s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>
