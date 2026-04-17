<template>
  <div class="h-screen bg-gradient p-4 flex flex-col overflow-hidden">
    <!-- 返回按钮 -->
    <div class="mb-4">
      <button
        @click="goBack"
        class="w-10 h-10 rounded-lg border transition-all flex items-center justify-center hover-border"
      >
        <i class="fa fa-arrow-left"></i>
      </button>
    </div>

    <!-- 主要内容区域：左右两栏 -->
    <div class="flex-1 grid grid-cols-1 lg:grid-cols-2 gap-6 min-h-0">
        <!-- 左侧容器：总结/提问 -->
        <div class="glass-effect rounded-xl overflow-hidden flex flex-col">
          <!-- 切换栏 -->
          <div class="flex border-b border-white/10 flex-shrink-0">
            <button
              v-for="tab in leftTabs"
              :key="tab.value"
              @click="leftActiveTab = tab.value"
              :class="[
                'flex-1 px-6 py-4 text-sm font-medium transition-all duration-200 flex items-center justify-center gap-2',
                leftActiveTab === tab.value
                  ? 'text-primary bg-primary/5 border-b-2 border-primary'
                  : 'text-white/60 hover:text-white/80 hover:bg-white/5'
              ]"
            >
              <i :class="tab.icon"></i>
              <span>{{ tab.label }}</span>
            </button>
          </div>

          <!-- 会议信息 - 仅在总结视图显示 -->
          <div v-if="leftActiveTab === 'summary'" class="px-6 py-4 border-b border-white/10 bg-white/5 flex-shrink-0">
            <h1 class="text-xl font-bold text-white mb-2">
              <span class="text-gradient">{{ meetingInfo.title }}</span>
            </h1>
            <p class="text-white/60 text-xs">
              <i class="fa fa-calendar-alt mr-2"></i>{{ meetingInfo.date }}
              <span class="mx-2">|</span>
              <i class="fa fa-clock mr-2"></i>{{ meetingInfo.duration }}
              <span class="mx-2">|</span>
              <i class="fa fa-users mr-2"></i>{{ meetingInfo.participantsCount }} 位参与者
              <span class="mx-2">|</span>
              <i class="fa fa-video mr-2"></i>{{ meetingInfo.cameraCount }} 个机位
            </p>
          </div>

          <!-- 内容区域 -->
          <div class="p-6 flex-1 overflow-y-auto overflow-x-hidden min-h-0">
            <!-- 会议总结 -->
            <div v-if="leftActiveTab === 'summary'" class="summary-content">
              <!-- 加载中状态 -->
              <div v-if="summaryLoading" class="flex items-center justify-center py-20">
                <div class="text-center">
                  <i class="fa fa-spinner fa-spin text-primary text-3xl mb-3"></i>
                  <p class="text-white/60 text-sm">正在加载会议总结...</p>
                </div>
              </div>

              <!-- 错误状态 -->
              <div v-else-if="summaryError" class="flex items-center justify-center py-20">
                <div class="text-center">
                  <i class="fa fa-exclamation-circle text-red-400 text-3xl mb-3"></i>
                  <p class="text-white/60 text-sm mb-2">加载会议总结失败</p>
                  <p class="text-white/40 text-xs">{{ summaryError }}</p>
                  <button
                    @click="loadMeetingSummary"
                    class="mt-4 px-4 py-2 rounded bg-primary/20 hover:bg-primary/30 text-primary text-sm transition-all"
                  >
                    <i class="fa fa-redo mr-2"></i>重试
                  </button>
                </div>
              </div>

              <!-- 空状态 -->
              <div v-else-if="!meetingSummary.summary" class="flex items-center justify-center py-20">
                <div class="text-center">
                  <i class="fa fa-file-alt text-white/20 text-3xl mb-3"></i>
                  <p class="text-white/40 text-sm">暂无会议总结</p>
                </div>
              </div>

              <!-- 总结内容 -->
              <div v-else class="space-y-6">
                <!-- 会议主题 -->
                <div v-if="meetingSummary.meetingTopic" class="bg-white/5 rounded-lg p-5 border border-white/10">
                  <h3 class="text-lg font-semibold text-white mb-3 flex items-center gap-2">
                    <i class="fa fa-bookmark text-primary"></i>
                    会议主题
                  </h3>
                  <p class="text-white/90 font-medium text-base">{{ meetingSummary.meetingTopic }}</p>
                </div>

                <!-- 全文摘要 -->
                <div v-if="meetingSummary.summary" class="bg-white/5 rounded-lg p-5 border border-white/10">
                  <h3 class="text-lg font-semibold text-white mb-3 flex items-center gap-2">
                    <i class="fa fa-file-alt text-accent"></i>
                    全文摘要
                  </h3>
                  <p class="text-white/70 leading-relaxed">{{ meetingSummary.summary }}</p>
                </div>

                <!-- 关键讨论 -->
                <div v-if="meetingSummary.keyDiscussions.length > 0" class="bg-white/5 rounded-lg p-5 border border-white/10">
                  <h3 class="text-lg font-semibold text-white mb-3 flex items-center gap-2">
                    <i class="fa fa-comments text-primary"></i>
                    关键讨论
                  </h3>
                  <div class="space-y-4">
                    <div
                      v-for="(discussion, index) in meetingSummary.keyDiscussions"
                      :key="index"
                      class="p-4 rounded-lg bg-white/5 border border-white/10"
                    >
                      <!-- 主题标签 -->
                      <div class="flex items-start gap-2 mb-2">
                        <span class="flex-shrink-0 w-6 h-6 rounded-full bg-primary/20 text-primary text-xs flex items-center justify-center font-bold">
                          {{ index + 1 }}
                        </span>
                        <h4 class="text-white/90 font-semibold flex-1">{{ discussion.topic }}</h4>
                        <!-- 确定性标签 -->
                        <span
                          :class="[
                            'px-2 py-0.5 rounded text-xs font-medium',
                            discussion.certainty === 'high' ? 'bg-green-500/20 text-green-400' :
                            discussion.certainty === 'medium' ? 'bg-yellow-500/20 text-yellow-400' :
                            'bg-gray-500/20 text-gray-400'
                          ]"
                        >
                          {{ discussion.certainty === 'high' ? '高置信度' : discussion.certainty === 'medium' ? '中置信度' : '低置信度' }}
                        </span>
                      </div>

                      <!-- 内容 -->
                      <p class="text-white/70 text-sm leading-relaxed mb-3 pl-8">
                        {{ discussion.summary }}
                      </p>

                      <!-- 说话人和时间引用 -->
                      <div class="pl-8 flex flex-wrap gap-2">
                        <span
                          v-for="(speaker, idx) in discussion.speakers"
                          :key="'speaker-' + idx"
                          class="inline-block px-2 py-1 rounded bg-blue-500/10 text-blue-400 text-xs overflow-hidden"
                        >
                          <i class="fa fa-user mr-1"></i>{{ speaker }}
                        </span>
                        <span
                          v-for="(timeRef, idx) in discussion.time_refs"
                          :key="'time-' + idx"
                          @click="jumpFromSummary(formatTimeToSeconds(timeRef))"
                          class="inline-block px-2 py-1 rounded bg-white/10 text-white/60 text-xs cursor-pointer hover:bg-white/20 transition-colors overflow-hidden"
                        >
                          <i class="fa fa-clock mr-1"></i>{{ timeRef }}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 时间线 -->
                <div v-if="meetingSummary.timeline.length > 0" class="bg-white/5 rounded-lg p-5 border border-white/10">
                  <h3 class="text-lg font-semibold text-white mb-3 flex items-center gap-2">
                    <i class="fa fa-clock text-warning"></i>
                    时间线
                  </h3>
                  <div class="space-y-3">
                    <div
                      v-for="(event, index) in meetingSummary.timeline"
                      :key="index"
                      @click="jumpFromSummary(event.start_sec)"
                      class="flex items-start gap-3 p-3 rounded-lg hover:bg-white/10 transition-colors cursor-pointer group"
                    >
                      <!-- 时间戳 -->
                      <div class="flex-shrink-0">
                        <span class="inline-block text-xs font-mono text-primary/70 bg-primary/10 px-2 py-1 rounded overflow-hidden">
                          {{ event.start_time }} - {{ event.end_time }}
                        </span>
                      </div>

                      <!-- 分类标签 -->
                      <div class="flex-shrink-0">
                        <span
                          :class="[
                            'inline-block px-2 py-0.5 rounded text-xs font-medium overflow-hidden',
                            event.category === 'discussion' ? 'bg-blue-500/20 text-blue-400' :
                            event.category === 'decision' ? 'bg-green-500/20 text-green-400' :
                            event.category === 'action' ? 'bg-orange-500/20 text-orange-400' :
                            'bg-gray-500/20 text-gray-400'
                          ]"
                        >
                          {{ event.category === 'discussion' ? '讨论' :
                             event.category === 'decision' ? '决策' :
                             event.category === 'action' ? '行动' : event.category }}
                        </span>
                      </div>

                      <!-- 内容 -->
                      <div class="flex-1 min-w-0">
                        <h5 class="text-white/90 font-medium text-sm mb-1">{{ event.headline }}</h5>
                        <p class="text-white/60 text-xs leading-relaxed">{{ event.detail }}</p>
                        <div v-if="event.speakers && event.speakers.length > 0" class="mt-2 flex flex-wrap gap-1">
                          <span
                            v-for="(speaker, idx) in event.speakers"
                            :key="'ev-speaker-' + idx"
                            class="text-xs text-white/50"
                          >
                            <i class="fa fa-user mr-1"></i>{{ speaker }}
                          </span>
                        </div>
                      </div>

                      <!-- 跳转图标 -->
                      <div class="flex-shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
                        <i class="fa fa-play-circle text-white/70 text-lg"></i>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 讨论结果 -->
                <div v-if="meetingSummary.discussionResults.agreed.length > 0 ||
                          meetingSummary.discussionResults.notAgreed.length > 0 ||
                          meetingSummary.discussionResults.actionItems.length > 0"
                     class="bg-white/5 rounded-lg p-5 border border-white/10">
                  <h3 class="text-lg font-semibold text-white mb-3 flex items-center gap-2">
                    <i class="fa fa-tasks text-accent"></i>
                    讨论结果
                  </h3>

                  <!-- 已达成共识 -->
                  <div v-if="meetingSummary.discussionResults.agreed.length > 0" class="mb-4">
                    <h4 class="text-white/80 font-medium text-sm mb-2 flex items-center gap-2">
                      <i class="fa fa-check-circle text-green-400"></i>
                      已达成共识
                    </h4>
                    <div class="space-y-2">
                      <div
                        v-for="(item, index) in meetingSummary.discussionResults.agreed"
                        :key="'agreed-' + index"
                        class="p-3 rounded bg-green-500/5 border border-green-500/20"
                      >
                        <p class="text-white/70 text-sm">{{ typeof item === 'string' ? item : item.content }}</p>
                        <div v-if="typeof item === 'object' && item" class="mt-1 flex items-center gap-2 text-xs text-white/50">
                          <span
                            v-if="item.time"
                            @click="jumpFromSummary(formatTimeToSeconds(item.time))"
                            class="cursor-pointer hover:text-primary/80 transition-colors"
                          >
                            <i class="fa fa-clock mr-1"></i>{{ item.time }}
                          </span>
                          <span v-if="item.speakers && item.speakers.length > 0">
                            <i class="fa fa-users mr-1"></i>{{ Array.isArray(item.speakers) ? item.speakers.join(', ') : item.speakers }}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>

                  <!-- 未达成共识 -->
                  <div v-if="meetingSummary.discussionResults.notAgreed.length > 0" class="mb-4">
                    <h4 class="text-white/80 font-medium text-sm mb-2 flex items-center gap-2">
                      <i class="fa fa-question-circle text-yellow-400"></i>
                      待讨论
                    </h4>
                    <div class="space-y-2">
                      <div
                        v-for="(item, index) in meetingSummary.discussionResults.notAgreed"
                        :key="'not-agreed-' + index"
                        class="p-3 rounded bg-yellow-500/5 border border-yellow-500/20"
                      >
                        <p class="text-white/70 text-sm">{{ typeof item === 'string' ? item : item.content }}</p>
                        <div v-if="typeof item === 'object' && item" class="mt-1 flex items-center gap-2 text-xs text-white/50">
                          <span
                            v-if="item.time"
                            @click="jumpFromSummary(formatTimeToSeconds(item.time))"
                            class="cursor-pointer hover:text-primary/80 transition-colors"
                          >
                            <i class="fa fa-clock mr-1"></i>{{ item.time }}
                          </span>
                          <span v-if="item.speakers && item.speakers.length > 0">
                            <i class="fa fa-users mr-1"></i>{{ Array.isArray(item.speakers) ? item.speakers.join(', ') : item.speakers }}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>

                  <!-- 行动项 -->
                  <div v-if="meetingSummary.discussionResults.actionItems.length > 0">
                    <h4 class="text-white/80 font-medium text-sm mb-2 flex items-center gap-2">
                      <i class="fa fa-clipboard-list text-orange-400"></i>
                      行动项
                    </h4>
                    <div class="space-y-2">
                      <div
                        v-for="(item, index) in meetingSummary.discussionResults.actionItems"
                        :key="'action-' + index"
                        class="p-3 rounded bg-orange-500/5 border border-orange-500/20"
                      >
                        <p class="text-white/70 text-sm">{{ item.content }}</p>
                        <div class="mt-1 flex items-center gap-3 text-xs text-white/50">
                          <span v-if="item.owner">
                            <i class="fa fa-user mr-1"></i>{{ item.owner }}
                          </span>
                          <span v-if="item.deadline">
                            <i class="fa fa-calendar mr-1"></i>{{ item.deadline }}
                          </span>
                          <span
                            v-if="item.time"
                            @click="jumpFromSummary(formatTimeToSeconds(item.time))"
                            class="cursor-pointer hover:text-primary/80 transition-colors"
                          >
                            <i class="fa fa-clock mr-1"></i>{{ item.time }}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 异常事件 -->
                <div v-if="meetingSummary.unexpectedEvents && meetingSummary.unexpectedEvents.length > 0" class="bg-white/5 rounded-lg p-5 border border-white/10">
                  <h3 class="text-lg font-semibold text-white mb-3 flex items-center gap-2">
                    <i class="fa fa-exclamation-triangle text-red-400"></i>
                    异常事件
                  </h3>
                  <div class="space-y-3">
                    <div
                      v-for="(event, index) in meetingSummary.unexpectedEvents"
                      :key="'unexpected-' + index"
                      @click="jumpFromSummary(event.start_sec)"
                      class="flex items-start gap-3 p-3 rounded bg-red-500/5 border border-red-500/20 hover:bg-red-500/10 transition-colors cursor-pointer group"
                    >
                      <!-- 时间戳 -->
                      <div class="flex-shrink-0">
                        <span class="inline-block text-xs font-mono text-red-400/70 bg-red-500/10 px-2 py-1 rounded overflow-hidden">
                          {{ event.time }}
                        </span>
                      </div>

                      <!-- 内容 -->
                      <div class="flex-1 min-w-0">
                        <h5 class="text-white/90 font-medium text-sm mb-1">{{ event.event }}</h5>
                        <p class="text-white/60 text-xs leading-relaxed">{{ event.detail }}</p>
                        <div v-if="event.source && event.source.length > 0" class="mt-2 flex flex-wrap gap-1">
                          <span
                            v-for="(source, idx) in event.source"
                            :key="'ev-source-' + idx"
                            class="text-xs text-white/50"
                          >
                            <i class="fa fa-tag mr-1"></i>{{ source }}
                          </span>
                        </div>
                      </div>

                      <!-- 跳转图标 -->
                      <div class="flex-shrink-0 opacity-0 group-hover:opacity-100 transition-opacity">
                        <i class="fa fa-play-circle text-white/70 text-lg"></i>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <!-- 对话式问答 -->
            <div v-else-if="leftActiveTab === 'chat'" class="chat-content h-full flex flex-col">
              <!-- 聊天消息区域 -->
              <div class="flex-1 overflow-y-auto space-y-4 mb-4 pr-2">
                <!-- 欢迎消息 -->
                <div class="flex items-start gap-3">
                  <div class="w-8 h-8 rounded-full bg-primary/20 flex items-center justify-center flex-shrink-0">
                    <i class="fa fa-robot text-primary text-sm"></i>
                  </div>
                  <div class="flex-1 bg-white/5 rounded-lg p-4 border border-white/10">
                    <p class="text-white/70 text-sm leading-relaxed whitespace-pre-wrap">
                      您好！我是智能会议助手。您可以问我关于这个会议的任何问题，例如：
                    </p>
                    <div class="mt-3 space-y-2">
                      <button
                        v-for="(suggestion, index) in chatSuggestions"
                        :key="index"
                        @click="sendMessage(suggestion)"
                        :disabled="chatLoading"
                        class="w-full text-left px-3 py-2 rounded bg-white/5 hover:bg-white/10 text-white/60 hover:text-white/80 text-sm transition-all border border-white/10 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:bg-white/5"
                      >
                        <i class="fa fa-question-circle mr-2 text-primary/70"></i>
                        {{ suggestion }}
                      </button>
                    </div>
                  </div>
                </div>

                <!-- 聊天历史 -->
                <div
                  v-for="(message, index) in chatMessages"
                  :key="index"
                  :class="['flex items-start gap-3', message.isUser ? 'flex-row-reverse' : '']"
                >
                  <div
                    :class="[
                      'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0',
                      message.isUser ? 'bg-accent/20' : 'bg-primary/20'
                    ]"
                  >
                    <i :class="[message.isUser ? 'fa fa-user text-accent' : 'fa fa-robot text-primary', 'text-sm']"></i>
                  </div>
                  <div
                    :class="[
                      'rounded-lg p-4 max-w-[80%]',
                      message.isUser
                        ? 'bg-accent/20 text-white/80'
                        : 'bg-white/5 text-white/70 border border-white/10'
                    ]"
                  >
                    <p class="text-sm leading-relaxed whitespace-pre-wrap">{{ message.content }}</p>
                    <!-- 参考来源 -->
                    <div v-if="message.sources && message.sources.length > 0" class="mt-2 pt-2 border-t border-white/10">
                      <p class="text-xs text-white/50 mb-1">
                        <i class="fa fa-link mr-1"></i>参考来源 ({{ message.sources.length }})：
                      </p>
                      <div class="flex flex-wrap gap-1.5">
                        <button
                          v-for="(source, index) in message.sources"
                          :key="'source-' + index"
                          @click="jumpToTime(source.start_time)"
                          class="group inline-flex items-center gap-1.5 px-2 py-1 rounded bg-white/5 hover:bg-primary/20 text-white/60 hover:text-primary text-xs transition-all border border-white/10 hover:border-primary/30 cursor-pointer"
                          title="点击跳转到视频时间点"
                        >
                          <i class="fa fa-clock text-primary/70"></i>
                          <span>{{ formatTime(source.start_time) }}</span>
                          <i class="fa fa-play text-xs opacity-50 group-hover:opacity-100 transition-opacity"></i>
                        </button>
                      </div>
                    </div>
                  </div>
                </div>

                <!-- 加载中 -->
                <div v-if="chatLoading" class="flex items-start gap-3">
                  <div class="w-8 h-8 rounded-full bg-primary/20 flex items-center justify-center flex-shrink-0">
                    <i class="fa fa-robot text-primary text-sm"></i>
                  </div>
                  <div class="bg-white/5 rounded-lg p-4 border border-white/10">
                    <div class="flex items-center gap-3 text-white/50 text-sm">
                      <div class="flex gap-1">
                        <span class="w-1.5 h-1.5 rounded-full bg-primary/60 animate-bounce" style="animation-delay: 0ms"></span>
                        <span class="w-1.5 h-1.5 rounded-full bg-primary/60 animate-bounce" style="animation-delay: 150ms"></span>
                        <span class="w-1.5 h-1.5 rounded-full bg-primary/60 animate-bounce" style="animation-delay: 300ms"></span>
                      </div>
                      <span>正在思考中...</span>
                    </div>
                  </div>
                </div>
              </div>

              <!-- 输入区域 -->
              <div class="mt-auto">
                <div class="relative">
                  <input
                    v-model="currentInput"
                    @keydown.enter="sendMessage(currentInput)"
                    type="text"
                    placeholder="输入您的问题..."
                    class="w-full bg-white/5 border border-white/10 rounded-lg px-4 py-3 pr-24 text-white placeholder-white/40 focus:outline-none focus:ring-2 focus:ring-primary/50 focus:border-transparent transition-all"
                  >
                  <div class="absolute right-2 top-1/2 transform -translate-y-1/2 flex items-center gap-1">
                    <button
                      @click="clearChat"
                      class="px-3 py-1.5 rounded bg-white/5 hover:bg-white/10 text-white/60 hover:text-white/80 text-xs transition-all"
                      title="清空对话"
                    >
                      <i class="fa fa-trash-alt"></i>
                    </button>
                    <button
                      @click="sendMessage(currentInput)"
                      :disabled="!currentInput.trim() || chatLoading"
                      class="px-3 py-1.5 rounded bg-primary/20 hover:bg-primary/30 text-primary text-xs transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      <i class="fa fa-paper-plane"></i>
                    </button>
                  </div>
                </div>
                <p class="text-white/40 text-xs mt-2 text-center">
                  按 Enter 发送，Shift + Enter 换行
                </p>
              </div>
            </div>
          </div>
        </div>

        <!-- 右侧容器：录像/逐字稿 -->
        <div class="glass-effect rounded-xl overflow-hidden flex flex-col">
          <!-- 切换栏 -->
          <div class="flex border-b border-white/10 flex-shrink-0">
            <button
              v-for="tab in rightTabs"
              :key="tab.value"
              @click="rightActiveTab = tab.value"
              :class="[
                'flex-1 px-6 py-4 text-sm font-medium transition-all duration-200 flex items-center justify-center gap-2',
                rightActiveTab === tab.value
                  ? 'text-primary bg-primary/5 border-b-2 border-primary'
                  : 'text-white/60 hover:text-white/80 hover:bg-white/5'
              ]"
            >
              <i :class="tab.icon"></i>
              <span>{{ tab.label }}</span>
            </button>
          </div>

          <!-- 内容区域 -->
          <div class="p-6 flex-1 overflow-y-auto overflow-x-hidden min-h-0">
            <!-- 录像播放器 -->
            <div v-if="rightActiveTab === 'video'" class="video-content">
              <!-- 主播放器 -->
              <VideoPlayer
                v-if="currentVideo"
                :src="currentVideo.url"
                :title="currentVideo.title"
                @timeupdate="onVideoTimeUpdate"
                ref="mainPlayer"
              />

              <!-- 加载中 -->
              <div v-else class="flex items-center justify-center py-20">
                <div class="text-center">
                  <i class="fa fa-spinner fa-spin text-primary text-3xl mb-3"></i>
                  <p class="text-white/60 text-sm">正在加载视频...</p>
                </div>
              </div>

              <!-- 副播放器列表 -->
              <div v-if="videoStreams.length > 1" class="grid gap-3 mt-3" :class="getVideoGridClass()">
                <button
                  v-for="video in videoStreams"
                  :key="video.id"
                  @click="switchVideo(video)"
                  :class="[
                    'relative rounded-lg overflow-hidden border-2 transition-all group',
                    currentVideo.id === video.id
                      ? 'border-primary shadow-lg shadow-primary/20'
                      : 'border-white/10 hover:border-white/30'
                  ]"
                  style="aspect-ratio: 16/9;"
                >
                  <!-- 视频预览 -->
                  <div v-if="video.url" class="absolute inset-0 bg-black">
                    <video
                      :ref="el => { if (el) previewPlayers[video.id] = el }"
                      :src="video.url"
                      class="w-full h-full object-cover"
                      :muted="true"
                      :autoplay="false"
                      :playsinline="true"
                      preload="metadata"
                    ></video>
                  </div>

                  <!-- 无视频时显示占位符 -->
                  <div v-else class="absolute inset-0 bg-black/80 flex items-center justify-center">
                    <div class="text-center">
                      <i class="fa fa-video text-white/40 text-2xl mb-2 group-hover:text-primary/70 transition-colors"></i>
                      <p class="text-white/60 text-xs">{{ video.title }}</p>
                    </div>
                  </div>

                  <!-- 播放中标记 -->
                  <div v-if="currentVideo.id === video.id && isPlaying" class="absolute top-2 right-2 w-2 h-2 rounded-full bg-primary animate-pulse"></div>

                  <!-- 当前播放指示器 -->
                  <div v-if="currentVideo.id === video.id" class="absolute inset-0 bg-primary/20 pointer-events-none"></div>

                  <!-- 悬停遮罩和切换提示 -->
                  <div class="absolute inset-0 bg-primary/30 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center">
                    <div class="text-center">
                      <i class="fa fa-exchange-alt text-white text-lg mb-1"></i>
                      <p class="text-white text-xs">点击切换</p>
                    </div>
                  </div>
                </button>
              </div>
            </div>

            <!-- 逐字稿 -->
            <div v-else-if="rightActiveTab === 'transcript'" class="transcript-content h-full flex flex-col">
              <!-- 加载中状态 -->
              <div v-if="transcriptsLoading" class="flex-1 flex items-center justify-center">
                <div class="text-center">
                  <i class="fa fa-spinner fa-spin text-primary text-3xl mb-3"></i>
                  <p class="text-white/60 text-sm">正在加载逐字稿...</p>
                </div>
              </div>

              <!-- 错误状态 -->
              <div v-else-if="transcriptsError" class="flex-1 flex items-center justify-center">
                <div class="text-center">
                  <i class="fa fa-exclamation-circle text-red-400 text-3xl mb-3"></i>
                  <p class="text-white/60 text-sm mb-2">加载逐字稿失败</p>
                  <p class="text-white/40 text-xs">{{ transcriptsError }}</p>
                  <button
                    @click="loadTranscripts"
                    class="mt-4 px-4 py-2 rounded bg-primary/20 hover:bg-primary/30 text-primary text-sm transition-all"
                  >
                    <i class="fa fa-redo mr-2"></i>重试
                  </button>
                </div>
              </div>

              <!-- 空状态 -->
              <div v-else-if="transcriptSegments.length === 0" class="flex-1 flex items-center justify-center">
                <div class="text-center">
                  <i class="fa fa-file-alt text-white/20 text-3xl mb-3"></i>
                  <p class="text-white/40 text-sm">暂无逐字稿数据</p>
                </div>
              </div>

              <!-- 时间轴 -->
              <div v-else ref="transcriptContainer" class="flex-1 overflow-y-auto overflow-x-hidden pr-2 space-y-4">
                <div
                  v-for="(segment, index) in transcriptSegments"
                  :key="segment.id || index"
                  :data-transcript-index="index"
                  class="flex gap-3 p-3 rounded-lg hover:bg-white/5 transition-colors cursor-pointer border border-transparent hover:border-white/10"
                  @click="jumpToTime(segment.start_time)"
                >
                  <!-- 时间戳 -->
                  <div class="flex-shrink-0">
                    <span class="inline-block text-xs font-mono text-primary/70 bg-primary/10 px-2 py-1 rounded overflow-hidden">
                      {{ formatTime(segment.start_time) }}
                    </span>
                  </div>

                  <!-- 内容 -->
                  <div class="flex-1 min-w-0">
                    <!-- 说话人 -->
                    <div class="flex items-center gap-2 mb-1">
                      <div
                        :class="[
                          'inline-flex w-6 h-6 rounded-full items-center justify-center text-xs font-medium overflow-hidden',
                          getSpeakerColor(segment.participant?.name || 'Unknown')
                        ]"
                      >
                        {{ (segment.participant?.name || 'Unknown').charAt(0) }}
                      </div>
                      <span class="text-white/80 text-sm font-medium">{{ segment.participant?.name || 'Unknown' }}</span>
                    </div>

                    <!-- 文本 -->
                    <p class="text-white/60 text-sm leading-relaxed pl-8">
                      {{ segment.text }}
                    </p>
                  </div>

                  <!-- 跳转按钮 -->
                  <div class="flex-shrink-0 flex items-center">
                    <button class="w-8 h-8 rounded bg-white/5 hover:bg-white/10 text-white/50 hover:text-white/70 transition-all flex items-center justify-center">
                      <i class="fa fa-play text-xs"></i>
                    </button>
                  </div>
                </div>
              </div>

              <!-- 底部导航 -->
              <div class="mt-4 pt-4 border-t border-white/10 flex items-center justify-between">
                <div class="text-white/50 text-sm">
                  <i class="fa fa-comment-alt mr-2"></i>
                  共 {{ transcriptSegments.length }} 条记录
                </div>
                <!-- 暂时注释掉导出和搜索按钮
                <div class="flex items-center gap-2">
                  <button class="px-3 py-1.5 rounded bg-white/5 hover:bg-white/10 text-white/60 hover:text-white/80 text-xs transition-all">
                    <i class="fa fa-download mr-1"></i>导出
                  </button>
                  <button class="px-3 py-1.5 rounded bg-white/5 hover:bg-white/10 text-white/60 hover:text-white/80 text-xs transition-all">
                    <i class="fa fa-search mr-1"></i>搜索
                  </button>
                </div>
                -->
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import VideoPlayer from '../components/VideoPlayer.vue'
import { fetchTranscripts, fetchMeetingDetail, fetchMeetingSummary, fetchMeetingVideos } from '../api/meeting.js'
import { searchChat } from '../api/chat.js'
import { API_BASE_URL } from '../api/config.js'

