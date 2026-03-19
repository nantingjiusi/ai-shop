<script setup>
import { ref, onMounted } from 'vue'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const percentage = ref(30)
const fixed = ref(0)
const minProfit = ref(5)
const cookieInput = ref('')
const saving = ref(false)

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

const t = {
  doubanTitle: '豆包 AI 标题生成',
  apiKey: 'API Key',
  modelId: '模型 ID',
  modelPlaceholder: '例如：ep-20260312161454-vzs4x',
  requiredKeywords: '标题必含词（逗号分隔）',
  requiredKeywordsPlaceholder: '例如：男装，春季，新款',
  extraPrompt: '补充提示词',
  extraPromptPlaceholder: '例如：强调宽松版型、春季新款',
  promptTemplate: '全局提示词模板',
  promptTemplatePlaceholder: '支持占位符：{product_types}、{source_text}、{price}、{sizes}、{shop_prompt}',
  configured: '已配置',
  notConfigured: '未配置',
  saveConfig: '保存配置',
  saveUploading: '保存中...',
  testHint: '测试说明',
  priceTitle: '价格策略配置',
  percentage: '加价百分比 (%)',
  fixed: '固定加价 (元)',
  minProfit: '最低利润 (元)',
  saveStrategy: '保存策略',
  testPrice: '测试价格',
  loginTitle: '登录凭证',
  cookieStatus: 'Cookie 状态',
  cookieUnset: '未设置 Cookie',
  refresh: '刷新',
  manualCookie: '手动输入 Cookie',
  scanLogin: '扫码登录',
  loginLoading: '登录中...',
  uploadTitle: '上传配置',
  uploadHeadless: '无头模式（不显示浏览器窗口）',
  autoPublish: '自动发布',
  keepSuccess: '成功后保留浏览器',
  keepFailure: '失败后保留浏览器',
  keepSuccessHint: '勾选后，自动发布成功后不自动关闭浏览器。',
  keepFailureHint: '建议开启，失败时可以直接看页面现场。',
  detailWait: '详情图上传后等待 (ms)',
  autoPublishWait: '自动发布前等待 (ms)',
  closeDelay: '关闭浏览器延迟 (ms)',
  closeDelayHint: '成功且未勾选“成功后保留浏览器”时，按此时间延迟关闭。',
  attributeDelay: '属性选择延迟 (ms)',
  pageLoadWait: '页面加载等待 (ms)',
  defaultPants: '默认兜底裤型',
  fallbackMap: '裤型兜底映射',
  addMap: '+ 添加映射',
  sourcePants: '原裤型，例如：弯刀裤',
  targetPants: '兜底裤型，例如：阔腿裤',
  remove: '删',
  saveUpload: '保存上传配置',
  limitsTitle: '数量限制',
  maxMain: '主图数量限制',
  maxDetail: '详情图数量限制',
  retryTimes: '上传重试次数',
  delayBetween: '商品间隔时间 (ms)'
}

