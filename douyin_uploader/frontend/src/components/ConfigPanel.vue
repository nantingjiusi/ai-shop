<script setup>
import { ref, onMounted } from 'vue'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const saving = ref(false)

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

const doubanApiKey = ref('')
const doubanModel = ref('')
const doubanHasKey = ref(false)
const doubanPromptTemplate = ref('')
const doubanExtraPrompt = ref('')
const doubanRequiredKeywords = ref('')

const autoPublish = ref(false)
const uploadHeadless = ref(true)
const detailUploadWaitMs = ref(10000)
const autoPublishWaitMs = ref(10000)
const closeBrowserDelayMs = ref(10000)
const attributeDelayMs = ref(1000)
const pageLoadWaitMs = ref(5000)
const keepBrowserOpenAfterPublish = ref(false)
const keepBrowserOpenOnFailure = ref(true)
const defaultPantsTypeFallback = ref('直筒裤')
const pantsTypeMappings = ref([{ key: '', value: '' }])
const maxMainImages = ref(10)
const maxDetailImages = ref(20)
const uploadRetryTimes = ref(3)
const uploadDelayBetweenItems = ref(3000)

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

async function loadPricingStrategies() {
  pricingStrategies.value = await store.fetchPricingStrategies()
}

async function loadConfig() {
  await store.fetchConfig()
  const cfg = store.config || {}
  const upload = cfg.upload || {}

  cookiePreview.value = getCookiePreview(cfg.cookies || '')

  autoPublish.value = upload.auto_publish ?? cfg.auto_publish ?? false
  uploadHeadless.value = upload.headless ?? cfg.upload_headless ?? true
  detailUploadWaitMs.value = upload.detail_upload_wait_ms ?? 10000
  autoPublishWaitMs.value = upload.auto_publish_wait_ms ?? 10000
  closeBrowserDelayMs.value = upload.close_browser_delay_ms ?? upload.post_publish_wait_ms ?? 10000
  attributeDelayMs.value = upload.attribute_delay_ms ?? 1000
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

  doubanExtraPrompt.value = cfg.douban?.extra_prompt || ''
  doubanRequiredKeywords.value = (cfg.douban?.required_keywords || []).join(', ')
}

async function loadDoubanConfig() {
  const doubanConfig = await store.fetchDoubanConfig()
  doubanApiKey.value = doubanConfig.api_key || ''
  doubanModel.value = doubanConfig.model || ''
  doubanPromptTemplate.value = doubanConfig.prompt_template || ''
  doubanHasKey.value = doubanConfig.has_key || false
}

async function saveStrategyItem() {
  if (!strategyForm.value.name.trim()) {
    alert('请输入策略名称')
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
      alert('策略已更新')
    } else {
      await store.createPricingStrategy(payload)
      alert('策略已创建')
    }
    await loadPricingStrategies()
    resetStrategyForm()
  } catch (e) {
    alert(`保存策略失败: ${e.message}`)
  } finally {
    saving.value = false
  }
}

async function removeStrategy(item) {
  if (!confirm(`确定删除策略“${item.name}”吗？`)) return
  saving.value = true
  try {
    await store.deletePricingStrategy(item.id)
    await loadPricingStrategies()
    if (editingStrategyId.value === item.id) {
      resetStrategyForm()
    }
    alert('策略已删除')
  } catch (e) {
    alert(`删除策略失败: ${e.message}`)
  } finally {
    saving.value = false
  }
}

async function saveCookie() {
  const cookie = prompt('请输入抖音 Cookie 字符串')
  if (!cookie) return

  saving.value = true
  try {
    await store.updateConfig('cookies', cookie)
    cookiePreview.value = getCookiePreview(cookie)
    alert('Cookie 保存成功')
  } catch (e) {
    alert(`保存 Cookie 失败: ${e.message}`)
  } finally {
    saving.value = false
  }
}

async function interactiveLogin() {
  if (!confirm('将打开浏览器窗口，请扫码登录抖音商家后台。登录完成后系统会自动保存 Cookie，是否继续？')) return

  saving.value = true
  try {
    const result = await store.login('', true)
    if (result.success) {
      await loadConfig()
      alert('登录成功')
    } else {
      alert('登录失败或超时')
    }
  } catch (e) {
    alert(`登录失败: ${e.message}`)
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
      alert('Cookie 刷新成功')
    } else {
      alert('Cookie 刷新失败')
    }
  } catch (e) {
    alert(`刷新失败: ${e.message}`)
  } finally {
    saving.value = false
  }
}

