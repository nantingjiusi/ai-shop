<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import {
  NButton,
  NCard,
  NCheckbox,
  NCollapse,
  NCollapseItem,
  NForm,
  NFormItem,
  NGrid,
  NGi,
  NInput,
  NInputNumber,
  NSelect,
  NSpace,
  NSpin,
  NTag,
  useMessage
} from 'naive-ui'

const message = useMessage()
const api = axios.create({ baseURL: '/api' })

const templates = ref([])
const selectedTemplateId = ref(null)
const previewUrl = ref('')
const loadingTemplates = ref(false)
const generating = ref(false)
const loadingTemplate = ref(false)
const showAdvanced = ref(false)

const form = ref({
  name: '',
  width: 450,
  height: 600,
  title: '',
  product_name: '',
  fabric: '',
  lining: '',
  color: '',
  size: '',
  standard: '',
  safety_level: '',
  wash_instruction: '',
  brand: '',
  manufacturer: '',
  address: '',
  wash_30: true,
  no_bleach: true,
  line_dry: true,
  no_dry_clean: true
})

const templateOptions = computed(() =>
  templates.value.map(t => ({ label: t.name, value: t.id }))
)

async function loadTemplates() {
  loadingTemplates.value = true
  try {
    const res = await api.get('/wash-label/templates')
    if (res.data?.templates) {
      templates.value = res.data.templates
    }
  } catch (e) {
    message.error(`加载模板失败: ${e.message}`)
  } finally {
    loadingTemplates.value = false
  }
}

async function loadTemplate(id) {
  const tpl = templates.value.find(t => t.id === id)
  if (!tpl) return
  Object.assign(form.value, {
    name: tpl.name,
    width: tpl.width || 450,
    height: tpl.height || 600,
    title: tpl.title || '',
    product_name: tpl.product_name || '',
    fabric: tpl.fabric || '',
    lining: tpl.lining || '',
    color: tpl.color || '',
    size: tpl.size || '',
    standard: tpl.standard || '',
    safety_level: tpl.safety_level || '',
    wash_instruction: tpl.wash_instruction || '',
    brand: tpl.brand || '',
    manufacturer: tpl.manufacturer || '',
    address: tpl.address || '',
    wash_30: tpl.wash_30 !== false,
    no_bleach: tpl.no_bleach !== false,
    line_dry: tpl.line_dry !== false,
    no_dry_clean: tpl.no_dry_clean !== false
  })
  await generatePreview()
}

async function saveTemplate() {
  if (!form.value.name.trim()) {
    message.warning('请输入模板名称')
    return
  }
  try {
    const payload = { ...form.value }
    if (selectedTemplateId.value) {
      await api.put(`/wash-label/templates/${selectedTemplateId.value}`, payload)
      message.success('模板已更新')
    } else {
      await api.post('/wash-label/templates', payload)
      message.success('模板已保存')
    }
    await loadTemplates()
  } catch (e) {
    message.error(e.response?.data?.detail || `保存失败: ${e.message}`)
  }
}

async function deleteTemplate() {
  if (!selectedTemplateId.value) return
  try {
    await api.delete(`/wash-label/templates/${selectedTemplateId.value}`)
    message.success('模板已删除')
    selectedTemplateId.value = null
    await loadTemplates()
  } catch (e) {
    message.error(`删除失败: ${e.message}`)
  }
}

async function generatePreview() {
  generating.value = true
  try {
    const payload = { ...form.value }
    delete payload.name
    const res = await api.post('/wash-label/generate', payload)
    if (res.data?.path) {
      previewUrl.value = res.data.path
    }
  } catch (e) {
    message.error(`生成预览失败: ${e.message}`)
  } finally {
    generating.value = false
  }
}

async function downloadImage() {
  if (!previewUrl.value) {
    await generatePreview()
  }
  const link = document.createElement('a')
  link.href = previewUrl.value
  link.download = `水洗标_${Date.now()}.png`
  link.click()
  message.success('图片已开始下载')
}

function clearForm() {
  form.value = {
    name: '',
    width: 450,
    height: 600,
    title: '',
    product_name: '',
    fabric: '',
    lining: '',
    color: '',
    size: '',
    standard: '',
    safety_level: '',
    wash_instruction: '',
    brand: '',
    manufacturer: '',
    address: '',
    wash_30: true,
    no_bleach: true,
    line_dry: true,
    no_dry_clean: true
  }
  selectedTemplateId.value = null
  previewUrl.value = ''
}

watch(selectedTemplateId, async (newId) => {
  if (newId) {
    loadingTemplate.value = true
    await loadTemplate(newId)
    loadingTemplate.value = false
  }
})

onMounted(() => {
  loadTemplates()
})
</script>