// 接收路由传递的参数
const props = defineProps({
  id: {
    type: String,
    default: 'demo_meeting_001'
  }
})

const router = useRouter()

// 播放器引用
const mainPlayer = ref(null)
const previewPlayers = ref({})
const transcriptContainer = ref(null)

// 使用路由传递的会议ID
const meetingId = ref(props.id)

// 会议信息（从API获取）
const meetingInfo = ref({
  title: '',
  description: '',
  date: '',
  duration: '',
  cameraCount: 0,
  participantsCount: 0,
  keywords: [],
  summary: '',
  timeline: []
})
const meetingLoading = ref(false)
const meetingError = ref(null)

// 会议总结数据
const meetingSummary = ref({
  meetingTopic: '',
  summary: '',
  keyDiscussions: [],
  timeline: [],
  discussionResults: {
    agreed: [],
    notAgreed: [],
    actionItems: []
  },
  unexpectedEvents: []
})
const summaryLoading = ref(false)
const summaryError = ref(null)

// 左侧标签页
const leftTabs = ref([
  { label: '总结', value: 'summary', icon: 'fa fa-file-alt' },
  { label: '提问', value: 'chat', icon: 'fa fa-comments' }
])
const leftActiveTab = ref('summary')

// 右侧标签页
const rightTabs = ref([
  { label: '录像', value: 'video', icon: 'fa fa-video' },
  { label: '逐字稿', value: 'transcript', icon: 'fa fa-file-text' }
])
const rightActiveTab = ref('video')

