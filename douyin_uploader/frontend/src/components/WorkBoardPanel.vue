<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const boardConfig = computed(() => store.boardConfig || {})
const todoItems = computed(() => boardConfig.value.todoItems || [])
const completedCount = computed(() => todoItems.value.filter((item) => item.done).length)
const progressText = computed(() => `${completedCount.value}/${todoItems.value.length || 0}`)
const progressPercent = computed(() => {
  if (!todoItems.value.length) return 0
  return Math.round((completedCount.value / todoItems.value.length) * 100)
})

const loading = ref(false)
const productTotal = ref(0)
const shopTotal = ref(0)
const warningTotal = ref(0)
const latestLogDate = ref('暂无')

const stats = computed(() => [
  {
    id: 'products',
    label: '当前产品数量',
    value: productTotal.value,
    tone: 'blue',
    detail: '商品库总量'
  },
  {
    id: 'shops',
    label: '商铺数量',
    value: shopTotal.value,
    tone: 'orange',
    detail: '商家管理已配置'
  },
  {
    id: 'tasks',
    label: '待处理任务',
    value: store.taskQueueStatus?.pending || 0,
    tone: 'green',
    detail: `处理中 ${store.taskQueueStatus?.processing || 0}`
  },
  {
    id: 'warnings',
    label: '材质告警',
    value: warningTotal.value,
    tone: 'red',
    detail: '最近告警数量'
  }
])

