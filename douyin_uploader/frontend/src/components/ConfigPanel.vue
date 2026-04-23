<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  NButton,
  NCard,
  NDescriptions,
  NDescriptionsItem,
  NEmpty,
  NForm,
  NFormItem,
  NGrid,
  NGridItem,
  NInput,
  NInputNumber,
  NModal,
  NSelect,
  NSpace,
  NSwitch,
  NTag,
  useDialog,
  useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()

const saving = ref(false)
const activeEditor = ref('')

const pricingStrategies = ref([])
const editingStrategyId = ref(null)
const strategyForm = ref({
  name: '',
  percentage: 30,
  fixed_fee: 0,
  min_profit: 5,
  enabled: true
})

const cookiePreview = ref('')
const cookieDraft = ref('')

const doubanApiKey = ref('')
const doubanModel = ref('')
const doubanHasKey = ref(false)
const doubanPromptTemplate = ref('')
const doubanRequiredKeywords = ref('')
const doubanExtraPrompt = ref('')
const doubanUseWashCheck = ref(false)
const testing = ref(false)
const doubanProvider = ref('douban')
const doubanOpenaiApiKey = ref('')
const doubanOpenaiBaseUrl = ref('https://api.deepseek.com')
const doubanOpenaiModel = ref('')

const autoPublish = ref(false)
const uploadHeadless = ref(true)
const detailUploadWaitMs = ref(10000)
const autoPublishWaitMs = ref(10000)
const closeBrowserDelayMs = ref(10000)
const attributeDelayMs = ref(1000)
const fastFailAttrThreshold = ref(3)
const pageLoadWaitMs = ref(5000)
const keepBrowserOpenAfterPublish = ref(false)
const keepBrowserOpenOnFailure = ref(true)
const defaultPantsTypeFallback = ref('直筒裤')
const pantsTypeMappings = ref([{ key: '', value: '' }])

const maxMainImages = ref(10)
const maxDetailImages = ref(20)
const uploadRetryTimes = ref(3)
const uploadDelayBetweenItems = ref(3000)

const excelTestMode = ref(false)

function getCookiePreview(value) {
  if (!value) return ''
  return value.length > 50 ? `${value.slice(0, 50)}...` : value
}

function resetStrategyForm() {
  editingStrategyId.value = null
  strategyForm.value = {
    name: '',
    percentage: 30,
    fixed_fee: 0,
    min_profit: 5,
    enabled: true
  }
}

function editStrategy(item) {
  editingStrategyId.value = item.id
  strategyForm.value = {
    name: item.name || '',
    percentage: Number(item.percentage || 0),
    fixed_fee: Number(item.fixed_fee || 0),
    min_profit: Number(item.min_profit || 0),
    enabled: !!item.enabled
  }
}

function closeEditor() {
  activeEditor.value = ''
}

function openEditor(name) {
  activeEditor.value = name
}

function isEditorVisible(name) {
  return activeEditor.value === name
}

function updateEditorVisible(name, visible) {
  activeEditor.value = visible ? name : ''
}

function confirmAction(title, content) {
  return new Promise((resolve) => {
    dialog.warning({
      title,
      content,
      positiveText: '确认',
      negativeText: '取消',
      onPositiveClick: () => resolve(true),
      onNegativeClick: () => resolve(false),
      onClose: () => resolve(false)
    })
  })
}

async function loadPricingStrategies() {
  pricingStrategies.value = await store.fetchPricingStrategies()
}

