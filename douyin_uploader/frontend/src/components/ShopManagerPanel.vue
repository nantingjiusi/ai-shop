<script setup>
import { ref, onMounted } from 'vue'
import { useAppStore } from '../stores/app'
import { createDiscreteApi } from 'naive-ui'

const store = useAppStore()
const { message } = createDiscreteApi(['message'])

const shops = ref({})
const form = ref({
  shop_id: '',
  shop_name: '',
  extra_prompt: '',
  title_prompt: '',
  require_menswear: false,
  required_keywords_text: '',
  attributes: [],
  remove_attribute_keys_text: '',
  attribute_key_mappings: [],
  title_source_configs: [],
  title_source_test_json_path: ''
})
const testingTitleSource = ref(false)
const titleSourceTestResult = ref(null)

const defaultTitleSourceConfigs = () => ([
  { id: 'title', label: '标题', enabled: true, path: 'title' },
  { id: 'main_text', label: '主图文字', enabled: true, path: 'images.main[].text_cn' },
  { id: 'detail_text', label: '详情图文字', enabled: false, path: 'images.detail[].text_cn' },
  { id: 'attributes', label: '属性', enabled: true, path: 'dom.attributes[]' }
])

function parseKeywords(text) {
  return (text || '')
    .split(/[，,\s]+/)
    .map(t => t.trim())
    .filter(Boolean)
}

function formatKeywords(list) {
  return (list || []).join(', ')
}

function addAttrRow() {
  form.value.attributes.push({ key: '', value: '' })
}

function removeAttrRow(index) {
  form.value.attributes.splice(index, 1)
}

function addMappingRow() {
  form.value.attribute_key_mappings.push({ source_key: '', target_key: '' })
}

function removeMappingRow(index) {
  form.value.attribute_key_mappings.splice(index, 1)
}

function cleanAttributes(attrs) {
  return (attrs || []).filter(a => a.key && a.value)
}

function cleanMappings(mappings) {
  return (mappings || []).filter(row => row.source_key && row.target_key)
}

function normalizeTitleSourceConfigs(configs) {
  const current = Array.isArray(configs) ? configs : []
  const incomingMap = Object.fromEntries(current.map(item => [item.id, item]))
  return defaultTitleSourceConfigs().map(item => ({
    ...item,
    enabled: incomingMap[item.id]?.enabled ?? item.enabled,
    path: incomingMap[item.id]?.path || item.path
  }))
}

async function loadShops() {
  try {
    shops.value = await store.fetchShops()
  } catch (e) {
    message.error('加载失败: ' + e.message)
  }
}

function selectShop(name) {
  const p = shops.value[name]
  if (!p) return
  form.value.shop_id = p.shop_id || ''
  form.value.shop_name = p.shop_name || name
  form.value.extra_prompt = p.extra_prompt || ''
  form.value.title_prompt = p.title_prompt || p.extra_prompt || ''
  form.value.require_menswear = !!p.require_menswear
  form.value.required_keywords_text = formatKeywords(p.required_keywords || [])
  form.value.attributes = Array.isArray(p.attributes) ? p.attributes.map(a => ({ key: a.key || '', value: a.value || '' })) : []
  form.value.remove_attribute_keys_text = formatKeywords(p.remove_attribute_keys || [])
  form.value.attribute_key_mappings = Array.isArray(p.attribute_key_mappings) ? p.attribute_key_mappings.map(row => ({ source_key: row.source_key || '', target_key: row.target_key || '' })) : []
  form.value.title_source_configs = normalizeTitleSourceConfigs(p.title_source_configs)
  titleSourceTestResult.value = null
}

function resetForm() {
  form.value = { shop_id: '', shop_name: '', extra_prompt: '', title_prompt: '', require_menswear: false, required_keywords_text: '', attributes: [], remove_attribute_keys_text: '', attribute_key_mappings: [], title_source_configs: defaultTitleSourceConfigs(), title_source_test_json_path: '' }
  titleSourceTestResult.value = null
}

