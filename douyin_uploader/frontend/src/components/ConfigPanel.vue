﻿﻿﻿﻿<script setup>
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
const doubanExtraPrompt = ref('')
const doubanRequiredKeywords = ref('')
const headless = ref(true)
const autoPublish = ref(false)
const uploadHeadless = ref(true)
const detailUploadWaitMs = ref(10000)
const autoPublishWaitMs = ref(10000)
const postPublishWaitMs = ref(10000)
const attributeDelayMs = ref(1000)
const pageLoadWaitMs = ref(5000)
const defaultPantsTypeFallback = ref('直筒裤')
const pantsTypeMappings = ref([{ key: '', value: '' }])
const keepBrowserOpenAfterPublish = ref(false)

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
  headless.value = store.config.upload?.headless !== undefined ? store.config.upload.headless : (store.config.headless ?? true)
  autoPublish.value = store.config.upload?.auto_publish !== undefined ? store.config.upload.auto_publish : (store.config.auto_publish ?? false)
  uploadHeadless.value = store.config.upload?.headless !== undefined ? store.config.upload.headless : (store.config.upload_headless ?? true)
  detailUploadWaitMs.value = store.config.upload?.detail_upload_wait_ms ?? 10000
  autoPublishWaitMs.value = store.config.upload?.auto_publish_wait_ms ?? 10000
  postPublishWaitMs.value = store.config.upload?.post_publish_wait_ms ?? 10000
  attributeDelayMs.value = store.config.upload?.attribute_delay_ms ?? 1000
  pageLoadWaitMs.value = store.config.upload?.page_load_wait_ms ?? 5000
  keepBrowserOpenAfterPublish.value = store.config.upload?.keep_browser_open_after_publish ?? false
  
  // 加载默认兜底裤型
  defaultPantsTypeFallback.value = store.config.upload?.default_pants_type_fallback ?? '直筒裤'
  
  // 加载裤型兜底映射配置（对象转数组）
  const fallbackConfig = store.config.upload?.pants_type_fallback
  if (fallbackConfig && typeof fallbackConfig === 'object' && Object.keys(fallbackConfig).length > 0) {
    pantsTypeMappings.value = Object.entries(fallbackConfig).map(([key, value]) => ({ key, value }))
  } else {
    pantsTypeMappings.value = [{ key: '', value: '' }]
  }

  try {
    const doubanConfig = await store.fetchDoubanConfig()
    doubanApiKey.value = doubanConfig.api_key || ''
    doubanModel.value = doubanConfig.model || ''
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
  const cookie = prompt('请输入抖音cookie字符串')
  if (cookie) {
    saving.value = true
    try {
      await store.updateConfig('cookies', cookie)
      cookieInput.value = cookie.substring(0, 50) + '...'
      alert('Cookie保存成功')
    } catch (e) {
      alert('保存失败: ' + e.message)
    } finally {
      saving.value = false
    }
  }
}