async function loadConfig() {
  await store.fetchConfig()
  const cfg = store.config || {}
  const upload = cfg.upload || {}

  cookiePreview.value = getCookiePreview(cfg.cookies || '')
  cookieDraft.value = cfg.cookies || ''

  autoPublish.value = upload.auto_publish ?? cfg.auto_publish ?? false
  uploadHeadless.value = upload.headless ?? cfg.upload_headless ?? true
  detailUploadWaitMs.value = upload.detail_upload_wait_ms ?? 10000
  autoPublishWaitMs.value = upload.auto_publish_wait_ms ?? 10000
  closeBrowserDelayMs.value = upload.close_browser_delay_ms ?? upload.post_publish_wait_ms ?? 10000
  attributeDelayMs.value = upload.attribute_delay_ms ?? 1000
  fastFailAttrThreshold.value = upload.fast_fail_attr_threshold ?? 3
  pageLoadWaitMs.value = upload.page_load_wait_ms ?? 5000
  keepBrowserOpenAfterPublish.value = upload.keep_browser_open_after_publish ?? false
  keepBrowserOpenOnFailure.value = upload.keep_browser_open_on_failure ?? true
  defaultPantsTypeFallback.value = upload.default_pants_type_fallback || '直筒裤'

  const fallbackConfig = upload.pants_type_fallback
  if (fallbackConfig && typeof fallbackConfig === 'object' && Object.keys(fallbackConfig).length > 0) {
    pantsTypeMappings.value = Object.entries(fallbackConfig).map(([key, value]) => ({ key, value }))
  } else {
    pantsTypeMappings.value = [{ key: '', value: '' }]
  }

  maxMainImages.value = Number(cfg.images?.max_main || 10)
  maxDetailImages.value = Number(cfg.images?.max_detail || 20)
  uploadRetryTimes.value = Number(upload.retry_times ?? 3)
  uploadDelayBetweenItems.value = Number(upload.delay_between_items || 3000)

  excelTestMode.value = Boolean(cfg.excel?.test_mode)

  doubanExtraPrompt.value = cfg.douban?.extra_prompt || ''
  doubanRequiredKeywords.value = (cfg.douban?.required_keywords || []).join(', ')
}

async function loadDoubanConfig() {
  const doubanConfig = await store.fetchDoubanConfig()
  doubanApiKey.value = doubanConfig.api_key || ''
  doubanModel.value = doubanConfig.douban_model || ''
  doubanPromptTemplate.value = doubanConfig.prompt_template || ''
  doubanHasKey.value = doubanConfig.has_key || false
  doubanProvider.value = doubanConfig.provider || 'douban'
  doubanOpenaiApiKey.value = doubanConfig.openai_api_key || ''
  doubanOpenaiBaseUrl.value = doubanConfig.openai_base_url || 'https://api.deepseek.com'
  doubanOpenaiModel.value = doubanConfig.openai_model || ''
  doubanUseWashCheck.value = doubanConfig.use_wash_check || false
}