async function saveShop() {
  if (!form.value.shop_name.trim()) {
    message.warning('请填写店铺名称')
    return
  }
  try {
    const attrs = cleanAttributes(form.value.attributes)
    const mappings = cleanMappings(form.value.attribute_key_mappings)
    shops.value = await store.upsertShop({
      shop_id: form.value.shop_id || undefined,
      shop_name: form.value.shop_name.trim(),
      extra_prompt: form.value.extra_prompt || '',
      title_prompt: form.value.title_prompt || '',
      require_menswear: !!form.value.require_menswear,
      required_keywords: parseKeywords(form.value.required_keywords_text),
      attributes: attrs,
      remove_attribute_keys: parseKeywords(form.value.remove_attribute_keys_text),
      attribute_key_mappings: mappings,
      title_source_configs: normalizeTitleSourceConfigs(form.value.title_source_configs)
    })
    message.success('已保存')
    resetForm()
  } catch (e) {
    message.error('保存失败: ' + e.message)
  }
}

async function removeShop(name) {
  if (!confirm(`确定删除店铺配置：${name}？`)) return
  try {
    shops.value = await store.deleteShop(name)
    message.success('已删除')
  } catch (e) {
    message.error('删除失败: ' + e.message)
  }
}

async function chooseTitleSourceJson() {
  try {
    const filePath = await store.selectInfoJson()
    if (filePath) {
      form.value.title_source_test_json_path = filePath
    }
  } catch (e) {
    message.error('选择 info.json 失败: ' + e.message)
  }
}

async function testTitleSource() {
  if (!form.value.title_source_test_json_path.trim()) {
    message.warning('请先选择一个 info.json')
    return
  }

  testingTitleSource.value = true
  try {
    titleSourceTestResult.value = await store.testTitleSourceExtraction(
      form.value.title_source_test_json_path.trim(),
      normalizeTitleSourceConfigs(form.value.title_source_configs)
    )
    message.success('标题来源提取测试完成')
  } catch (e) {
    message.error('测试提取失败: ' + e.message)
  } finally {
    testingTitleSource.value = false
  }
}

