<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  NButton,
  NCard,
  NConfigProvider,
  NDialogProvider,
  NDrawer,
  NDrawerContent,
  NLayout,
  NLayoutContent,
  NLayoutHeader,
  NLayoutSider,
  NMenu,
  NMessageProvider,
  NNotificationProvider,
  NSpace,
  NTag
} from 'naive-ui'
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
import KnowledgePanel from './components/KnowledgePanel.vue'
import SizeChartSupplementPanel from './components/SizeChartSupplementPanel.vue'
import ExcelProcessorPanel from './components/ExcelProcessorPanel.vue'
import WashLabelPanel from './components/WashLabelPanel.vue'
import WashLabelStrategyPanel from './components/WashLabelStrategyPanel.vue'
import BusinessOpportunityPanel from './components/BusinessOpportunityPanel.vue'

const HEADER_HEIGHT = 86

const store = useAppStore()
const mobileMenuVisible = ref(false)
const isMobile = ref(false)

const themeOverrides = {
  common: {
    primaryColor: '#0f766e',
    primaryColorHover: '#115e59',
    primaryColorPressed: '#134e4a',
    primaryColorSuppl: '#0f766e',
    infoColor: '#2563eb',
    successColor: '#059669',
    warningColor: '#d97706',
    errorColor: '#dc2626',
    borderRadius: '18px',
    borderRadiusSmall: '12px',
    fontFamily: "'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif",
    bodyColor: '#f4f7f4',
    cardColor: '#ffffff'
  },
  Layout: {
    siderColor: '#f8faf8',
    headerColor: '#f4f7f4'
  },
  Card: {
    borderRadius: '22px'
  },
  Button: {
    borderRadiusSmall: '12px',
    borderRadiusMedium: '14px',
    borderRadiusLarge: '16px'
  }
}

const primaryTabs = [
  { id: 'work-board', name: '工作看板', icon: '📊', desc: '查看每日待办、核心指标与运行状态。' },
 { id: 'scrape', name: '商品采集', icon: '🛰️', desc: '执行链接采集、文件轮询和列表页导出。' },
  { id: 'products', name: '商品管理', icon: '🗂', desc: '管理商品记录、状态与抖音信息。' },
  { id: 'shops', name: '商家管理', icon: '🏪', desc: '维护商家解析配置、提示词与字段映射。' },
  { id: 'tasks', name: '任务队列', icon: '🧱', desc: '查看待处理、失败和已完成任务。' },
  { id: 'logs', name: '日志管理', icon: '📝', desc: '按天记录、编辑和预览工作日志。' },
  { id: 'knowledge', name: '知识库', icon: '📚', desc: '记录心得，使用 Markdown 编辑。' },
   { id: 'scrape-warnings', name: '告警中心', icon: '🚨', desc: '集中查看采集异常与上传最终失败告警。' },
  { id: 'config', name: '配置管理', icon: '⚙️', desc: '统一维护系统参数、豆包配置和数量限制。' },
    { id: 'excel-processor', name: 'Excel处理', icon: '📊', desc: '上传Excel文件，使用AI批量处理数据。' },
    { id: 'business-opportunity', name: '商机关联', icon: '🔗', desc: '自动化抖店商机中心商品关联流程。' }
]

const secondaryTabs = [
  { id: 'report-repair', name: '报表修复', icon: '🛠', desc: '用抖音报表补全商品 ID 等关键字段。' },
  { id: 'color-options', name: '颜色图补充', icon: '🎨', desc: '补采颜色图资源并查看专用日志。' },
  { id: 'size-chart-supplement', name: '尺码图补充', icon: '📏', desc: '为缺少尺码图的失败任务补充详情图。' },

  { id: 'wash-label', name: '水洗标', icon: '🏷️', desc: '生成和管理水洗标模板。' },
  { id: 'wash-label-strategy', name: '水洗标策略', icon: '⚙️', desc: '配置自动生成策略和缓存管理。' },
    { id: 'work-board-config', name: '看板配置', icon: '🧩', desc: '编辑看板标题、Todo 和展示内容。' }

]