async function saveDoubanConfig() {
  if (!doubanApiKey.value) {
    alert('请输入豆包 API Key')
    return
  }
  if (!doubanModel.value) {
    alert('请输入模型 ID')
    return
  }

  saving.value = true
  try {
    await store.updateDoubanConfig({
      api_key: doubanApiKey.value,
      model: doubanModel.value,
      prompt_template: doubanPromptTemplate.value || ''
    })
    await store.updateConfig('douban.extra_prompt', doubanExtraPrompt.value || '')
    const keywords = (doubanRequiredKeywords.value || '')
      .split(/[，,\s]+/)
      .map((item) => item.trim())
      .filter(Boolean)
    await store.updateConfig('douban.required_keywords', keywords)
    await loadDoubanConfig()
    alert('豆包配置保存成功')
  } catch (e) {
    alert(`保存豆包配置失败: ${e.message}`)
  } finally {
    saving.value = false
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
    alert('上传配置保存成功')
  } catch (e) {
    alert(`保存上传配置失败: ${e.message}`)
  } finally {
    saving.value = false
  }
}

async function saveLimitConfig() {
  saving.value = true
  try {
    await store.updateConfig('images.max_main', parseInt(maxMainImages.value, 10))
    await store.updateConfig('images.max_detail', parseInt(maxDetailImages.value, 10))
    await store.updateConfig('upload.retry_times', parseInt(uploadRetryTimes.value, 10))
    await store.updateConfig('upload.delay_between_items', parseInt(uploadDelayBetweenItems.value, 10))
    await loadConfig()
    alert('数量限制保存成功')
  } catch (e) {
    alert(`数量限制保存失败: ${e.message}`)
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await Promise.all([
    loadConfig(),
    loadPricingStrategies(),
    loadDoubanConfig()
  ])
})
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">定价策略管理</h2>
      <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div class="space-y-3">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">策略名称</label>
            <input v-model="strategyForm.name" type="text" class="w-full px-4 py-2 border border-gray-300 rounded-lg" placeholder="例如：春装加价方案" />
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-2">加价百分比 (%)</label>
              <input v-model="strategyForm.percentage" type="number" step="0.1" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
            </div>
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-2">固定加价 (元)</label>
              <input v-model="strategyForm.fixed_fee" type="number" step="0.1" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
            </div>
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">最低利润 (元)</label>
            <input v-model="strategyForm.min_profit" type="number" step="0.1" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <label class="inline-flex items-center gap-2 text-sm text-gray-700">
            <input v-model="strategyForm.enabled" type="checkbox" />
            启用此策略
          </label>
          <div class="flex gap-3">
            <button @click="saveStrategyItem" :disabled="saving" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50">
              {{ editingStrategyId ? '更新策略' : '新增策略' }}
            </button>
            <button @click="resetStrategyForm" class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200">
              清空表单
            </button>
          </div>
        </div>

        <div class="space-y-3">
          <div
            v-for="item in pricingStrategies"
            :key="item.id"
            class="rounded-lg border border-gray-200 p-4"
          >
            <div class="flex items-start justify-between gap-3">
              <div>
                <div class="font-medium text-gray-800">{{ item.name }}</div>
                <div class="text-sm text-gray-500 mt-1">
                  加价 {{ item.percentage }}%，固定 {{ item.fixed_fee }} 元，最低利润 {{ item.min_profit }} 元
                </div>
                <div class="text-xs mt-2" :class="item.enabled ? 'text-green-600' : 'text-gray-400'">
                  {{ item.enabled ? '已启用' : '已停用' }}
                </div>
              </div>
              <div class="flex gap-2">
                <button @click="editStrategy(item)" class="px-3 py-1.5 text-sm bg-blue-100 text-blue-700 rounded-lg hover:bg-blue-200">编辑</button>
                <button @click="removeStrategy(item)" class="px-3 py-1.5 text-sm bg-red-100 text-red-700 rounded-lg hover:bg-red-200">删除</button>
              </div>
            </div>
          </div>
          <div v-if="!pricingStrategies.length" class="text-sm text-gray-400">暂无定价策略，请先新增。</div>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">豆包 AI 标题生成</h2>
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">API Key</label>
          <input v-model="doubanApiKey" type="password" placeholder="请输入豆包 API Key" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">模型 ID</label>
          <input v-model="doubanModel" type="text" placeholder="例如：ep-20260312161454-vzs4x" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">全局提示词模板</label>
          <textarea v-model="doubanPromptTemplate" class="w-full min-h-[180px] px-4 py-2 border border-gray-300 rounded-lg" placeholder="支持占位符：{product_types}、{source_text}、{price}、{sizes}、{shop_prompt}" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">标题必含词（逗号分隔）</label>
          <input v-model="doubanRequiredKeywords" type="text" placeholder="例如：男装，春季，新款" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">补充提示词</label>
          <input v-model="doubanExtraPrompt" type="text" placeholder="例如：强调宽松版型、春季新款" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div class="text-sm" :class="doubanHasKey ? 'text-green-600' : 'text-gray-500'">
          {{ doubanHasKey ? '已配置' : '未配置' }}
        </div>
        <button @click="saveDoubanConfig" :disabled="saving" class="px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50">
          {{ saving ? '保存中...' : '保存豆包配置' }}
        </button>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">登录凭证</h2>
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">Cookie 状态</label>
          <div class="flex items-center gap-2">
            <div class="flex-1 px-4 py-2 bg-gray-50 border border-gray-200 rounded-lg text-gray-600 text-sm truncate">
              {{ cookiePreview || '未设置 Cookie' }}
            </div>
            <button @click="refreshCookie" :disabled="saving" class="px-4 py-2 bg-blue-100 text-blue-600 rounded-lg hover:bg-blue-200 disabled:opacity-50">
              刷新
            </button>
          </div>
        </div>
        <div class="flex gap-3">
          <button @click="saveCookie" class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200">手动输入 Cookie</button>
          <button @click="interactiveLogin" :disabled="saving" class="px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50">
            {{ saving ? '登录中...' : '扫码登录' }}
          </button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">上传配置</h2>
      <div class="space-y-4">
        <label class="flex items-center space-x-3">
          <input v-model="uploadHeadless" type="checkbox" class="w-5 h-5 text-primary-600 rounded" />
          <span class="text-sm font-medium text-gray-700">无头模式（不显示浏览器窗口）</span>
        </label>
        <label class="flex items-center space-x-3">
          <input v-model="autoPublish" type="checkbox" class="w-5 h-5 text-primary-600 rounded" />
          <span class="text-sm font-medium text-gray-700">自动发布</span>
        </label>
        <label class="flex items-center space-x-3">
          <input v-model="keepBrowserOpenAfterPublish" type="checkbox" class="w-5 h-5 text-primary-600 rounded" />
          <span class="text-sm font-medium text-gray-700">发布成功后保留浏览器</span>
        </label>
        <label class="flex items-center space-x-3">
          <input v-model="keepBrowserOpenOnFailure" type="checkbox" class="w-5 h-5 text-primary-600 rounded" />
          <span class="text-sm font-medium text-gray-700">上传失败后保留浏览器</span>
        </label>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">详情图上传后等待 (ms)</label>
            <input v-model="detailUploadWaitMs" type="number" min="0" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">自动发布前等待 (ms)</label>
            <input v-model="autoPublishWaitMs" type="number" min="0" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">关闭浏览器延迟 (ms)</label>
            <input v-model="closeBrowserDelayMs" type="number" min="0" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">属性选择延迟 (ms)</label>
            <input v-model="attributeDelayMs" type="number" min="100" max="5000" step="100" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">页面加载等待 (ms)</label>
            <input v-model="pageLoadWaitMs" type="number" min="1000" max="30000" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">默认兜底裤型</label>
            <input v-model="defaultPantsTypeFallback" type="text" class="w-full px-4 py-2 border border-gray-300 rounded-lg" placeholder="例如：直筒裤" />
          </div>
        </div>

        <div>
          <div class="flex items-center justify-between mb-2">
            <label class="block text-sm font-medium text-gray-700">裤型兜底映射</label>
            <button @click="addPantsTypeMapping" class="text-sm text-blue-600 hover:text-blue-800">+ 添加映射</button>
          </div>
          <div class="space-y-2">
            <div v-for="(item, index) in pantsTypeMappings" :key="index" class="flex gap-2 items-center">
              <input v-model="item.key" type="text" placeholder="原裤型，例如：弯刀裤" class="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm" />
              <span class="text-gray-400">→</span>
              <input v-model="item.value" type="text" placeholder="兜底裤型，例如：阔腿裤" class="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm" />
              <button @click="removePantsTypeMapping(index)" class="text-red-500 hover:text-red-700 px-2">删</button>
            </div>
          </div>
        </div>

        <button @click="saveUploadConfig" :disabled="saving" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50">
          {{ saving ? '保存中...' : '保存上传配置' }}
        </button>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">数量限制</h2>
      <div class="space-y-4">
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">主图数量限制</label>
            <input v-model="maxMainImages" type="number" min="1" max="10" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">详情图数量限制</label>
            <input v-model="maxDetailImages" type="number" min="1" max="20" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">上传重试次数</label>
            <input v-model="uploadRetryTimes" type="number" min="1" max="10" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">商品间隔时间 (ms)</label>
            <input v-model="uploadDelayBetweenItems" type="number" min="1000" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <button @click="saveLimitConfig" :disabled="saving" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50">
          {{ saving ? '保存中...' : '保存数量限制' }}
        </button>
      </div>
    </div>
  </div>
</template>