onMounted(async () => {
  await store.fetchConfig()

  if (store.priceStrategy) {
    percentage.value = store.priceStrategy.percentage || 0
    fixed.value = store.priceStrategy.fixed || 0
    minProfit.value = store.priceStrategy.min_profit || 0
  }

  if (store.config.cookies) {
    cookieInput.value = store.config.cookies.substring(0, 50) + '...'
  }

  autoPublish.value = store.config.upload?.auto_publish !== undefined
    ? store.config.upload.auto_publish
    : (store.config.auto_publish ?? false)

  uploadHeadless.value = store.config.upload?.headless !== undefined
    ? store.config.upload.headless
    : (store.config.upload_headless ?? true)

  detailUploadWaitMs.value = store.config.upload?.detail_upload_wait_ms ?? 10000
  autoPublishWaitMs.value = store.config.upload?.auto_publish_wait_ms ?? 10000
  closeBrowserDelayMs.value = store.config.upload?.close_browser_delay_ms ?? (store.config.upload?.post_publish_wait_ms ?? 10000)
  attributeDelayMs.value = store.config.upload?.attribute_delay_ms ?? 1000
  pageLoadWaitMs.value = store.config.upload?.page_load_wait_ms ?? 5000
  keepBrowserOpenAfterPublish.value = store.config.upload?.keep_browser_open_after_publish ?? false
  keepBrowserOpenOnFailure.value = store.config.upload?.keep_browser_open_on_failure ?? true
  defaultPantsTypeFallback.value = store.config.upload?.default_pants_type_fallback ?? t.defaultPants.replace('??????', '')

  const fallbackConfig = store.config.upload?.pants_type_fallback
  if (fallbackConfig && typeof fallbackConfig === 'object' && Object.keys(fallbackConfig).length > 0) {
    pantsTypeMappings.value = Object.entries(fallbackConfig).map(([key, value]) => ({ key, value }))
  } else {
    pantsTypeMappings.value = [{ key: '', value: '' }]
  }

  try {
    const doubanConfig = await store.fetchDoubanConfig()
    doubanApiKey.value = doubanConfig.api_key === '*****' ? '' : (doubanConfig.api_key || '')
    doubanModel.value = doubanConfig.model || ''
    doubanPromptTemplate.value = doubanConfig.prompt_template || ''
    doubanHasKey.value = doubanConfig.has_key || false
  } catch (e) {
    console.error('获取豆包配置失败:', e)
  }

  doubanExtraPrompt.value = store.config.douban?.extra_prompt || ''
  doubanRequiredKeywords.value = (store.config.douban?.required_keywords || []).join(', ')
})

async function savePriceStrategy() {
  saving.value = true
  try {
    await store.updatePriceStrategy({
      percentage: parseFloat(percentage.value),
      fixed: parseFloat(fixed.value),
      min_profit: parseFloat(minProfit.value)
    })
    alert('价格策略保存成功')
  } catch (e) {
    alert('保存失败: ' + e.message)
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
    cookieInput.value = cookie.substring(0, 50) + '...'
    alert('Cookie 保存成功')
  } catch (e) {
    alert('保存失败: ' + e.message)
  } finally {
    saving.value = false
  }
}

async function interactiveLogin() {
  if (!confirm('将打开浏览器窗口，请扫码登录抖音商家后台。登录完成后程序会自动保存 Cookie，是否继续？')) return

  saving.value = true
  try {
    const success = await store.login('', true)
    if (success) {
      await store.fetchConfig()
      cookieInput.value = (store.config.cookies || '').substring(0, 50) + '...'
      alert('登录成功')
    } else {
      alert('登录失败或超时')
    }
  } catch (e) {
    alert('登录错误: ' + e.message)
  } finally {
    saving.value = false
  }
}

async function refreshCookie() {
  saving.value = true
  try {
    const result = await store.refreshCookie()
    if (result.success) {
      await store.fetchConfig()
      cookieInput.value = (store.config.cookies || '').substring(0, 50) + '...'
      alert('Cookie 刷新成功')
    }
  } catch (e) {
    alert('刷新失败: ' + e.message)
  } finally {
    saving.value = false
  }
}

function testPrice() {
  const originalPrice = 46
  const pct = parseFloat(percentage.value) || 0
  const fix = parseFloat(fixed.value) || 0
  const minP = parseFloat(minProfit.value) || 0

  let newPrice = originalPrice * (1 + pct / 100) + fix
  if (minP > 0 && newPrice - originalPrice < minP) {
    newPrice = originalPrice + minP
  }

  alert(`原价: ${originalPrice}元
百分比: +${pct}%
固定加价: +${fix}元
最低利润: ${minP}元
计算后: ${newPrice.toFixed(2)}元
实际利润: ${(newPrice - originalPrice).toFixed(2)}元`)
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
      .map(s => s.trim())
      .filter(Boolean)
    await store.updateConfig('douban.required_keywords', keywords)
    doubanHasKey.value = true
    alert('豆包配置保存成功')
  } catch (e) {
    alert('保存失败: ' + e.message)
  } finally {
    saving.value = false
  }
}