const tabs = [...primaryTabs, ...secondaryTabs]
const tabIds = new Set(tabs.map((tab) => tab.id))
const initialHash = typeof window !== 'undefined' ? window.location.hash.replace(/^#\/?/, '').trim() : ''
const activeTab = ref(tabIds.has(initialHash) ? initialHash : 'work-board')

const activeTabMeta = computed(() => tabs.find((tab) => tab.id === activeTab.value) || primaryTabs[0])

const menuOptions = computed(() => [
  ...primaryTabs.map((tab) => ({
    key: tab.id,
    label: `${tab.icon} ${tab.name}`
  })),
  {
    key: 'more',
    label: '更多',
    children: secondaryTabs.map((tab) => ({
      key: tab.id,
      label: `${tab.icon} ${tab.name}`
    }))
  }
])

const headerStatus = computed(() =>
  [
    store.scraperStatus.running
      ? { key: 'scrape', type: 'success', text: `采集中 ${store.scraperStatus.current}/${store.scraperStatus.total}` }
      : null,
    store.uploadStatus.running
      ? { key: 'upload', type: 'warning', text: `上传中 ${store.uploadStatus.current}/${store.uploadStatus.total}` }
      : null,
    store.taskQueueStatus?.failed
      ? { key: 'failed', type: 'error', text: `失败任务 ${store.taskQueueStatus.failed}` }
      : null
  ].filter(Boolean)
)

function handleResize() {
  isMobile.value = window.innerWidth <= 960
  if (!isMobile.value) mobileMenuVisible.value = false
}

function resolveTabFromHash() {
  const hash = window.location.hash.replace(/^#\/?/, '').trim()
  if (hash && tabIds.has(hash)) {
    activeTab.value = hash
  }
}

function handleSelectTab(key) {
  if (key === 'more') return
  activeTab.value = key
  mobileMenuVisible.value = false
}

const renderPanel = computed(() => {
  switch (activeTab.value) {
    case 'work-board':
      return WorkBoardPanel
    case 'work-board-config':
      return WorkBoardConfigPanel
    case 'scrape':
      return ScrapePanel
    case 'products':
      return ProductManagerPanel
    case 'shops':
      return ShopManagerPanel
    case 'tasks':
      return TaskManager
    case 'logs':
      return DailyLogPanel
    case 'config':
      return ConfigPanel
    case 'report-repair':
      return ReportRepairPanel
    case 'scrape-warnings':
      return ScrapeWarningPanel
    case 'color-options':
      return ColorOptionsPanel
    case 'knowledge':
      return KnowledgePanel
    case 'size-chart-supplement':
      return SizeChartSupplementPanel
    case 'excel-processor':
      return ExcelProcessorPanel
    case 'wash-label':
      return WashLabelPanel
    case 'wash-label-strategy':
      return WashLabelStrategyPanel
    case 'business-opportunity':
      return BusinessOpportunityPanel
    default:
      return WorkBoardPanel
  }
})

watch(
  activeTabMeta,
  (value) => {
    document.title = `${value.name} - 森畔货盘中台`
  },
  { immediate: true }
)

watch(
  activeTab,
  (value) => {
    const nextHash = `#/${value}`
    if (window.location.hash !== nextHash) {
      window.location.hash = nextHash
    }
  }
)

onMounted(async () => {
  resolveTabFromHash()
  if (!window.location.hash) {
    window.location.hash = `#/${activeTab.value}`
  }
  handleResize()
  window.addEventListener('resize', handleResize)
  window.addEventListener('hashchange', resolveTabFromHash)
  await store.fetchConfig()
  await store.fetchPriceStrategy()
  await store.fetchJsonDirs()
  await store.fetchBoardConfig()
  store.connectWs()
  store.connectScraperWs()
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  window.removeEventListener('hashchange', resolveTabFromHash)
  store.disconnectWs()
  store.disconnectScraperWs()
})
</script>

<template>
  <NConfigProvider :theme-overrides="themeOverrides">
    <NNotificationProvider>
      <NDialogProvider>
        <NMessageProvider>
          <NLayout class="app-shell">
            <NLayoutHeader bordered class="app-header">
              <div class="app-header__inner">
                <div class="app-header__left">
                  <NButton
                    v-if="isMobile"
                    quaternary
                    circle
                    size="large"
                    class="app-header__menu-btn"
                    @click="mobileMenuVisible = true"
                  >
                    ☰
                  </NButton>

                  <div class="brand-mark">森</div>

                  <div class="app-header__brand">
                    <div class="app-header__brand-title">森畔货盘中台</div>
                    <div class="app-header__brand-subtitle">{{ activeTabMeta.desc }}</div>
                  </div>
                </div>

                <div class="app-header__right">
                  <NSpace wrap :size="[8, 8]" justify="end">
                    <NTag
                      v-for="item in headerStatus"
                      :key="item.key"
                      :type="item.type"
                      round
                      size="medium"
                    >
                      {{ item.text }}
                    </NTag>
                    <NTag v-if="headerStatus.length === 0" round size="medium">系统空闲</NTag>
                  </NSpace>
                </div>
              </div>
            </NLayoutHeader>

            <NLayout has-sider class="app-main" :style="{ height: `calc(100vh - ${HEADER_HEIGHT}px)` }">
              <NLayoutSider
                v-if="!isMobile"
                bordered
                :width="280"
                content-style="padding: 18px 16px;"
                class="app-sider"
              >
                <div class="app-sider__inner">
                  <NCard :bordered="false" size="small" class="app-sider__intro">
                    <div class="app-sider__intro-title">当前页面</div>
                    <div class="app-sider__intro-name">{{ activeTabMeta.icon }} {{ activeTabMeta.name }}</div>
                    <div class="app-sider__intro-desc">{{ activeTabMeta.desc }}</div>
                  </NCard>

                  <NCard title="系统导航" size="small" :bordered="false" class="app-sider__menu-card">
                    <NMenu
                      :value="activeTab"
                      :options="menuOptions"
                      @update:value="handleSelectTab"
                    />
                  </NCard>
                </div>
              </NLayoutSider>

              <NLayoutContent content-style="padding: 18px;" class="app-content">
                <div class="app-panel-host">
                  <component :is="renderPanel" />
                </div>
              </NLayoutContent>
            </NLayout>

            <NDrawer v-model:show="mobileMenuVisible" placement="left" :width="300">
              <NDrawerContent title="系统导航" closable>
                <NCard :bordered="false" size="small" class="mb-4 rounded-2xl bg-slate-50">
                  <div class="app-sider__intro-title">当前页面</div>
                  <div class="app-sider__intro-name">{{ activeTabMeta.icon }} {{ activeTabMeta.name }}</div>
                  <div class="app-sider__intro-desc">{{ activeTabMeta.desc }}</div>
                </NCard>
                <NMenu
                  :value="activeTab"
                  :options="menuOptions"
                  @update:value="handleSelectTab"
                />
              </NDrawerContent>
            </NDrawer>
          </NLayout>
        </NMessageProvider>
      </NDialogProvider>
    </NNotificationProvider>
  </NConfigProvider>
</template>

<style scoped>
.app-shell {
  height: 100vh;
  overflow: hidden;
  background:
    radial-gradient(circle at top left, rgba(15, 118, 110, 0.07), transparent 28%),
    radial-gradient(circle at bottom right, rgba(37, 99, 235, 0.05), transparent 30%),
    #f4f7f4;
}

.app-header {
  height: 86px;
  background: rgba(244, 247, 244, 0.9);
  backdrop-filter: blur(16px);
}

.app-header__inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  height: 100%;
  padding: 18px 20px;
}

.app-header__left {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.app-header__right {
  min-width: 0;
}

.app-header__menu-btn {
  color: #0f172a;
}

.brand-mark {
  width: 46px;
  height: 46px;
  border-radius: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #0f766e, #2563eb);
  color: #fff;
  font-size: 20px;
  font-weight: 800;
  box-shadow: 0 10px 24px rgba(15, 118, 110, 0.22);
}

.app-header__brand {
  min-width: 0;
  min-height: 48px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.app-header__brand-title {
  font-size: 22px;
  line-height: 1.2;
  font-weight: 700;
  color: #0f172a;
}

.app-header__brand-subtitle {
  margin-top: 4px;
  font-size: 13px;
  color: #64748b;
  max-width: 720px;
  min-height: 20px;
}

.app-main {
  overflow: hidden;
}

.app-sider {
  height: 100%;
  background: #f8faf8;
}

.app-sider :deep(.n-layout-sider-scroll-container) {
  height: 100%;
}

.app-sider__inner {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-height: 100%;
}

.app-sider__intro {
  background: linear-gradient(135deg, #f0fdfa, #eff6ff);
  min-height: 132px;
}

.app-sider__menu-card {
  flex: 1;
}

.app-sider__menu-card :deep(.n-card-content) {
  min-height: 0;
}

.app-sider__menu-card :deep(.n-card-header) {
  padding-bottom: 8px;
}

.app-sider__intro-title {
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
}

.app-sider__intro-name {
  margin-top: 6px;
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
}

.app-sider__intro-desc {
  margin-top: 6px;
  font-size: 13px;
  line-height: 1.6;
  color: #475569;
  min-height: 42px;
}

.app-content {
  height: 100%;
  overflow: hidden;
}

.app-panel-host {
  height: 100%;
  overflow: auto;
  padding-right: 2px;
}

@media (max-width: 960px) {
  .app-header {
    height: auto;
    min-height: 86px;
  }

  .app-header__inner {
    padding: 14px 12px;
    align-items: flex-start;
    flex-direction: column;
    height: auto;
  }

  .app-header__brand-title {
    font-size: 18px;
  }

  .app-header__brand-subtitle {
    max-width: 100%;
  }

  .app-header__right {
    width: 100%;
  }

  .app-panel-host {
    padding-right: 0;
  }
}
</style>
