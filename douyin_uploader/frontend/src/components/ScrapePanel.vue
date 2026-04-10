<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import axios from 'axios'
import {
  NAlert,
  NButton,
  NCard,
  NCheckbox,
  NEmpty,
  NForm,
  NFormItem,
  NGrid,
  NGi,
  NInput,
  NSelect,
  NSpace,
  NTag,
  NThing,
  useDialog,
  useMessage,
  useNotification
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const api = axios.create({ baseURL: '/api' })

const LAST_SELECTED_SHOP_KEY = 'scrape.last_selected_shop_id'
const PANEL_COLLAPSED_KEY = 'scrape.panel_collapsed'
const EXPORT_PANEL_COLLAPSED_KEY = 'scrape.export_panel_collapsed'

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()
const notification = useNotification()

const shops = ref({})
const selectedShopId = ref('')
const linksInput = ref('')
const cookieInput = ref('')
const outputFolder = ref('17zwd_output')
const headless = ref(true)
const inputFile = ref('')
const fileOffset = ref(0)
const scrapeMode = ref('links')
const fileState = ref({})
const retryQueueCount = ref(0)

async function loadRetryQueueCount() {
  try {
    const res = await api.get('/scrape/retry-queue')
    retryQueueCount.value = res.data?.count || 0
  } catch (e) {
    retryQueueCount.value = 0
  }
}
const autoUploadEnabled = ref(false)
const queueStatus = ref({})
const queueRefreshTimer = ref(null)
const uploadHeadless = ref(true)
const autoPublish = ref(false)
const lastWarningId = ref('')
const listPageUrl = ref('')
const linkOutputFile = ref('')
const targetDate = ref('')
const extractingLinks = ref(false)
const panelCollapsed = ref(false)
const exportPanelCollapsed = ref(false)

const isRunning = computed(() => store.scraperStatus.running)
const logs = computed(() => store.scraperStatus.logs || [])
const uploadLogs = computed(() => store.uploadStatus.logs || [])
const rightColumnClass = computed(() => 'space-y-4 self-start')
const uploadCardClass = computed(() => 'rounded-3xl shadow-sm')
const exportCardClass = computed(() =>
  exportPanelCollapsed.value ? 'rounded-2xl shadow-sm' : 'rounded-3xl shadow-sm'
)

const shopOptions = computed(() => {
  const items = Object.entries(shops.value || {}).map(([id, item]) => ({
    label: item.shop_name || id,
    value: id
  }))
  return [{ label: '不选择（兼容旧数据）', value: '' }, ...items]
})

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
  exportFailed: '导出失败'
}

watch(
  () => store.scraperStatus.warning_event,
  (warning) => {
    if (!warning || !warning.id || warning.id === lastWarningId.value) return
    lastWarningId.value = warning.id
    const rawText = warning.detail?.raw_text ? `原始内容：${warning.detail.raw_text}` : ''
    const itemId = warning.detail?.item_id ? `17网商品ID：${warning.detail.item_id}` : ''
    const sku = warning.detail?.sku ? `货号：${warning.detail.sku}` : ''
    const title = warning.detail?.title ? `标题：${warning.detail.title}` : ''
    notification.warning({
      title: warning.source === 'upload' ? '上传告警' : '采集告警',
      content: [warning.message, itemId, sku, title, rawText].filter(Boolean).join('\n'),
      duration: 8000
    })
  },
  { deep: true }
)

watch(selectedShopId, (value) => {
  if (value) localStorage.setItem(LAST_SELECTED_SHOP_KEY, value)
  else localStorage.removeItem(LAST_SELECTED_SHOP_KEY)
})

watch(panelCollapsed, (value) => {
  localStorage.setItem(PANEL_COLLAPSED_KEY, value ? '1' : '0')
})

watch(exportPanelCollapsed, (value) => {
  localStorage.setItem(EXPORT_PANEL_COLLAPSED_KEY, value ? '1' : '0')
})