const runtimeCards = computed(() => [
  {
    id: 'upload',
    title: '上传状态',
    lines: [
      `运行状态：${store.uploadStatus?.running ? '执行中' : '空闲'}`,
      `当前进度：${store.uploadStatus?.current || 0}/${store.uploadStatus?.total || 0}`,
      `暂停状态：${store.uploadStatus?.paused ? '已暂停' : '未暂停'}`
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
      `待处理：${store.taskQueueStatus?.pending || 0}`,
      `处理中：${store.taskQueueStatus?.processing || 0}`,
      `失败：${store.taskQueueStatus?.failed || 0}`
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

async function loadDashboard() {
  loading.value = true
  try {
    const [productSummary, shops] = await Promise.all([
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
    loading.value = false
  }
}

function toggleTodo(todoId) {
  store.toggleBoardTodo(todoId)
}

onMounted(async () => {
  await loadDashboard()
})
</script>

<template>
  <div class="work-board-layout">
    <aside class="todo-sidebar">
      <section class="todo-card">
        <div class="todo-card__header">
          <div>
            <p class="todo-card__eyebrow">每日 Todo</p>
            <h2 class="todo-card__title">{{ boardConfig.title || '今日工作看板' }}</h2>
            <p class="todo-card__subtitle">{{ boardConfig.subtitle || '把每天必须完成的工作固定展示在左侧。' }}</p>
          </div>
          <button class="todo-card__refresh" :disabled="loading" @click="loadDashboard">
            {{ loading ? '刷新中...' : '刷新数据' }}
          </button>
        </div>

        <div class="todo-card__progress">
          <div class="todo-card__progress-top">
            <span>完成进度</span>
            <strong>{{ progressText }}</strong>
          </div>
          <div class="todo-card__bar">
            <div class="todo-card__bar-fill" :style="{ width: `${progressPercent}%` }"></div>
          </div>
        </div>

        <div class="todo-card__list">
          <label
            v-for="item in todoItems"
            :key="item.id"
            class="todo-card__item"
            :class="{ 'todo-card__item--done': item.done }"
          >
            <input
              class="todo-card__checkbox"
              type="checkbox"
              :checked="item.done"
              @change="toggleTodo(item.id)"
            >
            <span>{{ item.text }}</span>
          </label>
          <div v-if="!todoItems.length" class="todo-card__empty">去“看板配置”里填写 Todo 列表。</div>
        </div>
      </section>
    </aside>

    <section class="dashboard-main">
      <section class="dashboard-hero">
        <div>
          <p class="dashboard-hero__eyebrow">运营概览</p>
          <h2 class="dashboard-hero__title">今天先处理关键数据，再推进日常工作。</h2>
          <p class="dashboard-hero__subtitle">看板不再展示“必须完成 / 推进中”分组，改为直接展示当前系统状态和核心数量。</p>
        </div>
      </section>

      <section class="stats-grid">
        <article
          v-for="item in stats"
          :key="item.id"
          class="stat-card"
          :class="`stat-card--${item.tone}`"
        >
          <p class="stat-card__label">{{ item.label }}</p>
          <strong class="stat-card__value">{{ item.value }}</strong>
          <span class="stat-card__detail">{{ item.detail }}</span>
        </article>
      </section>

      <section class="runtime-grid">
        <article v-for="card in runtimeCards" :key="card.id" class="runtime-card">
          <h3 class="runtime-card__title">{{ card.title }}</h3>
          <ul class="runtime-card__list">
            <li v-for="line in card.lines" :key="line">{{ line }}</li>
          </ul>
        </article>
      </section>
    </section>
  </div>
</template>

<style scoped>
.work-board-layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 1.5rem;
}

.todo-sidebar {
  position: sticky;
  top: 1.25rem;
  align-self: start;
}

.todo-card {
  padding: 1.25rem;
  border-radius: 1.25rem;
  background: linear-gradient(180deg, #10233f, #152f54 55%, #173961);
  color: #f8fafc;
  box-shadow: 0 20px 45px rgba(15, 23, 42, 0.18);
}

.todo-card__header {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
}

.todo-card__eyebrow,
.dashboard-hero__eyebrow {
  margin: 0;
  font-size: 0.78rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: rgba(226, 232, 240, 0.72);
}

.todo-card__title {
  margin: 0.2rem 0 0;
  font-size: 1.45rem;
  line-height: 1.2;
}

.todo-card__subtitle {
  margin: 0.45rem 0 0;
  color: rgba(226, 232, 240, 0.82);
  line-height: 1.6;
  font-size: 0.92rem;
}

.todo-card__refresh {
  align-self: flex-start;
  border: 1px solid rgba(255, 255, 255, 0.18);
  border-radius: 999px;
  padding: 0.55rem 0.85rem;
  background: rgba(255, 255, 255, 0.08);
  color: #fff;
  cursor: pointer;
}

.todo-card__refresh:disabled {
  opacity: 0.6;
  cursor: default;
}

.todo-card__progress {
  margin-top: 1.1rem;
  padding: 0.9rem 1rem;
  border-radius: 1rem;
  background: rgba(255, 255, 255, 0.08);
}

.todo-card__progress-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.7rem;
}

.todo-card__bar {
  height: 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.12);
  overflow: hidden;
}

.todo-card__bar-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #f59e0b, #f97316);
}

.todo-card__list {
  margin-top: 1rem;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.todo-card__item {
  display: flex;
  gap: 0.75rem;
  align-items: flex-start;
  padding: 0.85rem 0.95rem;
  border-radius: 1rem;
  background: rgba(255, 255, 255, 0.08);
}

.todo-card__checkbox {
  margin-top: 0.15rem;
}

.todo-card__item--done span {
  opacity: 0.65;
  text-decoration: line-through;
}

.todo-card__empty {
  padding: 0.9rem 1rem;
  border-radius: 1rem;
  background: rgba(255, 255, 255, 0.08);
  color: rgba(226, 232, 240, 0.8);
}

.dashboard-main {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.dashboard-hero {
  padding: 1.4rem 1.5rem;
  border-radius: 1.25rem;
  background: linear-gradient(135deg, #fff9ed, #fff, #eef6ff);
  border: 1px solid #e5edf8;
}

.dashboard-hero__title {
  margin: 0.3rem 0 0;
  color: #0f172a;
  font-size: 1.55rem;
  line-height: 1.3;
}

.dashboard-hero__subtitle {
  margin: 0.5rem 0 0;
  color: #475569;
  line-height: 1.7;
}

.stats-grid,
.runtime-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
}

.stat-card,
.runtime-card {
  border-radius: 1.25rem;
  background: #fff;
  border: 1px solid #e2e8f0;
  box-shadow: 0 12px 28px rgba(15, 23, 42, 0.06);
}

.stat-card {
  padding: 1.1rem 1.2rem;
}

.stat-card__label {
  margin: 0;
  color: #64748b;
  font-size: 0.9rem;
}

.stat-card__value {
  display: block;
  margin-top: 0.45rem;
  color: #0f172a;
  font-size: 2rem;
  line-height: 1;
}

.stat-card__detail {
  display: block;
  margin-top: 0.55rem;
  color: #475569;
  font-size: 0.88rem;
}

.stat-card--blue {
  background: linear-gradient(135deg, #ffffff, #eff6ff);
}

.stat-card--orange {
  background: linear-gradient(135deg, #ffffff, #fff7ed);
}

.stat-card--green {
  background: linear-gradient(135deg, #ffffff, #ecfdf5);
}

.stat-card--red {
  background: linear-gradient(135deg, #ffffff, #fef2f2);
}

.runtime-card {
  padding: 1.15rem 1.2rem;
}

.runtime-card__title {
  margin: 0;
  color: #0f172a;
  font-size: 1rem;
}

.runtime-card__list {
  margin: 0.85rem 0 0;
  padding-left: 1rem;
  color: #475569;
  line-height: 1.8;
}

@media (max-width: 1080px) {
  .work-board-layout {
    grid-template-columns: 1fr;
  }

  .todo-sidebar {
    position: static;
  }
}

@media (max-width: 720px) {
  .stats-grid,
  .runtime-grid {
    grid-template-columns: 1fr;
  }
}
</style>