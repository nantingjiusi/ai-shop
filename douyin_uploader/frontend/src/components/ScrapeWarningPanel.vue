<script setup>
import { computed, h, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import {
  NButton,
  NCard,
  NDataTable,
  NEmpty,
  NInput,
  NSelect,
  NSpace,
  NTag, NThing,
  useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const message = useMessage()
const api = axios.create({ baseURL: '/api' })

const warnings = ref([])
const keyword = ref('')
const sourceFilter = ref('')
const loading = ref(false)
const clearingScreenshots = ref(false)
const retryQueueCount = ref(0)
const limit = 200

async function loadRetryQueueCount() {
  try {
    const res = await api.get('/scrape/retry-queue')
    retryQueueCount.value = res.data?.count || 0
  } catch (e) {
    retryQueueCount.value = 0
  }
}

const sourceOptions = [
  { label: '全部告警', value: '' },
  { label: '采集告警', value: 'scrape' },
  { label: '上传告警', value: 'upload' }
]

const sourceSummary = computed(() => {
  const counts = { scrape: 0, upload: 0 }
  for (const item of warnings.value) {
    if (item.source === 'upload') counts.upload += 1
    else counts.scrape += 1
  }
  return counts
})

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').slice(0, 19)
}

function sourceLabel(source) {
  return source === 'upload' ? '上传告警' : '采集告警'
}

function sourceTagType(source) {
  return source === 'upload' ? 'error' : 'warning'
}

function categoryLabel(category) {
  if (category === 'upload_error') return '上传失败'
  if (category === 'scrape_error') return '采集异常'
  return category || '-'
}

async function clearScreenshots() {
  clearingScreenshots.value = true
  try {
    const result = await store.clearErrorScreenshots()
    message.success(`已清除 ${result.deleted_count} 张错误截图`)
  } catch (error) {
    message.error(`清除失败: ${error.message}`)
  } finally {
    clearingScreenshots.value = false
  }
}

async function retryScrape(row) {
  try {
    const res = await api.post('/scrape/retry', {
      url: row.url
    })
    if (res.data?.success) {
      message.success(res.data?.message || '已加入待采队列')
      loadRetryQueueCount()
    } else {
      message.error(res.data?.message || '加入队列失败')
    }
    loadWarnings()
  } catch (error) {
    message.error(`加入队列失败: ${error.message}`)
  }
}

async function retryWashLabel(row) {
  try {
    const res = await api.post('/wash-label/retry', {
      json_path: row.json_path,
      url: row.url,
      warning_id: row.id
    })
    if (res.data?.success) {
      message.success('水洗标生成成功')
    } else {
      message.error(res.data?.message || '重试失败')
    }
    loadWarnings()
  } catch (error) {
    message.error(`重试失败: ${error.message}`)
  }
}

const columns = [
  {
    title: '时间',
    key: 'created_at',
    minWidth: 168,
    render: (row) => formatTime(row.created_at)
  },
  {
    title: '来源',
    key: 'source',
    minWidth: 110,
    render: (row) =>
      h(
        NTag,
        { round: true, size: 'small', type: sourceTagType(row.source) },
        { default: () => sourceLabel(row.source) }
      )
  },
  {
    title: '分类',
    key: 'category',
    minWidth: 120,
    render: (row) => categoryLabel(row.category)
  },
  {
    title: '任务 / 商品',
    key: 'target',
    minWidth: 220,
    render: (row) => row.task_id || row.item_id || row.sku || '-'
  },
  {
    title: '链接',
    key: 'url',
    minWidth: 260,
    render: (row) => row.url || '-'
  },
  {
    title: '告警内容',
    key: 'message',
    minWidth: 320,
    render: (row) => row.message || row.code || '-'
  },
  {
    title: '操作',
    key: 'actions',
    width: 180,
    render: (row) => {
      const buttons = []
      if (row.url) {
        buttons.push(
          h(NButton, {
            size: 'small',
            type: 'warning',
            onClick: () => retryScrape(row)
          }, () => '重新采集')
        )
      }
      if (row.category === 'wash_label') {
        buttons.push(
          h(NButton, {
            size: 'small',
            type: 'primary',
            onClick: () => retryWashLabel(row)
          }, () => '重试')
        )
      }
      return buttons.length > 0 ? h(NSpace, { size: 'small' }, { default: () => buttons }) : '-'
    }
  }
]

async function loadWarnings() {
  loading.value = true
  try {
    const res = await store.fetchScrapeWarnings({
      limit,
      keyword: keyword.value,
      source: sourceFilter.value || undefined
    })
    warnings.value = res.items || []
  } catch (error) {
    message.error(`加载告警记录失败: ${error.message}`)
  } finally {
    loading.value = false
  }
}

onMounted(() => { loadWarnings(); loadRetryQueueCount() })

watch(sourceFilter, loadWarnings)
watch(keyword, () => {
  if (keyword.value.length === 0 || keyword.value.length >= 2) {
    loadWarnings()
  }
})
</script>

<template>
  <div class="space-y-6">
    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
      <div class="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
<!--        <div>-->
<!--          <div class="text-2xl font-semibold text-slate-900">告警中心</div>-->
<!--          <p class="mt-1 text-sm text-slate-500">-->
<!--            集中查看采集告警与上传最终失败告警。上传过程中可通过重试自动恢复的错误，不会落到这里。-->
<!--          </p>-->
<!--        </div>-->


        <NThing>
          <template #header>
            <div class="text-2xl font-semibold text-slate-900">告警中心</div>
          </template>
          <template #description>
            <div class="text-sm text-slate-500">集中查看采集告警与上传最终失败告警。上传过程中可通过重试自动恢复的错误，不会落到这里。</div>
          </template>
        </NThing>

        <NSpace wrap :size="[10, 10]">
          <NSelect
            v-model:value="sourceFilter"
            :options="sourceOptions"
            size="small"
            class="min-w-[140px]"
          />
          <NInput
            v-model:value="keyword"
            clearable
            size="small"
            placeholder="搜索任务 ID / 商品 ID / 货号 / 标题 / 告警内容"
            class="min-w-[240px]"
            @keyup.enter="loadWarnings"
          />
          <NButton type="primary" size="small" :loading="loading" @click="loadWarnings">
            刷新记录
          </NButton>
          <NButton type="warning" size="small" :loading="clearingScreenshots" @click="clearScreenshots">
            清除错误截图
          </NButton>
        </NSpace>
      </div>

      <div class="mt-4 flex flex-wrap items-center gap-3 text-sm text-slate-500">
        <span>共 {{ warnings.length }} 条记录</span>
        <NTag round type="warning">采集告警 {{ sourceSummary.scrape }}</NTag>
        <NTag round type="error">上传告警 {{ sourceSummary.upload }}</NTag>
        <NTag v-if="retryQueueCount > 0" round type="success">{{ retryQueueCount }} 条待采</NTag>
        <NTag round type="info">默认显示最近 {{ limit }} 条</NTag>
      </div>

      <div class="mt-4">
        <NEmpty v-if="!warnings.length && !loading" description="暂无告警记录" />
        <NDataTable
          v-else
          :columns="columns"
          :data="warnings"
          :loading="loading"
          size="small"
          :pagination="{ pageSize: 10 }"
          scroll-x="1320"
        />
      </div>
    </NCard>
  </div>
</template>
