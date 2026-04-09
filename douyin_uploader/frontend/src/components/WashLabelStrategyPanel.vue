<script setup>
import { computed, h, onMounted, ref } from 'vue'
import axios from 'axios'
import {
  NButton,
  NCard,
  NDataTable,
  NDescriptions,
  NDescriptionsItem,
  NForm,
  NFormItem,
  NGrid,
  NGi,
  NInput,
  NModal,
  NProgress,
  NSelect,
  NSpace,
  NSpin,
  NTabs,
  NTabPane,
  NPopconfirm,
  useMessage,
  useDialog
} from 'naive-ui'

const message = useMessage()
const dialog = useDialog()
const api = axios.create({ baseURL: '/api' })

const activeTab = ref('strategy')
const templates = ref([])
const strategyConfig = ref({ output_dir: 'uploads/wash_labels', strategy_chain: [] })
const cacheList = ref([])
const loading = ref(false)

const batchModal = ref(false)
const batchDir = ref('')
const batchResult = ref(null)
const batchLoading = ref(false)
const batchProgress = ref(0)

const templateOptions = computed(() =>
  templates.value.map(t => ({ label: t.name, value: t.id }))
)

async function loadTemplates() {
  try {
    const res = await api.get('/wash-label/templates')
    if (res.data?.templates) {
      templates.value = res.data.templates
    }
  } catch (e) {
    message.error(`加载模板失败: ${e.message}`)
  }
}

async function loadStrategy() {
  loading.value = true
  try {
    const res = await api.get('/wash-label/strategy')
    if (res.data?.strategy) {
      strategyConfig.value = res.data.strategy
      for (const item of strategyConfig.value.strategy_chain) {
        if (item.type === 'keyword') {
          item.keywordsDisplay = Array.isArray(item.keywords) ? item.keywords.join(',') : (item.keywords || '')
        }
      }
    }
  } catch (e) {
    message.error(`加载策略失败: ${e.message}`)
  } finally {
    loading.value = false
  }
}

async function saveStrategy() {
  loading.value = true
  try {
    const dataToSave = JSON.parse(JSON.stringify(strategyConfig.value))
    for (const item of dataToSave.strategy_chain) {
      if (item.type === 'keyword' && item.keywordsDisplay !== undefined) {
        item.keywords = item.keywordsDisplay.split(/[,，]/).map(k => k.trim()).filter(k => k)
        delete item.keywordsDisplay
      }
    }
    const res = await api.put('/wash-label/strategy', dataToSave)
    message.success('策略已保存')
    if (res.data?.strategy) {
      strategyConfig.value = res.data.strategy
      for (const item of strategyConfig.value.strategy_chain) {
        if (item.type === 'keyword') {
          item.keywordsDisplay = Array.isArray(item.keywords) ? item.keywords.join(',') : (item.keywords || '')
        }
      }
    }
  } catch (e) {
    message.error(`保存失败: ${e.message}`)
  } finally {
    loading.value = false
  }
}

async function loadCache() {
  loading.value = true
  try {
    const res = await api.get('/wash-label/cache')
    if (res.data?.cache) {
      cacheList.value = res.data.cache
    }
  } catch (e) {
    message.error(`加载缓存失败: ${e.message}`)
  } finally {
    loading.value = false
  }
}

async function deleteCacheItem(id) {
  try {
    await api.delete(`/wash-label/cache/${id}`)
    message.success('已删除')
    await loadCache()
  } catch (e) {
    message.error(`删除失败: ${e.message}`)
  }
}

async function clearAllCache() {
  dialog.warning({
    title: '确认清空全部缓存',
    content: '图片文件也会被删除，此操作不可恢复。',
    positiveText: '确认清空',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await api.delete('/wash-label/cache')
        message.success(`缓存已清空，删除了 ${res.data?.deleted_files || 0} 个图片文件`)
        await loadCache()
      } catch (e) {
        message.error(`清空失败: ${e.message}`)
      }
    }
  })
}