// 视频流数据（每个摄像头不同的10秒测试视频）
const videoStreams = ref([])
const currentVideo = ref(null)

// 视频切换锁，防止快速连续切换
const isSwitchingVideo = ref(false)

// 根据摄像头数量生成视频流（已弃用，改用 loadVideoStreams）
function generateVideoStreams(cameraCount) {
  const testVideos = [
    'https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/720/Big_Buck_Bunny_720_10s_1MB.mp4',
    'https://test-videos.co.uk/vids/sintel/mp4/h264/720/Sintel_720_10s_5MB.mp4',
    'https://test-videos.co.uk/vids/jellyfish/mp4/h264/720/Jellyfish_720_10s_1MB.mp4',
    'https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_1MB.mp4'
  ]

  const streams = []
  for (let i = 0; i < cameraCount; i++) {
    streams.push({
      id: i + 1,
      title: `摄像头${i + 1}`,
      url: testVideos[i % testVideos.length]
    })
  }

  return streams
}

// 加载真实的视频流
async function loadVideoStreams() {
  if (!meetingId.value) return

  try {
    const data = await fetchMeetingVideos(meetingId.value)
    if (data && data.length > 0) {
      // 将 API 数据转换为视频流格式
      const streams = data.map((camera, index) => {
        const cameraId = camera.camera_id
        // 构造 HLS 流 URL
        const hlsUrl = `${API_BASE_URL}/videos/recordings/${meetingId.value}/hls/${cameraId}/stream.m3u8`

        return {
          id: index + 1,
          cameraId: cameraId,
          title: `摄像头${index + 1}`,
          url: hlsUrl,
          totalDuration: camera.total_duration,
          segments: camera.segments
        }
      })

      videoStreams.value = streams
      currentVideo.value = streams[0]

      console.log('成功加载视频流:', streams.length, '个摄像头')
      console.log('主视频源:', currentVideo.value.url)
    } else {
      console.log('未获取到视频流，使用测试视频')
      // 如果 API 返回空，回退到测试视频
      videoStreams.value = generateVideoStreams(1)
      currentVideo.value = videoStreams.value[0]
    }
  } catch (error) {
    console.error('加载视频流失败，使用测试视频:', error)
    // 出错时回退到测试视频
    videoStreams.value = generateVideoStreams(1)
    currentVideo.value = videoStreams.value[0]
  }
}

