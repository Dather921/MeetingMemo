<template>
  <button
    @click="toggleTheme"
    class="theme-toggle"
    :class="[`theme-toggle-${theme}`]"
    :title="isDark ? '切换到白天模式' : '切换到夜晚模式'"
  >
    <i :class="isDark ? 'fa fa-sun' : 'fa fa-moon'"></i>
  </button>
</template>

<script setup>
import { useTheme } from '../composables/useTheme'

const { theme, toggleTheme, isDark } = useTheme()
</script>

<style scoped>
.theme-toggle {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.3s ease;
  border: 1px solid;
  cursor: pointer;
}

/* 暗色模式 */
.theme-toggle-dark {
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.7);
}

.theme-toggle-dark:hover {
  background: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.9);
}

/* 亮色模式 */
.theme-toggle-light {
  background: rgba(0, 0, 0, 0.03);
  border-color: rgba(0, 0, 0, 0.08);
  color: rgba(0, 0, 0, 0.6);
}

.theme-toggle-light:hover {
  background: rgba(0, 0, 0, 0.06);
  color: rgba(0, 0, 0, 0.8);
}

.theme-toggle i {
  font-size: 16px;
}
</style>
