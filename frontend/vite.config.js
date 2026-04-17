import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const isProduction = mode === 'production'
  const disableHMR = isProduction || process.env.DISABLE_HMR === 'true'

  return {
    plugins: [vue()],

    server: {
      port: 3000,
      host: '0.0.0.0',
      strictPort: true,
      open: true,
      openPage: '/',

      // HMR 配置 - 修复页面自动刷新问题
      hmr: disableHMR ? false : {
        protocol: 'ws',
        host: 'localhost',
        port: 24678,
        clientPort: 3000,
        // 减少超时时间，从120秒降到30秒
        timeout: 30000,
        // 显示错误覆盖层，而不是静默失败后刷新页面
        overlay: true,
      },

      // 使用轮询监听文件变化（提高稳定性）
      watch: {
        usePolling: true,
        interval: 1000,
        ignored: ['**/node_modules/**', '**/.git/**', '**/dist/**']
      },

      // CORS 配置
      cors: true,

      // 代理配置
      proxy: {
        '/api': {
          target: 'http://localhost:8000',
          changeOrigin: true,
          secure: false,
          rewrite: (path) => path,
          // SSE 等流式响应需要关闭缓冲，否则心跳数据被缓存导致连接断开
          buffer: false
        },
        '/videos': {
          target: 'http://localhost:8000',
          changeOrigin: true,
          secure: false,
          rewrite: (path) => path,
          timeout: 60000,
          buffer: false
        }
      }
    },

    optimizeDeps: {
      include: ['vue', 'vue-router'],
      force: false
    },

    build: {
      sourcemap: false,
      minify: 'esbuild',
      target: 'es2015',
      outDir: 'dist',
      assetsDir: 'assets',
      rollupOptions: {
        output: {
          manualChunks: {
            'vendor': ['vue', 'vue-router']
          }
        }
      }
    },

    clearScreen: false
  }
})
