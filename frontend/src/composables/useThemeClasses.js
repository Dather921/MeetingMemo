import { computed } from 'vue'
import { useTheme } from './useTheme'

/**
 * 主题相关的工具函数
 */
export function useThemeClasses() {
  const { theme } = useTheme()

  // 是否为暗色主题
  const isDark = computed(() => theme.value === 'dark')

  // 背景类
  const bgClass = computed(() =>
    isDark.value ? 'bg-white/5' : 'bg-black/5'
  )

  const hoverBgClass = computed(() =>
    isDark.value ? 'hover:bg-white/10' : 'hover:bg-black/5'
  )

  // 文本类
  const textPrimaryClass = computed(() =>
    isDark.value ? 'text-white/90' : 'text-gray-900'
  )

  const textSecondaryClass = computed(() =>
    isDark.value ? 'text-white/70' : 'text-gray-600'
  )

  const textTertiaryClass = computed(() =>
    isDark.value ? 'text-white/60' : 'text-gray-500'
  )

  const textQuaternaryClass = computed(() =>
    isDark.value ? 'text-white/50' : 'text-gray-400'
  )

  // 边框类
  const borderClass = computed(() =>
    isDark.value ? 'border-white/10' : 'border-gray-200'
  )

  const hoverBorderClass = computed(() =>
    isDark.value ? 'hover:border-white/30' : 'hover:border-gray-300'
  )

  // 按钮样式
  const buttonBgClass = computed(() =>
    isDark.value ? 'bg-white/5' : 'bg-gray-100'
  )

  const buttonHoverBgClass = computed(() =>
    isDark.value ? 'hover:bg-white/10' : 'hover:bg-gray-200'
  )

  return {
    isDark,
    bgClass,
    hoverBgClass,
    textPrimaryClass,
    textSecondaryClass,
    textTertiaryClass,
    textQuaternaryClass,
    borderClass,
    hoverBorderClass,
    buttonBgClass,
    buttonHoverBgClass
  }
}
