# API 配置使用指南

## 📁 文件结构

```
src/api/
├── config.js       # API 全局配置（集中管理）
├── meeting.js      # 会议相关 API
├── status.js       # 状态相关 API
└── README.md       # 本文档
```

## 🚀 快速开始

### 1. 导入配置

```javascript
// 方式1：导入特定配置（推荐）
import { API_BASE_URL, API_TIMEOUT, API_ENDPOINTS } from '@/api/config.js'

// 方式2：导入所有配置
import apiConfig from '@/api/config.js'
const { API_BASE_URL, API_TIMEOUT } = apiConfig
```

### 2. 使用配置

#### 基础 URL

```javascript
import { API_BASE_URL } from '@/api/config.js'

// 使用环境变量自动处理
fetch(`${API_BASE_URL}/api/meeting/`)
```

#### 超时配置

```javascript
import { API_TIMEOUT } from '@/api/config.js'

// 为不同类型的请求设置超时
const controller = new AbortController()
setTimeout(() => controller.abort(), API_TIMEOUT.DEFAULT)

fetch('/api/meeting/', { signal: controller.signal })
```

#### API 端点

```javascript
import { API_ENDPOINTS } from '@/api/config.js'

// 使用预定义的端点（避免硬编码）
fetch(API_ENDPOINTS.MEETINGS)
fetch(API_ENDPOINTS.MEETING_DETAIL('meeting_123'))
fetch(API_ENDPOINTS.MEETING_VIDEOS('meeting_123'))
```

#### WebSocket 配置

```javascript
import { WS_CONFIG } from '@/api/config.js'

const ws = new WebSocket(`${WS_CONFIG.BASE_URL}/ws`)

// 自动重连
if (WS_CONFIG.RECONNECT) {
  // ... 重连逻辑
}
```

## 📝 配置项说明

### API_BASE_URL
```javascript
// 开发环境：使用 Vite 代理（空字符串）
// 生产环境：需要修改为实际 API 地址
API_BASE_URL: string
```

### API_TIMEOUT
```javascript
{
  DEFAULT: 30000,   // 普通请求 30 秒
  UPLOAD: 120000,   // 文件上传 120 秒
  VIDEO: 60000,     // 视频加载 60 秒
  STREAM: 300000    // 流式传输 5 分钟
}
```

### API_RETRY
```javascript
{
  MAX_RETRIES: 3,              // 最大重试次数
  RETRY_DELAY: 1000,           // 重试延迟 1 秒
  RETRY_STATUS_CODES: [...]    // 需要重试的状态码
}
```

### API_ENDPOINTS
```javascript
{
  // 会议相关
  MEETINGS: '/api/meeting/',
  MEETING_DETAIL: (id) => `/api/meeting/${id}`,
  MEETING_SUMMARY: (id) => `/api/meeting/${id}/summary`,
  MEETING_VIDEOS: (id) => `/api/meeting/${id}/videos`,

  // 视频相关
  VIDEO_HLS_STREAM: (meetingId, cameraId) =>
    `/videos/recordings/${meetingId}/hls/${cameraId}/stream.m3u8`
}
```

## 🔧 如何添加新配置

### 添加新的超时配置

```javascript
// config.js
export const API_TIMEOUT = {
  DEFAULT: 30000,
  UPLOAD: 120000,
  VIDEO: 60000,
  STREAM: 300000,
  YOUR_NEW_TIMEOUT: 15000  // 添加新配置
}
```

### 添加新的 API 端点

```javascript
// config.js
export const API_ENDPOINTS = {
  // ... 现有配置
  YOUR_NEW_ENDPOINT: (id) => `/api/your-resource/${id}`,
  YOUR_NEW_ENDPOINT_LIST: '/api/your-resource/'
}
```

### 添加新的配置类别

```javascript
// config.js

// 你的新配置类别
export const YOUR_NEW_CONFIG = {
  OPTION_1: 'value1',
  OPTION_2: 'value2'
}

// 记得在 default export 中添加
export default {
  // ... 现有导出
  YOUR_NEW_CONFIG
}
```

## 📦 最佳实践

### ✅ 推荐做法

```javascript
// 1. 使用预定义端点，避免硬编码
import { API_ENDPOINTS } from '@/api/config.js'
fetch(API_ENDPOINTS.MEETING_DETAIL(id))

// 2. 使用超时配置
import { API_TIMEOUT } from '@/api/config.js'
setTimeout(() => controller.abort(), API_TIMEOUT.VIDEO)

// 3. 使用环境判断
import { API_BASE_URL } from '@/api/config.js'
// 自动处理开发/生产环境
```

### ❌ 不推荐做法

```javascript
// 1. 硬编码 URL
fetch('http://localhost:8000/api/meeting/')  // ❌

// 2. 硬编码端点
fetch(`/api/meeting/${id}/summary`)  // ❌

// 3. 硬编码超时
setTimeout(() => controller.abort(), 30000)  // ❌
```

## 🌍 环境配置

### 开发环境
```javascript
// 自动使用 Vite 代理
API_BASE_URL = ''
// 请求：http://localhost:3000/api/meeting/
// 代理到：http://localhost:8000/api/meeting/
```

### 生产环境
```javascript
// 需要在 config.js 中修改
API_BASE_URL = 'https://api.yourdomain.com'
// 请求：https://api.yourdomain.com/api/meeting/
```

## 🔐 安全建议

1. **敏感信息不要放在配置文件中**
   - ❌ 不要在代码中硬编码 API 密钥
   - ✅ 使用环境变量：`import.meta.env.VITE_API_KEY`

2. **生产环境配置**
   - ✅ 部署前修改 `API_BASE_URL`
   - ✅ 使用环境变量或配置文件

3. **CORS 配置**
   - ✅ 开发环境使用 Vite 代理
   - ✅ 生产环境使用 Nginx 反向代理

## 📚 相关文档

- [Vite 代理配置](https://vitejs.dev/config/server-options.html#server-proxy)
- [Vue 环境变量](https://vuejs.org/guide/best-practices/feature-flags.html)
- [Fetch API](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API)
