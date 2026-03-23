<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useAppStore } from './stores/app'
import ConfigPanel from './components/ConfigPanel.vue'
import ScrapePanel from './components/ScrapePanel.vue'
import TaskManager from './components/TaskManager.vue'
import ColorOptionsPanel from './components/ColorOptionsPanel.vue'
import ShopManagerPanel from './components/ShopManagerPanel.vue'
import ProductManagerPanel from './components/ProductManagerPanel.vue'
import DailyLogPanel from './components/DailyLogPanel.vue'
import ReportRepairPanel from './components/ReportRepairPanel.vue'
import ScrapeWarningPanel from './components/ScrapeWarningPanel.vue'
import WorkBoardPanel from './components/WorkBoardPanel.vue'
import WorkBoardConfigPanel from './components/WorkBoardConfigPanel.vue'

const store = useAppStore()
const activeTab = ref('work-board')

const tabs = [
  { id: 'work-board', name: '工作看板', icon: '📋' },
  { id: 'work-board-config', name: '看板配置', icon: '🛠️' },
  { id: 'scrape', name: '商品爬取', icon: '🕷️' },
  { id: 'products', name: '商品管理', icon: '📦' },
  { id: 'shops', name: '商家管理', icon: '🏪' },
  { id: 'tasks', name: '任务队列', icon: '📤' },
  { id: 'logs', name: '日志管理', icon: '📝' },
  { id: 'config', name: '配置管理', icon: '⚙️' },
  { id: 'report-repair', name: '报表修复', icon: '📊' },
  { id: 'scrape-warnings', name: '材质告警', icon: '🚨' },
  { id: 'color-options', name: '颜色图补充', icon: '🎨' }
]

onMounted(async () => {
  await store.fetchConfig()
  await store.fetchPriceStrategy()
  await store.fetchJsonDirs()
  await store.fetchBoardConfig()
  store.connectWs()
  store.connectScraperWs()
})

onUnmounted(() => {
  store.disconnectWs()
  store.disconnectScraperWs()
})
</script>

<template>
  <n-config-provider>
    <n-message-provider>
      <div class="min-h-screen bg-gray-100">
        <header class="bg-gradient-to-r from-primary-600 to-primary-800 text-white shadow-lg">
          <div class="container mx-auto px-4 py-4">
            <div class="flex items-center justify-between">
              <div class="flex items-center space-x-3">
                <div class="brand-mark">
                  <div class="brand-mark__chip">抖</div>
                  <div class="brand-mark__text">
                    <span class="brand-mark__title">AI SHOP</span>
                    <span class="brand-mark__sub">DOUYIN UPLOADER</span>
                  </div>
                </div>
                <div>
                  <h1 class="text-2xl font-bold">抖音小店自动上架系统</h1>
                  <p class="text-primary-100 text-sm">基于 17 网数据完成采集、整理和自动上传</p>
                </div>
              </div>
              <div
                v-if="store.uploadStatus.running"
                class="flex items-center space-x-2 rounded-full bg-white/20 px-4 py-2"
              >
                <div class="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent"></div>
                <span class="text-sm">上传中 {{ store.uploadStatus.current }}/{{ store.uploadStatus.total }}</span>
              </div>
            </div>
          </div>
        </header>

        <div class="container mx-auto px-4 py-6">
          <div class="flex gap-6">
            <aside class="w-64 flex-shrink-0">
              <nav class="rounded-xl bg-white p-2 shadow-sm">
                <button
                  v-for="tab in tabs"
                  :key="tab.id"
                  :class="[
                    'w-full flex items-center space-x-3 rounded-lg px-4 py-3 transition-all duration-200',
                    activeTab === tab.id
                      ? 'bg-primary-50 font-medium text-primary-600'
                      : 'text-gray-600 hover:bg-gray-50'
                  ]"
                  @click="activeTab = tab.id"
                >
                  <span class="flex h-7 w-7 items-center justify-center text-sm font-semibold">
                    {{ tab.icon }}
                  </span>
                  <span>{{ tab.name }}</span>
                </button>
              </nav>
            </aside>

            <main class="flex-1">
              <WorkBoardPanel v-if="activeTab === 'work-board'" />
              <WorkBoardConfigPanel v-else-if="activeTab === 'work-board-config'" />
              <ScrapePanel v-else-if="activeTab === 'scrape'" />
              <ShopManagerPanel v-else-if="activeTab === 'shops'" />
              <DailyLogPanel v-else-if="activeTab === 'logs'" />
              <ConfigPanel v-else-if="activeTab === 'config'" />
              <ProductManagerPanel v-else-if="activeTab === 'products'" />
              <ReportRepairPanel v-else-if="activeTab === 'report-repair'" />
              <ScrapeWarningPanel v-else-if="activeTab === 'scrape-warnings'" />
              <TaskManager v-else-if="activeTab === 'tasks'" />
              <ColorOptionsPanel v-else-if="activeTab === 'color-options'" />
            </main>
          </div>
        </div>
      </div>
    </n-message-provider>
  </n-config-provider>
</template>

<style scoped>
.brand-mark {
  display: inline-flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.35rem 0.8rem 0.35rem 0.35rem;
  border-radius: 9999px;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.22), rgba(255, 255, 255, 0.08));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18);
}

.brand-mark__chip {
  width: 2.75rem;
  height: 2.75rem;
  border-radius: 9999px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #ffffff, #dbeafe);
  color: #1d4ed8;
  font-size: 1.25rem;
  font-weight: 800;
  letter-spacing: 0.08em;
}

.brand-mark__text {
  display: flex;
  flex-direction: column;
  line-height: 1.1;
}

.brand-mark__title {
  font-size: 0.82rem;
  font-weight: 800;
  letter-spacing: 0.16em;
  color: #eff6ff;
}

.brand-mark__sub {
  font-size: 0.62rem;
  letter-spacing: 0.12em;
  color: rgba(239, 246, 255, 0.78);
}
</style>
