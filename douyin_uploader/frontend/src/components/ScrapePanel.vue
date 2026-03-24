<script setup>
import { ref, onMounted, onUnmounted, computed, watch } from 'vue'
import { useAppStore } from '../stores/app'
import { createDiscreteApi } from 'naive-ui'

const store = useAppStore()
const { message, notification } = createDiscreteApi(['message', 'notification'])

const shops = ref({})
const selectedShopId = ref('')
const linksInput = ref('')
const cookieInput = ref('')
const outputFolder = ref('17zwd_output')
const headless = ref(true)
const inputFile = ref('')
const fileOffset = ref(0)
const scrapeMode = ref('links')
const isRunning = computed(() => store.scraperStatus.running)
const logs = computed(() => store.scraperStatus.logs || [])
const uploadLogs = computed(() => store.uploadStatus.logs || [])
const fileState = ref({})
const autoUploadEnabled = ref(false)
const queueStatus = ref({})
const queueRefreshTimer = ref(null)
const scraperHeadless = ref(true)
const uploadHeadless = ref(true)
const autoPublish = ref(false)
const lastWarningId = ref('')
const listPageUrl = ref('')
const linkOutputFile = ref('')
const targetDate = ref('')
const extractingLinks = ref(false)
const LAST_SELECTED_SHOP_KEY = 'scrape.last_selected_shop_id'
const listExportText = {
  title: '导出指定日期及之后的商品链接',
  listUrlPlaceholder: '请输入列表页链接',
  datePlaceholder: '指定日期，例如 03-20',
  outputPlaceholder: '输出 txt 文件路径（UTF-8）',
  chooseFile: '选择文件',
  hint: '仅导出该日期及之后的商品，每行格式：',
  exporting: '导出中...',
  export: '导出链接',
  needUrl: '请输入列表页链接',
  needDate: '请输入指定日期，例如 03-20',
  selectFileFailed: '选择输出文件失败',
  exportFailed: '导出失败',
}

watch(
  () => store.scraperStatus.warning_event,
  (warning) => {
    if (!warning || !warning.id || warning.id === lastWarningId.value) {
      return
    }
    lastWarningId.value = warning.id
    const rawText = warning.detail?.raw_text ? `原始内容：${warning.detail.raw_text}` : ''
    const itemId = warning.detail?.item_id ? `17网商品ID：${warning.detail.item_id}` : ''
    const sku = warning.detail?.sku ? `货号：${warning.detail.sku}` : ''
    const title = warning.detail?.title ? `标题：${warning.detail.title}` : ''
    notification.warning({
      title: '材质成分告警',
      content: [warning.message, itemId, sku, title, rawText].filter(Boolean).join('\n'),
      duration: 8000
    })
  },
  { deep: true }
)

onMounted(async () => {
  const cachedInputFile = localStorage.getItem('scrape.last_input_file') || ''
  if (cachedInputFile) {
    inputFile.value = cachedInputFile
  }
  selectedShopId.value = localStorage.getItem(LAST_SELECTED_SHOP_KEY) || ''
  store.connectScraperWs()
  store.connectWs()
  await loadFileState()
  await loadConfig()
  await loadShops()
  await loadQueueStatus()
  await store.fetchUploadStatus()
  startQueueStatusPolling()
  scraperHeadless.value = store.config.scraper_headless !== undefined ? store.config.scraper_headless : true
})

onUnmounted(() => {
  store.disconnectScraperWs()
  store.disconnectWs()
  stopQueueStatusPolling()
})

function startQueueStatusPolling() {
  stopQueueStatusPolling()
  queueRefreshTimer.value = setInterval(async () => {
    await loadQueueStatus()
  }, 5000)
}

function stopQueueStatusPolling() {
  if (queueRefreshTimer.value) {
    clearInterval(queueRefreshTimer.value)
    queueRefreshTimer.value = null
  }
}

async function loadQueueStatus() {
  try {
    const res = await store.fetchTaskQueueStatus()
    queueStatus.value = res.status || {}
    autoUploadEnabled.value = queueStatus.value.auto_upload_enabled || false
  } catch (e) {
    console.error('加载队列状态失败:', e)
  }
}

async function loadShops() {
  try {
    shops.value = await store.fetchShops()
    const shopList = Object.values(shops.value || {})
    if (selectedShopId.value && !shopList.some(item => item.shop_id === selectedShopId.value)) {
      selectedShopId.value = ''
      localStorage.removeItem(LAST_SELECTED_SHOP_KEY)
    }
  } catch (e) {
    console.error('加载商家失败:', e)
  }
}