// 视频播放状态
const isPlaying = ref(false)
const videoCurrentTime = ref(0) // 当前播放时间（秒）
const videoDuration = ref(2700) // 视频总时长（秒），45分钟

// 逐字稿数据
const transcriptSegments = ref([])
const transcriptsLoading = ref(false)
const transcriptsError = ref(null)

// 加载会议详情
async function loadMeetingDetail() {
  if (!meetingId.value) return

  meetingLoading.value = true
  meetingError.value = null

  try {
    const data = await fetchMeetingDetail(meetingId.value)
    if (data) {
      // 格式化日期
      const startDate = new Date(data.start_time)
      const endDate = new Date(data.end_time)
      const formatDate = (date) => {
        return date.toLocaleString('zh-CN', {
          year: 'numeric',
          month: 'long',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit'
        })
      }

      // 格式化时长
      const formatDuration = (seconds) => {
        const hours = Math.floor(seconds / 3600)
        const minutes = Math.floor((seconds % 3600) / 60)
        if (hours > 0) {
          return `${hours}小时${minutes}分`
        } else {
          return `${minutes}分钟`
        }
      }

      // 更新会议信息
      meetingInfo.value = {
        title: data.title || '未命名会议',
        description: data.description || '',
        date: `${formatDate(startDate)} - ${formatDate(endDate)}`,
        duration: formatDuration(data.duration_seconds),
        cameraCount: data.cameras_count || 0,
        participantsCount: data.participants_count || 0,
        keywords: [], // API暂未提供
        summary: data.description || '暂无摘要',
        timeline: [] // API暂未提供
      }

      console.log('成功加载会议详情:', data.title)
    }
  } catch (error) {
    console.error('加载会议详情失败:', error)
    meetingError.value = error.message
  } finally {
    meetingLoading.value = false
  }
}

