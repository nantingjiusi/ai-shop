﻿﻿﻿﻿﻿﻿<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { useAppStore } from './stores/app'
import ConfigPanel from './components/ConfigPanel.vue'
import UploadPanel from './components/UploadPanel.vue'
import ScrapePanel from './components/ScrapePanel.vue'
import TaskManager from './components/TaskManager.vue'
import ColorOptionsPanel from './components/ColorOptionsPanel.vue'
import ShopManagerPanel from './components/ShopManagerPanel.vue'
import ProductManagerPanel from './components/ProductManagerPanel.vue'

const store = useAppStore()
const activeTab = ref('scrape')

const tabs = [
  { id: 'scrape', name: '商品爬取', icon: '🕷️' },
  { id: 'color-options', name: '颜色图补全', icon: '🎨' },
  { id: 'shops', name: '商家管理', icon: '🏬' },
  { id: 'config', name: '配置管理', icon: '⚙️' },
  { id: 'products', name: '商品管理', icon: '🧾' },
  { id: 'upload', name: '上传任务', icon: '⬆️' },
  { id: 'tasks', name: '任务队列', icon: '📋' }
]

onMounted(async () => {
  await store.fetchConfig()
  await store.fetchPriceStrategy()
  await store.fetchJsonDirs()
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
              <span class="text-3xl">抖</span>
              <div>
                <h1 class="text-2xl font-bold">抖音小店自动上架系统</h1>
                <p class="text-primary-100 text-sm">基于17网JSON数据自动上架商品</p>
              </div>
            </div>
            <div v-if="store.uploadStatus.running" class="flex items-center space-x-2 bg-white/20 px-4 py-2 rounded-full">
              <div class="animate-spin w-4 h-4 border-2 border-white border-t-transparent rounded-full"></div>
              <span class="text-sm">上传中 {{ store.uploadStatus.current }}/{{ store.uploadStatus.total }}</span>
            </div>
          </div>
        </div>
      </header>

      <div class="container mx-auto px-4 py-6">
        <div class="flex gap-6">
          <aside class="w-64 flex-shrink-0">
            <nav class="bg-white rounded-xl shadow-sm p-2">
              <button
                v-for="tab in tabs"
                :key="tab.id"
                @click="activeTab = tab.id"
                :class="[
                  'w-full flex items-center space-x-3 px-4 py-3 rounded-lg transition-all duration-200',
                  activeTab === tab.id
                    ? 'bg-primary-50 text-primary-600 font-medium'
                    : 'text-gray-600 hover:bg-gray-50'
                ]"
              >
                <span class="text-xl">{{ tab.icon }}</span>
                <span>{{ tab.name }}</span>
              </button>
            </nav>
          </aside>

          <main class="flex-1">
            <ScrapePanel v-if="activeTab === 'scrape'" />
            <ColorOptionsPanel v-else-if="activeTab === 'color-options'" />
            <ShopManagerPanel v-else-if="activeTab === 'shops'" />
            <ConfigPanel v-else-if="activeTab === 'config'" />
            <ProductManagerPanel v-else-if="activeTab === 'products'" />
            <UploadPanel v-else-if="activeTab === 'upload'" />
            <TaskManager v-else-if="activeTab === 'tasks'" />
          </main>
        </div>
      </div>
    </div>
    </n-message-provider>
  </n-config-provider>
</template>