watch(selectedShopId, (value) => {
  if (value) {
    localStorage.setItem(LAST_SELECTED_SHOP_KEY, value)
  } else {
    localStorage.removeItem(LAST_SELECTED_SHOP_KEY)
  }
})

async function toggleAutoUpload() {
  try {
    const newValue = !autoUploadEnabled.value
    await store.setAutoUpload(newValue)
    autoUploadEnabled.value = newValue
    message.success(newValue ? '已开启自动上传' : '已关闭自动上传')

    if (newValue) {
      await store.startUploadWorker()
    }
  } catch (e) {
    message.error('设置失败: ' + e.message)
  }
}

async function clearQueue() {
  if (!confirm('确定要清空上传队列吗？')) return
  try {
    await store.clearTaskQueue()
    await loadQueueStatus()
    message.success('队列已清空')
  } catch (e) {
    message.error('清空失败：' + e.message)
  }
}

async function saveUploadConfig() {
  try {
    await store.updateConfig('upload_headless', uploadHeadless.value)
    await store.updateConfig('auto_publish', autoPublish.value)
    message.success('上传配置保存成功')
  } catch (e) {
    message.error('保存失败：' + e.message)
  }
}

async function loadConfig() {
  try {
    // 加载爬取器配置
    const config = await store.fetchScraperConfig()
    cookieInput.value = config.cookie || ''
    outputFolder.value = config.output_folder || '17zwd_output'
    headless.value = config.headless !== false
    inputFile.value = config.last_input_file || inputFile.value || ''
    if (inputFile.value) {
      localStorage.setItem('scrape.last_input_file', inputFile.value)
    }
    if (inputFile.value && fileState.value[inputFile.value] !== undefined) {
      fileOffset.value = fileState.value[inputFile.value]
    }
    
    // 加载上传配置
    await store.fetchConfig()
    uploadHeadless.value = store.config.upload_headless !== undefined ? store.config.upload_headless : true
    autoPublish.value = store.config.auto_publish !== undefined ? store.config.auto_publish : false
  } catch (e) {
    console.error('加载配置失败:', e)
  }
}

async function saveCookie() {
  if (!cookieInput.value.trim()) {
    message.warning('请先输入 Cookie')
    return
  }
  try {
    await store.saveScraperConfig(cookieInput.value.trim(), outputFolder.value, headless.value)
    message.success('Cookie 已保存')
  } catch (e) {
    message.error('保存失败: ' + e.message)
  }
}

async function loadFileState() {
  try {
    const res = await store.fetchFileState()
    fileState.value = res.file_state || {}
    if (inputFile.value && fileState.value[inputFile.value] !== undefined) {
      fileOffset.value = fileState.value[inputFile.value]
    }
  } catch (e) {
    console.error('获取文件状态失败:', e)
  }
}

async function selectOutputFolder() {
  const folder = await store.selectFolder()
  if (folder) {
    outputFolder.value = folder
    await store.updateScraperConfig(cookieInput.value, folder, inputFile.value, headless.value)
  }
}

async function selectTaskFile() {
  const file = await store.selectFile()
  if (file) {
    inputFile.value = file
    localStorage.setItem('scrape.last_input_file', file)
    await store.updateScraperConfig(cookieInput.value, outputFolder.value, file, headless.value)
    if (fileState.value[file] !== undefined) {
      fileOffset.value = fileState.value[file]
    } else {
      fileOffset.value = 0
    }
  }
}

async function startScrape() {
  if (scrapeMode.value === 'links') {
    const links = linksInput.value.split('\n')
      .map(l => l.trim())
      .filter(l => l && (l.startsWith('http://') || l.startsWith('https://')))

    if (links.length === 0) {
      message.warning('请输入至少一个有效的商品链接')
      return
    }

    const cookie = cookieInput.value.trim()

    try {
      const result = await store.startScrape(links, cookie, outputFolder.value, headless.value, selectedShopId.value)
      if (result.success) {
        console.log('爬取任务已启动')
      } else {
        message.error(result.message || '启动失败')
      }
    } catch (e) {
      message.error('启动失败: ' + e.message)
    }
  } else {
    if (!inputFile.value) {
      message.warning('请选择任务文件')
      return
    }

    localStorage.setItem('scrape.last_input_file', inputFile.value)

    const cookie = cookieInput.value.trim()

    try {
      const result = await store.startScrapeFromFile(inputFile.value, cookie, outputFolder.value, headless.value, selectedShopId.value)
      if (result.success) {
        console.log('文件轮询任务已启动')
      } else {
        message.error(result.message || '启动失败')
      }
    } catch (e) {
      message.error('启动失败: ' + e.message)
    }
  }
}