// 加载会议总结
async function loadMeetingSummary() {
  if (!meetingId.value) return

  summaryLoading.value = true
  summaryError.value = null

  try {
    const data = await fetchMeetingSummary(meetingId.value)
    if (data && data.full_summaries && data.full_summaries.length > 0) {
      // 获取最新的完整总结（第一个）
      const latestSummary = data.full_summaries[0]
      const content = latestSummary.content

      // 解析总结数据
      meetingSummary.value = {
        meetingTopic: content.meeting_topic || '未命名主题',
        summary: content.summary || '暂无总结',
        keyDiscussions: content.key_discussions || [],
        timeline: content.timeline || [],
        discussionResults: {
          agreed: content.discussion_results?.agreed || [],
          notAgreed: content.discussion_results?.not_agreed || [],
          actionItems: content.discussion_results?.action_items || []
        },
        unexpectedEvents: content.unexpected_events || []
      }

      console.log('成功加载会议总结:', meetingSummary.value.meetingTopic)
      console.log('关键讨论数:', meetingSummary.value.keyDiscussions.length)
      console.log('时间线事件数:', meetingSummary.value.timeline.length)
    } else {
      console.log('暂无会议总结数据')
    }
  } catch (error) {
    console.error('加载会议总结失败:', error)
    summaryError.value = error.message
  } finally {
    summaryLoading.value = false
  }
}

