<script setup>
import { ref, onMounted, onUnmounted, computed } from 'vue'
import axios from 'axios'
import { createDiscreteApi } from 'naive-ui'

const { message } = createDiscreteApi(['message'])
const api = axios.create({ baseURL: '/api' })

const mode = ref('folder')
const folderPath = ref('')
const linksInput = ref('')
const outputFolder = ref('17zwd_output')
const cookieInput = ref('')
const headless = ref(true)
const items = ref([])
const status = ref({
  running: false,
  current: 0,
  total: 0,
  logs: [],
  results: []
})

const isRunning = computed(() => status.value.running)
const progress = computed(() => {
  if (!status.value.total) return 0
  return Math.round((status.value.current / status.value.total) * 100)
})

let ws = null

function connectWs() {
  if (ws) return
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${protocol}//${window.location.host}/ws/color-options`
  ws = new WebSocket(wsUrl)
  ws.onmessage = (event) => {
    const data = JSON.parse(event.data)
    status.value = data
  }
  ws.onclose = () => {
    ws = null
    setTimeout(connectWs, 3000)
  }
}

function disconnectWs() {
  if (ws) {
    ws.close()
    ws = null
  }
}

onMounted(() => {
  connectWs()
})

onUnmounted(() => {
  disconnectWs()
})

async function selectFolder(target = 'folder') {
  try {
    const res = await api.get('/scrape/select-folder')
    if (res.data.folder) {
      if (target === 'output') {
        outputFolder.value = res.data.folder
      } else {
        folderPath.value = res.data.folder
      }
    }
  } catch (e) {
    message.error('选择文件夹失败: ' + e.message)
  }
}

async function scanFolder() {
  if (!folderPath.value) {
    message.warning('请先选择文件夹')
    return
  }
  try {
    const res = await api.post('/color-options/scan-folder', null, { params: { folder_path: folderPath.value } })
    if (res.data && res.data.items) {
      items.value = res.data.items
      message.success(`已识别 ${res.data.count} 个商品`)
    }
  } catch (e) {
    message.error('扫描失败: ' + e.message)
  }
}

async function startColorOptions() {
  if (mode.value === 'folder') {
    if (!folderPath.value) {
      message.warning('请先选择文件夹')
      return
    }
  } else {
    const links = linksInput.value.split('\n')
      .map(l => l.trim())
      .filter(l => l && (l.startsWith('http://') || l.startsWith('https://')))
    if (links.length === 0) {
      message.warning('请输入至少一个有效链接')
      return
    }
  }
  try {
    let res
    if (mode.value === 'folder') {
      res = await api.post('/color-options/start', {
        folder_path: folderPath.value,
        cookie: cookieInput.value.trim(),
        headless: headless.value
      })
    } else {
      const links = linksInput.value.split('\n')
        .map(l => l.trim())
        .filter(l => l && (l.startsWith('http://') || l.startsWith('https://')))
      res = await api.post('/color-options/start-links', {
        links,
        cookie: cookieInput.value.trim(),
        output_folder: outputFolder.value,
        headless: headless.value
      })
    }
    if (res.data.success) {
      message.success('颜色图任务已启动')
    } else {
      message.error(res.data.message || '启动失败')
    }
  } catch (e) {
    message.error('启动失败: ' + e.message)
  }
}

