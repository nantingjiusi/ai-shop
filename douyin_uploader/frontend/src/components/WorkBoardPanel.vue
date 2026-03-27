<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  NAlert,
  NBadge,
  NButton,
  NCard,
  NCheckbox,
  NDivider,
  NProgress,
  NSpace,
  NTag,
  NText
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const boardConfig = computed(() => store.boardConfig || {})
const todoItems = computed(() => boardConfig.value.todoItems || [])
const completedCount = computed(() => todoItems.value.filter((item) => item.done).length)
const progressPercent = computed(() => {
  if (!todoItems.value.length) return 0
  return Math.round((completedCount.value / todoItems.value.length) * 100)
})

const loading = ref(false)
const productTotal = ref(0)
const shopTotal = ref(0)
const warningTotal = ref(0)
const latestLogDate = ref('暂无')
const refreshTimer = ref(null)

const queuePending = computed(() => Number(store.taskQueueStatus?.pending || 0))
const queueProcessing = computed(() => Number(store.taskQueueStatus?.processing || 0))
const queueFailed = computed(() => Number(store.taskQueueStatus?.failed || 0))
const queueWorkerRunning = computed(() => !!store.taskQueueStatus?.worker_running)
const queueAutoUploadEnabled = computed(() => !!store.taskQueueStatus?.auto_upload_enabled)
const queueUploadVisible = computed(() =>
  queueWorkerRunning.value ||
  queueAutoUploadEnabled.value ||
  queuePending.value > 0 ||
  queueProcessing.value > 0 ||
  queueFailed.value > 0
)

const uploadRuntimeState = computed(() => {
  if (queueWorkerRunning.value) return { text: '执行中', type: 'success', icon: '🔄' }
  if (queueAutoUploadEnabled.value) return { text: '待命', type: 'warning', icon: '⏳' }
  if (store.uploadStatus?.running) return { text: '执行中', type: 'success', icon: '🔄' }
  return { text: '空闲', type: 'default', icon: '💤' }
})

const uploadProgressCurrent = computed(() =>
  queueUploadVisible.value ? queueProcessing.value : Number(store.uploadStatus?.current || 0)
)
const uploadProgressTotal = computed(() =>
  queueUploadVisible.value ? (queuePending.value + queueProcessing.value) : Number(store.uploadStatus?.total || 0)
)
const uploadProgressPercent = computed(() => {
  if (!uploadProgressTotal.value) return 0
  return Math.round((uploadProgressCurrent.value / uploadProgressTotal.value) * 100)
})

const scrapeProgressPercent = computed(() => {
  const total = Number(store.scraperStatus?.total || 0)
  if (!total) return 0
  return Math.round((Number(store.scraperStatus?.current || 0) / total) * 100)
})

const hasUrgentTasks = computed(() => queueFailed.value > 0 || warningTotal.value > 5)

const stats = computed(() => [
  {
    id: 'products',
    label: '当前产品数量',
    value: productTotal.value,
    suffix: '个',
    icon: '📦'
  },
  {
    id: 'shops',
    label: '商铺数量',
    value: shopTotal.value,
    suffix: '家',
    icon: '🏪'
  },
  {
    id: 'tasks',
    label: '待处理任务',
    value: queuePending.value,
    suffix: '条',
    icon: '📋',
    alert: queuePending.value > 10
  },
  {
    id: 'warnings',
    label: '材质告警',
    value: warningTotal.value,
    suffix: '条',
    icon: '⚠️',
    alert: warningTotal.value > 0
  }
])

const runtimeCards = computed(() => [
  {
    id: 'upload',
    title: '📤 上传状态',
    status: uploadRuntimeState.value,
    progress: uploadProgressPercent.value,
    lines: [
      `运行状态：${uploadRuntimeState.value.text}`,
      `当前进度：${uploadProgressCurrent.value}/${uploadProgressTotal.value}`,
      `自动上传：${queueAutoUploadEnabled.value ? '✅ 已开启' : '❌ 已关闭'}`
    ]
  },
  {
    id: 'scrape',
    title: '🕷️ 采集状态',
    status: store.scraperStatus?.running
      ? { text: '执行中', type: 'success', icon: '🔄' }
      : { text: '空闲', type: 'default', icon: '💤' },
    progress: scrapeProgressPercent.value,
    lines: [
      `运行状态：${store.scraperStatus?.running ? '执行中' : '空闲'}`,
      `当前进度：${store.scraperStatus?.current || 0}/${store.scraperStatus?.total || 0}`,
      `空闲超时：${store.scraperStatus?.idle_timed_out ? '⚠️ 是' : '✅ 否'}`
    ]
  },
  {
    id: 'queue',
    title: '📋 任务队列',
    status: queueFailed.value > 0 ? { text: '异常', type: 'error', icon: '🚨' } : { text: '正常', type: 'success', icon: '✅' },
    progress: queuePending.value + queueProcessing.value > 0
      ? Math.round((queueProcessing.value / (queuePending.value + queueProcessing.value)) * 100)
      : 0,
    lines: [
      `待处理：${queuePending.value} 📝`,
      `处理中：${queueProcessing.value} ⚙️`,
      `失败：${queueFailed.value} ${queueFailed.value > 0 ? '🚨' : '✅'}`
    ]
  },
  {
    id: 'daily-log',
    title: '📊 日志与复盘',
    status: { text: '正常', type: 'info', icon: '📋' },
    progress: progressPercent.value,
    lines: [
      `最新日志：${latestLogDate.value}`,
      `日志总数：${store.dailyLogs?.length || 0}`,
      `Todo完成率：${progressPercent.value}% ${progressPercent.value === 100 ? '🎉' : ''}`
    ]
  }
])