// 加载转录文本
async function loadTranscripts() {
  if (!meetingId.value) return

  transcriptsLoading.value = true
  transcriptsError.value = null

  try {
    const data = await fetchTranscripts(meetingId.value)
    transcriptSegments.value = data
    console.log('成功加载转录文本:', data.length, '条')
  } catch (error) {
    console.error('加载转录文本失败:', error)
    transcriptsError.value = error.message
  } finally {
    transcriptsLoading.value = false
  }
}

// 页面加载时获取数据
onMounted(() => {
  loadMeetingDetail()
  loadMeetingSummary()
  loadVideoStreams()
  loadTranscripts()
})

// 聊天相关
const chatMessages = ref([])
const chatSuggestions = ref([
  '会议中途有谁离开了座位？',
  '在会上提到了哪些个存储厂商的名字？',
  'PPT有没有关于HBM的结构示意图的内容？',
  '会议最终形成了哪些对汇报内容优化建议？'
])
const currentInput = ref('')
const chatLoading = ref(false)

// 切换视频
async function switchVideo(video) {
  // 如果正在切换，忽略新的切换请求
  if (isSwitchingVideo.value) {
    console.log('正在切换中，忽略新的切换请求')
    return
  }

  // 如果点击的是当前视频，不做任何事
  if (currentVideo.value.id === video.id) {
    return
  }

  // 设置切换锁
  isSwitchingVideo.value = true

  try {
    // 保存当前播放状态和时间
    const wasPlaying = isPlaying.value
    const currentTime = videoCurrentTime.value

    console.log(`切换到摄像头 ${video.id}, 当前播放: ${wasPlaying}, 时间: ${currentTime}`)

    // 先暂停当前视频，忽略可能的错误
    if (mainPlayer.value) {
      try {
        mainPlayer.value.pause()
      } catch (e) {
        console.log('暂停旧视频时出错（已忽略）:', e.message)
      }
    }

    // 切换视频源
    currentVideo.value = video

    // 等待 Vue 更新 DOM（VideoPlayer 组件重新挂载）
    await nextTick()

    // 等待 VideoPlayer 初始化并加载新视频
    if (mainPlayer.value) {
      try {
        // 如果之前在播放，等待加载完成后恢复播放
        if (wasPlaying) {
          console.log('等待视频加载并恢复播放...')
          await mainPlayer.value.loadAndPlay(currentTime)
          console.log('视频切换成功，继续播放')
        } else {
          // 如果之前没在播放，只设置时间，不播放
          await mainPlayer.value.waitForLoad()
          mainPlayer.value.seek(currentTime)
          console.log('视频切换成功，保持暂停状态')
        }
      } catch (error) {
        // 忽略 AbortError（用户快速切换导致的正常中断）
        if (error.name === 'AbortError') {
          console.log('播放请求被中断（正常情况）')
        } else {
          console.error('视频切换失败:', error)
        }

        // 失败时至少设置时间，不要影响后续切换
        try {
          await mainPlayer.value.waitForLoad()
          mainPlayer.value.seek(currentTime)
        } catch (e) {
          // 忽略设置时间的错误，确保锁被释放
          console.log('设置时间失败（已忽略）:', e.message)
        }
      }
    } else {
      console.error('VideoPlayer 组件未就绪')
    }
  } finally {
    // 确保锁被释放
    isSwitchingVideo.value = false
    console.log('视频切换完成，锁已释放')
  }
}

