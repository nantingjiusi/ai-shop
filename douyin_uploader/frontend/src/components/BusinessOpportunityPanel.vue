<script setup>
import { computed, onMounted, ref, onUnmounted } from 'vue'
import axios from 'axios'
import {
  NButton,
  NCard,
  NCollapse,
  NCollapseItem,
  NForm,
  NFormItem,
  NGrid,
  NGi,
  NInput,
  NSpace,
  NProgress,
  NText,
  NAlert,
  NSpin,
  NSwitch,
  useMessage
} from 'naive-ui'

const message = useMessage()
const api = axios.create({ baseURL: '/api' })

const keywordsInput = ref('')
const filterKeyword = ref('')
const headlessMode = ref(true)
const running = ref(false)
const progress = ref({ current: 0, total: 0, current_keyword: '' })
const logs = ref([])
const result = ref(null)
let ws = null
let wsReconnectTimer = null

const keywords = computed(() => {
  return keywordsInput.value
    .split('\n')
    .map(k => k.trim())
    .filter(k => k.length > 0)
})

const progressPercent = computed(() => {
  if (!progress.value.total) return 0
  return Math.round((progress.value.current / progress.value.total) * 100)
})

function connectWebSocket() {
  if (ws) {
    ws.close()
  }

  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${protocol}//${window.location.host}/ws/business-opportunity`

  ws = new WebSocket(wsUrl)

  ws.onopen = () => {
    console.log('WebSocket connected')
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      running.value = data.running

      progress.value = {
        current: data.progress?.current || 0,
        total: data.progress?.total || 0,
        current_keyword: data.progress?.current_keyword || ''
      }

      if (data.progress?.logs) {
        logs.value = data.progress.logs.map(log => log.message || log)
      }

      if (!data.running && result.value === null) {
        message.success('任务已完成')
      }
    } catch (e) {
      console.error('WebSocket message parse error:', e)
    }
  }

  ws.onclose = () => {
    console.log('WebSocket disconnected')
    if (running.value) {
      wsReconnectTimer = setTimeout(connectWebSocket, 3000)
    }
  }

  ws.onerror = (error) => {
    console.error('WebSocket error:', error)
  }
}

function disconnectWebSocket() {
  if (wsReconnectTimer) {
    clearTimeout(wsReconnectTimer)
    wsReconnectTimer = null
  }
  if (ws) {
    ws.close()
    ws = null
  }
}

async function startAutomation() {
  if (keywords.value.length === 0) {
    message.warning('请输入至少一个商机关键词')
    return
  }

  if (!filterKeyword.value.trim()) {
    message.warning('请输入筛选关键词')
    return
  }

  result.value = null
  logs.value = []

  try {
    const res = await api.post('/business-opportunity/start', {
      keywords: keywords.value,
      filter_keyword: filterKeyword.value.trim(),
      headless: headlessMode.value
    })
    result.value = res.data
    message.success('自动化任务已启动，请观察进度或打开浏览器查看')
    connectWebSocket()
  } catch (e) {
    message.error(e.response?.data?.detail || `启动失败: ${e.message}`)
  }
}

async function stopAutomation() {
  try {
    await api.post('/business-opportunity/stop')
    message.info('停止指令已发送')
  } catch (e) {
    message.error(e.response?.data?.detail || `停止失败: ${e.message}`)
  }
}

async function loadLogs() {
  try {
    const res = await api.get('/business-opportunity/logs')
    if (res.data?.logs) {
      logs.value = res.data.logs.map(l => `${l.keyword}: ${l.status}`)
    }
  } catch (e) {
    console.error('Load logs error:', e)
  }
}

async function clearLogs() {
  try {
    await api.post('/business-opportunity/clear-logs')
    logs.value = []
    message.success('日志已清空')
  } catch (e) {
    message.error(`清空失败: ${e.message}`)
  }
}

function getLogColor(msg) {
  if (!msg) return '#666'
  if (msg.includes('ERROR') || msg.includes('失败') || msg.includes('错误')) return '#dc2626'
  if (msg.includes('WARNING') || msg.includes('警告')) return '#d97706'
  if (msg.includes('成功') || msg.includes('完成')) return '#059669'
  return '#666'
}

onMounted(async () => {
  await loadLogs()
  await checkRunningStatus()
})

async function checkRunningStatus() {
  try {
    const res = await api.get('/business-opportunity/status')
    if (res.data?.running) {
      running.value = true
      progress.value = res.data.progress || {}

      if (res.data.progress?.logs) {
        logs.value = res.data.progress.logs.map(log => log.message || log)
      }

      message.info('检测到有任务正在运行，正在同步状态...')
      connectWebSocket()
    }
  } catch (e) {
    console.error('Check running status error:', e)
  }
}

