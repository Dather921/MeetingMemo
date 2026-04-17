<template>
  <header class="glass-effect py-4 px-8 sticky top-0 z-50">
    <div class="max-w-7xl mx-auto flex justify-between items-center">
      <!-- 左侧：Logo 或返回按钮 -->
      <div class="flex items-center space-x-4">
        <!-- 返回按钮 - 仅在非首页显示 -->
        <router-link
          v-if="$route.name !== 'home'"
          to="/"
          class="text-primary hover:opacity-80 transition-colors"
        >
          <i class="fa fa-arrow-left text-xl"></i>
        </router-link>

        <!-- Logo 和标题 -->
        <div class="flex items-center space-x-3">
          <div class="w-10 h-10 rounded-full bg-gradient-blue flex items-center justify-center">
            <i class="fa fa-video text-white text-xl"></i>
          </div>
          <h1 class="text-xl md:text-2xl font-bold tracking-tight text-primary">
            <span v-if="$route.name === 'home'">
              <span class="text-gradient">智能</span>视频监控系统
            </span>
            <span v-else>实时视频监控</span>
          </h1>
        </div>
      </div>

      <!-- 右侧：导航或用户信息 -->
      <div class="flex items-center space-x-4">
        <!-- 桌面端导航 - 仅在首页显示 -->
        <nav v-if="$route.name === 'home'" class="hidden md:flex items-center space-x-8">
          <a href="#dashboard" class="text-primary hover:opacity-80 transition-colors">仪表盘</a>
          <a href="#features" class="text-secondary hover:text-primary transition-colors">功能特点</a>
          <a href="#system-status" class="text-secondary hover:text-primary transition-colors">系统状态</a>
        </nav>

        <!-- 主题切换按钮 -->
        <ThemeToggle />

        <!-- 用户信息 -->
        <div class="flex items-center space-x-3">
          <div class="w-10 h-10 rounded-full bg-primary/20 flex items-center justify-center">
            <i class="fa fa-user"></i>
          </div>
          <span class="hidden md:inline text-secondary">管理员</span>
        </div>

        <!-- 移动端菜单按钮 - 仅在首页显示 -->
        <div v-if="$route.name === 'home'" class="md:hidden">
          <button
            @click="openMobileMenu"
            class="text-primary text-2xl"
          >
            <i class="fa fa-bars"></i>
          </button>
        </div>
      </div>
    </div>

    <!-- 移动端菜单 - 仅在首页显示 -->
    <Transition name="slide">
      <div
        v-if="isMobileMenuOpen && $route.name === 'home'"
        class="fixed inset-0 bg-secondary z-50 md:hidden"
      >
        <div class="flex justify-end p-6">
          <button
            @click="closeMobileMenu"
            class="text-primary text-2xl"
          >
            <i class="fa fa-times"></i>
          </button>
        </div>
        <nav class="flex flex-col items-center space-y-8 mt-16">
          <a
            href="#dashboard"
            @click="closeMobileMenu"
            class="text-primary text-xl hover:opacity-80 transition-colors"
          >
            仪表盘
          </a>
          <a
            href="#features"
            @click="closeMobileMenu"
            class="text-secondary text-xl hover:text-primary transition-colors"
          >
            功能特点
          </a>
          <a
            href="#system-status"
            @click="closeMobileMenu"
            class="text-secondary text-xl hover:text-primary transition-colors"
          >
            系统状态
          </a>
        </nav>
      </div>
    </Transition>
  </header>
</template>

<script setup>
import { ref } from 'vue'
import ThemeToggle from './ThemeToggle.vue'

const isMobileMenuOpen = ref(false)

const openMobileMenu = () => {
  isMobileMenuOpen.value = true
}

const closeMobileMenu = () => {
  isMobileMenuOpen.value = false
}
</script>

<style scoped>
.slide-enter-active,
.slide-leave-active {
  transition: transform 0.3s ease-in-out;
}

.slide-enter-from,
.slide-leave-to {
  transform: translateX(100%);
}
</style>
