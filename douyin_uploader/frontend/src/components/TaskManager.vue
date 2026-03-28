<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NEmpty,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NSelect,
  NSpace,
  NTag, NThing,
  useDialog,
  useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app.js'

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()

const loading = ref(false)
const loadingFailed = ref(false)
const deletingFailed = ref(false)
const addingTasks = ref(false)
const prioritizingTaskId = ref('')

const processedTasks = ref({})
const processedCount = ref(0)
const failedTasks = ref([])
const pricingStrategies = ref([])
let refreshTimer = null

const showProcessedTasks = ref(true)
const showPendingTasks = ref(true)
const showFailedTasks = ref(true)
const showAddDialog = ref(false)
const showUpdateReasonDialog = ref(false)
const updateReasonTask = ref(null)
const updateReasonValue = ref('')
const newTaskPaths = ref('')
const selectedStrategyId = ref(null)
const failedCategoryFilter = ref('all')
const failedSkuFilter = ref('')

const taskQueueStatus = computed(() => store.taskQueueStatus || {})
const taskQueueTasks = computed(() => store.taskQueueTasks || [])
const autoUploadEnabled = computed(() => !!taskQueueStatus.value.auto_upload_enabled)

const pendingTasks = computed(() =>
  taskQueueTasks.value.filter((task) => ['pending', 'processing'].includes(task.status))
)

const processedTasksList = computed(() =>
  Object.entries(processedTasks.value || {})
    .map(([task_id, info]) => ({ task_id, ...info }))
    .sort((a, b) => new Date(b.completed_at || 0) - new Date(a.completed_at || 0))
)

const parsedPaths = computed(() =>
  newTaskPaths.value
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean)
)

const strategyOptions = computed(() => [
  { label: '不指定定价策略', value: null },
  ...pricingStrategies.value.map((item) => ({
    label: `${item.name}（加价 ${item.percentage}% / 固定 ${item.fixed_fee} 元）`,
    value: String(item.id)
  }))
])

const statusCards = computed(() => [
  {
    key: 'pending',
    label: '待处理',
    value: taskQueueStatus.value.pending || 0,
    tip: '等待进入上传流程',
    type: 'warning'
  },
  {
    key: 'processing',
    label: '处理中',
    value: taskQueueStatus.value.processing || 0,
    tip: '正在执行上传',
    type: 'info'
  },
  {
    key: 'failed',
    label: '失败任务',
    value: taskQueueStatus.value.failed || 0,
    tip: '可按错误原因筛选',
    type: 'error'
  },
  {
    key: 'completed',
    label: '已完成',
    value: processedCount.value,
    tip: '已处理并记录',
    type: 'success'
  }
])

const failedCategoryOptions = computed(() => {
  const counts = new Map()
  for (const task of failedTasks.value) {
    const category = (task.category || '未记录原因').trim() || '未记录原因'
    counts.set(category, (counts.get(category) || 0) + 1)
  }

  return [
    { key: 'all', label: '全部', count: failedTasks.value.length },
    ...Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1])
      .map(([key, count]) => ({ key, label: key, count }))
  ]
})

const filteredFailedTasks = computed(() => {
  let tasks = failedTasks.value
  if (failedCategoryFilter.value !== 'all') {
    tasks = tasks.filter((task) => (task.category || '未记录原因') === failedCategoryFilter.value)
  }
  if (failedSkuFilter.value.trim()) {
    const searchSku = failedSkuFilter.value.trim().toLowerCase()
    tasks = tasks.filter((task) => (task.sku || '').toLowerCase().includes(searchSku))
  }
  return tasks
})

function formatTime(value) {
  if (!value) return '-'
  try {
    return new Date(value).toLocaleString('zh-CN')
  } catch {
    return value
  }
}

function taskPrimaryText(task) {
  return task.title || task.folder_name || task.shop_name || task.task_id || '未命名任务'
}

function taskSecondaryText(task) {
  const parts = []
  if (task.shop_name) parts.push(`商家：${task.shop_name}`)
  if (task.sku) parts.push(`货号：${task.sku}`)
  if (task.price !== null && task.price !== undefined && task.price !== '') parts.push(`价格：${task.price}`)
  if (task.price_strategy_name) parts.push(`策略：${task.price_strategy_name}`)
  if (task.folder_name) parts.push(`目录：${task.folder_name}`)
  return parts.join(' · ') || task.folder_path || '暂无明细'
}

