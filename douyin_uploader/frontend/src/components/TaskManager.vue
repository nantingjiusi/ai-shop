<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  NAlert,
  NAvatar,
  NButton,
  NCard,
  NDescriptions,
  NDescriptionsItem,
  NEmpty,
  NForm,
  NFormItem,
  NGrid,
  NGi,
  NInput,
  NModal,
  NSelect,
  NSpace,
  NTag,
  NThing,
  NTooltip,
  useDialog,
  useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app.js'

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()

const loading = ref(false)
const showProcessedTasks = ref(true)
const processedCount = ref(0)
const processedTasks = ref({})
const showAddDialog = ref(false)
const newTaskPaths = ref('')
const pricingStrategies = ref([])
const selectedStrategyId = ref(null)
const failedTasks = ref([])
const loadingFailed = ref(false)
const addingTasks = ref(false)

const parsedPaths = computed(() =>
  newTaskPaths.value
    .split('\n')
    .map((path) => path.trim())
    .filter(Boolean)
)

const taskQueueStatus = computed(() => store.taskQueueStatus || {})
const taskQueueTasks = computed(() => store.taskQueueTasks || [])

const pendingTasks = computed(() =>
  taskQueueTasks.value.filter((task) => task.status === 'pending' || task.status === 'processing')
)

const processedTasksList = computed(() =>
  Object.entries(processedTasks.value)
    .map(([task_id, info]) => ({ task_id, ...info }))
    .sort((a, b) => new Date(b.completed_at || 0) - new Date(a.completed_at || 0))
)

const statusCards = computed(() => [
  {
    key: 'pending',
    label: '待处理',
    value: taskQueueStatus.value.pending || 0,
    tip: '等待上传',
    type: 'warning',
    color: '#f59e0b',
    icon: '待'
  },
  {
    key: 'processing',
    label: '处理中',
    value: taskQueueStatus.value.processing || 0,
    tip: '正在执行',
    type: 'info',
    color: '#2563eb',
    icon: '进'
  },
  {
    key: 'failed',
    label: '失败任务',
    value: taskQueueStatus.value.failed || 0,
    tip: '需要复核',
    type: 'error',
    color: '#dc2626',
    icon: '错'
  },
  {
    key: 'completed',
    label: '已完成',
    value: processedCount.value,
    tip: '已落库',
    type: 'success',
    color: '#059669',
    icon: '成'
  }
])

const strategyOptions = computed(() =>
  pricingStrategies.value.map((item) => ({
    label: `${item.name}（加价 ${item.percentage}% ，固定 ${item.fixed_fee} 元）`,
    value: String(item.id)
  }))
)

function formatTime(isoString) {
  if (!isoString) return '-'
  return new Date(isoString).toLocaleString('zh-CN')
}

function getTaskStatusType(status) {
  if (status === 'processing') return 'info'
  if (status === 'pending') return 'warning'
  if (status === 'failed') return 'error'
  return 'default'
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
    console.error('刷新任务数据失败:', error)
    message.error(`刷新任务数据失败：${error.message}`)
  } finally {
    loading.value = false
  }
}

async function loadFailedTasks() {
  loadingFailed.value = true
  try {
    failedTasks.value = await store.fetchFailedTasks()
  } catch (error) {
    console.error('加载失败任务失败:', error)
    message.error(`加载失败任务失败：${error.message}`)
  } finally {
    loadingFailed.value = false
  }
}

async function retryTask(taskId) {
  try {
    await store.retryFailedTask(taskId)
    message.success('任务已重新投递到队列')
    await loadFailedTasks()
    await store.fetchTaskQueueStatus()
  } catch (error) {
    message.error(`重试失败：${error.message}`)
  }
}

async function removeFailedTask(taskId) {
  try {
    await store.removeTask(taskId)
    message.success('失败任务已删除')
    await loadFailedTasks()
  } catch (error) {
    message.error(`删除失败任务失败：${error.message}`)
  }
}

async function removeTaskItem(taskId) {
  try {
    await store.removeTask(taskId)
    message.success('任务已删除')
    await refreshData()
  } catch (error) {
    message.error(`删除任务失败：${error.message}`)
  }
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
      message.success('已重置，但缺少 folder_path，请手动重新添加')
    }
    processedTasks.value = await store.fetchProcessedTasks()
    processedCount.value = await store.getProcessedCount()
    await store.fetchTaskQueueStatus()
  } catch (error) {
    console.error('重置任务失败:', error)
    message.error(`重置任务失败：${error.message}`)
  }
}

function confirmClearQueue() {
  dialog.warning({
    title: '清空队列',
    content: '这会移除所有待处理任务，是否继续？',
    positiveText: '确认清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await store.clearTaskQueue()
        message.success('队列已清空')
        await refreshData()
      } catch (error) {
        message.error(`清空队列失败：${error.message}`)
      }
    }
  })
}

