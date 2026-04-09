import { defineStore } from 'pinia'
import { ref } from 'vue'
import axios from 'axios'

const api = axios.create({
  baseURL: '/api'
})

function createDefaultBoardConfig() {
  return {
    title: '森畔货盘中台',
    subtitle: '每日运营看板与待办事项总览。',
    todoItems: [
      { id: 'todo-1', text: '检查采集异常和告警', done: false },
      { id: 'todo-2', text: '处理待上传商品', done: false },
      { id: 'todo-3', text: '复盘今天的问题和修复项', done: false }
    ],
    sections: [
      {
        id: 'section-must',
        title: '必须完成',
        items: ['修复阻塞问题', '跟进高优先级任务']
      },
      {
        id: 'section-doing',
        title: '推进中',
        items: ['整理今天的采集数据', '确认上传结果']
      },
      {
        id: 'section-notes',
        title: '备注',
        items: ['记录需要明天继续处理的事项']
      }
    ]
  }
}
export const useAppStore = defineStore('app', () => {
  const config = ref({})
  const priceStrategy = ref({ percentage: 30, fixed: 0, min_profit: 5 })
  const pricingStrategies = ref([])
  const products = ref([])
  const jsonDirs = ref([])
  const uploadStatus = ref({
    running: false,
    paused: false,
    current: 0,
    total: 0,
    logs: [],
    results: []
  })
  const scraperStatus = ref({
    running: false,
    current: 0,
    total: 0,
    logs: [],
    warnings: [],
    warning_event: null,
    idle_timed_out: false,
    idle_message: ''
  })
  const taskQueueStatus = ref({
    pending: 0,
    processing: 0,
    failed: 0,
    total: 0,
    auto_upload_enabled: false
  })
  const taskQueueTasks = ref([])
  const dailyLogs = ref([])
  const scrapeWarnings = ref([])
  const boardConfig = ref(createDefaultBoardConfig())
  const ws = ref(null)
  const scraperWs = ref(null)

  async function fetchBoardConfig() {
    const res = await api.get('/work-board')
    boardConfig.value = res.data?.data || createDefaultBoardConfig()
    return boardConfig.value
  }

  async function saveBoardConfig(payload) {
    const res = await api.post('/work-board', payload)
    boardConfig.value = res.data?.data || payload
    return boardConfig.value
  }

  async function updateBoardConfig(payload) {
    return saveBoardConfig({
      ...boardConfig.value,
      ...payload
    })
  }

  async function resetBoardConfig() {
    return saveBoardConfig(createDefaultBoardConfig())
  }

  async function toggleBoardTodo(todoId) {
    const nextTodos = boardConfig.value.todoItems.map((item) =>
      item.id === todoId ? { ...item, done: !item.done } : item
    )
    return updateBoardConfig({ todoItems: nextTodos })
  }

  async function fetchConfig() {
    const res = await api.get('/config')
    config.value = res.data
    return res.data
  }

  async function updateConfig(key, value) {
    await api.post('/config', { key, value })
    await fetchConfig()
  }

  async function fetchPriceStrategy() {
    const res = await api.get('/config/price-strategy')
    priceStrategy.value = res.data
    return res.data
  }

  async function updatePriceStrategy(strategy) {
    await api.post('/config/price-strategy', strategy)
    priceStrategy.value = strategy
  }

  async function fetchPricingStrategies(enabledOnly = false) {
    const res = await api.get('/pricing-strategies', { params: { enabled_only: enabledOnly } })
    pricingStrategies.value = res.data.items || []
    return pricingStrategies.value
  }

  async function createPricingStrategy(payload) {
    const res = await api.post('/pricing-strategies', payload)
    await fetchPricingStrategies()
    return res.data
  }

  async function updatePricingStrategyItem(id, payload) {
    const res = await api.put(`/pricing-strategies/${id}`, payload)
    await fetchPricingStrategies()
    return res.data
  }

  async function deletePricingStrategy(id) {
    const res = await api.delete(`/pricing-strategies/${id}`)
    await fetchPricingStrategies()
    return res.data
  }

  async function fetchDoubanConfig() {
    const res = await api.get('/config/douban')
    return res.data
  }

  async function updateDoubanConfig(payload) {
    await api.post('/config/douban', payload)
  }

  async function testDoubanConfig() {
    const res = await api.post('/config/douban/test')
    return res.data
  }

  async function uploadExcel(file, headerRow = 1) {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/excel/upload', formData, { params: { header_row: headerRow } })
    return res.data
  }

  async function refreshPreview(filePath, headerRow = 1) {
    const res = await api.get('/excel/preview', { params: { file_path: filePath, header_row: headerRow } })
    return res.data
  }

  async function processExcel(params) {
    const res = await api.post('/excel/process', params)
    return res.data
  }

  async function retryFailedExcel(params) {
    const res = await api.post('/excel/retry-failed', params)
    return res.data
  }

  async function downloadExcel(filePath) {
    const res = await api.get('/excel/download', { params: { file_path: filePath }, responseType: 'blob' })
    const blob = new Blob([res.data], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filePath.split('/').pop()
    a.click()
    window.URL.revokeObjectURL(url)
  }

  async function deleteExcelRecord(recordId) {
    await api.delete(`/excel/record/${recordId}`)
  }

  let excelWs = null
  const excelProcessorStatus = ref({
    running: false,
    current: 0,
    total: 0,
    current_title: '',
    errors: [],
    completed_indices: [],
    failed_indices: [],
    output_path: '',
    file_path: '',
  })

  function connectExcelProcessorWs() {
    if (excelWs && excelWs.readyState === WebSocket.OPEN) return Promise.resolve()
    return new Promise((resolve, reject) => {
      try {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
        const host = window.location.host
        excelWs = new WebSocket(`${protocol}//${host}/ws/excel-processor`)

        excelWs.onopen = () => {
          console.log('[Excel WS] Connected')
          resolve()
        }

        excelWs.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data)
            excelProcessorStatus.value = data
          } catch (e) {
            console.error('[Excel WS] Parse error:', e)
          }
        }

        excelWs.onclose = () => {
          excelWs = null
          if (excelProcessorStatus.value.running) {
            setTimeout(() => connectExcelProcessorWs(), 3000)
          }
        }

        excelWs.onerror = (error) => {
          console.warn('[Excel WS] Error (may be transient):', error)
          reject(error)
        }
      } catch (e) {
        console.error('[Excel WS] Connection error:', e)
        reject(e)
      }
    })
  }

  function disconnectExcelProcessorWs() {
    if (excelWs) {
      excelWs.close()
      excelWs = null
    }
  }

  async function fetchExcelProcessorStatus() {
    const res = await api.get('/excel-processor/status')
    excelProcessorStatus.value = res.data
    return res.data
  }

  async function fetchExcelProcessRecords() {
    const res = await api.get('/excel/records')
    return res.data
  }

  async function fetchExcelProcessRecord(recordId) {
    const res = await api.get(`/excel/record/${recordId}`)
    return res.data
  }

  async function continueExcelProcess(recordId, cursor = null) {
    const params = { record_id: recordId }
    if (cursor !== null) {
      params.cursor = cursor
    }
    const res = await api.post('/excel/continue', null, { params })
    return res.data
  }

  async function updateRecordPrompt(recordId, prompt) {
    const res = await api.post(`/excel/record/${recordId}/prompt`, null, { params: { prompt } })
    return res.data
  }

  async function updateExcelCursor(recordId, cursor) {
    const res = await api.post(`/excel/record/${recordId}/cursor`, null, { params: { cursor } })
    return res.data
  }

  async function stopExcelProcessor() {
    const res = await api.post('/excel-processor/stop')
    return res.data
  }

  async function updateExcelProcessorStatus(params) {
    const res = await api.post('/excel/update-status', params)
    return res.data
  }

  async function fetchShops() {
    const res = await api.get('/shops')
    return res.data.shops || {}
  }

  async function upsertShop(profile) {
    const res = await api.post('/shops', profile)
    return res.data.shops || {}
  }

  async function batchUpdateTitleSource(titleSourceConfigs) {
    const res = await api.post('/shops/batch-title-source', { title_source_configs: titleSourceConfigs })
    return res.data
  }

  async function deleteShop(shopId) {
    const res = await api.delete('/shops', { params: { shop_id: shopId } })
    return res.data.shops || {}
  }

  async function login(cookie, interactive = false) {
    const res = await api.post('/login', { cookie, interactive })
    return res.data
  }

  async function checkLogin() {
    const res = await api.post('/login/check')
    return res.data
  }

  async function refreshCookie() {
    const res = await api.post('/login/refresh')
    return res.data
  }

  async function fetchProducts(dir) {
    const res = await api.get('/products', { params: { json_dir: dir } })
    products.value = res.data
    return res.data
  }

  async function fetchProductSummary(params = {}) {
    const res = await api.get('/products/summary', { params })
    return res.data
  }

  async function fetchProductDetail(jsonPath) {
    const res = await api.get('/products/detail', { params: { json_path: jsonPath } })
    return res.data
  }

  async function fetchProductImages(folderPath) {
    const res = await api.get('/products/images', { params: { folder_path: folderPath } })
    return res.data
  }

  async function fetchDetailImages(folderPath) {
    const res = await api.get('/products/detail-images', { params: { folder_path: folderPath } })
    return res.data
  }

  async function openProductFolder(folderPath) {
    const res = await api.post('/products/open-folder', null, { params: { folder_path: folderPath } })
    return res.data
  }

  async function repairDouyinIds(reportPath) {
    const res = await api.post('/products/repair-douyin-ids', null, { params: { report_path: reportPath } })
    return res.data
  }

  async function updateProductFields(jsonPath, title, douyinTitle, douyinUrl, douyinItemId, status) {
    const res = await api.post('/products/update', null, {
      params: { json_path: jsonPath, title, douyin_title: douyinTitle, douyin_url: douyinUrl, douyin_item_id: douyinItemId, status }
    })
    return res.data
  }

  async function setProductStatus(jsonPath, status) {
    const res = await api.post('/products/set-status', null, {
      params: { json_path: jsonPath, status }
    })
    return res.data
  }

  async function importProductsFromFolder(folderPath) {
    const res = await api.post('/products/import-folder', null, { params: { folder_path: folderPath } })
    return res.data
  }

  async function backfillProductPrices(params = {}) {
    const res = await api.post('/products/backfill-prices', null, { params })
    return res.data
  }

  async function createProductRecord(payload) {
    const res = await api.post('/products/create', null, { params: payload })
    return res.data
  }

  async function deleteProductRecord(jsonPath) {
    const res = await api.post('/products/delete', null, { params: { json_path: jsonPath } })
    return res.data
  }

  async function fetchJsonDirs() {
    const res = await api.get('/files/json-dirs')
    jsonDirs.value = res.data
    return res.data
  }

  async function startUpload(jsonDir, startIndex = 0, priceStrategyId) {
    const res = await api.post('/upload', {
      json_dir: jsonDir,
      start_index: startIndex,
      price_strategy_id: priceStrategyId
    })
    return res.data
  }

  async function exportProductsExcel(params = {}) {
    const res = await api.get('/products/export-excel', {
      params,
      responseType: 'blob'
    })
    const blob = new Blob([res.data], { type: res.headers['content-type'] || 'application/octet-stream' })
    const disposition = res.headers['content-disposition'] || ''
    const match = disposition.match(/filename=\"?([^\";]+)\"?/)
    const filename = match?.[1] || 'products.xlsx'
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
    return filename
  }

  async function exportProductsDouyinIds(params = {}) {
    const res = await api.get('/products/export-douyin-ids', { params })
    return res.data
  }

  async function stopUpload() {
    const res = await api.post('/upload/stop')
    return res.data
  }

  async function resumeUpload() {
    const res = await api.post('/upload/resume')
    return res.data
  }

  async function fetchUploadStatus() {
    const res = await api.get('/upload/status')
    uploadStatus.value = res.data
    return res.data
  }

  function connectWs() {
    if (ws.value) return
    
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws/status`
    
    ws.value = new WebSocket(wsUrl)
    
    ws.value.onmessage = (event) => {
      const data = JSON.parse(event.data)
      uploadStatus.value = data
    }
    
    ws.value.onclose = () => {
      ws.value = null
      setTimeout(connectWs, 3000)
    }
  }

  function disconnectWs() {
    if (ws.value) {
      ws.value.close()
      ws.value = null
    }
  }

  async function startScrape(links, cookie = '', outputFolder = '17zwd_output', headless = true, shopId = '') {
    const res = await api.post('/scrape', {
      links,
      input_file: '',
      cookie,
      output_folder: outputFolder,
      headless,
      shop_id: shopId
    })
    return res.data
  }

  async function startScrapeFromFile(inputFile, cookie = '', outputFolder = '17zwd_output', headless = true, shopId = '') {
    const res = await api.post('/scrape', {
      links: [],
      input_file: inputFile,
      cookie,
      output_folder: outputFolder,
      headless,
      shop_id: shopId
    })
    return res.data
  }

  async function extractListLinks(listUrl, outputFile = '', targetDate = '', cookie = '', headless = true) {
    const res = await api.post('/scrape/extract-links', {
      list_url: listUrl,
      output_file: outputFile,
      target_date: targetDate,
      cookie,
      headless
    })
    return res.data
  }

  async function stopScrape() {
    console.log('[DEBUG] store.stopScrape called')
    console.log('[DEBUG] Calling API: /api/scrape/stop')
    const res = await api.post('/scrape/stop')
    console.log('[DEBUG] API response:', res)
    scraperStatus.value = {
      ...scraperStatus.value,
      running: false
    }
    return res.data
  }

  async function fetchScraperStatus() {
    const res = await api.get('/scrape/status')
    scraperStatus.value = res.data
    return res.data
  }

  async function fetchFileState() {
    const res = await api.get('/scrape/file-state')
    return res.data
  }

  async function fetchScraperConfig() {
    const res = await api.get('/scrape/config')
    return res.data
  }

  async function saveScraperConfig(cookie, outputFolder, headless) {
    const params = {}
    if (cookie !== undefined) params.cookie = cookie
    if (outputFolder !== undefined) params.output_folder = outputFolder
    if (headless !== undefined) params.headless = headless
    const res = await api.post('/scrape/config', null, { params })
    return res.data
  }

  async function updateScraperConfig(cookie, outputFolder, inputFile, headless) {
    const params = {}
    if (cookie !== undefined) params.cookie = cookie
    if (outputFolder !== undefined) params.output_folder = outputFolder
    if (inputFile !== undefined) params.input_file = inputFile
    if (headless !== undefined) params.headless = headless
    const res = await api.post('/scrape/update-config', null, { params })
    return res.data
  }

  async function selectFolder() {
    const res = await api.get('/scrape/select-folder')
    return res.data.folder || ''
  }

  async function selectFile() {
    const res = await api.get('/scrape/select-file')
    return res.data.file_path || ''
  }

  async function selectOutputFile() {
    const res = await api.get('/scrape/select-output-file')
    return res.data.file_path || ''
  }

  async function selectInfoJson() {
    const res = await api.get('/select-info-json')
    return res.data.file_path || ''
  }

  async function selectFolder() {
    const res = await api.get('/scrape/select-folder')
    return res.data.folder || ''
  }

  async function resetScraper() {
    const res = await api.post('/scrape/reset')
    scraperStatus.value = {
      running: false,
      current: 0,
      total: 0,
      logs: [],
      warnings: [],
      warning_event: null,
      idle_timed_out: false,
      idle_message: ''
    }
    return res.data
  }

  async function resetFileOffset(filePath) {
    const res = await api.post('/scrape/file-state/reset', null, { params: { file_path: filePath } })
    return res.data
  }

  function connectScraperWs() {
    if (scraperWs.value) return

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws/scraper`

    scraperWs.value = new WebSocket(wsUrl)

    scraperWs.value.onmessage = (event) => {
      const data = JSON.parse(event.data)
      scraperStatus.value = data
    }

    scraperWs.value.onclose = () => {
      scraperWs.value = null
      setTimeout(connectScraperWs, 3000)
    }
  }

  function disconnectScraperWs() {
    if (scraperWs.value) {
      scraperWs.value.close()
      scraperWs.value = null
    }
  }

  async function fetchTaskQueueStatus() {
    const res = await api.get('/task-queue/status')
    taskQueueStatus.value = res.data.status
    taskQueueTasks.value = res.data.tasks || []
    return res.data
  }

  async function setAutoUpload(enabled) {
    const res = await api.post('/task-queue/auto-upload', null, { params: { enabled } })
    taskQueueStatus.value.auto_upload_enabled = enabled
    return res.data
  }

  async function clearTaskQueue() {
    const res = await api.post('/task-queue/clear')
    await fetchTaskQueueStatus()
    return res.data
  }

  async function resetProcessedRecord(folderName = null) {
    const res = await api.post('/task-queue/reset-processed', null, { params: { folder_name: folderName } })
    return res.data
  }

  async function getProcessedCount() {
    const res = await api.get('/task-queue/processed-count')
    return res.data.count
  }

  async function startUploadWorker() {
    const res = await api.post('/task-queue/start-worker')
    return res.data
  }

  async function stopUploadWorker() {
    const res = await api.post('/task-queue/stop-worker')
    return res.data
  }

  // 任务队列管理功能
  async function fetchProcessedTasks() {
    const res = await api.get('/task-queue/processed-tasks')
    return res.data.tasks || {}
  }

  async function removeTask(taskId) {
    const res = await api.post('/task-queue/remove-task', null, { params: { task_id: taskId } })
    await fetchTaskQueueStatus()
    return res.data
  }

  async function prioritizeTask(taskId) {
    const res = await api.post('/task-queue/prioritize-task', null, { params: { task_id: taskId } })
    await fetchTaskQueueStatus()
    return res.data
  }

  async function resetProcessedById(taskId) {
    const res = await api.post('/task-queue/reset-processed-by-id', null, { params: { task_id: taskId } })
    return res.data
  }

  async function addToQueue(folderPath, priceStrategyId = null) {
    const params = { folder_path: folderPath }
    if (priceStrategyId !== null && priceStrategyId !== undefined && priceStrategyId !== '') {
      params.price_strategy_id = priceStrategyId
    }
    const res = await api.post('/task-queue/add-to-queue', null, { params })
    await fetchTaskQueueStatus()
    return res.data
  }

  async function repairProcessedTaskIds() {
    const res = await api.post('/task-queue/repair-processed-task-ids')
    return res.data
  }

  async function selectFoldersBatch() {
    const res = await api.get('/scrape/select-folders-batch')
    return res.data
  }

  async function fetchFailedTasks() {
    const res = await api.get('/task-queue/failed-tasks')
    return res.data.tasks || []
  }

  async function retryFailedTask(taskId) {
    const res = await api.post('/task-queue/retry-failed', null, { params: { task_id: taskId } })
    await fetchTaskQueueStatus()
    return res.data
  }

  async function confirmManualPublishSuccess(taskId) {
    const res = await api.post('/task-queue/confirm-success', null, { params: { task_id: taskId } })
    await fetchTaskQueueStatus()
    return res.data
  }

  async function updateFailedReason(taskId, newError) {
    const res = await api.post('/task-queue/update-failed-reason', null, { params: { task_id: taskId, new_error: newError } })
    return res.data
  }

  async function fetchDailyLogs() {
    const res = await api.get('/daily-logs')
    dailyLogs.value = res.data.items || []
    return dailyLogs.value
  }

  async function fetchDailyLogDetail(date) {
    const res = await api.get('/daily-logs/detail', { params: { date } })
    return res.data
  }

  async function saveDailyLog(date, content) {
    const res = await api.post('/daily-logs/save', { date, content })
    await fetchDailyLogs()
    return res.data
  }

  async function deleteDailyLog(date) {
    const res = await api.delete('/daily-logs', { params: { date } })
    await fetchDailyLogs()
    return res.data
  }

  async function clearErrorScreenshots() {
    const res = await api.post('/upload/clear-screenshots')
    return res.data
  }

  async function fetchScrapeWarnings(params = {}) {
    const res = await api.get('/scrape/warnings', { params })
    scrapeWarnings.value = res.data.items || []
    return res.data
  }

  async function testTitleSourceExtraction(jsonPath, titleSourceConfigs) {
    const res = await api.post('/title-source/test', {
      json_path: jsonPath,
      title_source_configs: titleSourceConfigs
    })
    return res.data
  }

  return {
    config,
    priceStrategy,
    pricingStrategies,
    products,
    jsonDirs,
    uploadStatus,
    scraperStatus,
    taskQueueStatus,
    taskQueueTasks,
    dailyLogs,
    scrapeWarnings,
    boardConfig,
    fetchBoardConfig,
    fetchConfig,
    updateConfig,
    fetchPriceStrategy,
    updatePriceStrategy,
    fetchPricingStrategies,
    createPricingStrategy,
    updatePricingStrategyItem,
    deletePricingStrategy,
    fetchDoubanConfig,
    updateDoubanConfig,
    testDoubanConfig,
    uploadExcel,
    refreshPreview,
    processExcel,
    retryFailedExcel,
    downloadExcel,
    deleteExcelRecord,
    updateExcelCursor,
    fetchShops,
    upsertShop,
    batchUpdateTitleSource,
    deleteShop,
    login,
    refreshCookie,
    checkLogin,
    fetchProducts,
    fetchProductSummary,
    fetchProductDetail,
    fetchProductImages,
    fetchDetailImages,
    openProductFolder,
    repairDouyinIds,
    updateProductFields,
    setProductStatus,
    importProductsFromFolder,
    backfillProductPrices,
    createProductRecord,
    deleteProductRecord,
    fetchJsonDirs,
    startUpload,
    exportProductsExcel,
    exportProductsDouyinIds,
    stopUpload,
    resumeUpload,
    fetchUploadStatus,
    connectWs,
    disconnectWs,
    startScrape,
    startScrapeFromFile,
    extractListLinks,
    stopScrape,
    fetchScraperStatus,
    fetchFileState,
    fetchScraperConfig,
    saveScraperConfig,
    updateScraperConfig,
    selectFile,
    selectOutputFile,
    selectInfoJson,
    selectFolder,
    resetScraper,
    resetFileOffset,
    connectScraperWs,
    disconnectScraperWs,
    fetchTaskQueueStatus,
    setAutoUpload,
    clearTaskQueue,
    resetProcessedRecord,
    getProcessedCount,
    startUploadWorker,
    stopUploadWorker,
    fetchProcessedTasks,
    removeTask,
    prioritizeTask,
    resetProcessedById,
    addToQueue,
    repairProcessedTaskIds,
    fetchFailedTasks,
    retryFailedTask,
    confirmManualPublishSuccess,
    updateFailedReason,
    selectFoldersBatch,
    fetchDailyLogs,
    fetchDailyLogDetail,
    saveDailyLog,
    deleteDailyLog,
    clearErrorScreenshots,
    fetchScrapeWarnings,
    testTitleSourceExtraction,
    saveBoardConfig,
    updateBoardConfig,
    resetBoardConfig,
    toggleBoardTodo,
    excelProcessorStatus,
    connectExcelProcessorWs,
    disconnectExcelProcessorWs,
    fetchExcelProcessorStatus,
    fetchExcelProcessRecords,
    fetchExcelProcessRecord,
    continueExcelProcess,
    updateRecordPrompt,
    updateExcelProcessorStatus,
    stopExcelProcessor
  }
})