async function refreshData() {
  loading.value = true
  try {
    pricingStrategies.value = await store.fetchPricingStrategies(true)
    await store.fetchTaskQueueStatus()
    processedCount.value = await store.getProcessedCount()
    processedTasks.value = await store.fetchProcessedTasks()
    await loadFailedTasks()
  } catch (error) {
    console.error('刷新任务数据失败', error)
    message.error(`刷新任务数据失败：${error.message || error}`)
  } finally {
    loading.value = false
  }
}

async function loadFailedTasks() {
  loadingFailed.value = true
  try {
    failedTasks.value = await store.fetchFailedTasks()
    if (
      failedCategoryFilter.value !== 'all' &&
      !failedTasks.value.some((task) => (task.category || '未记录原因') === failedCategoryFilter.value)
    ) {
      failedCategoryFilter.value = 'all'
    }
  } catch (error) {
    console.error('加载失败任务失败', error)
    message.error(`加载失败任务失败：${error.message || error}`)
  } finally {
    loadingFailed.value = false
  }
}

async function retryTask(taskId) {
  try {
    await store.retryFailedTask(taskId)
    message.success('任务已重新投递到队列')
    await refreshData()
  } catch (error) {
    message.error(`重试失败：${error.message || error}`)
  }
}

async function confirmManualPublishSuccess(taskId) {
  try {
    await store.confirmManualPublishSuccess(taskId)
    message.success('已确认手动发布成功')
    await refreshData()
  } catch (error) {
    message.error(`确认失败：${error.message || error}`)
  }
}

async function removeTaskItem(taskId, tip = '任务已删除') {
  try {
    await store.removeTask(taskId)
    message.success(tip)
    await refreshData()
  } catch (error) {
    message.error(`删除任务失败：${error.message || error}`)
  }
}

async function updateFailedReasonItem(task) {
  if (!task || task.status !== 'failed') {
    return
  }
  updateReasonTask.value = task
  updateReasonValue.value = task.error || ''
  showUpdateReasonDialog.value = true
}

async function confirmUpdateFailedReason() {
  if (!updateReasonTask.value) return
  const newError = updateReasonValue.value.trim()
  if (!newError) {
    message.warning('失败原因不能为空')
    return
  }
  try {
    const result = await store.updateFailedReason(updateReasonTask.value.task_id, newError)
    message.success(`已修改 ${result.updated_count} 个任务的失败原因`)
    showUpdateReasonDialog.value = false
    await refreshData()
  } catch (error) {
    message.error(`修改失败：${error.message || error}`)
  }
}

async function prioritizeTaskItem(task) {
  if (!task || task.status !== 'pending') {
    return
  }

  prioritizingTaskId.value = task.task_id
  try {
    const result = await store.prioritizeTask(task.task_id)
    if (!result?.success) {
      message.warning('插队失败，任务可能已经开始处理')
      return
    }
    message.success('已插队，下一条将优先处理')
    await refreshData()
  } catch (error) {
    message.error(`插队失败：${error.message || error}`)
  } finally {
    prioritizingTaskId.value = ''
  }
}

