<template>
  <footer class="glass-effect py-8 px-8 border-t border-white/10">
    <div class="max-w-7xl mx-auto">
      <div class="flex flex-col md:flex-row justify-between items-center">
        <!-- Logo -->
        <div class="flex items-center space-x-3 mb-6 md:mb-0">
          <div class="w-8 h-8 rounded-full bg-gradient-blue flex items-center justify-center">
            <i class="fa fa-video text-white text-sm"></i>
          </div>
          <span class="font-semibold text-lg">智能视频监控系统</span>
        </div>

        <!-- 导航链接 -->
        <div class="flex space-x-6 mb-6 md:mb-0">
          <a href="#dashboard" class="text-white/70 hover:text-primary transition-colors">仪表盘</a>
          <a href="#features" class="text-white/70 hover:text-primary transition-colors">功能</a>
          <a href="#system-status" class="text-white/70 hover:text-primary transition-colors">状态</a>
        </div>

        <!-- 社交媒体图标 -->
        <div class="flex space-x-4">
          <a
            href="https://github.com"
            target="_blank"
            class="w-10 h-10 rounded-full bg-white/10 flex items-center justify-center text-white hover:bg-primary transition-colors"
            title="GitHub"
          >
            <i class="fa-brands fa-github"></i>
          </a>
          <a
            href="https://huggingface.co"
            target="_blank"
            class="w-10 h-10 rounded-full bg-white/10 flex items-center justify-center text-white hover:bg-primary transition-colors"
            title="Hugging Face"
          >
            <i class="fa-solid fa-face-smile"></i>
          </a>
        </div>
      </div>

      <!-- 版权信息 -->
      <div class="border-t border-white/10 mt-8 pt-8 text-center text-white/50 text-sm">
        <p>© 2026 MeetingMemo. 保留所有权利。</p>
      </div>
    </div>
  </footer>
</template>

<script setup>
// Footer 组件不需要额外的逻辑
</script>
