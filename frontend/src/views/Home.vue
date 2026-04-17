<template>
  <div>
    <!-- 英雄区域 -->
    <section class="relative z-10 py-20 px-8 flex-grow flex flex-col items-center justify-center">
      <div class="max-w-7xl mx-auto text-center">
        <div class="inline-block p-2 bg-primary/10 rounded-full mb-6 animate-pulse-slow">
          <span class="text-primary font-medium">实时智能监控平台</span>
        </div>
        <h1 class="text-[clamp(2.5rem,6vw,4rem)] font-extrabold leading-tight mb-6 text-shadow">
          智能视觉与<span class="text-gradient">语音分析</span><br>
          实时洞察监控场景
        </h1>
        <p class="text-[clamp(1rem,2vw,1.25rem)] text-white/70 max-w-3xl mx-auto mb-12 leading-relaxed">
          集成先进的计算机视觉和音频分析技术，为您提供全方位的实时监控解决方案，
          支持实时视频流、语音识别和内容智能分析。
        </p>

        <!-- 主操作按钮 -->
        <div class="flex flex-col sm:flex-row gap-6 justify-center mb-16">
          <router-link to="/live-monitor" class="btn-primary animate-glow">
            <i class="fa fa-bolt"></i>
            <span>实时监控</span>
          </router-link>
          <router-link to="/meetings" class="btn-secondary">
            <i class="fa fa-play-circle"></i>
            <span>查看会议</span>
          </router-link>
          <!-- <a href="meeting_playback.html?meeting_id=demo_meeting_001" class="btn-secondary">
            <i class="fa fa-history"></i>
            <span>会议回看</span>
          </a> -->
        </div>
      </div>

      <!-- 动画装饰元素 -->
      <div class="absolute bottom-10 left-1/2 transform -translate-x-1/2 animate-bounce">
        <i class="fa fa-chevron-down text-white/50 text-2xl"></i>
      </div>
    </section>

    <!-- 仪表盘部分 -->
    <section id="dashboard" class="relative z-10 py-20 px-8 bg-dark/50">
      <div class="max-w-7xl mx-auto">
        <div class="text-center mb-16">
          <h2 class="text-[clamp(1.5rem,3vw,2.5rem)] font-bold mb-4">系统仪表盘</h2>
          <p class="text-white/60 max-w-2xl mx-auto">实时监控系统运行状态和资源使用情况</p>
        </div>

        <!-- 状态卡片 -->
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-6 mb-12">
          <StatCard
            title="在线摄像头"
            :value="systemData.onlineCameras"
            icon="fas fa-video"
            iconBg="bg-green-500/20"
            iconColor="text-green-400"
            description="实时更新"
          />
          <StatCard
            title="活跃摄像头"
            :value="systemData.activeCameras"
            icon="fas fa-circle"
            iconBg="bg-blue-500/20"
            iconColor="text-blue-400"
            description="正在分析"
          />
          <StatCard
            title="视频片段"
            :value="systemData.videoClips"
            icon="fas fa-film"
            iconBg="bg-purple-500/20"
            iconColor="text-purple-400"
            description="已存储"
          />
          <StatCard
            title="存储使用"
            :value="systemData.storageUsed.toFixed(2)"
            icon="fas fa-hdd"
            iconBg="bg-red-500/20"
            iconColor="text-red-400"
            description="MB"
          />
          <StatCard
            title="监控总时长"
            :value="formattedDuration"
            icon="fas fa-clock"
            iconBg="bg-indigo-500/20"
            iconColor="text-indigo-400"
            description="小时:分钟:秒"
          />
        </div>
      </div>
    </section>

    <!-- 功能特点部分 -->
    <section id="features" class="relative z-10 py-20 px-8">
      <div class="max-w-7xl mx-auto">
        <div class="text-center mb-16">
          <h2 class="text-[clamp(1.5rem,3vw,2.5rem)] font-bold mb-4">核心功能</h2>
          <p class="text-white/60 max-w-2xl mx-auto">先进的视频监控与智能分析技术</p>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
          <FeatureCard
            v-for="feature in features"
            :key="feature.title"
            :title="feature.title"
            :description="feature.description"
            :icon="feature.icon"
            :iconBg="feature.iconBg"
            :titleColor="feature.titleColor"
            :tags="feature.tags"
          />
        </div>
      </div>
    </section>

    <!-- 系统状态部分 -->
    <section id="system-status" class="relative z-10 py-20 px-8 bg-dark/50">
      <div class="max-w-7xl mx-auto">
        <div class="text-center mb-16">
          <h2 class="text-[clamp(1.5rem,3vw,2.5rem)] font-bold mb-4">系统状态</h2>
          <p class="text-white/60 max-w-2xl mx-auto">查看系统服务运行情况</p>
        </div>

        <SystemStatus :activeCameras="systemData.activeCameras" />
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { formatDuration } from '../api/status'
import StatCard from '../components/StatCard.vue'
import FeatureCard from '../components/FeatureCard.vue'
import SystemStatus from '../components/SystemStatus.vue'

const props = defineProps({
  systemData: {
    type: Object,
    required: true
  }
})

// 格式化后的时长
const formattedDuration = computed(() => {
  return formatDuration(props.systemData.totalDuration)
})

// 功能特点数据
const features = [
  {
    title: '实时视频流监控',
    description: '基于WebRTC技术的高质量实时视频传输，支持多路摄像头同时监控，低延迟，高清画质。',
    icon: 'fa-solid fa-video',
    iconBg: 'bg-primary/10',
    titleColor: 'text-primary',
    tags: ['WebRTC', '低延迟']
  },
  {
    title: '图像音频实时转写',
    description: '实时分析视频内容和音频流，自动识别场景、物体、行为和语音内容，提供精准的实时转写和分析结果。',
    icon: 'fa-solid fa-wave-square',
    iconBg: 'bg-accent/10',
    titleColor: 'text-accent',
    tags: ['实时分析', '多模态']
  },
  {
    title: '语音识别与分析',
    description: '实现实时语音识别、语音活动检测和声纹识别，支持音频内容转写、情感分析和关键词提取。',
    icon: 'fa-solid fa-microphone-lines',
    iconBg: 'bg-warning/10',
    titleColor: 'text-warning',
    tags: ['ASR', '声纹识别']
  },
  {
    title: '多模态综合离线撰写',
    description: '对录制的视频和音频内容进行深度分析和处理，生成结构化报告和综合分析结果，支持多种输出格式。',
    icon: 'fa-solid fa-file-lines',
    iconBg: 'bg-danger/10',
    titleColor: 'text-danger',
    tags: ['深度分析', '结构化报告']
  },
  {
    title: '动态资源管理',
    description: '智能资源调度，根据观看需求自动启停分析服务，优化系统资源使用，提高整体效率。',
    icon: 'fa-solid fa-gears',
    iconBg: 'bg-purple-500/10',
    titleColor: 'text-purple-500',
    tags: ['自适应', '节能']
  },
  {
    title: '检索和总结',
    description: '自动生成视频和音频内容摘要，支持关键词搜索、语义检索和时间点精确定位，快速查找重要信息。',
    icon: 'fa-solid fa-magnifying-glass-chart',
    iconBg: 'bg-blue-500/10',
    titleColor: 'text-blue-500',
    tags: ['摘要', '检索']
  }
]
</script>