onMounted(() => {
  resetForm()
  loadShops()
})
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">商家管理</h2>

      <div class="grid grid-cols-2 gap-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">店铺名称（shop_name）</label>
          <input
            v-model="form.shop_name"
            type="text"
            placeholder="例如：某某旗舰店"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
          />
        </div>
        <div class="flex items-center mt-6">
          <label class="flex items-center space-x-2 cursor-pointer">
            <input v-model="form.require_menswear" type="checkbox" class="w-4 h-4 text-primary-600 rounded focus:ring-primary-500" />
            <span class="text-sm text-gray-700">标题强制包含“男装”</span>
          </label>
        </div>
      </div>

      <div class="mt-4">
        <label class="block text-sm font-medium text-gray-700 mb-2">标题必含词（逗号分隔，可多词）</label>
        <input
          v-model="form.required_keywords_text"
          type="text"
          placeholder="例如：男装, 春季, 新款"
          class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
        />
      </div>

      <div class="mt-4">
        <label class="block text-sm font-medium text-gray-700 mb-2">豆包补充提示词</label>
        <input
          v-model="form.extra_prompt"
          type="text"
          placeholder="例如：强调宽松版型、春季新款"
          class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
        />
      </div>

      <div class="mt-4">
        <label class="block text-sm font-medium text-gray-700 mb-2">商家标题提示词</label>
        <textarea
          v-model="form.title_prompt"
          rows="4"
          placeholder="例如：更强调版型修饰、垂感面料、适合通勤男装风格"
          class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
        />
      </div>

      <div class="mt-4">
        <div class="flex items-center justify-between mb-2">
          <label class="block text-sm font-medium text-gray-700">标题文字来源</label>
          <div class="text-xs text-gray-500">支持点号层级和数组展开，例如：images.main[].text_cn</div>
        </div>
        <div class="space-y-2">
          <div v-for="(row, idx) in form.title_source_configs" :key="row.id || idx" class="grid grid-cols-6 gap-2 items-center">
            <label class="col-span-2 flex items-center space-x-2 text-sm text-gray-700">
              <input v-model="row.enabled" type="checkbox" class="w-4 h-4 text-primary-600 rounded focus:ring-primary-500" />
              <span>{{ row.label }}</span>
            </label>
            <input
              v-model="row.path"
              type="text"
              placeholder="直接填写 JSON key 路径"
              class="col-span-4 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            />
          </div>
        </div>
        <div class="text-xs text-gray-500 mt-1">内置建议：标题用 `title`，主图文字用 `images.main[].text_cn`，详情图文字用 `images.detail[].text_cn`，属性用 `dom.attributes[]`。如果是数组，就在字段名后面加 `[]`。</div>
      </div>

      <div class="mt-4 border border-dashed border-gray-300 rounded-lg p-4 bg-gray-50">
        <div class="flex items-center justify-between mb-2">
          <label class="block text-sm font-medium text-gray-700">标题来源路径测试</label>
          <button @click="testTitleSource" :disabled="testingTitleSource" class="px-3 py-1 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 disabled:opacity-50">
            {{ testingTitleSource ? '测试中...' : '测试提取' }}
          </button>
        </div>
        <div class="flex gap-2">
          <input
            v-model="form.title_source_test_json_path"
            type="text"
            placeholder="选择一个 info.json 看每条路径能提取到什么"
            class="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
          />
          <button @click="chooseTitleSourceJson" class="px-3 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 text-sm">选择文件</button>
        </div>
        <div class="text-xs text-gray-500 mt-2">这里不会依赖你先保存商家配置，直接按当前表单里的路径现场测试。</div>

        <div v-if="titleSourceTestResult" class="mt-4 space-y-3">
          <div class="text-sm text-gray-600">测试文件：{{ titleSourceTestResult.json_path }}</div>
          <div class="space-y-2">
            <div v-for="item in titleSourceTestResult.items" :key="item.id" class="bg-white border rounded-lg p-3">
              <div class="flex items-center justify-between">
                <div class="text-sm font-medium text-gray-800">{{ item.label }}</div>
                <div class="text-xs" :class="item.enabled ? 'text-green-600' : 'text-gray-400'">
                  {{ item.enabled ? `已启用，提取 ${item.count} 条` : '未启用' }}
                </div>
              </div>
              <div class="text-xs text-gray-500 mt-1">路径：{{ item.path || '-' }}</div>
              <div v-if="item.values && item.values.length" class="mt-2 bg-gray-50 rounded p-2 text-xs text-gray-700 space-y-1">
                <div v-for="(value, idx) in item.values" :key="`${item.id}-${idx}`">{{ value }}</div>
              </div>
              <div v-else class="mt-2 text-xs text-gray-400">没有提取到内容</div>
            </div>
          </div>

          <div class="bg-white border rounded-lg p-3">
            <div class="text-sm font-medium text-gray-800">汇总结果</div>
            <div v-if="titleSourceTestResult.combined && titleSourceTestResult.combined.length" class="mt-2 bg-gray-50 rounded p-2 text-xs text-gray-700 space-y-1">
              <div v-for="(value, idx) in titleSourceTestResult.combined" :key="`combined-${idx}`">{{ value }}</div>
            </div>
            <div v-else class="mt-2 text-xs text-gray-400">汇总后没有可用文本</div>
          </div>
        </div>
      </div>

      <div class="mt-4">
        <div class="flex items-center justify-between mb-2">
          <label class="block text-sm font-medium text-gray-700">属性补充</label>
          <button @click="addAttrRow" class="px-3 py-1 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">添加属性</button>
        </div>
        <div v-if="form.attributes.length === 0" class="text-sm text-gray-500">暂无属性</div>
        <div v-else class="space-y-2">
          <div v-for="(row, idx) in form.attributes" :key="idx" class="grid grid-cols-5 gap-2">
            <input
              v-model="row.key"
              type="text"
              placeholder="属性名"
              class="col-span-2 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            />
            <input
              v-model="row.value"
              type="text"
              placeholder="属性值"
              class="col-span-2 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            />
            <button @click="removeAttrRow(idx)" class="px-3 py-2 bg-red-100 text-red-700 rounded-lg text-sm hover:bg-red-200">删除</button>
          </div>
        </div>
      </div>

      <div class="mt-4">
        <label class="block text-sm font-medium text-gray-700 mb-2">删除属性 Key（逗号分隔）</label>
        <input
          v-model="form.remove_attribute_keys_text"
          type="text"
          placeholder="例如：厚度, 腰型, 裤门襟"
          class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
        />
        <div class="text-xs text-gray-500 mt-1">采集时如果命中这些属性名，会直接从结果里移除；补充属性如果同 key 已存在，也不会重复补。</div>
      </div>

      <div class="mt-4">
        <div class="flex items-center justify-between mb-2">
          <label class="block text-sm font-medium text-gray-700">属性名映射</label>
          <button @click="addMappingRow" class="px-3 py-1 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">添加映射</button>
        </div>
        <div v-if="form.attribute_key_mappings.length === 0" class="text-sm text-gray-500">暂无映射</div>
        <div v-else class="space-y-2">
          <div v-for="(row, idx) in form.attribute_key_mappings" :key="idx" class="grid grid-cols-5 gap-2">
            <input
              v-model="row.source_key"
              type="text"
              placeholder="17网属性名"
              class="col-span-2 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            />
            <input
              v-model="row.target_key"
              type="text"
              placeholder="抖音属性名"
              class="col-span-2 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
            />
            <button @click="removeMappingRow(idx)" class="px-3 py-2 bg-red-100 text-red-700 rounded-lg text-sm hover:bg-red-200">删除</button>
          </div>
        </div>
        <div class="text-xs text-gray-500 mt-1">上传填写前会按这里的映射替换属性名。只要 key 命中映射，就会替换成目标 key，不看 value 是否为空。</div>
      </div>

      <div class="flex gap-3 mt-4">
        <button @click="saveShop" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm">保存</button>
        <button @click="resetForm" class="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg hover:bg-gray-200 text-sm">清空</button>
      </div>
    </div>

    <div class="bg-white rounded-xl shadow-sm p-6">
      <div class="flex items-center justify-between mb-3">
        <h3 class="text-md font-semibold text-gray-800">已配置店铺</h3>
        <button @click="loadShops" class="px-3 py-1 bg-gray-100 text-gray-600 rounded-lg text-sm hover:bg-gray-200">刷新</button>
      </div>
      <div v-if="Object.keys(shops).length === 0" class="text-sm text-gray-500">暂无配置</div>
      <div v-else class="space-y-2">
        <div v-for="(value, key) in shops" :key="key" class="flex items-center justify-between border rounded-lg p-3">
          <div>
            <div class="text-sm font-medium text-gray-800">{{ value.shop_name || key }}</div>
            <div class="text-xs text-gray-500">ID：{{ value.shop_id || key }}</div>
            <div class="text-xs text-gray-500">提示词：{{ value.title_prompt || value.extra_prompt || '-' }}</div>
            <div class="text-xs text-gray-500">必含词：{{ (value.required_keywords || []).join('、') || '-' }}</div>
            <div class="text-xs text-gray-500">男装：{{ value.require_menswear ? '是' : '否' }}</div>
            <div class="text-xs text-gray-500">删除属性：{{ (value.remove_attribute_keys || []).join('、') || '-' }}</div>
            <div class="text-xs text-gray-500">属性映射：{{ (value.attribute_key_mappings || []).map(row => `${row.source_key}→${row.target_key}`).join('、') || '-' }}</div>
            <div class="text-xs text-gray-500">标题来源：{{ (value.title_source_configs || []).filter(row => row.enabled).map(row => `${row.label}:${row.path}`).join('、') || '-' }}</div>
          </div>
          <div class="flex gap-2">
            <button @click="selectShop(key)" class="px-3 py-1 bg-blue-100 text-blue-700 rounded-lg text-sm hover:bg-blue-200">编辑</button>
            <button @click="removeShop(key)" class="px-3 py-1 bg-red-100 text-red-700 rounded-lg text-sm hover:bg-red-200">删除</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