async function selectOutputDir() {
  try {
    const res = await api.post('/wash-label/select-output-dir')
    if (res.data?.success && res.data.path) {
      strategyConfig.value.output_dir = res.data.path
    }
  } catch (e) {
    message.error(`选择目录失败: ${e.message}`)
  }
}

function addStrategyItem() {
  strategyConfig.value.strategy_chain.push({
    type: 'keyword',
    keywords: [],
    keywordsDisplay: '',
    template_id: null
  })
}

function removeStrategyItem(index) {
  strategyConfig.value.strategy_chain.splice(index, 1)
}

async function selectBatchDir() {
  try {
    const res = await api.post('/wash-label/select-output-dir')
    if (res.data?.success && res.data.path) {
      batchDir.value = res.data.path
    }
  } catch (e) {
    message.error(`选择目录失败: ${e.message}`)
  }
}

async function startBatchRegenerate() {
  if (!batchDir.value) return
  batchLoading.value = true
  batchResult.value = null
  batchProgress.value = 0
  try {
    const res = await api.post('/wash-label/batch-regenerate', { base_dir: batchDir.value })
    if (res.data?.success) {
      batchResult.value = res.data
      batchProgress.value = 100
      message.success(`处理完成：成功 ${res.data.success_count}，失败 ${res.data.fail_count}`)
    } else {
      message.error(res.data?.message || '批量生成失败')
    }
  } catch (e) {
    message.error(`批量生成失败: ${e.message}`)
  } finally {
    batchLoading.value = false
  }
}

function updateStrategyItemType(index, type) {
  strategyConfig.value.strategy_chain[index] = {
    type,
    keywords: type === 'keyword' ? [] : undefined,
    template_id: null
  }
}

const cacheColumns = [
  { title: 'ID', key: 'id', width: 60 },
  { title: '模板', key: 'template_name', width: 120 },
  { title: '面料', key: 'fabric_text' },
  { title: '生成时间', key: 'created_at', width: 180 },
  {
    title: '操作',
    key: 'actions',
    width: 80,
    render(row) {
      return h(NPopconfirm, {
        onPositiveClick: () => deleteCacheItem(row.id)
      }, {
        trigger: () => h(NButton, { size: 'small', type: 'error' }, () => '删除'),
        default: () => '确认删除？'
      })
    }
  }
]

onMounted(() => {
  loadTemplates()
  loadStrategy()
  loadCache()
})
</script>