async function loadDashboard({ silent = false } = {}) {
  if (!silent) loading.value = true
  try {
    const [, productSummary, shops] = await Promise.all([
      store.fetchBoardConfig(),
      store.fetchProductSummary({ page: 1, page_size: 1 }),
      store.fetchShops(),
      store.fetchTaskQueueStatus(),
      store.fetchScrapeWarnings({ limit: 20 }),
      store.fetchDailyLogs(),
      store.fetchUploadStatus(),
      store.fetchScraperStatus()
    ])

    productTotal.value = Number(productSummary?.total || 0)
    shopTotal.value = Object.keys(shops || {}).length
    warningTotal.value = Number(store.scrapeWarnings?.length || 0)
    latestLogDate.value = store.dailyLogs?.[0]?.date || '暂无'
  } finally {
    if (!silent) loading.value = false
  }
}

function startAutoRefresh() {
  stopAutoRefresh()
  refreshTimer.value = setInterval(() => {
    loadDashboard({ silent: true })
  }, 5000)
}

function stopAutoRefresh() {
  if (refreshTimer.value) {
    clearInterval(refreshTimer.value)
    refreshTimer.value = null
  }
}

function toggleTodo(todoId) {
  store.toggleBoardTodo(todoId)
}

onMounted(async () => {
  store.connectWs()
  store.connectScraperWs()
  await loadDashboard()
  startAutoRefresh()
})

onUnmounted(() => {
  stopAutoRefresh()
  store.disconnectWs()
  store.disconnectScraperWs()
})
</script>

<template>
  <div class="work-board">
    <n-alert v-if="hasUrgentTasks" type="error" class="urgent-alert" :show-icon="true">
      <template #icon>🚨</template>
      <template #default>
        <strong>注意：</strong>存在需要处理的任务！
        <template v-if="queueFailed > 0">失败任务 {{ queueFailed }} 条。</template>
        <template v-if="warningTotal > 5">材质告警 {{ warningTotal }} 条。</template>
      </template>
    </n-alert>

    <div class="work-board__layout">
      <n-card :bordered="false" class="todo-panel">
        <n-space vertical :size="16">
          <n-space vertical :size="6">
            <n-space align="center" :size="8">
              <n-badge dot type="success" />
              <n-text depth="3">每日 Todo</n-text>
            </n-space>
            <div class="panel-title">{{ boardConfig.title || '森畔货盘中台' }}</div>
            <div class="panel-subtitle">
              {{ boardConfig.subtitle || '每日运营看板与待办事项总览。' }}
            </div>
          </n-space>

          <div class="progress-header">
            <n-text depth="3">完成进度</n-text>
            <div class="progress-count">{{ completedCount }}/{{ todoItems.length || 0 }}</div>
          </div>

          <n-progress
            type="line"
            :percentage="progressPercent"
            :show-indicator="false"
            :status="progressPercent === 100 ? 'success' : 'default'"
            :height="10"
            :rail-color="'#e2e8f0'"
          />

          <n-alert v-if="progressPercent === 100 && todoItems.length > 0" type="success" :show-icon="true">
            🎉 今日任务全部完成！
          </n-alert>
          <n-alert v-else-if="!todoItems.length" type="info" :show-icon="false">
            去"看板配置"里添加 Todo 列表吧。
          </n-alert>
          <n-alert v-else type="warning" :show-icon="false">
            今日总任务 {{ todoItems.length }} 项，已完成 {{ completedCount }} 项，还剩 {{ todoItems.length - completedCount }} 项。
          </n-alert>

          <n-space vertical :size="10">
            <div
              v-for="item in todoItems"
              :key="item.id"
              class="todo-item"
              :class="{ 'todo-item--done': item.done }"
            >
              <n-checkbox
                :checked="item.done"
                @update:checked="toggleTodo(item.id)"
              >
                <span :class="{ 'todo-item__text--done': item.done }">{{ item.text }}</span>
              </n-checkbox>
            </div>
          </n-space>

          <n-button type="primary" secondary :loading="loading" @click="loadDashboard">
            🔄 刷新数据
          </n-button>
        </n-space>
      </n-card>

      <div class="overview-panel">
        <n-card :bordered="false">
          <n-space vertical :size="6">
            <n-space align="center" :size="8">
              <n-badge dot type="warning" />
              <n-text depth="3">运营概览</n-text>
            </n-space>
            <div class="overview-title">处理关键数据，推进日常工作。</div>
          </n-space>
          <n-divider />
          <div class="overview-grid">
            <div
              v-for="item in stats"
              :key="item.id"
              class="stat-item"
              :class="{ 'stat-item--alert': item.alert }"
            >
              <span class="stat-item__icon">{{ item.icon }}</span>
              <div class="stat-item__content">
                <div class="stat-item__value">{{ item.value }}{{ item.suffix }}</div>
                <div class="stat-item__label">{{ item.label }}</div>
              </div>
              <n-badge v-if="item.alert" value="!" type="error" :offset="[-5, 5]" />
            </div>
          </div>
        </n-card>

        <div class="runtime-grid">
          <n-card
            v-for="card in runtimeCards"
            :key="card.id"
            :bordered="false"
            size="small"
            class="runtime-card"
          >
            <template #header>
              <div class="runtime-card__header">
                <span>{{ card.title }}</span>
                <n-tag :type="card.status.type" size="small" round>
                  {{ card.status.icon }} {{ card.status.text }}
                </n-tag>
              </div>
            </template>

            <n-progress
              v-if="card.progress > 0"
              type="line"
              :percentage="card.progress"
              :show-indicator="false"
              :status="card.status.type === 'error' ? 'error' : card.status.type === 'success' ? 'success' : 'default'"
              :height="6"
              :rail-color="'#e2e8f0'"
            />

            <n-space vertical :size="8" class="runtime-lines">
              <div
                v-for="(line, idx) in card.lines"
                :key="idx"
                class="runtime-line"
              >
                {{ line }}
              </div>
            </n-space>
          </n-card>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.work-board {
  width: 100%;
}

