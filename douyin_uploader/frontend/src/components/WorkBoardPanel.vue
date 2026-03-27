<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  NAlert,
  NAvatar,
  NBadge,
  NButton,
  NCard,
  NCheckbox,
  NDescriptions,
  NDescriptionsItem,
  NDivider,
  NEmpty,
  NProgress,
  NSpace,
  NStatistic,
  NThing,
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
  if (queueWorkerRunning.value) return '执行中'
  if (queueAutoUploadEnabled.value) return '待命'
  if (store.uploadStatus?.running) return '执行中'
  return '空闲'
})
const uploadProgressCurrent = computed(() =>
  queueUploadVisible.value ? queueProcessing.value : Number(store.uploadStatus?.current || 0)
)
const uploadProgressTotal = computed(() =>
  queueUploadVisible.value ? (queuePending.value + queueProcessing.value) : Number(store.uploadStatus?.total || 0)
)
const uploadExtraLine = computed(() => {
  if (queueUploadVisible.value) {
    return `自动上传：${queueAutoUploadEnabled.value ? '已开启' : '已关闭'}`
  }
  return `暂停状态：${store.uploadStatus?.paused ? '已暂停' : '未暂停'}`
})

const stats = computed(() => [
  {
    id: 'products',
    label: '当前产品数量',
    value: productTotal.value,
    suffix: '个',
    detail: '商品库中的可用商品总量',
    icon: '货'
  },
  {
    id: 'shops',
    label: '商铺数量',
    value: shopTotal.value,
    suffix: '家',
    detail: '已配置商家档案数',
    icon: '店'
  },
  {
    id: 'tasks',
    label: '待处理任务',
    value: queuePending.value,
    suffix: '条',
    detail: `处理中 ${queueProcessing.value} 条`,
    icon: '任务'
  },
  {
    id: 'warnings',
    label: '材质告警',
    value: warningTotal.value,
    suffix: '条',
    detail: '最近采集告警数量',
    icon: '警'
  }
])

const runtimeCards = computed(() => [
  {
    id: 'upload',
    title: '上传状态',
    lines: [
      `运行状态：${uploadRuntimeState.value}`,
      `当前进度：${uploadProgressCurrent.value}/${uploadProgressTotal.value}`,
      uploadExtraLine.value
    ]
  },
  {
    id: 'scrape',
    title: '采集状态',
    lines: [
      `运行状态：${store.scraperStatus?.running ? '执行中' : '空闲'}`,
      `当前进度：${store.scraperStatus?.current || 0}/${store.scraperStatus?.total || 0}`,
      `空闲超时：${store.scraperStatus?.idle_timed_out ? '是' : '否'}`
    ]
  },
  {
    id: 'queue',
    title: '任务队列',
    lines: [
      `待处理：${queuePending.value}`,
      `处理中：${queueProcessing.value}`,
      `失败：${queueFailed.value}`
    ]
  },
  {
    id: 'daily-log',
    title: '日志与复盘',
    lines: [
      `最新日志日期：${latestLogDate.value}`,
      `日志总数：${store.dailyLogs?.length || 0}`,
      `今日 Todo 完成率：${progressPercent.value}%`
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
            status="success"
            :height="8"
          />

          <n-alert type="info" :show-icon="false">
            今日总任务 {{ todoItems.length || 0 }} 项，已完成 {{ completedCount }} 项。
          </n-alert>

          <n-space vertical :size="10">
            <div
              v-for="item in todoItems"
              :key="item.id"
              class="todo-item"
            >
              <n-checkbox
                :checked="item.done"
                @update:checked="toggleTodo(item.id)"
              >
                <span :class="{ 'todo-item__text--done': item.done }">{{ item.text }}</span>
              </n-checkbox>
            </div>

            <n-empty v-if="!todoItems.length" description="去“看板配置”里维护 Todo 列表。" />
          </n-space>

          <n-button type="primary" secondary :loading="loading" @click="loadDashboard">
            刷新数据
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
          <n-descriptions label-placement="top" :column="2" size="small">
            <n-descriptions-item label="最新日志日期">{{ latestLogDate }}</n-descriptions-item>
            <n-descriptions-item label="今日完成率">{{ progressPercent }}%</n-descriptions-item>
            <n-descriptions-item label="采集运行">{{ store.scraperStatus?.running ? '执行中' : '空闲' }}</n-descriptions-item>
            <n-descriptions-item label="上传运行">{{ store.uploadStatus?.running ? '执行中' : '空闲' }}</n-descriptions-item>
          </n-descriptions>
        </n-card>

        <div class="overview-grid">
          <n-card
            v-for="item in stats"
            :key="item.id"
            :bordered="false"
            size="small"
            class="stat-card"
          >
            <n-thing>
              <template #avatar>
                <n-avatar round size="small" color="#e2e8f0" class="stat-card__avatar">
                  {{ item.icon }}
                </n-avatar>
              </template>
              <template #header>
                <span class="stat-card__label">{{ item.label }}</span>
              </template>
              <template #description>
                <span class="stat-card__detail">{{ item.detail }}</span>
              </template>
              <n-statistic :value="item.value" class="stat-card__value">
                <template #suffix>{{ item.suffix }}</template>
              </n-statistic>
            </n-thing>
          </n-card>
        </div>

        <div class="runtime-grid">
          <n-card
            v-for="card in runtimeCards"
            :key="card.id"
            :title="card.title"
            :bordered="false"
            size="small"
            class="runtime-card"
          >
            <n-space vertical :size="10">
              <n-alert
                v-for="line in card.lines"
                :key="line"
                type="default"
                :show-icon="false"
                class="runtime-line"
              >
                {{ line }}
              </n-alert>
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

.work-board__layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.todo-panel,
.stat-card,
.runtime-card {
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.06);
}

.overview-panel {
  display: grid;
  gap: 16px;
}

.overview-grid,
.runtime-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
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

.stat-card__label {
  font-size: 14px;
  font-weight: 600;
}

.stat-card__value :deep(.n-statistic-value) {
  font-size: 38px;
  font-weight: 800;
  line-height: 1;
  color: #0f172a;
}

.stat-card__value :deep(.n-statistic-value__suffix) {
  font-size: 16px;
  font-weight: 600;
  color: #475569;
}

.stat-card__detail {
  line-height: 1.6;
}

.stat-card__avatar {
  color: #334155;
  font-weight: 700;
}

.runtime-line {
  border-radius: 10px;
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

  .stat-card__value :deep(.n-statistic-value) {
    font-size: 32px;
  }
}

@media (max-width: 640px) {
  .overview-grid,
  .runtime-grid {
    grid-template-columns: 1fr;
  }
}
</style>