// 视频时间更新处理
function onVideoTimeUpdate(time) {
  videoCurrentTime.value = time

  // 获取主播放器的播放状态
  const mainVideo = mainPlayer.value?.video
  const shouldPlay = !mainVideo?.paused

  // 同步所有副播放器的时间和播放状态
  Object.values(previewPlayers.value).forEach(video => {
    if (video && video !== mainVideo) {
      // 同步时间
      if (Math.abs(video.currentTime - time) > 0.5) {
        video.currentTime = time
      }

      // 同步播放/暂停状态
      if (shouldPlay && video.paused && video.readyState >= 2) {
        video.play().catch(err => {
          // 某些浏览器可能阻止自动播放，忽略错误
          console.log('副播放器自动播放被阻止:', err)
        })
      } else if (!shouldPlay && !video.paused) {
        video.pause()
      }
    }
  })

  // 更新播放状态
  isPlaying.value = shouldPlay
}

// 跳转到指定时间（从 Timeline 点击）
function jumpToVideoTime(seconds) {
  videoCurrentTime.value = seconds
  if (mainPlayer.value) {
    mainPlayer.value.seek(seconds)
    mainPlayer.value.pause()  // 跳转后暂停
  }
  console.log('跳转到视频时间:', formatTime(seconds))
}

// 找到最接近指定时间的逐字稿段落索引
function findNearestTranscriptIndex(targetTime) {
  if (!transcriptSegments.value || transcriptSegments.value.length === 0) {
    return -1
  }

  let nearestIndex = 0
  let minDiff = Math.abs(transcriptSegments.value[0].start_time - targetTime)

  for (let i = 1; i < transcriptSegments.value.length; i++) {
    const diff = Math.abs(transcriptSegments.value[i].start_time - targetTime)
    if (diff < minDiff) {
      minDiff = diff
      nearestIndex = i
    }
  }

  return nearestIndex
}