async function saveStrategyItem() {
  if (!strategyForm.value.name.trim()) {
    message.warning('请输入策略名称')
    return
  }
  saving.value = true
  try {
    const payload = {
      name: strategyForm.value.name.trim(),
      percentage: Number(strategyForm.value.percentage || 0),
      fixed_fee: Number(strategyForm.value.fixed_fee || 0),
      min_profit: Number(strategyForm.value.min_profit || 0),
      enabled: !!strategyForm.value.enabled
    }
    if (editingStrategyId.value) {
      await store.updatePricingStrategyItem(editingStrategyId.value, payload)
      message.success('策略已更新')
    } else {
      await store.createPricingStrategy(payload)
      message.success('策略已创建')
    }
    await loadPricingStrategies()
    resetStrategyForm()
  } catch (error) {
    message.error(`保存策略失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function removeStrategy(item) {
  const confirmed = await confirmAction(`删除策略：${item.name}`, '删除后无法恢复，确定继续吗？')
  if (!confirmed) return

  saving.value = true
  try {
    await store.deletePricingStrategy(item.id)
    await loadPricingStrategies()
    if (editingStrategyId.value === item.id) {
      resetStrategyForm()
    }
    message.success('策略已删除')
  } catch (error) {
    message.error(`删除策略失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function saveCookie() {
  if (!cookieDraft.value.trim()) {
    message.warning('请输入抖音 Cookie')
    return
  }

  saving.value = true
  try {
    await store.updateConfig('cookies', cookieDraft.value.trim())
    cookiePreview.value = getCookiePreview(cookieDraft.value.trim())
    message.success('Cookie 保存成功')
    closeEditor()
  } catch (error) {
    message.error(`保存 Cookie 失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function interactiveLogin() {
  const confirmed = await confirmAction(
    '扫码登录抖音商家后台',
    '将打开浏览器窗口，登录完成后系统会自动保存 Cookie，是否继续？'
  )
  if (!confirmed) return

  saving.value = true
  try {
    const result = await store.login('', true)
    if (result.success) {
      await loadConfig()
      message.success('登录成功')
    } else {
      message.warning('登录失败或超时')
    }
  } catch (error) {
    message.error(`登录失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function testLogin() {
  saving.value = true
  try {
    const result = await store.checkLogin()
    if (result.success) {
      message.success('登录有效')
    } else {
      message.warning('登录已失效，请重新扫码登录')
    }
  } catch (error) {
    message.error(`检查登录失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function refreshCookie() {
  saving.value = true
  try {
    const result = await store.refreshCookie()
    if (result.success) {
      await loadConfig()
      message.success('Cookie 刷新成功')
    } else {
      message.warning('Cookie 刷新失败')
    }
  } catch (error) {
    message.error(`刷新失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function saveDoubanConfig() {
  if (doubanProvider.value === 'douban' && !doubanApiKey.value) {
    message.warning('请输入豆包 API Key')
    return
  }
  if (doubanProvider.value !== 'douban' && !doubanOpenaiApiKey.value) {
    message.warning('请输入 OpenAI 兼容 API Key')
    return
  }
  if (doubanProvider.value === 'douban' && !doubanModel.value) {
    message.warning('请输入豆包模型 ID')
    return
  }
  if (doubanProvider.value !== 'douban' && !doubanOpenaiModel.value) {
    message.warning('请输入 OpenAI 兼容模型 ID')
    return
  }

  saving.value = true
  try {
    await store.updateDoubanConfig({
      api_key: doubanApiKey.value,
      model: doubanModel.value,
      prompt_template: doubanPromptTemplate.value || '',
      provider: doubanProvider.value,
      openai_api_key: doubanOpenaiApiKey.value,
      openai_base_url: doubanOpenaiBaseUrl.value,
      openai_model: doubanOpenaiModel.value,
      use_wash_check: doubanUseWashCheck.value
    })
    await store.updateConfig('douban.extra_prompt', doubanExtraPrompt.value || '')
    const keywords = (doubanRequiredKeywords.value || '')
      .split(/[，,\s]+/)
      .map((item) => item.trim())
      .filter(Boolean)
    await store.updateConfig('douban.required_keywords', keywords)
    await loadDoubanConfig()
    message.success('配置保存成功')
    closeEditor()
  } catch (error) {
    message.error(`保存配置失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function testDoubanConfig() {
  if (doubanProvider.value === 'douban') {
    if (!doubanApiKey.value) {
      message.warning('请先输入豆包 API Key')
      return
    }
    if (!doubanModel.value) {
      message.warning('请先输入豆包模型 ID')
      return
    }
  } else {
    if (!doubanOpenaiApiKey.value) {
      message.warning('请先输入 OpenAI 兼容 API Key')
      return
    }
    if (!doubanOpenaiModel.value) {
      message.warning('请先输入 OpenAI 兼容模型 ID')
      return
    }
  }
  testing.value = true
  try {
    await store.updateDoubanConfig({
      api_key: doubanApiKey.value,
      model: doubanModel.value,
      prompt_template: doubanPromptTemplate.value || '',
      provider: doubanProvider.value,
      openai_api_key: doubanOpenaiApiKey.value,
      openai_base_url: doubanOpenaiBaseUrl.value,
      openai_model: doubanOpenaiModel.value
    })
    const result = await store.testDoubanConfig()
    if (result.success) {
      message.success(`连接成功！模型：${result.model}`)
    } else {
      message.error(result.message || '测试失败')
    }
  } catch (error) {
    message.error(`测试失败：${error.message}`)
  } finally {
    testing.value = false
  }
}

function addPantsTypeMapping() {
  pantsTypeMappings.value.push({ key: '', value: '' })
}

function removePantsTypeMapping(index) {
  pantsTypeMappings.value.splice(index, 1)
  if (pantsTypeMappings.value.length === 0) {
    pantsTypeMappings.value.push({ key: '', value: '' })
  }
}

async function saveUploadConfig() {
  saving.value = true
  try {
    await store.updateConfig('upload.headless', uploadHeadless.value)
    await store.updateConfig('upload.auto_publish', autoPublish.value)
    await store.updateConfig('upload.detail_upload_wait_ms', parseInt(detailUploadWaitMs.value, 10))
    await store.updateConfig('upload.auto_publish_wait_ms', parseInt(autoPublishWaitMs.value, 10))
    await store.updateConfig('upload.close_browser_delay_ms', parseInt(closeBrowserDelayMs.value, 10))
    await store.updateConfig('upload.post_publish_wait_ms', parseInt(closeBrowserDelayMs.value, 10))
    await store.updateConfig('upload.attribute_delay_ms', parseInt(attributeDelayMs.value, 10))
    await store.updateConfig('upload.fast_fail_attr_threshold', parseInt(fastFailAttrThreshold.value, 10))
    await store.updateConfig('upload.page_load_wait_ms', parseInt(pageLoadWaitMs.value, 10))
    await store.updateConfig('upload.keep_browser_open_after_publish', keepBrowserOpenAfterPublish.value)
    await store.updateConfig('upload.keep_browser_open_on_failure', keepBrowserOpenOnFailure.value)
    await store.updateConfig('upload.default_pants_type_fallback', defaultPantsTypeFallback.value)

    const fallbackObj = {}
    for (const item of pantsTypeMappings.value) {
      if (item.key.trim() && item.value.trim()) {
        fallbackObj[item.key.trim()] = item.value.trim()
      }
    }
    await store.updateConfig('upload.pants_type_fallback', fallbackObj)
    await loadConfig()
    message.success('上传配置保存成功')
    closeEditor()
  } catch (error) {
    message.error(`保存上传配置失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function saveLimitConfig() {
  saving.value = true
  try {
    await store.updateConfig('images.max_main', parseInt(maxMainImages.value, 10))
    await store.updateConfig('images.max_detail', parseInt(maxDetailImages.value, 10))
    await store.updateConfig('upload.retry_times', Math.max(0, parseInt(uploadRetryTimes.value ?? 0, 10) || 0))
    await store.updateConfig('upload.delay_between_items', parseInt(uploadDelayBetweenItems.value, 10))
    await store.updateConfig('excel.test_mode', excelTestMode.value)
    await loadConfig()
    message.success('数量限制保存成功')
    closeEditor()
  } catch (error) {
    message.error(`数量限制保存失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

const strategySummary = computed(() => {
  if (!pricingStrategies.value.length) return '暂无定价策略'
  return `共 ${pricingStrategies.value.length} 套策略，当前可用 ${pricingStrategies.value.filter((item) => item.enabled).length} 套`
})

const doubanSummary = computed(() => ({
  hasKey: doubanHasKey.value ? '已配置' : '未配置',
  model: doubanModel.value || '-',
  keywords: doubanRequiredKeywords.value || '-'
}))

const uploadSummary = computed(() => ({
  autoPublish: autoPublish.value ? '开启' : '关闭',
  headless: uploadHeadless.value ? '开启' : '关闭',
  pageLoadWaitMs: `${pageLoadWaitMs.value} ms`,
  retry: `${uploadRetryTimes.value} 次`
}))

const limitSummary = computed(() => ({
  main: `${maxMainImages.value} 张`,
  detail: `${maxDetailImages.value} 张`,
  retry: `${uploadRetryTimes.value} 次`,
  delay: `${uploadDelayBetweenItems.value} ms`
}))

onMounted(async () => {
  await Promise.all([loadConfig(), loadPricingStrategies(), loadDoubanConfig()])
})
</script>

<template>
  <div class="config-panel">
    <NGrid :cols="24" :x-gap="16" :y-gap="16" responsive="screen">
      <NGridItem :span="24" :m-span="12" :xl-span="8">
        <NCard :bordered="false" class="config-card">
          <template #header>
            <div class="config-card__header">
              <div>
                <div class="config-card__kicker">定价策略</div>
                <div class="config-card__title">管理策略集合</div>
              </div>
              <NButton size="small" type="primary" secondary @click="openEditor('strategy')">编辑</NButton>
            </div>
          </template>
          <div class="config-card__summary">{{ strategySummary }}</div>
        </NCard>
      </NGridItem>

      <NGridItem :span="24" :m-span="12" :xl-span="8">
        <NCard :bordered="false" class="config-card">
          <template #header>
            <div class="config-card__header">
              <div>
                <div class="config-card__kicker">登录凭证</div>
                <div class="config-card__title">Cookie 与扫码登录</div>
              </div>
              <NButton size="small" type="primary" secondary @click="openEditor('cookie')">编辑</NButton>
            </div>
          </template>
          <NDescriptions :column="1" size="small" label-placement="left">
            <NDescriptionsItem label="Cookie 预览">{{ cookiePreview || '未设置 Cookie' }}</NDescriptionsItem>
          </NDescriptions>
        </NCard>
      </NGridItem>

      <NGridItem :span="24" :m-span="12" :xl-span="8">
        <NCard :bordered="false" class="config-card">
          <template #header>
            <div class="config-card__header">
              <div>
                <div class="config-card__kicker">豆包 AI</div>
                <div class="config-card__title">标题生成配置</div>
              </div>
              <NButton size="small" type="primary" secondary @click="openEditor('douban')">编辑</NButton>
            </div>
          </template>
          <NDescriptions :column="1" size="small" label-placement="left">
            <NDescriptionsItem label="API Key">{{ doubanSummary.hasKey }}</NDescriptionsItem>
            <NDescriptionsItem label="模型">{{ doubanSummary.model }}</NDescriptionsItem>
            <NDescriptionsItem label="必含词">{{ doubanSummary.keywords }}</NDescriptionsItem>
          </NDescriptions>
        </NCard>
      </NGridItem>

      <NGridItem :span="24" :m-span="12" :xl-span="12">
        <NCard :bordered="false" class="config-card">
          <template #header>
            <div class="config-card__header">
              <div>
                <div class="config-card__kicker">上传配置</div>
                <div class="config-card__title">上传流程与浏览器行为</div>
              </div>
              <NButton size="small" type="primary" secondary @click="openEditor('upload')">编辑</NButton>
            </div>
          </template>
          <NDescriptions :column="2" size="small" label-placement="left">
            <NDescriptionsItem label="自动发布">{{ uploadSummary.autoPublish }}</NDescriptionsItem>
            <NDescriptionsItem label="无头模式">{{ uploadSummary.headless }}</NDescriptionsItem>
            <NDescriptionsItem label="页面等待">{{ uploadSummary.pageLoadWaitMs }}</NDescriptionsItem>
            <NDescriptionsItem label="重试次数">{{ uploadSummary.retry }}</NDescriptionsItem>
          </NDescriptions>
        </NCard>
      </NGridItem>

      <NGridItem :span="24" :m-span="12" :xl-span="12">
        <NCard :bordered="false" class="config-card">
          <template #header>
            <div class="config-card__header">
              <div>
                <div class="config-card__kicker">数量限制</div>
                <div class="config-card__title">图片数量与重试间隔</div>
              </div>
              <NButton size="small" type="primary" secondary @click="openEditor('limits')">编辑</NButton>
            </div>
          </template>
          <NDescriptions :column="2" size="small" label-placement="left">
            <NDescriptionsItem label="主图">{{ limitSummary.main }}</NDescriptionsItem>
            <NDescriptionsItem label="详情图">{{ limitSummary.detail }}</NDescriptionsItem>
            <NDescriptionsItem label="重试">{{ limitSummary.retry }}</NDescriptionsItem>
            <NDescriptionsItem label="间隔">{{ limitSummary.delay }}</NDescriptionsItem>
          </NDescriptions>
        </NCard>
      </NGridItem>
    </NGrid>

    <NModal
      :show="isEditorVisible('strategy')"
      @update:show="(value) => updateEditorVisible('strategy', value)"
      preset="card"
      title="编辑定价策略"
      :bordered="false"
      :style="{ width: 'min(760px, calc(100vw - 40px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
      @close="closeEditor"
    >
      <NGrid :cols="24" :x-gap="16" :y-gap="16" responsive="screen">
        <NGridItem :span="24" :xl-span="12">
          <NForm label-placement="top">
            <NFormItem label="策略名称" size="small">
              <NInput v-model:value="strategyForm.name" placeholder="例如：春装加价方案" />
            </NFormItem>
            <NGrid :cols="2" :x-gap="12">
              <NGridItem>
                <NFormItem label="加价百分比 (%)" size="small">
                  <NInputNumber v-model:value="strategyForm.percentage" :precision="1" :step="0.1" class="full-width" />
                </NFormItem>
              </NGridItem>
              <NGridItem>
                <NFormItem label="固定加价 (元)" size="small">
                  <NInputNumber v-model:value="strategyForm.fixed_fee" :precision="1" :step="0.1" class="full-width" />
                </NFormItem>
              </NGridItem>
            </NGrid>
            <NFormItem label="最低利润 (元)" size="small">
              <NInputNumber v-model:value="strategyForm.min_profit" :precision="1" :step="0.1" class="full-width" />
            </NFormItem>
            <NFormItem label="启用状态" size="small">
              <NSwitch v-model:value="strategyForm.enabled">
                <template #checked>启用</template>
                <template #unchecked>停用</template>
              </NSwitch>
            </NFormItem>
            <NSpace>
              <NButton type="primary" @click="saveStrategyItem" :loading="saving">
                {{ editingStrategyId ? '更新策略' : '新增策略' }}
              </NButton>
              <NButton secondary @click="resetStrategyForm">清空表单</NButton>
            </NSpace>
          </NForm>
        </NGridItem>
        <NGridItem :span="24" :xl-span="12">
          <div class="strategy-list">
            <NCard v-for="item in pricingStrategies" :key="item.id" size="small" class="nested-card">
              <div class="strategy-item">
                <div>
                  <div class="strategy-item__title">{{ item.name }}</div>
                  <div class="strategy-item__desc">加价 {{ item.percentage }}%，固定 {{ item.fixed_fee }} 元，最低利润 {{ item.min_profit }} 元</div>
                  <NTag size="small" :type="item.enabled ? 'success' : 'default'" round>{{ item.enabled ? '已启用' : '已停用' }}</NTag>
                </div>
                <NSpace>
                  <NButton size="small" secondary type="info" @click="editStrategy(item)">编辑</NButton>
                  <NButton size="small" secondary type="error" @click="removeStrategy(item)">删除</NButton>
                </NSpace>
              </div>
            </NCard>
            <NEmpty v-if="!pricingStrategies.length" description="暂无定价策略" />
          </div>
        </NGridItem>
      </NGrid>
    </NModal>

    <NModal
      :show="isEditorVisible('cookie')"
      @update:show="(value) => updateEditorVisible('cookie', value)"
      preset="card"
      title="编辑登录凭证"
      :bordered="false"
      :style="{ width: 'min(680px, calc(100vw - 40px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
      @close="closeEditor"
    >
      <NForm label-placement="top">
        <NFormItem label="Cookie 状态" size="small">
          <div class="cookie-row">
            <div class="cookie-preview">{{ cookiePreview || '未设置 Cookie' }}</div>
            <NButton secondary @click="refreshCookie" :loading="saving">刷新</NButton>
          </div>
        </NFormItem>
        <NFormItem label="手动输入 Cookie" size="small">
          <NInput
            v-model:value="cookieDraft"
            type="textarea"
            :autosize="{ minRows: 5, maxRows: 10 }"
            placeholder="请输入抖音商家后台 Cookie"
          />
        </NFormItem>
        <NSpace wrap>
          <NButton @click="testLogin" :loading="saving">测试登录</NButton>
          <NButton secondary @click="refreshCookie" :loading="saving">刷新 Cookie</NButton>
          <NButton secondary @click="saveCookie" :loading="saving">保存 Cookie</NButton>
          <NButton type="primary" @click="interactiveLogin" :loading="saving">扫码登录</NButton>
        </NSpace>
      </NForm>
    </NModal>

    <NModal
      :show="isEditorVisible('douban')"
      @update:show="(value) => updateEditorVisible('douban', value)"
      preset="card"
      title="编辑豆包 AI 配置"
      :bordered="false"
      :style="{ width: 'min(760px, calc(100vw - 40px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
      @close="closeEditor"
    >
      <NForm label-placement="top">
        <NFormItem label="API Provider" size="small">
          <NSelect v-model:value="doubanProvider" :options="[
            { label: '豆包/火山引擎', value: 'douban' },
            { label: 'OpenAI 兼容 (DeepSeek等)', value: 'openai' }
          ]" />
        </NFormItem>
        <template v-if="doubanProvider === 'douban'">
          <NFormItem label="豆包 API Key" size="small">
            <NInput v-model:value="doubanApiKey" type="password" placeholder="请输入豆包 API Key" />
          </NFormItem>
          <NFormItem label="豆包模型 ID" size="small">
            <NInput v-model:value="doubanModel" placeholder="例如：ep-20260312161454-vzs4x" />
          </NFormItem>
        </template>
        <template v-else>
          <NFormItem label="OpenAI 兼容 API Key" size="small">
            <NInput v-model:value="doubanOpenaiApiKey" type="password" placeholder="请输入 API Key" />
          </NFormItem>
          <NFormItem label="Base URL" size="small">
            <NInput v-model:value="doubanOpenaiBaseUrl" placeholder="https://api.deepseek.com" />
          </NFormItem>
          <NFormItem label="OpenAI 兼容模型 ID" size="small">
            <NInput v-model:value="doubanOpenaiModel" placeholder="例如：deepseek-chat" />
          </NFormItem>
        </template>
        <NFormItem label="全局提示词模板" size="small">
          <NInput
            v-model:value="doubanPromptTemplate"
            type="textarea"
            :autosize="{ minRows: 8, maxRows: 14 }"
            placeholder="支持占位符：{product_types}、{source_text}、{price}、{sizes}、{shop_prompt}"
          />
        </NFormItem>
        <NFormItem label="标题必含词（逗号分隔）" size="small">
          <NInput v-model:value="doubanRequiredKeywords" placeholder="例如：男装，春季，新款" />
        </NFormItem>
        <NFormItem label="补充提示词" size="small">
          <NInput v-model:value="doubanExtraPrompt" placeholder="例如：强调宽松版型、春季新款" />
        </NFormItem>
        <NFormItem label="OCR 清洗检查" size="small">
          <NSwitch v-model:value="doubanUseWashCheck">
            <template #checked>开启</template>
            <template #unchecked>关闭</template>
          </NSwitch>
        </NFormItem>
        <NSpace align="center" justify="space-between" wrap>
          <NSpace>
            <NTag :type="doubanHasKey ? 'success' : 'warning'" round>{{ doubanHasKey ? '已配置' : '未配置' }}</NTag>
            <NTag v-if="doubanHasKey" type="info" round>{{ doubanModel || '未知模型' }}</NTag>
          </NSpace>
          <NSpace>
            <NButton @click="testDoubanConfig" :loading="testing">测试连接</NButton>
            <NButton type="primary" @click="saveDoubanConfig" :loading="saving">保存配置</NButton>
          </NSpace>
        </NSpace>
      </NForm>
    </NModal>

    <NModal
      :show="isEditorVisible('upload')"
      @update:show="(value) => updateEditorVisible('upload', value)"
      preset="card"
      title="编辑上传配置"
      :bordered="false"
      :style="{ width: 'min(860px, calc(100vw - 40px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
      @close="closeEditor"
    >
      <NForm label-placement="top">
        <NGrid :cols="24" :x-gap="16" :y-gap="12" responsive="screen">
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="无头模式" size="small">
              <NSwitch v-model:value="uploadHeadless">
                <template #checked>开启</template>
                <template #unchecked>关闭</template>
              </NSwitch>
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="自动发布" size="small">
              <NSwitch v-model:value="autoPublish">
                <template #checked>开启</template>
                <template #unchecked>关闭</template>
              </NSwitch>
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="发布成功后保留浏览器" size="small">
              <NSwitch v-model:value="keepBrowserOpenAfterPublish" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="上传失败后保留浏览器" size="small">
              <NSwitch v-model:value="keepBrowserOpenOnFailure" />
            </NFormItem>
          </NGridItem>

          <NGridItem :span="24" :m-span="12">
            <NFormItem label="详情图上传后等待 (ms)" size="small">
              <NInputNumber v-model:value="detailUploadWaitMs" :min="0" :step="500" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="自动发布前等待 (ms)" size="small">
              <NInputNumber v-model:value="autoPublishWaitMs" :min="0" :step="500" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="关闭浏览器延迟 (ms)" size="small">
              <NInputNumber v-model:value="closeBrowserDelayMs" :min="0" :step="500" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="属性选择延迟 (ms)" size="small">
              <NInputNumber v-model:value="attributeDelayMs" :min="100" :max="5000" :step="100" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="属性快速失败阈值" size="small">
              <NInputNumber v-model:value="fastFailAttrThreshold" :min="1" :max="10" :step="1" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="页面加载等待 (ms)" size="small">
              <NInputNumber v-model:value="pageLoadWaitMs" :min="1000" :max="30000" :step="500" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="默认兜底裤型" size="small">
              <NInput v-model:value="defaultPantsTypeFallback" placeholder="例如：直筒裤" />
            </NFormItem>
          </NGridItem>

          <NGridItem :span="24">
            <NFormItem label="裤型兜底映射" size="small">
              <div class="mapping-list">
                <div v-for="(item, index) in pantsTypeMappings" :key="index" class="mapping-row">
                  <NInput v-model:value="item.key" placeholder="原裤型，例如：弯刀裤" />
                  <span class="mapping-arrow">→</span>
                  <NInput v-model:value="item.value" placeholder="兜底裤型，例如：阔腿裤" />
                  <NButton text type="error" @click="removePantsTypeMapping(index)">删除</NButton>
                </div>
                <NButton dashed @click="addPantsTypeMapping">添加映射</NButton>
              </div>
            </NFormItem>
          </NGridItem>
        </NGrid>
        <NButton type="primary" @click="saveUploadConfig" :loading="saving">保存上传配置</NButton>
      </NForm>
    </NModal>

    <NModal
      :show="isEditorVisible('limits')"
      @update:show="(value) => updateEditorVisible('limits', value)"
      preset="card"
      title="编辑数量限制"
      :bordered="false"
      :style="{ width: 'min(680px, calc(100vw - 40px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
      @close="closeEditor"
    >
      <NForm label-placement="top">
        <NGrid :cols="24" :x-gap="16" :y-gap="12">
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="主图数量限制" size="small">
              <NInputNumber v-model:value="maxMainImages" :min="1" :max="10" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="详情图数量限制" size="small">
              <NInputNumber v-model:value="maxDetailImages" :min="1" :max="20" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="上传重试次数" size="small">
              <NInputNumber v-model:value="uploadRetryTimes" :min="0" :max="10" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="商品间隔时间 (ms)" size="small">
              <NInputNumber v-model:value="uploadDelayBetweenItems" :min="1000" :step="500" class="full-width" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="Excel 测试模式" size="small">
              <NSwitch v-model:value="excelTestMode" />
            </NFormItem>
          </NGridItem>
        </NGrid>
        <NButton type="primary" @click="saveLimitConfig" :loading="saving">保存数量限制</NButton>
      </NForm>
    </NModal>
  </div>
</template>

<style scoped>
.config-panel {
  width: 100%;
}

.config-card {
  border-radius: 20px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
}

.config-card__header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}

.config-card__kicker {
  margin-bottom: 6px;
  font-size: 12px;
  color: #64748b;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.config-card__title {
  font-size: 18px;
  font-weight: 700;
  color: #0f172a;
}

.config-card__summary {
  font-size: 13px;
  line-height: 1.7;
  color: #64748b;
}

.full-width {
  width: 100%;
}

.strategy-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.nested-card {
  background: #f8fafc;
}

.strategy-item {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}

.strategy-item__title {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}

.strategy-item__desc {
  margin: 6px 0 10px;
  font-size: 13px;
  line-height: 1.6;
  color: #64748b;
}

.cookie-row {
  display: flex;
  gap: 12px;
  align-items: center;
}

.cookie-preview {
  flex: 1;
  min-height: 40px;
  display: flex;
  align-items: center;
  padding: 0 14px;
  border-radius: 14px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  color: #475569;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mapping-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 100%;
}

.mapping-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
}

.mapping-arrow {
  color: #94a3b8;
  font-weight: 700;
}

@media (max-width: 960px) {
  .config-card__header,
  .strategy-item,
  .cookie-row {
    flex-direction: column;
    align-items: stretch;
  }
}

@media (max-width: 640px) {
  .mapping-row {
    grid-template-columns: 1fr;
  }

  .mapping-arrow {
    display: none;
  }
}
</style>