onMounted(async () => {
  const cachedInputFile = localStorage.getItem('scrape.last_input_file') || ''
  if (cachedInputFile) inputFile.value = cachedInputFile
  selectedShopId.value = localStorage.getItem(LAST_SELECTED_SHOP_KEY) || ''
  panelCollapsed.value = localStorage.getItem(PANEL_COLLAPSED_KEY) === '1'
  exportPanelCollapsed.value = localStorage.getItem(EXPORT_PANEL_COLLAPSED_KEY) === '1'
  store.connectScraperWs()
  store.connectWs()
  await Promise.all([
    loadFileState(),
    loadRetryQueueCount(),
    loadConfig(),
    loadShops(),
    loadQueueStatus(),
    store.fetchUploadStatus()
  ])
  startQueueStatusPolling()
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
    autoUploadEnabled.value = !!queueStatus.value.auto_upload_enabled
  } catch (error) {
    console.error('加载队列状态失败:', error)
  }
}

async function loadShops() {
  try {
    shops.value = await store.fetchShops()
    const ids = Object.keys(shops.value || {})
    if (selectedShopId.value && !ids.includes(selectedShopId.value)) {
      selectedShopId.value = ''
      localStorage.removeItem(LAST_SELECTED_SHOP_KEY)
    }
  } catch (error) {
    console.error('加载商家失败:', error)
  }
}

async function loadConfig() {
  try {
    const config = await store.fetchScraperConfig()
    cookieInput.value = config.cookie || ''
    outputFolder.value = config.output_folder || '17zwd_output'
    headless.value = config.headless !== false
    inputFile.value = config.last_input_file || inputFile.value || ''
    if (inputFile.value) localStorage.setItem('scrape.last_input_file', inputFile.value)

    await store.fetchConfig()
    const uploadConfig = store.config.upload || {}
    uploadHeadless.value = uploadConfig.headless ?? store.config.upload_headless ?? true
    autoPublish.value = uploadConfig.auto_publish ?? store.config.auto_publish ?? false
  } catch (error) {
    console.error('加载配置失败:', error)
  }
}

async function loadFileState() {
  try {
    const res = await store.fetchFileState()
    fileState.value = res.file_state || {}
    fileOffset.value = res.last_offset || 0
  } catch (error) {
    console.error('获取文件状态失败:', error)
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
  } catch (error) {
    message.error(`保存失败: ${error.message}`)
  }
}

async function selectOutputFolder() {
  const folder = await store.selectFolder()
  if (!folder) return
  outputFolder.value = folder
  await store.updateScraperConfig(cookieInput.value, folder, inputFile.value, headless.value)
}

async function selectTaskFile() {
  const file = await store.selectFile()
  if (!file) return
  inputFile.value = file
  localStorage.setItem('scrape.last_input_file', file)
  await store.updateScraperConfig(cookieInput.value, outputFolder.value, file, headless.value)
  await loadFileState()
}

async function selectLinkOutputFile() {
  try {
    const file = await store.selectOutputFile()
    if (file) linkOutputFile.value = file
  } catch (error) {
    message.error(`${listExportText.selectFileFailed}: ${error.message}`)
  }
}