onUnmounted(() => {
  disconnectWebSocket()
})
</script>

<template>
  <div style="padding: 20px; max-width: 1200px; margin: 0 auto;">
    <n-card title="抖店商机关联自动化" style="margin-bottom: 20px;">
      <n-alert type="info" style="margin-bottom: 16px;">
        通过 Playwright 自动化模拟点击商机词、关联商品、输入筛选关键词、选中商品并提交。支持批量处理多个商机关键词。
      </n-alert>

      <n-grid :cols="2" :x-gap="20" :y-gap="20">
        <n-gi>
          <n-card title="商机关键词" size="small">
            <n-form-item label="每行一个关键词">
              <n-input
                v-model:value="keywordsInput"
                type="textarea"
                placeholder="男士短袖T恤
女士连衣裙
运动鞋"
                :rows="10"
                :disabled="running"
              />
            </n-form-item>
            <n-text depth="3" style="font-size: 12px;">
              共 {{ keywords.length }} 个关键词
            </n-text>
          </n-card>
        </n-gi>

        <n-gi>
          <n-card title="筛选配置" size="small">
            <n-form-item label="筛选关键词">
              <n-input
                v-model:value="filterKeyword"
                placeholder="输入商品筛选关键词"
                :disabled="running"
              />
            </n-form-item>

            <n-form-item label="每页条数">
              <n-text>10 条/页</n-text>
            </n-form-item>

            <n-form-item label="无头模式">
              <n-space vertical>
                <n-switch v-model:value="headlessMode" :disabled="running" />
                <n-text depth="3" style="font-size: 12px;">
                  {{ headlessMode ? '后台运行，不显示浏览器' : '显示浏览器，可观察执行过程' }}
                </n-text>
              </n-space>
            </n-form-item>

            <n-divider />

            <n-space vertical>
              <n-button
                type="primary"
                :loading="running"
                :disabled="running"
                @click="startAutomation"
                block
              >
                {{ running ? '执行中...' : '开始自动化' }}
              </n-button>
              <n-button
                v-if="running"
                type="warning"
                @click="stopAutomation"
                block
              >
                停止
              </n-button>
            </n-space>
          </n-card>
        </n-gi>
      </n-grid>

      <n-divider />

      <n-grid v-if="running || progress.total > 0" :cols="1">
        <n-gi>
          <n-card title="执行进度" size="small">
            <n-space vertical>
              <n-progress
                type="line"
                :percentage="progressPercent"
                :indicator-placement="'inside'"
              />
              <n-text>
                当前处理: {{ progress.current_keyword || '等待中' }}
                ({{ progress.current }} / {{ progress.total }})
              </n-text>
            </n-space>
          </n-card>
        </n-gi>
      </n-grid>

      <n-divider v-if="running || progress.total > 0" />

      <n-grid v-if="result" :cols="1">
        <n-gi>
          <n-card title="执行结果" size="small">
            <n-space vertical>
              <n-text>
                处理成功: {{ result.processed_keywords }} 个关键词
              </n-text>
              <n-text>
                关联商品总数: {{ result.total_associated }} 个
              </n-text>
              <n-text v-if="result.failed_keywords?.length > 0" type="warning">
                失败关键词: {{ result.failed_keywords.join(', ') }}
              </n-text>
              <n-text v-if="result.errors?.length > 0" type="error">
                错误信息: {{ result.errors.join('; ') }}
              </n-text>
            </n-space>
          </n-card>
        </n-gi>
      </n-grid>

      <n-divider v-if="result" />

      <n-grid :cols="1">
        <n-gi>
          <n-card title="操作日志" size="small">
            <template #header-extra>
              <n-button size="small" @click="clearLogs" :disabled="running">
                清空日志
              </n-button>
            </template>
            <div
              v-if="logs.length > 0"
              style="
                max-height: 300px;
                overflow-y: auto;
                font-family: monospace;
                font-size: 12px;
                background: #f5f5f5;
                padding: 10px;
                border-radius: 4px;
              "
            >
              <div v-for="(log, idx) in logs" :key="idx" style="margin-bottom: 4px;">
                <span v-if="typeof log === 'string'" :style="{ color: getLogColor(log) }">{{ log }}</span>
                <span v-else :style="{ color: getLogColor(log.message) }">[{{ log.level }}] {{ log.message }}</span>
              </div>
            </div>
            <n-text v-else depth="3">暂无日志</n-text>
          </n-card>
        </n-gi>
      </n-grid>
    </n-card>
  </div>
</template>