async function interactiveLogin() {
  if (confirm('将打开浏览器窗口，请扫码登录抖音商家后台，登录完成后程序会自动保存Cookie。是否继续？')) {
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
}

async function refreshCookie() {
  saving.value = true
  try {
    const result = await store.refreshCookie()
    if (result.success) {
      await store.fetchConfig()
      cookieInput.value = (store.config.cookies || '').substring(0, 50) + '...'
      alert('Cookie刷新成功')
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

  alert(`原价: ${originalPrice}元\n百分比: +${pct}%\n固定: +${fix}元\n最低利润: ${minP}元\n计算后: ${newPrice.toFixed(2)}元\n实际利润: ${(newPrice - originalPrice).toFixed(2)}元`)
}

async function saveDoubanConfig() {
  if (!doubanApiKey.value) {
    alert('请输入豆包API Key')
    return
  }
  if (!doubanModel.value) {
    alert('请输入模型ID')
    return
  }
  saving.value = true
  try {
    await store.updateDoubanConfig(doubanApiKey.value, doubanModel.value)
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

async function testDoubanAPI() {
  alert('测试功能将在上传时自动验证 API 是否可用')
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
    await store.updateConfig('upload.post_publish_wait_ms', parseInt(postPublishWaitMs.value))
    await store.updateConfig('upload.attribute_delay_ms', parseInt(attributeDelayMs.value))
    await store.updateConfig('upload.page_load_wait_ms', parseInt(pageLoadWaitMs.value))
    await store.updateConfig('upload.keep_browser_open_after_publish', keepBrowserOpenAfterPublish.value)
    
    // 保存裤型兜底映射配置（数组转对象）
    const fallbackObj = {}
    for (const item of pantsTypeMappings.value) {
      if (item.key.trim() && item.value.trim()) {
        fallbackObj[item.key.trim()] = item.value.trim()
      }
    }
    await store.updateConfig('upload.pants_type_fallback', fallbackObj)
    
    // 保存默认兜底裤型
    await store.updateConfig('upload.default_pants_type_fallback', defaultPantsTypeFallback.value)
    
    alert('上传配置保存成功')
  } catch (e) {
    alert('保存失败：' + e.message)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">豆包AI标题生成</h2>

      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">API Key</label>
          <input
            v-model="doubanApiKey"
            type="password"
            placeholder="请输入豆包API Key"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
          />
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">模型</label>
          <input
            v-model="doubanModel"
            type="text"
            placeholder="例如：ep-20260312161454-vzs4x"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
          />
          <p class="text-xs text-gray-500 mt-1">在火山引擎控制台 -> 模型推理 -> 创建推理接入点获取</p>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">标题必含词（逗号分隔）</label>
          <input
            v-model="doubanRequiredKeywords"
            type="text"
            placeholder="例如：男装, 春季, 新款"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
          />
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">豆包补充提示词</label>
          <input
            v-model="doubanExtraPrompt"
            type="text"
            placeholder="例如：强调宽松版型、春季新款"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
          />
        </div>

        <div class="flex items-center gap-2">
          <span class="text-sm" :class="doubanHasKey ? 'text-green-600' : 'text-gray-500'">
            {{ doubanHasKey ? '已配置' : '未配置' }}
          </span>
        </div>

        <div class="flex gap-3">
          <button
            @click="saveDoubanConfig"
            :disabled="saving"
            class="px-4 py-2 bg-purple-600 text-white rounded-lg hover:bg-purple-700 disabled:opacity-50"
          >
            {{ saving ? '保存中...' : '保存配置' }}
          </button>
          <button
            @click="testDoubanAPI"
            class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200"
          >
            测试API
          </button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">价格策略配置</h2>

      <div class="space-y-4">
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">加价百分比(%)</label>
            <input
              v-model="percentage"
              type="number"
              step="0.1"
              min="0"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            />
            <p class="text-xs text-gray-500 mt-1">如 30 表示加价30%</p>
          </div>

          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">固定金额(元)</label>
            <input
              v-model="fixed"
              type="number"
              step="0.1"
              min="0"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            />
            <p class="text-xs text-gray-500 mt-1">如 10 表示固定加10元</p>
          </div>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">最低利润(元)</label>
          <input
            v-model="minProfit"
            type="number"
            step="0.1"
            min="0"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
          />
          <p class="text-xs text-gray-500 mt-1">确保每单至少有此利润</p>
        </div>

        <div class="flex gap-3">
          <button
            @click="savePriceStrategy"
            :disabled="saving"
            class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
          >
            {{ saving ? '保存中...' : '保存策略' }}
          </button>
          <button
            @click="testPrice"
            class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200"
          >
            测试价格
          </button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">登录凭证</h2>

      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">Cookie 状态</label>
          <div class="flex items-center gap-2">
            <div class="flex-1 px-4 py-2 bg-gray-50 border border-gray-200 rounded-lg text-gray-600 text-sm truncate">
              {{ cookieInput || '未设置Cookie' }}
            </div>
            <button
              @click="refreshCookie"
              :disabled="saving"
              class="px-4 py-2 bg-blue-100 text-blue-600 rounded-lg hover:bg-blue-200 disabled:opacity-50"
            >
              刷新
            </button>
          </div>
        </div>

        <div class="flex gap-3">
          <button
            @click="saveCookie"
            class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200"
          >
            手动输入Cookie
          </button>
          <button
            @click="interactiveLogin"
            :disabled="saving"
            class="px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50"
          >
            {{ saving ? '登录中...' : '扫码登录' }}
          </button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">上传配置</h2>

      <div class="space-y-4">
        <div>
          <label class="flex items-center space-x-3">
            <input
              v-model="keepBrowserOpenAfterPublish"
              type="checkbox"
              class="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
            />
            <span class="text-sm font-medium text-gray-700">自动发布后保留浏览器（调试用）</span>
          </label>
          <p class="text-xs text-gray-500 mt-1 ml-8">勾选后发布成功不关闭浏览器，便于页面调试</p>
        </div>

        <div>
          <label class="flex items-center space-x-3">
            <input
              v-model="uploadHeadless"
              type="checkbox"
              class="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
            />
            <span class="text-sm font-medium text-gray-700">无头模式（不显示浏览器窗口）</span>
          </label>
          <p class="text-xs text-gray-500 mt-1 ml-8">勾选后后台运行，不显示浏览器界面</p>
        </div>

        <div>
          <label class="flex items-center space-x-3">
            <input
              v-model="autoPublish"
              type="checkbox"
              class="w-5 h-5 text-primary-600 rounded focus:ring-primary-500"
            />
            <span class="text-sm font-medium text-gray-700">自动发布（上传后自动点击发布）</span>
          </label>
          <p class="text-xs text-gray-500 mt-1 ml-8">勾选后自动提交发布，否则需要手动点击发布按钮</p>
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">详情图上传后等待 (ms)</label>
            <input
              v-model="detailUploadWaitMs"
              type="number"
              min="0"
              step="500"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
            <p class="text-xs text-gray-500 mt-1">等待详情图上传完成后再继续，默认 10000ms</p>
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">自动发布前等待 (ms)</label>
            <input
              v-model="autoPublishWaitMs"
              type="number"
              min="0"
              step="500"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
            <p class="text-xs text-gray-500 mt-1">自动发布模式下，提交发布前等待时间</p>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">发布成功后等待 (ms)</label>
            <input
              v-model="postPublishWaitMs"
              type="number"
              min="0"
              step="500"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
            <p class="text-xs text-gray-500 mt-1">发布成功后等待时间，默认 10000ms</p>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">属性选择延迟 (ms)</label>
            <input
              v-model="attributeDelayMs"
              type="number"
              min="100"
              max="5000"
              step="100"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
            <p class="text-xs text-gray-500 mt-1">选择商品属性之间的等待时间，默认 1000ms</p>
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">页面加载等待 (ms)</label>
            <input
              v-model="pageLoadWaitMs"
              type="number"
              min="1000"
              max="30000"
              step="500"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
            <p class="text-xs text-gray-500 mt-1">页面加载后等待网络稳定的时间，默认 5000ms</p>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">默认兜底裤型</label>
            <input
              v-model="defaultPantsTypeFallback"
              type="text"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
              placeholder="直筒裤"
            />
            <p class="text-xs text-gray-500 mt-1">未在映射中配置的裤型默认使用此值</p>
          </div>
        </div>

        <div>
          <div class="flex items-center justify-between mb-2">
            <label class="block text-sm font-medium text-gray-700">裤型兜底映射</label>
            <button @click="addPantsTypeMapping" class="text-sm text-blue-600 hover:text-blue-800">+ 添加映射</button>
          </div>
          <div class="space-y-2">
            <div v-for="(item, index) in pantsTypeMappings" :key="index" class="flex gap-2 items-center">
              <input
                v-model="item.key"
                type="text"
                placeholder="原裤型（如：弯刀裤）"
                class="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
              <span class="text-gray-500">→</span>
              <input
                v-model="item.value"
                type="text"
                placeholder="兜底裤型（如：阔腿裤）"
                class="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
              <button @click="removePantsTypeMapping(index)" class="text-red-500 hover:text-red-700 px-2">×</button>
            </div>
          </div>
          <p class="text-xs text-gray-500 mt-1">填写原裤型和对应的兜底裤型，未配置的裤型将使用默认值</p>
        </div>

        <div class="flex gap-3">
          <button
            @click="saveUploadConfig"
            :disabled="saving"
            class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
          >
            {{ saving ? '保存中...' : '保存上传配置' }}
          </button>
        </div>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">数量限制</h2>

      <div class="space-y-4">
        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">主图数量限制</label>
            <input
              :value="store.config.images?.max_main || 10"
              @change="store.updateConfig('images.max_main', parseInt($event.target.value))"
              type="number"
              min="1"
              max="10"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">详情图数量限制</label>
            <input
              :value="store.config.images?.max_detail || 20"
              @change="store.updateConfig('images.max_detail', parseInt($event.target.value))"
              type="number"
              min="1"
              max="20"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
          </div>
        </div>

        <div class="grid grid-cols-2 gap-4">
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">上传重试次数</label>
            <input
              :value="store.config.upload?.retry_times || 3"
              @change="store.updateConfig('upload.retry_times', parseInt($event.target.value))"
              type="number"
              min="1"
              max="10"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
          </div>
          <div>
            <label class="block text-sm font-medium text-gray-700 mb-2">商品间隔时间 (ms)</label>
            <input
              :value="store.config.upload?.delay_between_items || 3000"
              @change="store.updateConfig('upload.delay_between_items', parseInt($event.target.value))"
              type="number"
              min="1000"
              step="500"
              class="w-full px-4 py-2 border border-gray-300 rounded-lg"
            />
          </div>
        </div>

        <div class="flex gap-3">
          <button
            class="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg hover:bg-gray-200"
            @click="() => {}"
          >
            已自动保存
          </button>
        </div>
      </div>
    </div>
  </div>
</template>


