async function startScrape() {
  if (scrapeMode.value === 'links') {
    const links = linksInput.value
      .split('\n')
      .map((item) => item.trim())
      .filter((item) => item && /^https?:\/\//.test(item))

    if (!links.length) {
      if (retryQueueCount.value > 0) {
        const confirmed = await new Promise((resolve) => {
          dialog.warning({
            title: '无有效链接',
            content: `当前无有效链接，是否采集待采队列（${retryQueueCount.value} 条）？`,
            positiveText: '采集队列',
            negativeText: '取消',
            onPositiveClick: () => resolve(true),
            onNegativeClick: () => resolve(false)
          })
        })
        if (!confirmed) return
      } else {
        message.warning('请输入至少一个有效的商品链接')
        return
      }
    }

    try {
      const result = await store.startScrape(
        links,
        cookieInput.value.trim(),
        outputFolder.value,
        headless.value,
        selectedShopId.value
      )
      if (!result.success) message.error(result.message || '启动失败')
    } catch (error) {
      message.error(`启动失败: ${error.message}`)
    }
    return
  }

  if (!inputFile.value) {
    message.warning('请选择任务文件')
    return
  }

  localStorage.setItem('scrape.last_input_file', inputFile.value)

  try {
    const result = await store.startScrapeFromFile(
      inputFile.value,
      cookieInput.value.trim(),
      outputFolder.value,
      headless.value,
      selectedShopId.value
    )
    if (!result.success) message.error(result.message || '启动失败')
  } catch (error) {
    message.error(`启动失败: ${error.message}`)
  }
}

async function stopScrape() {
  try {
    await store.stopScrape()
    message.success('已发送停止请求')
  } catch (error) {
    message.error(`停止失败: ${error.message}`)
  }
}

function clearLogs() {
  store.resetScraper()
}

async function resetOffset() {
  if (!inputFile.value) {
    message.warning('请先选择任务文件')
    return
  }
  dialog.warning({
    title: '重置偏移',
    content: `确定要重置文件“${inputFile.value}”的偏移量吗？`,
    positiveText: '确定',
    negativeText: '取消',
    async onPositiveClick() {
      try {
        await store.resetFileOffset(inputFile.value)
        fileOffset.value = 0
        await loadFileState()
        message.success('偏移量已重置')
      } catch (error) {
        message.error(`重置失败: ${error.message}`)
      }
    }
  })
}

async function toggleAutoUpload() {
  try {
    const nextValue = !autoUploadEnabled.value
    await store.setAutoUpload(nextValue)
    autoUploadEnabled.value = nextValue
    message.success(nextValue ? '已开启自动上传' : '已关闭自动上传')
    if (nextValue) await store.startUploadWorker()
  } catch (error) {
    message.error(`设置失败: ${error.message}`)
  }
}

async function clearQueue() {
  dialog.warning({
    title: '清空上传队列',
    content: '确定要清空当前上传队列吗？',
    positiveText: '清空',
    negativeText: '取消',
    async onPositiveClick() {
      try {
        await store.clearTaskQueue()
        await loadQueueStatus()
        message.success('队列已清空')
      } catch (error) {
        message.error(`清空失败: ${error.message}`)
      }
    }
  })
}

async function saveUploadConfig() {
  try {
    await store.updateConfig('upload.headless', uploadHeadless.value)
    await store.updateConfig('upload.auto_publish', autoPublish.value)
    message.success('上传配置已保存')
  } catch (error) {
    message.error(`保存失败: ${error.message}`)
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
      if (result.file_path) linkOutputFile.value = result.file_path
      message.success(`已导出 ${result.count || 0} 条商品链接`)
    } else {
      message.error(result.message || listExportText.exportFailed)
    }
  } catch (error) {
    message.error(`${listExportText.exportFailed}: ${error.message}`)
  } finally {
    extractingLinks.value = false
  }
}

function togglePanelCollapsed() {
  panelCollapsed.value = !panelCollapsed.value
}

function toggleExportPanelCollapsed() {
  exportPanelCollapsed.value = !exportPanelCollapsed.value
}
</script>

<template>
  <div class="space-y-6">
    <div class="grid items-stretch gap-4 lg:grid-cols-[minmax(0,1fr)_400px] xl:grid-cols-[minmax(0,1fr)_440px]">
      <div class="min-w-0 space-y-4">
        <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
          <template #header>
            <div class="flex items-start justify-between gap-4">
