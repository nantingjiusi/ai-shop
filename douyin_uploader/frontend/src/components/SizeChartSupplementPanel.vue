<script setup>
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import {
  NButton,
  NCard,
  NCheckbox,
  NEmpty,
  NGi,
  NGrid,
  NInput,
  NSelect,
  NSpace,
  NThing,
  useMessage
} from 'naive-ui'

const message = useMessage()
const api = axios.create({ baseURL: '/api' })

const sizeChartPath = ref('')
const failedTasks = ref([])
const selectedTaskIds = ref([])
const loading = ref(false)
const submitting = ref(false)
const loaded = ref(false)
const categoryFilter = ref('all')
const skuFilter = ref('')

const hasSizeChart = computed(() => !!sizeChartPath.value)

const canSubmit = computed(() => hasSizeChart.value && selectedTaskIds.value.length > 0)

const categoryOptions = computed(() => {
  const counts = new Map()
  for (const task of failedTasks.value) {
    const cat = task.category || '未记录原因'
    counts.set(cat, (counts.get(cat) || 0) + 1)
  }
  return [
    { label: `全部 (${failedTasks.value.length})`, value: 'all' },
    ...Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1])
      .map(([key, count]) => ({ label: `${key} (${count})`, value: key }))
  ]
})

const filteredTasks = computed(() => {
  let tasks = failedTasks.value
  if (categoryFilter.value !== 'all') {
    tasks = tasks.filter(t => (t.category || '未记录原因') === categoryFilter.value)
  }
  if (skuFilter.value.trim()) {
    const searchSku = skuFilter.value.trim().toLowerCase()
    tasks = tasks.filter(t => (t.sku || '').toLowerCase().includes(searchSku))
  }
  return tasks
})

function toggleTaskSelection(task, checked) {
  if (task.is_supplemented) {
    return
  }
  if (checked) {
    selectedTaskIds.value.push(task.task_id)
    const taskSku = task.sku
    if (taskSku) {
      failedTasks.value.forEach(t => {
        if (t.sku === taskSku && !t.is_supplemented && !selectedTaskIds.value.includes(t.task_id)) {
          selectedTaskIds.value.push(t.task_id)
        }
      })
    }
  } else {
    const taskSku = task.sku
    if (taskSku) {
      selectedTaskIds.value = selectedTaskIds.value.filter(id => {
        const t = failedTasks.value.find(f => f.task_id === id)
        return !t || t.sku !== taskSku
      })
    } else {
      selectedTaskIds.value = selectedTaskIds.value.filter(id => id !== task.task_id)
    }
  }
}

async function selectSizeChart() {
  try {
    const res = await api.get('/product-supplement/select-image')
    if (res.data?.file_path) {
      const filePath = res.data.file_path
      sizeChartPath.value = filePath
      message.success('已选择尺码图')
    }
  } catch (error) {
    message.error(`选择尺码图失败: ${error.message}`)
  }
}

async function loadFailedTasks() {
  loading.value = true
  try {
    const res = await api.get('/product-supplement/failed-tasks')
    if (res.data?.tasks) {
      failedTasks.value = res.data.tasks
    }
  } catch (error) {
    message.error(`加载失败任务失败: ${error.message}`)
  } finally {
    loading.value = false
    loaded.value = true
  }
}

async function submitSupplement() {
  if (!canSubmit.value) {
    message.warning('请先选择尺码图并选择要补充的任务')
    return
  }

  submitting.value = true
  try {
    const res = await api.post('/product-supplement/add-size-chart', {
      size_chart_path: sizeChartPath.value,
      task_ids: selectedTaskIds.value
    })

    if (res.data?.success) {
      const count = res.data.updated_count || 0
      message.success(`已成功补充 ${count} 个任务的详情图`)

      failedTasks.value = failedTasks.value.filter(
        task => !selectedTaskIds.value.includes(task.task_id)
      )
      selectedTaskIds.value = []
      sizeChartPath.value = ''
    } else {
      message.error(res.data?.message || '补充失败')
    }
  } catch (error) {
    message.error(`补充失败: ${error.message}`)
  } finally {
    submitting.value = false
  }
}

function getTaskPrimaryText(task) {
  return task.title || task.folder_name || task.shop_name || task.task_id || '未命名任务'
}

function getTaskSecondaryText(task) {
  const parts = []
  if (task.shop_name) parts.push(`商家：${task.shop_name}`)
  if (task.sku) parts.push(`货号：${task.sku}`)
  if (task.folder_name) parts.push(`目录：${task.folder_name}`)
  return parts.join(' · ') || task.folder_path || '暂无明细'
}

onMounted(() => {
  loadFailedTasks()
})
</script>