function confirmResetAll() {
  dialog.warning({
    title: '重置全部记录',
    content: '这会清空全部已完成记录，是否继续？',
    positiveText: '确认重置',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await store.resetProcessedRecord()
        processedTasks.value = {}
        processedCount.value = 0
        message.success('全部记录已重置')
      } catch (error) {
        message.error(`重置记录失败：${error.message}`)
      }
    }
  })
}

async function repairProcessedTaskIdsAction() {
  try {
    loading.value = true
    const result = await store.repairProcessedTaskIds()
    message.success(`修正完成：更新 ${result.updated || 0} 条，合并 ${result.merged || 0} 条，跳过 ${result.skipped || 0} 条`)
    await refreshData()
  } catch (error) {
    message.error(`修正失败：${error.message}`)
  } finally {
    loading.value = false
  }
}

async function addNewTasks() {
  if (parsedPaths.value.length === 0) return
  if (!selectedStrategyId.value) {
    message.warning('请先选择定价策略')
    return
  }

  addingTasks.value = true
  let successCount = 0
  let failCount = 0
  let skipCount = 0

  try {
    for (const folderPath of parsedPaths.value) {
      try {
        const result = await store.addToQueue(folderPath, Number(selectedStrategyId.value))
        if (result.success) {
          successCount += 1
        } else {
          skipCount += 1
        }
      } catch (error) {
        console.error(`添加任务失败 ${folderPath}:`, error)
        failCount += 1
      }
    }

    if (successCount > 0) {
      message.success(`成功添加 ${successCount} 个任务`)
    }
    if (skipCount > 0) {
      message.warning(`${skipCount} 个任务已在队列中或已处理，已自动跳过`)
    }
    if (failCount > 0) {
      message.error(`${failCount} 个任务添加失败`)
    }

    if (successCount > 0) {
      showAddDialog.value = false
      newTaskPaths.value = ''
      selectedStrategyId.value = null
      await refreshData()
    }
  } catch (error) {
    message.error(`批量添加任务失败：${error.message}`)
  } finally {
    addingTasks.value = false
  }
}

async function selectFolders() {
  try {
    const folder = await store.selectFolder()
    if (folder) {
      newTaskPaths.value = newTaskPaths.value ? `${newTaskPaths.value}\n${folder}` : folder
    }
  } catch (error) {
    message.error(`选择文件夹失败：${error.message}`)
  }
}

async function selectFoldersBatch() {
  try {
    const result = await store.selectFoldersBatch()
    if (result.folders && result.folders.length > 0) {
      const foldersText = result.folders.join('\n')
      newTaskPaths.value = newTaskPaths.value ? `${newTaskPaths.value}\n${foldersText}` : foldersText
      message.success(`已识别 ${result.folders.length} 个商品文件夹`)
    } else {
      message.warning('未找到包含 info.json 的商品文件夹')
    }
  } catch (error) {
    message.error(`批量选择商品目录失败：${error.message}`)
  }
}

function clearPaths() {
  newTaskPaths.value = ''
}

onMounted(() => {
  refreshData()
})
</script>