<template>
  <div class="space-y-6">
    <NGrid cols="1 xl:2" responsive="screen" :x-gap="16" :y-gap="16">
      <NGi>
        <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
          <template #header>
            <div class="text-xl font-semibold text-slate-900">水洗标配置</div>
          </template>

          <div class="space-y-4">
            <NGrid cols="2" responsive="screen" :x-gap="12" :y-gap="8">
              <NGi>
                <NFormItem label="模板名称" size="small">
                  <NInput v-model:value="form.name" placeholder="输入模板名称" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="选择模板" size="small">
                  <NSelect
                    v-model:value="selectedTemplateId"
                    :options="templateOptions"
                    placeholder="加载已有模板"
                    clearable
                    :loading="loadingTemplates"
                  />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="宽度" size="small">
                  <NInputNumber v-model:value="form.width" :min="100" :max="2000" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="高度" size="small">
                  <NInputNumber v-model:value="form.height" :min="100" :max="2000" />
                </NFormItem>
              </NGi>
            </NGrid>

            <NGrid cols="2" responsive="screen" :x-gap="12" :y-gap="8">
              <NGi>
                <NFormItem label="标题" size="small">
                  <NInput v-model:value="form.title" placeholder="如水洗标" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="品名" size="small">
                  <NInput v-model:value="form.product_name" placeholder="产品名称" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="面料" size="small">
                  <NInput v-model:value="form.fabric" placeholder="如棉100%" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="里料" size="small">
                  <NInput v-model:value="form.lining" placeholder="里料成分" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="颜色" size="small">
                  <NInput v-model:value="form.color" placeholder="颜色" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="尺码" size="small">
                  <NInput v-model:value="form.size" placeholder="如M/L/XL" />
                </NFormItem>
              </NGi>
            </NGrid>

            <NGrid cols="1" responsive="screen" :x-gap="12" :y-gap="8">
              <NGi>
                <NFormItem label="执行标准" size="small">
                  <NInput v-model:value="form.standard" placeholder="执行标准" />
                </NFormItem>
              </NGi>
            </NGrid>

            <div>
              <button
                type="button"
                class="text-sm text-slate-500 hover:text-teal-600 flex items-center gap-1 transition-colors"
                @click="showAdvanced = !showAdvanced"
              >
                <span>{{ showAdvanced ? '▼' : '▶' }}</span>
                更多字段（安全类别/洗涤说明/品牌/经销商/地址）
              </button>
            </div>

            <NGrid v-if="showAdvanced" cols="1" responsive="screen" :x-gap="12" :y-gap="8">
              <NGi>
                <NFormItem label="安全类别" size="small">
                  <NInput v-model:value="form.safety_level" placeholder="如GB 18401-2010" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="洗涤说明" size="small">
                  <NInput v-model:value="form.wash_instruction" placeholder="洗涤说明" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="品牌" size="small">
                  <NInput v-model:value="form.brand" placeholder="品牌名称" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="经销商" size="small">
                  <NInput v-model:value="form.manufacturer" placeholder="经销商" />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="地址" size="small">
                  <NInput v-model:value="form.address" placeholder="地址" />
                </NFormItem>
              </NGi>
            </NGrid>

            <div>
              <div class="text-sm font-medium text-slate-700 mb-2">护理图标</div>
              <NSpace>
                <NCheckbox v-model:checked="form.wash_30">30°C水洗</NCheckbox>
                <NCheckbox v-model:checked="form.no_bleach">不可漂白</NCheckbox>
                <NCheckbox v-model:checked="form.line_dry">悬挂晾干</NCheckbox>
                <NCheckbox v-model:checked="form.no_dry_clean">不可干洗</NCheckbox>
              </NSpace>
            </div>

            <NSpace>
              <NButton type="primary" :loading="generating" @click="generatePreview">
                生成预览
              </NButton>
              <NButton @click="downloadImage" :disabled="!previewUrl">
                下载图片
              </NButton>
              <NButton @click="saveTemplate">
                保存模板
              </NButton>
              <NButton @click="deleteTemplate" :disabled="!selectedTemplateId" type="error">
                删除模板
              </NButton>
              <NButton @click="clearForm">
                清空
              </NButton>
            </NSpace>
          </div>
        </NCard>
      </NGi>

      <NGi>
        <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
          <template #header>
            <div class="text-xl font-semibold text-slate-900">预览效果</div>
          </template>

          <div class="flex items-center justify-center bg-slate-100 rounded-2xl" style="min-height: 400px;">
            <NSpin v-if="generating" />
            <img
              v-else-if="previewUrl"
              :src="previewUrl"
              style="max-width: 100%; max-height: 600px; border-radius: 12px; box-shadow: 0 4px 12px rgba(0,0,0,0.1);"
            />
            <div v-else class="text-slate-400 text-center py-16">
              <div class="text-5xl mb-4">🏷️</div>
              <div class="text-sm">点击「生成预览」查看效果</div>
            </div>
          </div>

          <div v-if="previewUrl" class="mt-4 text-center text-sm text-slate-500">
            尺寸: {{ form.width }} × {{ form.height }} px
          </div>
        </NCard>
      </NGi>
    </NGrid>
  </div>
</template>
