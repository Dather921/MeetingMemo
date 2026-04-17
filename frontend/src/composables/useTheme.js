import { ref, watch } from 'vue'

// 主题类型
export const THEMES = {
  LIGHT: 'light',
  DARK: 'dark'
}

// LocalStorage key
const THEME_KEY = 'meeting-theme'

// 当前主题（从 localStorage 读取，默认亮色）
const currentTheme = ref(localStorage.getItem(THEME_KEY) || THEMES.LIGHT)

// 监听主题变化，自动保存
watch(currentTheme, (newTheme) => {
  localStorage.setItem(THEME_KEY, newTheme)
  applyTheme(newTheme)
})

// 应用主题到 DOM
function applyTheme(theme) {
  const root = document.documentElement

  if (theme === THEMES.LIGHT) {
    root.classList.remove('dark')
    root.classList.add('light')
  } else {
    root.classList.remove('light')
    root.classList.add('dark')
  }
}

// 初始化主题
export function useTheme() {
  // 切换主题
  const toggleTheme = () => {
    currentTheme.value = currentTheme.value === THEMES.DARK
      ? THEMES.LIGHT
      : THEMES.DARK
  }

  // 设置主题
  const setTheme = (theme) => {
    if (Object.values(THEMES).includes(theme)) {
      currentTheme.value = theme
    }
  }

  // 初始化时应用主题
  applyTheme(currentTheme.value)

  return {
    theme: currentTheme,
    isDark: () => currentTheme.value === THEMES.DARK,
    isLight: () => currentTheme.value === THEMES.LIGHT,
    toggleTheme,
    setTheme
  }
}