async function selectLinkOutputFile() {
  try {
    const file = await store.selectOutputFile()
    if (file) {
      linkOutputFile.value = file
    }
  } catch (e) {
    message.error(listExportText.selectFileFailed + ': ' + e.message)
  }
}

async function extractListLinks() {
  const listUrl = listPageUrl.value.trim()
  if (!listUrl) {
    message.warning(listExportText.needUrl)
    return
  }

  if (!targetDate.value.trim()) {
    message.warning(listExportText.needDate)
    return
  }

  extractingLinks.value = true
  try {
    const result = await store.extractListLinks(
      listUrl,
      linkOutputFile.value.trim(),
      targetDate.value.trim(),
      cookieInput.value.trim(),
      headless.value
    )

    if (result.success) {
      if (result.file_path) {
        linkOutputFile.value = result.file_path
      }
      message.success(`已导出 ${result.count || 0} 条商品链接`)
    } else {
      message.error(result.message || listExportText.exportFailed)
    }
  } catch (e) {
    message.error(listExportText.exportFailed + ': ' + e.message)
  } finally {
    extractingLinks.value = false
  }
}

async function stopScrape() {
  console.log('[DEBUG] stopScrape clicked!')
  try {
    console.log('[DEBUG] Calling store.stopScrape...')
    const result = await store.stopScrape()
    console.log('[DEBUG] store.stopScrape result:', result)
    message.success('已发送停止请求')
  } catch (e) {
    console.error('[DEBUG] stopScrape failed:', e)
    message.error('停止失败: ' + e.message)
  }
}

function clearLogs() {
  store.resetScraper()
}

function toggleMode(mode) {
  scrapeMode.value = mode
}

function onInputFileChange(e) {
  inputFile.value = e.target.value
  if (fileState.value[inputFile.value] !== undefined) {
    fileOffset.value = fileState.value[inputFile.value]
  } else {
    fileOffset.value = 0
  }
}