<template>
  <div class="space-y-6">
    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
      <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div class="space-y-2">
          <NThing>
            <template #avatar>
              <NAvatar round :size="48" color="#1d4ed8">队</NAvatar>
            </template>
            <template #header>
              <div class="text-2xl font-semibold text-slate-900">任务队列管理</div>
            </template>
            <template #description>
              <div class="text-sm text-slate-500">
                统一查看待处理、失败与已完成任务，并支持批量补录和重试。
              </div>
            </template>
          </NThing>
          <NSpace wrap :size="[8, 8]">
            <NTag type="info" round>待处理 {{ taskQueueStatus.pending || 0 }}</NTag>
            <NTag type="warning" round>处理中 {{ taskQueueStatus.processing || 0 }}</NTag>
            <NTag type="error" round>失败 {{ taskQueueStatus.failed || 0 }}</NTag>
            <NTag type="success" round>已完成 {{ processedCount }}</NTag>
          </NSpace>
        </div>

        <NSpace wrap>
          <NButton type="primary" :loading="loading" @click="refreshData">刷新数据</NButton>
          <NButton type="success" secondary @click="showAddDialog = true">批量添加任务</NButton>
          <NButton secondary @click="showProcessedTasks = !showProcessedTasks">
            {{ showProcessedTasks ? '隐藏已完成' : '显示已完成' }}
          </NButton>
          <NButton secondary type="warning" :loading="loading" @click="repairProcessedTaskIdsAction">
            修正已完成任务 ID
          </NButton>
          <NButton type="error" secondary @click="confirmClearQueue">清空队列</NButton>
          <NButton type="error" secondary @click="confirmResetAll">重置全部记录</NButton>
        </NSpace>
      </div>
    </NCard>

    <NGrid cols="1 s:2 xl:4" responsive="screen" :x-gap="16" :y-gap="16">
      <NGi v-for="card in statusCards" :key="card.key">
        <NCard size="small" class="rounded-2xl shadow-sm">
          <NThing>
            <template #avatar>
              <NAvatar round :size="36" :color="card.color">{{ card.icon }}</NAvatar>
            </template>
            <template #header>
              <div class="text-sm font-medium text-slate-500">{{ card.label }}</div>
            </template>
          </NThing>
          <div class="mt-3 flex items-end justify-between gap-3">
            <div class="text-3xl font-semibold text-slate-900">{{ card.value }}</div>
            <NTag size="small" :type="card.type" round>{{ card.tip }}</NTag>
          </div>
        </NCard>
      </NGi>
    </NGrid>

    <NGrid cols="1 xl:2" responsive="screen" :x-gap="16" :y-gap="16">
      <NGi>
        <NCard title="待处理任务" size="large" class="rounded-3xl shadow-sm">
          <template #header-extra>
            <NTag round type="warning">{{ pendingTasks.length }} 条</NTag>
          </template>

          <div class="task-scroll-panel">
            <NEmpty v-if="pendingTasks.length === 0" description="暂无待处理任务" />

            <NSpace v-else vertical :size="12">
              <NCard
                v-for="task in pendingTasks"
                :key="task.task_id"
                size="small"
                embedded
                class="rounded-2xl"
              >
                <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                  <div class="min-w-0 flex-1 space-y-3">
                    <div class="flex flex-wrap items-center gap-2">
                      <NTooltip trigger="hover">
                        <template #trigger>
                          <span class="task-id-text">{{ task.task_id }}</span>
                        </template>
                        {{ task.task_id }}
                      </NTooltip>
                      <NTag :type="getTaskStatusType(task.status)" round size="small">
                        {{ task.status === 'processing' ? '处理中' : '待处理' }}
                      </NTag>
                      <span class="text-xs text-slate-400">{{ formatTime(task.created_at) }}</span>
                    </div>

                    <NSpace wrap :size="[8, 8]">
                      <NTag v-if="task.shop_name" size="small" round>{{ task.shop_name }}</NTag>
                      <NTag v-if="task.sku" size="small" round>SKU: {{ task.sku }}</NTag>
                      <NTag v-if="task.price !== undefined && task.price !== null" size="small" round>
                        价格: {{ task.price }}
                      </NTag>
                    </NSpace>

                    <div v-if="task.title" class="task-desc-text">
                      {{ task.title }}
                    </div>
                  </div>

                  <NSpace>
                    <NButton
                      type="error"
                      secondary
                      size="small"
                      :disabled="task.status === 'processing'"
                      @click="removeTaskItem(task.task_id)"
                    >
                      删除
                    </NButton>
                  </NSpace>
                </div>
              </NCard>
            </NSpace>
          </div>
        </NCard>
      </NGi>

      <NGi>
        <NCard size="large" class="rounded-3xl shadow-sm">
          <template #header>
            <div class="flex items-center gap-2">
              <span>失败任务</span>
              <NTag round type="error">{{ failedTasks.length }} 条</NTag>
            </div>
          </template>
          <template #header-extra>
            <NButton quaternary size="small" :loading="loadingFailed" @click="loadFailedTasks">刷新</NButton>
          </template>

          <div class="task-scroll-panel">
            <NEmpty v-if="failedTasks.length === 0" description="暂无失败任务" />

            <NSpace v-else vertical :size="12">
              <NAlert
                v-for="task in failedTasks"
                :key="task.task_id"
                type="error"
                :show-icon="false"
                class="rounded-2xl"
              >
                <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
                  <div class="min-w-0 flex-1 space-y-3">
                    <div class="flex flex-wrap items-center gap-2">
                      <NTooltip trigger="hover">
                        <template #trigger>
                          <span class="task-id-text">{{ task.task_id }}</span>
                        </template>
                        {{ task.task_id }}
                      </NTooltip>
                      <span class="text-xs text-slate-400">{{ formatTime(task.created_at) }}</span>
                    </div>

                    <NSpace wrap :size="[8, 8]">
                      <NTag v-if="task.shop_name" size="small" round>{{ task.shop_name }}</NTag>
                      <NTag v-if="task.sku" size="small" round>SKU: {{ task.sku }}</NTag>
                      <NTag v-if="task.price !== undefined && task.price !== null" size="small" round>
                        价格: {{ task.price }}
                      </NTag>
                    </NSpace>

                    <div v-if="task.title" class="task-desc-text">
                      {{ task.title }}
                    </div>
                    <div v-if="task.error" class="task-error-text">
                      {{ task.error }}
                    </div>
                  </div>

                  <NSpace>
                    <NButton type="success" secondary size="small" @click="retryTask(task.task_id)">
                      重试
                    </NButton>
                    <NButton type="error" secondary size="small" @click="removeFailedTask(task.task_id)">
                      删除
                    </NButton>
                  </NSpace>
                </div>
              </NAlert>
            </NSpace>
          </div>
        </NCard>
      </NGi>
    </NGrid>

    <NCard
      v-if="showProcessedTasks"
      title="已完成任务"
      size="large"
      class="rounded-3xl shadow-sm"
    >
      <template #header-extra>
        <NTag round type="success">{{ processedTasksList.length }} 条</NTag>
      </template>

      <div class="task-scroll-panel">
        <NEmpty v-if="processedTasksList.length === 0" description="暂无已完成任务" />

        <NSpace v-else vertical :size="12">
          <NCard
            v-for="task in processedTasksList"
            :key="task.task_id"
            size="small"
            embedded
            class="rounded-2xl"
          >
            <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div class="min-w-0 flex-1 space-y-3">
                <div class="flex flex-wrap items-center gap-2">
                  <NTooltip trigger="hover">
                    <template #trigger>
                      <span class="task-id-text">{{ task.task_id }}</span>
                    </template>
                    {{ task.task_id }}
                  </NTooltip>
                  <NTag round type="success" size="small">已完成</NTag>
                  <span class="text-xs text-slate-400">完成时间：{{ formatTime(task.completed_at) }}</span>
                </div>

                <NSpace wrap :size="[8, 8]">
                  <NTag v-if="task.shop_name" size="small" round>{{ task.shop_name }}</NTag>
                  <NTag v-if="task.sku" size="small" round>SKU: {{ task.sku }}</NTag>
                </NSpace>

                <div v-if="task.title" class="task-desc-text">
                  {{ task.title }}
                </div>
              </div>

              <NSpace>
                <NButton type="warning" secondary size="small" @click="resetProcessedItem(task)">
                  重置并重新入队
                </NButton>
              </NSpace>
            </div>
          </NCard>
        </NSpace>
      </div>
    </NCard>

    <NModal
      v-model:show="showAddDialog"
      preset="card"
      title="批量添加任务"
      :style="{ width: 'min(92vw, 860px)' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
    >
      <NSpace vertical :size="16">
        <NAlert type="info" :show-icon="false">
          输入商品文件夹路径，每行一个；也可以用下面的按钮批量选择。
        </NAlert>

        <NForm label-placement="top">
          <NFormItem label="定价策略">
            <NSelect
              v-model:value="selectedStrategyId"
              :options="strategyOptions"
              placeholder="请选择定价策略"
              clearable
            />
          </NFormItem>

          <NFormItem label="任务路径">
            <NInput
              v-model:value="newTaskPaths"
              type="textarea"
              :autosize="{ minRows: 8, maxRows: 12 }"
              placeholder="例如：E:\\code\\ai-shop\\17zwd_output\\1_item_123456"
            />
          </NFormItem>
        </NForm>

        <NSpace wrap>
          <NButton secondary @click="selectFolders">选择单个文件夹</NButton>
          <NButton secondary @click="selectFoldersBatch">批量选择商品目录</NButton>
          <NButton quaternary @click="clearPaths">清空</NButton>
        </NSpace>

        <NDescriptions bordered size="small" label-placement="left" :column="1">
          <NDescriptionsItem label="已识别路径">{{ parsedPaths.length }} 个</NDescriptionsItem>
          <NDescriptionsItem label="添加说明">
            若任务已存在队列或已经处理，系统会自动跳过。
          </NDescriptionsItem>
        </NDescriptions>
      </NSpace>

      <template #action>
        <NSpace justify="end">
          <NButton @click="showAddDialog = false">取消</NButton>
          <NButton
            type="primary"
            :loading="addingTasks"
            :disabled="parsedPaths.length === 0 || !selectedStrategyId"
            @click="addNewTasks"
          >
            添加 {{ parsedPaths.length }} 个任务
          </NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<style scoped>
.task-scroll-panel {
  max-height: 520px;
  overflow-y: auto;
  padding-right: 4px;
}

.task-id-text {
  display: inline-block;
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 16px;
  font-weight: 600;
  color: #0f172a;
  vertical-align: bottom;
}

.task-desc-text {
  display: -webkit-box;
  overflow: hidden;
  font-size: 14px;
  color: #475569;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.task-error-text {
  word-break: break-all;
  font-size: 14px;
  color: #dc2626;
}

@media (max-width: 960px) {
  .task-scroll-panel {
    max-height: 420px;
  }

  .task-id-text {
    max-width: 180px;
    font-size: 15px;
  }
}
</style>