async function stopColorOptions() {
  try {
    await api.post('/color-options/stop')
    message.success('已发送停止请求')
  } catch (e) {
    message.error('停止失败: ' + e.message)
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <div class="flex items-center justify-between mb-4">
        <h2 class="text-lg font-semibold text-gray-800">颜色图专用爬取</h2>
        <div v-if="isRunning" class="flex items-center space-x-2 bg-green-100 px-3 py-1 rounded-full">
          <div class="animate-spin w-4 h-4 border-2 border-green-600 border-t-transparent rounded-full"></div>
          <span class="text-sm text-green-700">进行中 {{ status.current }}/{{ status.total }}</span>
        </div>
      </div>

      <div class="space-y-4">
        <div class="flex gap-2 mb-2">
          <button
            @click="mode = 'folder'"
            :class="[
              'px-4 py-2 rounded-lg text-sm font-medium transition-colors',
              mode === 'folder'
                ? 'bg-orange-100 text-orange-700 border border-orange-300'
                : 'bg-gray-100 text-gray-600 border border-gray-200 hover:bg-gray-200'
            ]"
          >
            文件夹模式
          </button>
          <button
            @click="mode = 'links'"
            :class="[
              'px-4 py-2 rounded-lg text-sm font-medium transition-colors',
              mode === 'links'
                ? 'bg-orange-100 text-orange-700 border border-orange-300'
                : 'bg-gray-100 text-gray-600 border border-gray-200 hover:bg-gray-200'
            ]"
          >
            链接模式
          </button>
        </div>

        <div v-if="mode === 'folder'">
          <label class="block text-sm font-medium text-gray-700 mb-2">目标文件夹（包含多个子文件夹的 info.json）</label>
          <div class="flex gap-2">
            <input
              v-model="folderPath"
              type="text"
              placeholder="选择包含 info.json 的父目录"
              class="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              :disabled="isRunning"
            />
            <button
              @click="selectFolder('folder')"
              :disabled="isRunning"
              class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 disabled:opacity-50"
            >
              浏览
            </button>
            <button
              @click="scanFolder"
              :disabled="isRunning"
              class="px-4 py-2 bg-blue-100 text-blue-700 rounded-lg hover:bg-blue-200 disabled:opacity-50"
            >
              扫描
            </button>
          </div>
        </div>

        <div v-else>
          <label class="block text-sm font-medium text-gray-700 mb-2">商品链接（每行一个）</label>
          <textarea
            v-model="linksInput"
            rows="6"
            placeholder="https://xt.17zwd.com/item/xxx"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500 font-mono text-sm"
            :disabled="isRunning"
          ></textarea>
          <label class="block text-sm font-medium text-gray-700 mt-3 mb-2">输出文件夹</label>
          <div class="flex gap-2">
            <input
              v-model="outputFolder"
              type="text"
              placeholder="17zwd_output"
              class="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              :disabled="isRunning"
            />
            <button
              @click="selectFolder('output')"
              :disabled="isRunning"
              class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 disabled:opacity-50"
            >
              浏览
            </button>
          </div>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">Cookie（可选）</label>
          <input
            v-model="cookieInput"
            type="text"
            placeholder="需要登录时填写"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            :disabled="isRunning"
          />
        </div>

        <div class="flex items-center pt-2">
          <label class="flex items-center space-x-2 cursor-pointer">
            <input
              v-model="headless"
              type="checkbox"
              class="w-4 h-4 text-primary-600 rounded focus:ring-primary-500"
              :disabled="isRunning"
            />
            <span class="text-sm text-gray-700">无头模式（不显示浏览器）</span>
          </label>
        </div>

        <div class="flex gap-3">
          <button
            @click="startColorOptions"
            :disabled="isRunning || (mode === 'folder' && !folderPath) || (mode === 'links' && !linksInput)"
            class="px-6 py-2 bg-orange-600 text-white rounded-lg hover:bg-orange-700 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {{ isRunning ? '任务进行中...' : '开始爬取颜色图' }}
          </button>
          <button
            @click="stopColorOptions"
            :disabled="!isRunning"
            class="px-6 py-2 bg-red-100 text-red-600 rounded-lg hover:bg-red-200 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            停止
          </button>
        </div>
      </div>
    </div>

    <div v-if="mode === 'folder' && items.length > 0" class="bg-white rounded-xl shadow-sm p-4">
      <div class="flex items-center justify-between mb-2">
        <span class="text-sm font-medium text-gray-700">已识别商品</span>
        <span class="text-sm text-gray-500">{{ items.length }} 个</span>
      </div>
      <div class="overflow-auto max-h-72">
        <table class="min-w-full text-sm">
          <thead class="text-gray-500">
            <tr>
              <th class="text-left py-2 pr-4">店铺</th>
              <th class="text-left py-2 pr-4">SKU</th>
              <th class="text-left py-2">URL</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(it, idx) in items" :key="idx" class="border-t">
              <td class="py-2 pr-4 text-gray-700">{{ it.shop_name || '-' }}</td>
              <td class="py-2 pr-4 text-gray-700">{{ it.sku || '-' }}</td>
              <td class="py-2 text-gray-500 break-all">{{ it.url || '-' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="progress > 0" class="bg-white rounded-xl shadow-sm p-4">
      <div class="flex items-center justify-between mb-2">
        <span class="text-sm font-medium text-gray-700">任务进度</span>
        <span class="text-sm text-gray-500">{{ progress }}%</span>
      </div>
      <div class="w-full bg-gray-200 rounded-full h-2">
        <div
          class="bg-orange-500 h-2 rounded-full transition-all duration-300"
          :style="{ width: progress + '%' }"
        ></div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h3 class="text-md font-semibold text-gray-800 mb-3">颜色图日志</h3>
      <div class="bg-gray-900 rounded-lg p-4 h-72 overflow-y-auto font-mono text-sm">
        <div v-if="(status.logs || []).length === 0" class="text-gray-500">
          等待任务开始...
        </div>
        <div v-for="(log, index) in status.logs || []" :key="index" class="text-gray-300 mb-1">
          <span class="ml-2">{{ log }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