.urgent-alert {
  margin-bottom: 16px;
  background: linear-gradient(135deg, #fef2f2 0%, #fee2e2 100%);
  border: 1px solid #fecaca;
}

.work-board__layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.todo-panel,
.runtime-card {
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.06);
}

.overview-panel {
  display: grid;
  gap: 16px;
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.stat-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px;
  background: #f8fafc;
  border-radius: 12px;
  position: relative;
  transition: all 0.2s ease;
}

.stat-item--alert {
  background: linear-gradient(135deg, #fef2f2 0%, #fee2e2 100%);
  border: 1px solid #fecaca;
}

.stat-item__icon {
  font-size: 28px;
  line-height: 1;
}

.stat-item__content {
  flex: 1;
  min-width: 0;
}

.stat-item__value {
  font-size: 20px;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.2;
}

.stat-item__label {
  font-size: 12px;
  color: #64748b;
  margin-top: 2px;
}

.runtime-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.runtime-card__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.runtime-lines {
  margin-top: 12px;
}

.runtime-line {
  font-size: 13px;
  color: #475569;
  padding: 6px 0;
  border-bottom: 1px solid #f1f5f9;
}

.runtime-line:last-child {
  border-bottom: none;
}

.panel-title,
.overview-title {
  color: #0f172a;
  font-size: 24px;
  font-weight: 700;
  line-height: 1.3;
  text-align: left;
}

.panel-subtitle,
.overview-subtitle {
  color: #475569;
  line-height: 1.7;
  text-align: left;
}

.todo-item {
  display: block;
  padding: 10px 12px;
  border-radius: 12px;
  background: #f8fafc;
  transition: all 0.2s ease;
}

.todo-item:hover {
  background: #f1f5f9;
}

.todo-item--done {
  background: #f0fdf4;
}

.todo-item--done:hover {
  background: #dcfce7;
}

.todo-item :deep(.n-checkbox) {
  width: 100%;
}

.todo-item :deep(.n-checkbox__label) {
  display: inline-flex;
  align-items: center;
  line-height: 1.6;
}

.todo-item__text--done {
  opacity: 0.65;
  text-decoration: line-through;
  color: #64748b;
}

.progress-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.progress-count {
  font-size: 30px;
  font-weight: 800;
  line-height: 1;
  color: #0f172a;
}

@media (max-width: 1200px) {
  .overview-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 960px) {
  .work-board__layout {
    grid-template-columns: 1fr;
  }

  .overview-grid,
  .runtime-grid {
    grid-template-columns: 1fr 1fr;
  }

  .panel-title,
  .overview-title {
    font-size: 20px;
  }

  .progress-count {
    font-size: 24px;
  }
}

@media (max-width: 640px) {
  .overview-grid,
  .runtime-grid {
    grid-template-columns: 1fr;
  }
}
</style>