// 滚动到指定的逐字稿段落
function scrollToTranscript(index) {
  // 只有在逐字稿标签激活时才滚动
  if (rightActiveTab.value !== 'transcript') {
    return
  }

  // 需要等待 DOM 更新
  setTimeout(() => {
    const container = transcriptContainer.value
    if (!container) return

    const transcriptElements = container.querySelectorAll('[data-transcript-index]')
    const targetElement = transcriptElements[index]

    if (targetElement) {
      // 计算滚动位置（让目标元素在容器中间）
      const containerHeight = container.clientHeight
      const elementTop = targetElement.offsetTop
      const elementHeight = targetElement.offsetHeight
      const scrollTop = elementTop - containerHeight / 2 + elementHeight / 2

      // 平滑滚动
      container.scrollTo({
        top: scrollTop,
        behavior: 'smooth'
      })

      // 高亮显示
      targetElement.classList.add('bg-primary/20')
      setTimeout(() => {
        targetElement.classList.remove('bg-primary/20')
      }, 2000)
    }
  }, 100)
}

// 跳转函数（从左侧总结/时间线点击）
function jumpFromSummary(seconds) {
  // 跳转视频时间
  jumpToVideoTime(seconds)

  // 跳转到逐字稿对应段落（不切换标签）
  const nearestIndex = findNearestTranscriptIndex(seconds)
  if (nearestIndex >= 0) {
    scrollToTranscript(nearestIndex)
  }
}

// 跳转到指定时间（从逐字稿/参考来源点击）
function jumpToTime(timestamp) {
  // 根据当前标签页决定跳转行为
  if (rightActiveTab.value === 'transcript') {
    // 当前在逐字稿标签页：只滚动到对应的逐字稿段落
    const nearestIndex = findNearestTranscriptIndex(timestamp)
    if (nearestIndex >= 0) {
      scrollToTranscript(nearestIndex)
    }
  } else {
    // 当前在视频标签页：使用 jumpFromSummary 逻辑（跳转视频 + 高亮逐字稿）
    jumpFromSummary(timestamp)
  }
}

// 格式化时间（支持小时、分钟、秒）
function formatTime(seconds) {
  const hrs = Math.floor(seconds / 3600)
  const mins = Math.floor((seconds % 3600) / 60)
  const secs = Math.floor(seconds % 60)

  if (hrs > 0) {
    return `${hrs.toString().padStart(2, '0')}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  } else {
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  }
}

// 将时间字符串（如 "00:25" 或 "01:17:51"）转换为秒数
function formatTimeToSeconds(timeString) {
  const parts = timeString.split(':').map(Number)
  if (parts.length === 3) {
    // HH:MM:SS 格式
    return parts[0] * 3600 + parts[1] * 60 + parts[2]
  } else if (parts.length === 2) {
    // MM:SS 格式
    return parts[0] * 60 + parts[1]
  }
  return 0
}

// 获取说话人颜色
function getSpeakerColor(speaker) {
  const colors = [
    'bg-blue-500/20 text-blue-400',
    'bg-green-500/20 text-green-400',
    'bg-purple-500/20 text-purple-400',
    'bg-orange-500/20 text-orange-400',
    'bg-pink-500/20 text-pink-400'
  ]
  const index = speaker.charCodeAt(0) % colors.length
  return colors[index]
}

// 根据摄像头数量获取网格布局类
function getVideoGridClass() {
  const count = videoStreams.value.length
  if (count === 2) return 'grid-cols-2'
  if (count === 3) return 'grid-cols-3'
  if (count >= 4) return 'grid-cols-2 md:grid-cols-4'
  return 'grid-cols-2'
}

// 发送消息
async function sendMessage(text) {
  if (!text || !text.trim()) return

  // 防止在上一次请求未完成时提交新请求
  if (chatLoading.value) {
    console.log('请求正在进行中，忽略新的提交')
    return
  }

  // 添加用户消息
  chatMessages.value.push({
    isUser: true,
    content: text
  })

  // 清空输入
  currentInput.value = ''

  // 调用真实 API
  chatLoading.value = true

  // 构造请求参数
  const requestParams = {
    query: text,
    meeting_id: meetingId.value,
    top_k: 5
    // 注意：不传 session_id，测试临时对话
  }

  console.log('=== 聊天请求 ===')
  console.log('请求参数:', JSON.stringify(requestParams, null, 2))
  console.log('请求时间:', new Date().toLocaleString())

  try {
    const result = await searchChat(requestParams)

    console.log('=== 聊天响应 ===')
    console.log('响应时间:', new Date().toLocaleString())
    console.log('完整响应:', JSON.stringify(result, null, 2))

    if (result.success) {
      console.log('✅ 请求成功')
      console.log('AI 回复:', result.answer)
      console.log('参考来源数量:', result.sources?.length || 0)

      // 成功获取回复
      chatMessages.value.push({
        isUser: false,
        content: result.answer,
        sources: result.sources && result.sources.length > 0 ? result.sources : null
      })
    } else {
      console.log('❌ 请求失败')
      console.log('错误信息:', result.error)

      // API 返回错误
      chatMessages.value.push({
        isUser: false,
        content: `抱歉，${result.error || '回答问题时出现了问题'}`
      })
    }
  } catch (error) {
    // 请求异常
    console.error('=== 聊天请求异常 ===')
    console.error('异常时间:', new Date().toLocaleString())
    console.error('异常详情:', error)
    chatMessages.value.push({
      isUser: false,
      content: '抱歉，网络连接出现问题，请稍后重试。'
    })
  } finally {
    chatLoading.value = false
    console.log('=== 请求结束 ===\n')
  }
}

// 清空对话
function clearChat() {
  chatMessages.value = []
}

// 返回
function goBack() {
  router.push('/meetings')
}
</script>

<style scoped>
/* 确保页面没有滚动条 */
:deep(body) {
  overflow: hidden;
}

/* 隐藏横向滚动条 */
* {
  overflow-x: hidden !important;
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
</style>