function testDoubanAPI() {
  alert('测试会在实际上传时自动验证接口是否可用')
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
    await store.updateConfig('upload.detail_upload_wait_ms', parseInt(detailUploadWaitMs.value))
    await store.updateConfig('upload.auto_publish_wait_ms', parseInt(autoPublishWaitMs.value))
    await store.updateConfig('upload.close_browser_delay_ms', parseInt(closeBrowserDelayMs.value))
    await store.updateConfig('upload.post_publish_wait_ms', parseInt(closeBrowserDelayMs.value))
    await store.updateConfig('upload.attribute_delay_ms', parseInt(attributeDelayMs.value))
    await store.updateConfig('upload.page_load_wait_ms', parseInt(pageLoadWaitMs.value))
    await store.updateConfig('upload.keep_browser_open_after_publish', keepBrowserOpenAfterPublish.value)
    await store.updateConfig('upload.keep_browser_open_on_failure', keepBrowserOpenOnFailure.value)

    const fallbackObj = {}
    for (const item of pantsTypeMappings.value) {
      if (item.key.trim() && item.value.trim()) {
        fallbackObj[item.key.trim()] = item.value.trim()
      }
    }
    await store.updateConfig('upload.pants_type_fallback', fallbackObj)
    await store.updateConfig('upload.default_pants_type_fallback', defaultPantsTypeFallback.value)

    alert('上传配置保存成功')
  } catch (e) {
    alert('保存失败: ' + e.message)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">{{ t.doubanTitle }}</h2>
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.apiKey }}</label>
          <input v-model="doubanApiKey" type="password" :placeholder="t.apiKey" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.modelId }}</label>
          <input v-model="doubanModel" type="text" :placeholder="t.modelPlaceholder" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.promptTemplate }}</label>
          <textarea v-model="doubanPromptTemplate" :placeholder="t.promptTemplatePlaceholder" class="w-full min-h-[180px] px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.requiredKeywords }}</label>
          <input v-model="doubanRequiredKeywords" type="text" :placeholder="t.requiredKeywordsPlaceholder" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.extraPrompt }}</label>
          <input v-model="doubanExtraPrompt" type="text" :placeholder="t.extraPromptPlaceholder" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div class="text-sm" :class="doubanHasKey ? 'text-green-600' : 'text-gray-500'">{{ doubanHasKey ? t.configured : t.notConfigured }}</div>
        <div class="flex gap-3">
          <button @click="saveDoubanConfig" :disabled="saving" class="px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50">{{ saving ? t.saveUploading : t.saveConfig }}</button>
          <button @click="testDoubanAPI" class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200">{{ t.testHint }}</button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">{{ t.priceTitle }}</h2>
      <div class="space-y-4">
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.percentage }}</label>
            <input v-model="percentage" type="number" step="0.1" min="0" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.fixed }}</label>
            <input v-model="fixed" type="number" step="0.1" min="0" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.minProfit }}</label>
          <input v-model="minProfit" type="number" step="0.1" min="0" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
        </div>
        <div class="flex gap-3">
          <button @click="savePriceStrategy" :disabled="saving" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50">{{ saving ? t.saveUploading : t.saveStrategy }}</button>
          <button @click="testPrice" class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200">{{ t.testPrice }}</button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">{{ t.loginTitle }}</h2>
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.cookieStatus }}</label>
          <div class="flex items-center gap-2">
            <div class="flex-1 px-4 py-2 bg-gray-50 border border-gray-200 rounded-lg text-gray-600 text-sm truncate">{{ cookieInput || t.cookieUnset }}</div>
            <button @click="refreshCookie" :disabled="saving" class="px-4 py-2 bg-blue-100 text-blue-600 rounded-lg hover:bg-blue-200 disabled:opacity-50">{{ t.refresh }}</button>
          </div>
        </div>
        <div class="flex gap-3">
          <button @click="saveCookie" class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200">{{ t.manualCookie }}</button>
          <button @click="interactiveLogin" :disabled="saving" class="px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50">{{ saving ? t.loginLoading : t.scanLogin }}</button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">{{ t.uploadTitle }}</h2>
      <div class="space-y-4">
        <label class="flex items-center space-x-3"><input v-model="uploadHeadless" type="checkbox" class="w-5 h-5 text-primary-600 rounded" /><span class="text-sm font-medium text-gray-700">{{ t.uploadHeadless }}</span></label>
        <label class="flex items-center space-x-3"><input v-model="autoPublish" type="checkbox" class="w-5 h-5 text-primary-600 rounded" /><span class="text-sm font-medium text-gray-700">{{ t.autoPublish }}</span></label>
        <div>
          <label class="flex items-center space-x-3"><input v-model="keepBrowserOpenAfterPublish" type="checkbox" class="w-5 h-5 text-primary-600 rounded" /><span class="text-sm font-medium text-gray-700">{{ t.keepSuccess }}</span></label>
          <p class="text-xs text-gray-500 mt-1 ml-8">{{ t.keepSuccessHint }}</p>
        </div>
        <div>
          <label class="flex items-center space-x-3"><input v-model="keepBrowserOpenOnFailure" type="checkbox" class="w-5 h-5 text-primary-600 rounded" /><span class="text-sm font-medium text-gray-700">{{ t.keepFailure }}</span></label>
          <p class="text-xs text-gray-500 mt-1 ml-8">{{ t.keepFailureHint }}</p>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.detailWait }}</label>
            <input v-model="detailUploadWaitMs" type="number" min="0" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.autoPublishWait }}</label>
            <input v-model="autoPublishWaitMs" type="number" min="0" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.closeDelay }}</label>
            <input v-model="closeBrowserDelayMs" type="number" min="0" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
            <p class="text-xs text-gray-500 mt-1">{{ t.closeDelayHint }}</p>
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.attributeDelay }}</label>
            <input v-model="attributeDelayMs" type="number" min="100" max="5000" step="100" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.pageLoadWait }}</label>
            <input v-model="pageLoadWaitMs" type="number" min="1000" max="30000" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.defaultPants }}</label>
            <input v-model="defaultPantsTypeFallback" type="text" :placeholder="defaultPantsTypeFallback" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <div>
          <div class="flex items-center justify-between mb-2">
            <label class="block text-sm font-medium text-gray-700">{{ t.fallbackMap }}</label>
            <button @click="addPantsTypeMapping" class="text-sm text-blue-600 hover:text-blue-800">{{ t.addMap }}</button>
          </div>
          <div class="space-y-2">
            <div v-for="(item, index) in pantsTypeMappings" :key="index" class="flex gap-2 items-center">
              <input v-model="item.key" type="text" :placeholder="t.sourcePants" class="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm" />
              <span class="text-gray-500">?</span>
              <input v-model="item.value" type="text" :placeholder="t.targetPants" class="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm" />
              <button @click="removePantsTypeMapping(index)" class="text-red-500 hover:text-red-700 px-2">{{ t.remove }}</button>
            </div>
          </div>
        </div>
        <div class="flex gap-3">
          <button @click="saveUploadConfig" :disabled="saving" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50">{{ saving ? t.saveUploading : t.saveUpload }}</button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">{{ t.limitsTitle }}</h2>
      <div class="space-y-4">
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.maxMain }}</label>
            <input :value="store.config.images?.max_main || 10" @change="store.updateConfig('images.max_main', parseInt($event.target.value))" type="number" min="1" max="10" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.maxDetail }}</label>
            <input :value="store.config.images?.max_detail || 20" @change="store.updateConfig('images.max_detail', parseInt($event.target.value))" type="number" min="1" max="20" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.retryTimes }}</label>
            <input :value="store.config.upload?.retry_times || 3" @change="store.updateConfig('upload.retry_times', parseInt($event.target.value))" type="number" min="1" max="10" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">{{ t.delayBetween }}</label>
            <input :value="store.config.upload?.delay_between_items || 3000" @change="store.updateConfig('upload.delay_between_items', parseInt($event.target.value))" type="number" min="1000" step="500" class="w-full px-4 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