<!--              <NThing title="商品采集" description="支持链接采集与文件轮询，结果自动接入上传队列。" />-->
              <NThing>
                <template #header>
                  <div class="text-2xl font-semibold text-slate-900">商品采集</div>
                </template>
                <template #description>
                  <div class="text-sm text-slate-500">支持链接采集与文件轮询，结果自动接入上传队列。</div>
                </template>
              </NThing>
              <NSpace size="small" align="center" wrap>
                <NTag v-if="isRunning" type="success" round size="small">
                  {{ scrapeMode === 'file' ? '轮询中' : '采集中' }}
                </NTag>
                <NTag v-else type="default" round size="small">空闲</NTag>
                <NButton size="small" secondary @click="togglePanelCollapsed">
                  {{ panelCollapsed ? '展开配置' : '收起配置' }}
                </NButton>
              </NSpace>
            </div>
          </template>

          <div v-if="panelCollapsed" class="space-y-4">
            <NAlert type="info">
              配置区已收起。任务运行时可以专注查看采集日志和上传日志，需要调整参数时再展开即可。
            </NAlert>
            <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <div class="rounded-2xl bg-slate-50 p-4">
                <div class="text-xs text-slate-500">采集模式</div>
                <div class="mt-1 text-sm font-medium text-slate-900">
                  {{ scrapeMode === 'file' ? '文件轮询模式' : '链接模式' }}
                </div>
              </div>
              <div class="rounded-2xl bg-slate-50 p-4">
                <div class="text-xs text-slate-500">商家配置</div>
                <div class="mt-1 text-sm font-medium text-slate-900">
                  {{ selectedShopId ? (shops[selectedShopId]?.shop_name || selectedShopId) : '未选择' }}
                </div>
              </div>
              <div class="rounded-2xl bg-slate-50 p-4">
                <div class="text-xs text-slate-500">输出目录</div>
                <div class="mt-1 truncate text-sm font-medium text-slate-900">{{ outputFolder || '-' }}</div>
              </div>
              <div class="rounded-2xl bg-slate-50 p-4">
                <div class="text-xs text-slate-500">运行选项</div>
                <div class="mt-1 text-sm font-medium text-slate-900">
                  {{ headless ? '无头模式' : '显示浏览器' }}
                </div>
              </div>
            </div>
          </div>

          <NForm v-else label-placement="top" size="small">
            <NGrid :cols="24" :x-gap="12">
              <NGi :span="24" :md="12">
                <NFormItem label="采集模式">
                  <NSpace>
                    <NButton :type="scrapeMode === 'links' ? 'primary' : 'default'" size="small" @click="scrapeMode = 'links'">
                      链接模式
                    </NButton>
                    <NButton :type="scrapeMode === 'file' ? 'primary' : 'default'" size="small" @click="scrapeMode = 'file'">
                      文件轮询模式
                    </NButton>
                    <NTag v-if="retryQueueCount > 0" round type="success" size="small">{{ retryQueueCount }} 条待采</NTag>
                  </NSpace>
                </NFormItem>
              </NGi>
              <NGi :span="24" :md="12">
                <NFormItem label="商家配置（可选）">
                  <NSelect v-model:value="selectedShopId" :options="shopOptions" :disabled="isRunning" />
                </NFormItem>
              </NGi>
            </NGrid>

            <NFormItem v-if="scrapeMode === 'links'" label="商品链接（每行一个）">
              <NInput
                v-model:value="linksInput"
                type="textarea"
                :autosize="{ minRows: 4, maxRows: 10 }"
                placeholder="https://xt.17zwd.com/item/xxx"
                :disabled="isRunning"
              />
            </NFormItem>

            <template v-else>
              <NFormItem label="任务文件（JSONL）">
                <NSpace vertical size="small" style="width: 100%">
                  <NSpace wrap style="width: 100%">
                    <NInput
                      v-model:value="inputFile"
                      placeholder="输入任务文件路径，或点击选择文件"
                      :disabled="isRunning"
                      style="min-width: 260px; flex: 1"
                    />
                    <NButton size="small" @click="selectTaskFile" :disabled="isRunning">选择文件</NButton>
                    <NButton size="small" secondary type="warning" @click="resetOffset" :disabled="isRunning || !inputFile">
                      重置偏移
                    </NButton>
                  </NSpace>
                  <div class="text-xs text-slate-500">
                    当前偏移量：
                    <span class="font-mono text-orange-600">
                      {{ fileOffset }}
                    </span>
                  </div>
                </NSpace>
              </NFormItem>
            </template>

            <NGrid :cols="24" :x-gap="12">
              <NGi :span="24" :md="16">
                <NFormItem label="Cookie（可选）">
                  <NSpace wrap style="width: 100%">
                    <NInput
                      v-model:value="cookieInput"
                      placeholder="登录 17 网后的 Cookie，保存后会自动回填"
                      :disabled="isRunning"
                      style="min-width: 280px; flex: 1"
                    />
                    <NButton size="small" secondary type="success" @click="saveCookie" :disabled="isRunning">
                      保存 Cookie
                    </NButton>
                  </NSpace>
                </NFormItem>
              </NGi>
              <NGi :span="24" :md="8">
                <NFormItem label="输出目录">
                  <NSpace wrap style="width: 100%">
                    <NInput v-model:value="outputFolder" :disabled="isRunning" style="min-width: 180px; flex: 1" />
                    <NButton size="small" @click="selectOutputFolder" :disabled="isRunning">浏览</NButton>
                  </NSpace>
                </NFormItem>
              </NGi>
            </NGrid>

            <NFormItem>
              <NCheckbox v-model:checked="headless" :disabled="isRunning">
                无头模式（采集时不显示浏览器窗口）
              </NCheckbox>
            </NFormItem>

            <NSpace wrap>
              <NButton type="primary" :disabled="isRunning" @click="startScrape">
                {{ scrapeMode === 'file' ? '开始轮询' : '开始采集' }}
              </NButton>
              <NButton type="error" secondary :disabled="!isRunning" @click="stopScrape">停止</NButton>
              <NButton secondary @click="clearLogs">清空日志</NButton>
            </NSpace>

            <NAlert
              v-if="store.scraperStatus.idle_timed_out && store.scraperStatus.idle_message"
              type="warning"
              class="mt-4"
            >
              {{ store.scraperStatus.idle_message }}
            </NAlert>
          </NForm>
        </NCard>

        <div class="grid gap-4 md:grid-cols-2">
          <div class="min-w-0">
            <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
              <template #header>
                <NThing title="采集日志" description="商品采集日志" />
              </template>
              <div class="rounded-2xl bg-slate-950 p-4 text-sm text-slate-100" style="height: 24rem; overflow-y: auto;">
                <NEmpty
                  v-if="logs.length === 0"
                  description="当前没有采集输出"
                  class="flex h-full items-center justify-center"
                />
                <div v-else class="space-y-2 font-mono">
                  <div v-for="(log, index) in logs" :key="`scrape-${index}`">
                    <span class="text-slate-500">[{{ log.time }}]</span>
                    <span class="ml-2 break-all">{{ log.message }}</span>
                  </div>
                </div>
              </div>
            </NCard>
          </div>

          <div class="min-w-0">
            <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
              <template #header>
                <NThing title="上传日志" description="商品自动上传日志" />
              </template>
              <div class="rounded-2xl bg-slate-950 p-4 text-sm text-slate-100" style="height: 24rem; overflow-y: auto;">
                <NEmpty
                  v-if="uploadLogs.length === 0"
                  description="当前没有上传输出"
                  class="flex h-full items-center justify-center"
                />
                <div v-else class="space-y-2 font-mono">
                  <div v-for="(log, index) in uploadLogs" :key="`upload-${index}`">
                    <span class="text-slate-500">[{{ log.time }}]</span>
                    <span class="ml-2 break-all">{{ log.message }}</span>
                  </div>
                </div>
              </div>
            </NCard>
          </div>
        </div>
      </div>

      <div class="min-w-0">
        <div :class="rightColumnClass">
          <NCard :bordered="false" size="large" :class="uploadCardClass">
            <template #header>
              <div class="flex items-start justify-between gap-4">
                <NThing title="上传任务" description="查看队列状态，控制自动上传与发布模式。" />
                <NTag :type="autoUploadEnabled ? 'success' : 'default'" round size="small">
                  {{ autoUploadEnabled ? '自动上传已开启' : '自动上传已关闭' }}
                </NTag>
              </div>
            </template>

            <NGrid :cols="24" :x-gap="12" :y-gap="12">
              <NGi :span="12">
                <div class="rounded-2xl bg-slate-50 p-4">
                  <div class="text-xs text-slate-500">待处理</div>
                  <div class="mt-1 text-2xl font-semibold text-slate-900">{{ queueStatus.pending || 0 }}</div>
                </div>
              </NGi>
              <NGi :span="12">
                <div class="rounded-2xl bg-slate-50 p-4">
                  <div class="text-xs text-slate-500">处理中</div>
                  <div class="mt-1 text-2xl font-semibold text-sky-600">{{ queueStatus.processing || 0 }}</div>
                </div>
              </NGi>
              <NGi :span="12">
                <div class="rounded-2xl bg-slate-50 p-4">
                  <div class="text-xs text-slate-500">失败</div>
                  <div class="mt-1 text-2xl font-semibold text-rose-600">{{ queueStatus.failed || 0 }}</div>
                </div>
              </NGi>
              <NGi :span="12">
                <div class="rounded-2xl bg-slate-50 p-4">
                  <div class="text-xs text-slate-500">总计</div>
                  <div class="mt-1 text-2xl font-semibold text-slate-900">{{ queueStatus.total || 0 }}</div>
                </div>
              </NGi>
            </NGrid>

            <div class="mt-3 space-y-2">
              <NCheckbox v-model:checked="uploadHeadless">
                无头模式（上传时不显示浏览器窗口）
              </NCheckbox>
              <NCheckbox v-model:checked="autoPublish">
                自动发布（上传完成后自动点击发布按钮）
              </NCheckbox>
            </div>

            <NSpace wrap class="mt-4">
              <NButton size="small" :type="autoUploadEnabled ? 'error' : 'success'" secondary @click="toggleAutoUpload">
                {{ autoUploadEnabled ? '关闭自动上传' : '开启自动上传' }}
              </NButton>
              <NButton size="small" secondary @click="saveUploadConfig">保存上传配置</NButton>
              <NButton size="small" secondary type="warning" @click="clearQueue">清空队列</NButton>
            </NSpace>
          </NCard>

          <NCard :bordered="false" :size="exportPanelCollapsed ? 'small' : 'large'" :class="exportCardClass">
            <template #header>
              <div class="flex items-start justify-between gap-4">
                <NThing title="链接导出" description="将列表页中指定日期及之后的商品链接导出成任务 txt。" />
                <NButton size="small" secondary @click="toggleExportPanelCollapsed">
                  {{ exportPanelCollapsed ? '展开导出' : '收起导出' }}
                </NButton>
              </div>
            </template>

            <div v-if="exportPanelCollapsed" class="space-y-3">
              <div class="rounded-2xl bg-slate-50 p-4">
                <div class="mb-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  <span class="font-medium text-slate-700">导出摘要</span>
                  <NTag size="small" round>{{ targetDate || '未填写日期' }}</NTag>
                  <NTag size="small" round type="info">{{ listPageUrl ? '已填列表页链接' : '未填列表页链接' }}</NTag>
                </div>
                <div class="grid gap-3">
                  <div>
                    <div class="text-xs text-slate-500">指定日期</div>
                    <div class="mt-1 text-sm font-medium text-slate-900">{{ targetDate || '未填写' }}</div>
                  </div>
                  <div>
                    <div class="text-xs text-slate-500">列表页链接</div>
                    <div class="mt-1 truncate text-sm font-medium text-slate-900">{{ listPageUrl || '未填写' }}</div>
                  </div>
                  <div>
                    <div class="text-xs text-slate-500">输出文件</div>
                    <div class="mt-1 truncate text-sm font-medium text-slate-900">{{ linkOutputFile || '未设置输出文件' }}</div>
                  </div>
                </div>
              </div>
            </div>

            <template v-else>
              <NForm label-placement="top" size="small">
                <NFormItem label="列表页链接">
                  <NInput v-model:value="listPageUrl" :placeholder="listExportText.listUrlPlaceholder" :disabled="isRunning || extractingLinks" />
                </NFormItem>
                <NFormItem label="指定日期">
                  <NInput v-model:value="targetDate" :placeholder="listExportText.datePlaceholder" :disabled="isRunning || extractingLinks" />
                </NFormItem>
                <NFormItem label="输出文件">
                  <NSpace wrap style="width: 100%">
                    <NInput
                      v-model:value="linkOutputFile"
                      :placeholder="listExportText.outputPlaceholder"
                      :disabled="isRunning || extractingLinks"
                      style="min-width: 220px; flex: 1"
                    />
                    <NButton size="small" @click="selectLinkOutputFile" :disabled="isRunning || extractingLinks">
                      {{ listExportText.chooseFile }}
                    </NButton>
                  </NSpace>
                </NFormItem>
              </NForm>

              <NAlert type="info" class="mb-4">
                {{ listExportText.hint }} <code>{"{\"link\":\"url\",\"offset\":0}"}</code>
              </NAlert>

              <NButton type="primary" size="small" :loading="extractingLinks" :disabled="isRunning || extractingLinks" @click="extractListLinks">
                {{ extractingLinks ? listExportText.exporting : listExportText.export }}
              </NButton>
            </template>
          </NCard>
        </div>
      </div>
    </div>
  </div>
</template>