function confirmRemoveTask(taskId, label) {
  dialog.warning({
    title: '删除任务',
    content: `确认删除${label}吗？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: () => removeTaskItem(taskId)
  })
}

function confirmDeleteFilteredFailedTasks() {
  if (!filteredFailedTasks.value.length) {
    message.warning('当前筛选下没有可删除的失败任务')
    return
  }

  const label = failedCategoryFilter.value === 'all' ? '全部失败任务' : `“${failedCategoryFilter.value}”分类下的失败任务`
  dialog.warning({
    title: '批量删除失败任务',
    content: `确认删除${label}吗？共 ${filteredFailedTasks.value.length} 条。`,
    positiveText: '确认删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      deletingFailed.value = true
      let successCount = 0
      let failedCount = 0

      for (const task of filteredFailedTasks.value) {
        try {
          await store.removeTask(task.task_id)
          successCount += 1
        } catch {
          failedCount += 1
        }
      }

      deletingFailed.value = false
      if (successCount > 0) {
        message.success(`已删除 ${successCount} 条失败任务`)
      }
      if (failedCount > 0) {
        message.warning(`${failedCount} 条失败任务删除失败，请稍后重试`)
      }
      await refreshData()
    }
  })
}

async function resetProcessedItem(task) {
  try {
    await store.resetProcessedById(task.task_id)
    if (task.folder_path) {
      const result = await store.addToQueue(task.folder_path, task.price_strategy_id || null)
      if (result.success) {
        message.success('已重置并重新加入队列')
      } else {
        message.warning('已重置，但重新加入队列失败，可能已在队列中')
      }
    } else {
      message.success('已重置，请手动重新加入队列')
    }
    await refreshData()
  } catch (error) {
    message.error(`重置失败：${error.message || error}`)
  }
}

async function addBatchTasks() {
  if (!parsedPaths.value.length) {
    message.warning('请先输入目录路径')
    return
  }

  addingTasks.value = true
  let successCount = 0
  let failedCount = 0

  for (const folderPath of parsedPaths.value) {
    try {
      const result = await store.addToQueue(folderPath, selectedStrategyId.value || null)
      if (result.success) {
        successCount += 1
      } else {
        failedCount += 1
      }
    } catch {
      failedCount += 1
    }
  }

  addingTasks.value = false
  showAddDialog.value = false
  newTaskPaths.value = ''
  selectedStrategyId.value = null

  if (successCount > 0) {
    message.success(`成功添加 ${successCount} 个任务`)
  }
  if (failedCount > 0) {
    message.warning(`${failedCount} 个任务添加失败`)
  }
  await refreshData()
}

async function importFoldersFromPicker() {
  try {
    const result = await store.selectFoldersBatch()
    const folders = result?.folders || []
    if (!folders.length) {
      message.warning('未选择包含 info.json 的目录')
      return
    }
    newTaskPaths.value = folders.join('\n')
    showAddDialog.value = true
    message.success(`已加载 ${folders.length} 个目录`)
  } catch (error) {
    message.error(`选择目录失败：${error.message || error}`)
  }
}

function clearQueue() {
  dialog.warning({
    title: '清空待处理队列',
    content: '确认清空当前待处理与处理中队列吗？失败任务和已完成记录不会删除。',
    positiveText: '确认清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await store.clearTaskQueue()
        message.success('待处理队列已清空')
        await refreshData()
      } catch (error) {
        message.error(`清空队列失败：${error.message || error}`)
      }
    }
  })
}

async function startWorker() {
  try {
    await store.startUploadWorker()
    message.success('自动上传已启动')
    await refreshData()
  } catch (error) {
    message.error(`启动自动上传失败：${error.message || error}`)
  }
}

async function stopWorker() {
  try {
    await store.stopUploadWorker()
    message.success('正在强制中断当前上传')
    await refreshData()
  } catch (error) {
    message.error(`停止自动上传失败：${error.message || error}`)
  }
}

async function toggleWorker() {
  if (autoUploadEnabled.value) {
    await stopWorker()
  } else {
    await startWorker()
  }
}

function startAutoRefresh() {
  stopAutoRefresh()
  refreshTimer = window.setInterval(() => {
    refreshData()
  }, 5000)
}

function stopAutoRefresh() {
  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
    refreshTimer = null
  }
}

onMounted(() => {
  refreshData()
  startAutoRefresh()
})

onBeforeUnmount(() => {
  stopAutoRefresh()
})
</script>

<template>
  <div class="task-manager-page">
    <NCard  class="page-card">
      <template #header>
        <div class="page-header">
<!--          <div>-->
<!--            <div class="page-kicker">任务队列</div>-->
<!--            <h2 class="page-title">任务队列处理</h2>-->
<!--          </div>-->


          <NThing>
            <template #header>
              <div class="text-2xl font-semibold text-slate-900">任务队列</div>
            </template>
            <template #description>
              <div class="text-sm text-slate-500">待处理与失败任务看板，管理上传任务队列。</div>
            </template>
          </NThing>
          <NSpace :size="8" wrap class="action-toolbar">
            <NButton size="small" :loading="loading" @click="refreshData">刷新</NButton>
            <NButton size="small" secondary @click="showAddDialog = true">批量添加任务</NButton>
            <NButton size="small" tertiary @click="importFoldersFromPicker">选择目录批量导入</NButton>
            <NButton
              size="small"
              :type="autoUploadEnabled ? 'warning' : 'primary'"
              :secondary="autoUploadEnabled"
              @click="toggleWorker"
            >
              {{ autoUploadEnabled ? '停止自动上传' : '启动自动上传' }}
            </NButton>
            <NButton size="small" type="error" secondary @click="clearQueue">清空待处理队列</NButton>
          </NSpace>
        </div>
      </template>

      <div class="summary-grid">
        <div v-for="card in statusCards" :key="card.key" class="summary-cell">
          <NAlert :type="card.type" :title="card.label" :show-icon="false">
            <div class="summary-value">{{ card.value }}</div>
            <div class="summary-tip">{{ card.tip }}</div>
          </NAlert>
        </div>
      </div>

      <div class="content-grid">
        <NCard title="待处理任务" size="small" class="section-card pending-panel">
          <template #header-extra>
            <NSpace :size="8">
              <NTag size="small" type="warning">{{ pendingTasks.length }} 条</NTag>
              <NButton size="tiny" tertiary @click="showPendingTasks = !showPendingTasks">
                {{ showPendingTasks ? '收起' : '展开' }}
              </NButton>
            </NSpace>
          </template>
          <div v-show="showPendingTasks" class="task-list-panel pending-list-panel">
            <NEmpty v-if="!pendingTasks.length" description="当前没有待处理任务" />
            <div v-else class="task-list">
              <div v-for="task in pendingTasks" :key="task.task_id" class="task-item">
                <div class="task-header">
                  <span class="task-title">{{ taskPrimaryText(task) }}</span>
                  <NTag size="small" :type="task.status === 'processing' ? 'info' : 'warning'">
                    {{ task.status === 'processing' ? '处理中' : '待处理' }}
                  </NTag>
                </div>
                <div class="task-desc">{{ taskSecondaryText(task) }}</div>
                <div class="task-meta">任务ID：{{ task.task_id }}</div>
                <div class="task-meta">创建时间：{{ formatTime(task.created_at) }}</div>
                <div class="task-actions">
                  <NButton
                    v-if="task.status === 'pending'"
                    size="tiny"
                    tertiary
                    type="primary"
                    :loading="prioritizingTaskId === task.task_id"
                    @click="prioritizeTaskItem(task)"
                  >
                    插队
                  </NButton>
                  <NButton
                    size="tiny"
                    tertiary
                    type="success"
                    @click="confirmManualPublishSuccess(task.task_id)"
                  >
                    确认成功
                  </NButton>
                  <NButton size="tiny" tertiary type="error" @click="confirmRemoveTask(task.task_id, '这条待处理任务')">删除</NButton>
                </div>
              </div>
            </div>
          </div>
        </NCard>

        <NCard title="失败任务" size="small" class="section-card failed-panel">
          <template #header-extra>
            <NSpace :size="8" align="center">
              <NSelect
                v-model:value="failedCategoryFilter"
                :options="failedCategoryOptions.map(o => ({ label: `${o.label}（${o.count}）`, value: o.key }))"
                size="small"
                style="width: 120px;"
                placeholder="筛选"
                class="failed-category-select"
              />
              <NInput
                v-model:value="failedSkuFilter"
                size="small"
                placeholder="按货号筛选"
                clearable
                style="width: 120px;"
                class="failed-sku-input"
              />
              <NTag size="small" type="error">{{ filteredFailedTasks.length }} 条</NTag>
              <NButton size="tiny" tertiary :loading="loadingFailed" @click="loadFailedTasks">刷新</NButton>
              <NButton size="tiny" tertiary @click="showFailedTasks = !showFailedTasks">
                {{ showFailedTasks ? '收起' : '展开' }}
              </NButton>
              <NButton size="tiny" type="error" secondary :loading="deletingFailed" @click="confirmDeleteFilteredFailedTasks">删除</NButton>
            </NSpace>
          </template>
          <div v-show="showFailedTasks" class="task-list-panel failed-list-panel">
            <NEmpty v-if="!filteredFailedTasks.length" description="当前筛选下没有失败任务" />
            <div v-else class="task-list">
              <div v-for="task in filteredFailedTasks" :key="task.task_id" class="task-item task-item-error">
                <div class="task-header">
                  <span class="task-title">{{ taskPrimaryText(task) }}</span>
                </div>
                <div class="task-desc">{{ taskSecondaryText(task) }}</div>
                <div class="task-meta">任务ID：{{ task.task_id }}</div>
                <div class="task-meta">失败时间：{{ formatTime(task.completed_at || task.created_at) }}</div>
                <div class="task-error">{{ task.error || '未记录错误原因' }}</div>
                <div v-if="task.has_successful_sku" class="task-meta text-teal-600">[同SKU已成功]</div>
                <div class="task-actions">
                  <NButton size="tiny" tertiary type="primary" @click="retryTask(task.task_id)">重试</NButton>
                  <NButton size="tiny" tertiary type="warning" @click="updateFailedReasonItem(task)">改原因</NButton>
                  <NButton size="tiny" tertiary type="error" @click="confirmRemoveTask(task.task_id, '这条失败任务')">删除</NButton>
                </div>
              </div>
            </div>
          </div>
        </NCard>
      </div>

      <NCard title="已完成任务" size="small" class="section-card completed-card">
        <template #header-extra>
          <NSpace :size="8" wrap>
            <NTag size="small" type="success">{{ processedTasksList.length }} 条</NTag>
            <NButton size="small" tertiary @click="showProcessedTasks = !showProcessedTasks">
              {{ showProcessedTasks ? '收起' : '展开' }}
            </NButton>
          </NSpace>
        </template>
        <div v-show="showProcessedTasks" class="task-list-panel processed-panel">
          <NEmpty v-if="!processedTasksList.length" description="暂无已完成任务记录" />
          <div v-else class="task-list processed-list">
            <div v-for="task in processedTasksList" :key="task.task_id" class="task-item">
              <div class="task-header">
                <span class="task-title">{{ task.title || task.folder_name || task.task_id }}</span>
                <NTag size="small" type="success">已完成</NTag>
              </div>
              <div class="task-desc">{{ task.folder_path || '无目录信息' }}</div>
              <div class="task-meta">任务ID：{{ task.task_id }}</div>
              <div class="task-meta">完成时间：{{ formatTime(task.completed_at) }}</div>
              <div class="task-meta">抖音商品ID：{{ task.douyin_item_id || '-' }}</div>
              <div class="task-actions">
                <NButton size="tiny" tertiary @click="resetProcessedItem(task)">重置并重试</NButton>
              </div>
            </div>
          </div>
        </div>
      </NCard>
    </NCard>

    <NModal
      v-model:show="showAddDialog"
      preset="card"
      title="批量添加任务"
      :style="{ width: 'min(680px, calc(100vw - 32px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
    >
      <NForm label-placement="top">
        <NFormItem label="目录路径（每行一个）">
          <NInput
            v-model:value="newTaskPaths"
            type="textarea"
            :autosize="{ minRows: 8, maxRows: 14 }"
            placeholder="请输入包含 info.json 的商品目录路径，每行一个"
          />
        </NFormItem>
        <NFormItem label="定价策略（可选）">
          <NSelect v-model:value="selectedStrategyId" :options="strategyOptions" clearable placeholder="不指定时沿用默认策略" />
        </NFormItem>
      </NForm>
      <NAlert type="info" :show-icon="false" style="margin-bottom: 16px;">
        当前共识别 {{ parsedPaths.length }} 个目录。
      </NAlert>
      <template #action>
        <NSpace justify="end">
          <NButton @click="showAddDialog = false">取消</NButton>
          <NButton type="primary" :loading="addingTasks" @click="addBatchTasks">开始添加</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal
      v-model:show="showUpdateReasonDialog"
      preset="card"
      title="修改失败原因"
      :style="{ width: '400px' }"
    >
      <NForm label-placement="top">
        <NFormItem label="任务ID">
          <NInput :value="updateReasonTask?.task_id || ''" disabled />
        </NFormItem>
        <NFormItem label="新的失败原因">
          <NInput
            v-model:value="updateReasonValue"
            type="textarea"
            :rows="3"
            placeholder="请输入新的失败原因"
          />
        </NFormItem>
      </NForm>
      <template #action>
        <NSpace justify="end">
          <NButton @click="showUpdateReasonDialog = false">取消</NButton>
          <NButton type="primary" @click="confirmUpdateFailedReason">确认修改</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<style scoped>
.task-manager-page {
  min-height: 0;
}

.page-card,
.section-card {
  border-radius: 20px;
  box-shadow: 0 12px 32px rgba(15,23,42,0.08);
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}

.page-kicker {
  font-size: 12px;
  color: #64748b;
  letter-spacing: .08em;
  text-transform: uppercase;
  margin-bottom: 6px;
}

.page-title {
  margin: 0;
  font-size: 22px;
  line-height: 1.3;
  font-weight: 700;
  color: #0f172a;
}

.action-toolbar {
  justify-content: flex-end;
}

.summary-grid,
.content-grid {
  margin-top: 16px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}

.summary-cell {
  min-width: 0;
}

.content-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
}

.completed-card {
  margin-top: 16px;
}

.equal-panel {
  min-height: 0;
}

.equal-panel :deep(.n-card__content) {
  min-height: 0;
}

.panel-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.pending-panel {
}

.pending-panel :deep(.n-card__content) {
  padding: 0 !important;
}

.pending-list-panel {
  height: 480px;
  overflow-y: auto;
  overflow-x: hidden;
}

.summary-value {
  font-size: 28px;
  font-weight: 700;
  color: #0f172a;
  line-height: 1.1;
}

.summary-tip {
  margin-top: 6px;
  font-size: 12px;
  color: #64748b;
}

.category-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
  flex-shrink: 0;
}

.category-bar .error-tag {
  --n-color-checked: #fef2f2 !important;
  --n-color-checked-hover: #fee2e2 !important;
  --n-text-color-checked: #dc2626 !important;
  --n-border-checked: 1px solid #f87171 !important;
  --n-border-checked-hover: 1px solid #ef4444 !important;
}

.task-list-panel {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
}

.failed-panel {
}

.failed-panel :deep(.n-card__content) {
  padding: 0 !important;
}

.failed-list-panel {
  height: 480px;
  overflow-y: auto;
  overflow-x: hidden;
}

.failed-category-select {
}

.failed-category-select :deep(.n-base-selection) {
  padding: 0 6px !important;
  line-height: 22px !important;
  min-height: 24px !important;
}

.failed-category-select :deep(.n-base-selection .n-base-loading) {
  top: 50% !important;
  transform: translateY(-50%) !important;
}

.failed-category-select :deep(.n-base-selection .n-base-select-placeholder) {
  line-height: 22px !important;
}

.failed-category-select :deep(.n-base-select .n-base-select-peer) {
  height: 24px !important;
}

.failed-sku-input {
  --n-height: 24px !important;
}

.failed-sku-input :deep(.n-input__input-el) {
  height: 22px !important;
}

.failed-panel :deep(.n-card-header__extra) {
  flex-wrap: nowrap;
  overflow: hidden;
}

.processed-panel {
  max-height: 360px;
  overflow-y: auto;
  overflow-x: hidden;
}

.task-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.task-item {
  padding: 14px 16px;
  border: 1px solid #e5e7eb;
  border-radius: 16px;
  background: #fff;
  flex-shrink: 0;
}

.task-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.task-item-error {
  border-color: #fecaca;
  background: #fff8f8;
}


.task-title {
  font-size: 15px;
  font-weight: 600;
  color: #0f172a;
  min-width: 0;
  flex: 1;
  word-break: break-word;
}

.task-desc {
  color: #334155;
  word-break: break-all;
  overflow-wrap: break-word;
}

.task-meta {
  margin-top: 4px;
  font-size: 12px;
  color: #64748b;
  word-break: break-all;
}

.task-error {
  margin-top: 8px;
  font-size: 13px;
  color: #b91c1c;
  white-space: pre-wrap;
  word-break: break-word;
  overflow-wrap: break-word;
  max-height: 120px;
  overflow-y: auto;
}

.task-actions {
  margin-top: 10px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.task-actions :deep(.n-button) {
  min-width: 64px;
}

@media (max-width: 960px) {
  .action-toolbar {
    justify-content: flex-start;
  }

  .action-toolbar :deep(.n-button) {
    width: 100%;
  }

  .summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .content-grid {
    grid-template-columns: 1fr;
  }

  .equal-panel,
  .equal-panel:nth-child(2) {
    height: auto;
  }

  .equal-list-panel,
  .equal-panel:nth-child(2) .equal-list-panel {
    height: 400px;
  }

  .summary-value {
    font-size: 24px;
  }

  .task-item {
    padding: 12px;
  }
}

@media (max-width: 640px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }

  .equal-list-panel,
  .equal-panel:nth-child(2) .equal-list-panel {
    height: 320px;
  }
}
</style>
