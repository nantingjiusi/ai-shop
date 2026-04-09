<script setup>
import { computed, h, onMounted, ref } from 'vue'
import axios from 'axios'
import {
  NButton,
  NCard,
  NDataTable,
  NForm,
  NFormItem,
  NGrid,
  NGi,
  NInput,
  NSelect,
  NSpace,
  NSpin,
  NTabs,
  NTabPane,
  NPopconfirm,
  useMessage
} from 'naive-ui'

const message = useMessage()
const api = axios.create({ baseURL: '/api' })

const activeTab = ref('strategy')
const templates = ref([])
const strategyConfig = ref({ output_dir: 'uploads/wash_labels', strategy_chain: [] })
const cacheList = ref([])
const loading = ref(false)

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
    } else if (res.data?.saved) {
      try {
        const savedData = typeof res.data.saved === 'string' ? JSON.parse(res.data.saved) : res.data.saved
        strategyConfig.value = savedData
      } catch (e) {
        console.error('解析策略失败', e)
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
    const res = await api.put('/wash-label/strategy', strategyConfig.value)
    message.success('策略已保存')
    if (res.data?.saved) {
      try {
        const savedData = typeof res.data.saved === 'string' ? JSON.parse(res.data.saved) : res.data.saved
        if (savedData.output_dir !== undefined) {
          strategyConfig.value.output_dir = savedData.output_dir
        }
        if (savedData.strategy_chain !== undefined) {
          strategyConfig.value.strategy_chain = savedData.strategy_chain
        }
      } catch (e) {
        console.error('解析保存结果失败', e)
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
  try {
    await api.delete('/wash-label/cache')
    message.success('缓存已清空')
    await loadCache()
  } catch (e) {
    message.error(`清空失败: ${e.message}`)
  }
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
    template_id: null
  })
}

function removeStrategyItem(index) {
  strategyConfig.value.strategy_chain.splice(index, 1)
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
                      v-model:value="item.keywords"
                      type="text"
                      placeholder="关键词，多个用逗号分隔，如：牛仔裤,T恤"
                      @update:value="(val) => item.keywords = val.split(',').map(k => k.trim()).filter(k => k)"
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
                确认清空所有缓存？图片文件不会被删除。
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
  </div>
</template>