<template>
  <div class="space-y-6">
    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
      <template #header>
        <div class="text-xl font-semibold text-slate-900">水洗标策略配置</div>
      </template>

      <NTabs v-model:value="activeTab" type="line" animated>
        <NTabPane name="strategy" tab="策略配置">
          <div class="space-y-6 pt-4">
            <NGrid cols="1" responsive="screen" :x-gap="12" :y-gap="8">
              <NGi>
                <NFormItem label="输出目录" size="small">
                  <div class="flex gap-2">
                    <NInput v-model:value="strategyConfig.output_dir" placeholder="uploads/wash_labels" style="flex: 1" />
                    <NButton @click="selectOutputDir">浏览...</NButton>
                  </div>
                </NFormItem>
              </NGi>
            </NGrid>

            <div>
              <div class="flex items-center justify-between mb-3">
                <div class="text-sm font-medium text-slate-700">策略链（按顺序匹配）</div>
                <NButton size="small" type="primary" @click="addStrategyItem">
                  + 添加策略
                </NButton>
              </div>

              <div class="space-y-3">
                <div
                  v-for="(item, index) in strategyConfig.strategy_chain"
                  :key="index"
                  class="border border-slate-200 rounded-xl p-4 bg-slate-50"
                >
                  <div class="flex items-center gap-3 mb-3">
                    <NSelect
                      :value="item.type"
                      :options="[
                        { label: '关键词匹配', value: 'keyword' },
                        { label: '兜底策略', value: 'fallback' }
                      ]"
                      placeholder="选择类型"
                      style="width: 140px"
                      @update:value="(val) => updateStrategyItemType(index, val)"
                    />
                    <NSelect
                      v-model:value="item.template_id"
                      :options="templateOptions"
                      placeholder="选择模板"
                      filterable
                      style="flex: 1"
                    />
                    <NButton size="small" type="error" @click="removeStrategyItem(index)">
                      删除
                    </NButton>
                  </div>

                  <div v-if="item.type === 'keyword'" class="mt-2">
                    <NInput
                      v-model:value="item.keywordsDisplay"
                      type="text"
                      placeholder="关键词，多个用逗号分隔，如：牛仔裤,T恤"
                    />
                  </div>

                  <div v-if="item.type === 'fallback'" class="mt-2 text-xs text-slate-500">
                    兜底策略：当所有关键词都未匹配时使用
                  </div>
                </div>

                <div v-if="strategyConfig.strategy_chain.length === 0" class="text-center text-slate-400 py-8">
                  暂无策略，点击上方按钮添加
                </div>
              </div>
            </div>

            <NSpace>
              <NButton type="primary" :loading="loading" @click="saveStrategy">
                保存策略
              </NButton>
              <NButton @click="loadStrategy">
                重置
              </NButton>
              <NButton type="warning" @click="batchModal = true">
                批量重新生成
              </NButton>
            </NSpace>
          </div>
        </NTabPane>

        <NTabPane name="cache" tab="缓存管理">
          <div class="pt-4">
            <div class="flex items-center justify-between mb-4">
              <div class="text-sm text-slate-600">
                共 {{ cacheList.length }} 条缓存记录（相同模板+面料会复用已有图片）
              </div>
              <NPopconfirm @positive-click="clearAllCache">
                <template #trigger>
                  <NButton size="small" type="error">清空全部</NButton>
                </template>
                确认清空所有缓存？图片文件也会被删除。
              </NPopconfirm>
            </div>

            <NDataTable
              :columns="cacheColumns"
              :data="cacheList"
              :loading="loading"
              :bordered="false"
              size="small"
              :max-height="500"
              striped
            />
          </div>
        </NTabPane>
      </NTabs>
    </NCard>

    <NModal v-model:show="batchModal" preset="card" title="批量重新生成水洗标" style="max-width: 560px" :mask-closable="!batchLoading">
      <div class="space-y-4">
        <NFormItem label="商品目录" size="small">
          <div class="flex gap-2">
            <NInput v-model:value="batchDir" placeholder="选择要批量处理的商品目录，如 F:/Uku/杂图/17zwd_output" style="flex: 1" :disabled="batchLoading" />
            <NButton @click="selectBatchDir" :disabled="batchLoading">浏览...</NButton>
          </div>
        </NFormItem>

        <div class="text-sm text-slate-500">
          将扫描该目录下所有子文件夹中的 info.json，为每个商品重新生成水洗标。已生成的图片会被覆盖。
        </div>

        <div v-if="batchLoading" class="space-y-2">
          <NProgress type="line" :percentage="batchProgress" indicator-text-color="teal-600" />
          <div class="text-sm text-slate-500">处理中...</div>
        </div>

        <div v-if="batchResult" class="space-y-2">
          <NDescriptions :column="1" size="small" bordered>
            <NDescriptionsItem label="成功">{{ batchResult.success_count }}</NDescriptionsItem>
            <NDescriptionsItem label="失败">{{ batchResult.fail_count }}</NDescriptionsItem>
            <NDescriptionsItem label="跳过">{{ batchResult.skipped_count }}</NDescriptionsItem>
          </NDescriptions>
        </div>
      </div>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="batchModal = false" :disabled="batchLoading">关闭</NButton>
          <NButton type="primary" @click="startBatchRegenerate" :loading="batchLoading" :disabled="!batchDir">
            开始处理
          </NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>