<template>
  <div class="space-y-6">
    <NGrid cols="1 xl:2" responsive="screen" :x-gap="16" :y-gap="16">
      <NGi>
        <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
          <NThing>
            <template #header>
              <div class="text-2xl font-semibold text-slate-900">尺码图选择</div>
            </template>
            <template #description>
              <div class="text-sm text-slate-500">
                选择一张尺码表图片，将被添加到选中任务的详情图第一位。
              </div>
            </template>
          </NThing>

          <div class="mt-6">
            <div v-if="hasSizeChart" class="space-y-4">
              <div class="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-center">
                <div class="text-4xl mb-2">📏</div>
                <div class="text-sm text-slate-600">尺码图已选择</div>
              </div>
              <div class="text-sm text-slate-500 break-all">
                {{ sizeChartPath }}
              </div>
            </div>
            <NEmpty v-else description="尚未选择尺码图" class="py-8" />

            <NSpace class="mt-4">
              <NButton @click="selectSizeChart">选择尺码图</NButton>
              <NButton v-if="hasSizeChart" @click="sizeChartPath = ''">
                清除选择
              </NButton>
            </NSpace>

            <NSpace v-if="canSubmit" vertical :size="12" class="mt-6 pt-6 border-t border-slate-200">
              <div class="text-sm text-slate-600">
                已选择 <strong>{{ selectedTaskIds.length }}</strong> 个任务
              </div>
              <div class="text-sm text-slate-500">
                尺码图：<span class="break-all">{{ sizeChartPath }}</span>
              </div>
              <NButton
                type="primary"
                :loading="submitting"
                @click="submitSupplement"
              >
                确认补充
              </NButton>
            </NSpace>
          </div>
        </NCard>
      </NGi>

      <NGi>
        <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
          <template #header>
            <div class="flex items-center gap-3">
              <span class="text-lg font-semibold text-slate-900">选择任务</span>
              <NButton size="small" tertiary :loading="loading" @click="loadFailedTasks">
                刷新
              </NButton>
            </div>
          </template>

          <NSelect
            v-model:value="categoryFilter"
            :options="categoryOptions"
            placeholder="按失败原因筛选"
            size="small"
            clearable
            class="mb-3"
            style="width: 200px;"
          />
          <NInput
            v-model:value="skuFilter"
            placeholder="按货号筛选"
            size="small"
            clearable
            class="mb-3"
            style="width: 150px;"
          />

          <NSpace vertical :size="12">
            <NEmpty
              v-if="!loading && filteredTasks.length === 0 && loaded"
              :description="categoryFilter === 'all' ? '当前没有失败任务' : '该分类下没有任务'"
            />
            <NEmpty
              v-else-if="loading && failedTasks.length === 0"
              description="加载中..."
            />

            <div v-else class="task-list">
              <NCard
                v-for="task in filteredTasks"
                :key="task.task_id"
                size="small"
                embedded
                class="task-item rounded-2xl"
                :class="{ 'task-item-selected': selectedTaskIds.includes(task.task_id) }"
              >
                <div class="flex items-start gap-3">
                  <NCheckbox
                    :value="task.task_id"
                    :checked="selectedTaskIds.includes(task.task_id)"
                    :disabled="task.is_supplemented"
                    @update:checked="(checked) => toggleTaskSelection(task, checked)"
                  />
                  <div class="flex-1 min-w-0">
                    <div class="font-medium text-slate-900">{{ getTaskPrimaryText(task) }}</div>
                    <div class="text-sm text-slate-500 mt-1">{{ getTaskSecondaryText(task) }}</div>
                    <div class="text-xs text-slate-400 mt-1">
                      详情图：{{ task.detail_count || 0 }} 张
                      <span v-if="task.has_successful_sku" class="ml-2 text-teal-600 font-medium">[同SKU已成功]</span>
                      <span v-if="task.is_supplemented" class="ml-2 text-blue-600 font-medium">[已补充尺码图]</span>
                    </div>
                    <div v-if="task.category" class="text-xs text-red-500 mt-1">
                      {{ task.category }}
                    </div>
                  </div>
                </div>
              </NCard>
            </div>

            <div v-if="selectedTaskIds.length > 0" class="text-sm text-slate-600">
              已选择 {{ selectedTaskIds.length }} 个任务
            </div>
          </NSpace>
        </NCard>
      </NGi>
    </NGrid>
  </div>
</template>

<style scoped>
.size-chart-preview {
  max-height: 300px;
}

.task-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 400px;
  overflow-y: auto;
}

.task-item {
  cursor: pointer;
}

.task-item-selected {
  border-color: #0f766e;
  background: #f0fdfa;
}
</style>