async function resetOffset() {
  if (!inputFile.value) {
    message.warning('请先选择任务文件')
    return
  }
  if (confirm(`确定要重置"${inputFile.value}" 的偏移量吗？`)) {
    try {
      await store.resetFileOffset(inputFile.value)
      fileOffset.value = 0
      await loadFileState()
      message.success('偏移量已重置')
    } catch (e) {
      message.error('重置失败: ' + e.message)
    }
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <div class="flex items-center justify-between mb-4">
        <h2 class="text-lg font-semibold text-gray-800">17 网商品采集</h2>
        <div v-if="isRunning" class="flex items-center space-x-2 bg-green-100 px-3 py-1 rounded-full">
          <div class="animate-spin w-4 h-4 border-2 border-green-600 border-t-transparent rounded-full"></div>
          <span class="text-sm text-green-700">
            {{ scrapeMode === 'file' ? '轮询中' : '采集中' }}
            <span v-if="scrapeMode === 'file' && fileState[inputFile] !== undefined" class="text-green-600">
              (偏移量：{{ fileState[inputFile] }})
            </span>
          </span>
        </div>
      </div>

      <div class="mb-4 p-3 bg-gray-50 rounded-lg">
        <label class="flex items-center space-x-3">
          <input
            v-model="scraperHeadless"
            type="checkbox"
            class="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
          />
          <span class="text-sm font-medium text-gray-700">无头模式（爬虫运行时不显示浏览器窗口）</span>
        </label>
      </div>

      <div class="space-y-4">
        <div class="flex gap-2 mb-4">
          <button
            @click="toggleMode('links')"
            :class="[
              'px-4 py-2 rounded-lg text-sm font-medium transition-colors',
              scrapeMode === 'links'
                ? 'bg-orange-100 text-orange-700 border border-orange-300'
                : 'bg-gray-100 text-gray-600 border border-gray-200 hover:bg-gray-200'
            ]"
          >
            链接模式
          </button>
          <button
            @click="toggleMode('file')"
            :class="[
              'px-4 py-2 rounded-lg text-sm font-medium transition-colors',
              scrapeMode === 'file'
                ? 'bg-orange-100 text-orange-700 border border-orange-300'
                : 'bg-gray-100 text-gray-600 border border-gray-200 hover:bg-gray-200'
            ]"
          >
            文件轮询模式
          </button>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">选择商家配置（可选）</label>
          <select
            v-model="selectedShopId"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            :disabled="isRunning"
          >
            <option value="">不选择（兼容旧数据）</option>
            <option v-for="(s, id) in shops" :key="id" :value="id">
              {{ s.shop_name || id }}
            </option>
          </select>
          <p class="text-xs text-gray-500 mt-1">选择后会写入 shop_profile_id，上传时按该商家配置应用标题/属性补充</p>
        </div>

        <div v-if="scrapeMode === 'links'">
          <label class="block text-sm font-medium text-gray-700 mb-2">商品链接（每行一个）</label>
          <textarea
            v-model="linksInput"
            rows="6"
            placeholder="https://xt.17zwd.com/item/xxx"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500 font-mono text-sm"
            :disabled="isRunning"
          ></textarea>
          <div class="mt-4 rounded-lg border border-blue-200 bg-blue-50 p-4 space-y-3">
            <div class="text-sm font-semibold text-blue-900">{{ listExportText.title }}</div>
            <input
              v-model="listPageUrl"
              type="text"
              :placeholder="listExportText.listUrlPlaceholder"
              class="w-full px-4 py-2 border border-blue-200 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              :disabled="isRunning || extractingLinks"
            />
            <input
              v-model="targetDate"
              type="text"
              :placeholder="listExportText.datePlaceholder"
              class="w-full px-4 py-2 border border-blue-200 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              :disabled="isRunning || extractingLinks"
            />
            <div class="flex gap-2">
              <input
                v-model="linkOutputFile"
                type="text"
                :placeholder="listExportText.outputPlaceholder"
                class="flex-1 px-4 py-2 border border-blue-200 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
                :disabled="isRunning || extractingLinks"
              />
              <button
                @click="selectLinkOutputFile"
                :disabled="isRunning || extractingLinks"
                class="px-4 py-2 bg-white text-blue-700 rounded-lg border border-blue-200 hover:bg-blue-100 disabled:opacity-50"
              >
                {{ listExportText.chooseFile }}
              </button>
            </div>
            <div class="flex items-center justify-between gap-3">
              <p class="text-xs text-blue-800">
                {{ listExportText.hint }} <code>{"{\"link\":\"url\",\"offset\":0}"}</code>
              </p>
              <button
                @click="extractListLinks"
                :disabled="isRunning || extractingLinks"
                class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {{ extractingLinks ? listExportText.exporting : listExportText.export }}
              </button>
            </div>
          </div>
        </div>

        <div v-else>
          <label class="block text-sm font-medium text-gray-700 mb-2">任务文件 (JSONL)</label>
          <div class="flex gap-2">
            <input
              type="text"
              v-model="inputFile"
              placeholder="输入任务文件路径，或点击选择文件"
              class="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              :disabled="isRunning"
              @change="onInputFileChange({ target: { value: inputFile } })"
            />
            <button
              @click="selectTaskFile"
              :disabled="isRunning"
              class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 disabled:opacity-50"
            >
              选择文件
            </button>
            <button
              @click="resetOffset"
              :disabled="isRunning || !inputFile"
              class="px-4 py-2 bg-yellow-100 text-yellow-700 rounded-lg hover:bg-yellow-200 disabled:opacity-50"
            >
              重置Offset
            </button>
          </div>
          <div v-if="inputFile && fileState[inputFile] !== undefined" class="mt-2 text-sm text-gray-600">
            当前偏移量 <span class="font-mono text-orange-600">{{ fileState[inputFile] }}</span>
          </div>
          <p class="text-xs text-gray-500 mt-1">文件格式：每行一个JSON，包含 link 和 offset 字段</p>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">
            Cookie（可选，需要登录时填写）
            <button
              @click="saveCookie"
              :disabled="isRunning"
              class="ml-2 px-2 py-1 text-xs bg-green-100 text-green-700 rounded hover:bg-green-200 disabled:opacity-50"
            >
              保存
            </button>
          </label>
          <input
            v-model="cookieInput"
            type="text"
            placeholder="登录17网后的Cookie，保存后会自动填写"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            :disabled="isRunning"
          />
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">输出文件夹</label>
            <div class="flex gap-2">
              <input
                v-model="outputFolder"
                type="text"
                placeholder="17zwd_output"
                class="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
                :disabled="isRunning"
              />
              <button
                @click="selectOutputFolder"
                :disabled="isRunning"
                class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 disabled:opacity-50"
              >
                浏览
              </button>
            </div>
          </div>
          <div class="flex items-center pt-6">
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
        </div>

        <div class="flex gap-3">
          <button
            @click="startScrape"
            :disabled="isRunning"
            class="px-6 py-2 bg-orange-600 text-white rounded-lg hover:bg-orange-700 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {{ isRunning ? (scrapeMode === 'file' ? '轮询中...' : '采集中...') : (scrapeMode === 'file' ? '开始轮询' : '开始采集') }}
          </button>
          <button
            @click="stopScrape"
            :disabled="!isRunning"
            class="px-6 py-2 bg-red-100 text-red-600 rounded-lg hover:bg-red-200 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            停止
          </button>
          <button
            @click="clearLogs"
            class="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg hover:bg-gray-200"
          >
            清空日志
          </button>
        </div>

        <div
          v-if="store.scraperStatus.idle_timed_out && store.scraperStatus.idle_message"
          class="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700"
        >
          {{ store.scraperStatus.idle_message }}
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-4">
      <div class="flex items-center justify-between mb-3">
        <div class="flex items-center space-x-2">
          <h3 class="text-md font-semibold text-gray-800">上传队列</h3>
          <span v-if="autoUploadEnabled" class="px-2 py-0.5 text-xs bg-green-100 text-green-700 rounded-full">自动上传已开启</span>
        </div>
        <div class="flex items-center space-x-2">
          <button
            @click="toggleAutoUpload"
            :class="[
              'px-3 py-1 rounded-lg text-sm font-medium transition-colors',
              autoUploadEnabled
                ? 'bg-red-100 text-red-700 hover:bg-red-200'
                : 'bg-green-100 text-green-700 hover:bg-green-200'
            ]"
          >
            {{ autoUploadEnabled ? '关闭自动上传' : '开启自动上传' }}
          </button>
          <button
            @click="clearQueue"
            class="px-3 py-1 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200"
          >
            清空队列
          </button>
        </div>
      </div>
      <div class="grid grid-cols-4 gap-4 text-sm mb-4">
        <div class="bg-gray-50 rounded-lg p-3">
          <div class="text-gray-500">待处理</div>
          <div class="text-xl font-semibold text-gray-800">{{ queueStatus.pending || 0 }}</div>
        </div>
        <div class="bg-gray-50 rounded-lg p-3">
          <div class="text-gray-500">处理中</div>
          <div class="text-xl font-semibold text-blue-600">{{ queueStatus.processing || 0 }}</div>
        </div>
        <div class="bg-gray-50 rounded-lg p-3">
          <div class="text-gray-500">失败</div>
          <div class="text-xl font-semibold text-red-600">{{ queueStatus.failed || 0 }}</div>
        </div>
        <div class="bg-gray-50 rounded-lg p-3">
          <div class="text-gray-500">总计</div>
          <div class="text-xl font-semibold text-gray-800">{{ queueStatus.total || 0 }}</div>
        </div>
      </div>

      <div class="border-t pt-4 space-y-3">
        <h4 class="text-sm font-semibold text-gray-700">自动上传配置</h4>
        <div>
          <label class="flex items-center space-x-3">
            <input
              v-model="uploadHeadless"
              type="checkbox"
              class="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
            />
            <span class="text-sm font-medium text-gray-700">无头模式（上传时不显示浏览器窗口）</span>
          </label>
        </div>
        <div>
          <label class="flex items-center space-x-3">
            <input
              v-model="autoPublish"
              type="checkbox"
              class="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
            />
            <span class="text-sm font-medium text-gray-700">自动发布（上传完成后自动点击发布按钮）</span>
          </label>
        </div>
        <button
          @click="saveUploadConfig"
          class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm"
        >
          保存上传配置
        </button>
      </div>
    </div>

    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div class="bg-white rounded-xl shadow-sm p-6">
        <h3 class="text-md font-semibold text-gray-800 mb-3">采集日志</h3>
        <div class="bg-gray-900 rounded-lg p-4 h-80 overflow-y-auto font-mono text-sm">
          <div v-if="logs.length === 0" class="text-gray-500">
            等待采集任务开始...
          </div>
          <div v-for="(log, index) in logs" :key="`scrape-${index}`" class="text-gray-300 mb-1">
            <span class="text-gray-500">[{{ log.time }}]</span>
            <span class="ml-2">{{ log.message }}</span>
          </div>
        </div>
      </div>

      <div class="bg-white rounded-xl shadow-sm p-6">
        <h3 class="text-md font-semibold text-gray-800 mb-3">上传日志</h3>
        <div class="bg-gray-900 rounded-lg p-4 h-80 overflow-y-auto font-mono text-sm">
          <div v-if="uploadLogs.length === 0" class="text-gray-500">
            等待上传任务开始...
          </div>
          <div v-for="(log, index) in uploadLogs" :key="`upload-${index}`" class="text-gray-300 mb-1">
            <span class="text-gray-500">[{{ log.time }}]</span>
            <span class="ml-2">{{ log.message }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
