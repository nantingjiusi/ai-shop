<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <div class="flex items-center justify-between mb-4">
        <h2 class="text-lg font-semibold text-gray-800">商品管理</h2>
        <div class="flex gap-2">
          <button @click="importFromFolder" class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 text-sm">
            扫描文件夹导入
          </button>
          <button @click="loadProducts" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm" :disabled="loading">
            {{ loading ? '加载中...' : '刷新列表' }}
          </button>
        </div>
      </div>

      <div class="mb-4 bg-gray-50 rounded-lg p-4">
        <h3 class="text-sm font-semibold text-gray-700 mb-2">手动新增/更新</h3>
        <div class="grid grid-cols-2 gap-3">
          <input v-model="createForm.shop_name" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="店铺名" />
          <input v-model="createForm.sku" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="SKU" />
          <input v-model="createForm.title" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="标题" />
          <input v-model="createForm.douyin_title" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="抖音标题" />
          <input v-model="createForm.url" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="原始URL" />
          <input v-model="createForm.douyin_url" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="抖音链接" />
          <input v-model="createForm.folder_path" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="本地路径" />
          <input v-model="createForm.json_path" class="px-3 py-2 border border-gray-300 rounded-lg col-span-2" placeholder="json_path（必填）" />
        </div>
        <div class="mt-3">
          <button @click="createRecord" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm">保存到数据库</button>
        </div>
      </div>

      <div class="mb-4 grid grid-cols-1 md:grid-cols-3 gap-3">
        <select v-model="filters.shop_profile_id" class="px-3 py-2 border border-gray-300 rounded-lg bg-white" @change="handleFilterChange">
          <option value="">全部商家</option>
          <option v-for="shop in shopOptions" :key="shop.shop_id || shop.shop_name" :value="shop.shop_id || shop.shop_name">
            {{ shop.shop_name }}
          </option>
        </select>
        <input
          v-model="filters.title_keyword"
          class="px-3 py-2 border border-gray-300 rounded-lg md:col-span-2"
          placeholder="根据抖音标题搜索"
          @keyup.enter="handleFilterChange"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm table-fixed">
          <thead class="text-gray-500">
            <tr>
              <th class="text-left py-2 pr-4 w-16">序号</th>
              <th class="text-left py-2 pr-4 w-40">店铺</th>
              <th class="text-left py-2 pr-4 w-32">SKU</th>
              <th class="text-left py-2 pr-4">抖音标题</th>
              <th class="text-left py-2 w-20">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in items" :key="item.json_path" class="border-t hover:bg-gray-50 cursor-pointer" @click="showDetail(item)">
              <td class="py-2 pr-4 text-gray-500">{{ (pagination.page - 1) * pagination.page_size + index + 1 }}</td>
              <td class="py-2 pr-4 text-gray-700 truncate">{{ item.shop_name || '-' }}</td>
              <td class="py-2 pr-4 text-gray-700 truncate">{{ item.sku || '-' }}</td>
              <td class="py-2 pr-4 text-gray-500 truncate">
                <button class="text-left text-gray-600 hover:text-primary-600 max-w-full truncate" @click.stop="openTitlePreview(item.douyin_title || '')">
                  {{ truncateText(item.douyin_title || '-', 30) }}
                </button>
              </td>
              <td class="py-2">
                <button @click.stop="deleteRecord(item)" class="px-2 py-1 bg-red-100 text-red-700 rounded text-xs">删除</button>
              </td>
            </tr>
            <tr v-if="!items.length">
              <td colspan="5" class="py-8 text-center text-gray-400">暂无数据</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="mt-4 flex items-center justify-between">
        <div class="text-sm text-gray-500">共 {{ pagination.total }} 条</div>
        <div class="flex items-center gap-2">
          <button class="px-3 py-1.5 text-sm bg-gray-100 rounded-lg disabled:opacity-50" :disabled="pagination.page <= 1 || loading" @click="changePage(pagination.page - 1)">上一页</button>
          <span class="text-sm text-gray-600">第 {{ pagination.page }} / {{ totalPages }} 页</span>
          <button class="px-3 py-1.5 text-sm bg-gray-100 rounded-lg disabled:opacity-50" :disabled="pagination.page >= totalPages || loading" @click="changePage(pagination.page + 1)">下一页</button>
        </div>
      </div>
    </div>

    <div v-if="detail" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="bg-white rounded-xl shadow-lg w-full max-w-3xl mx-4 p-6 relative">
        <button class="absolute top-3 right-3 text-gray-500 hover:text-gray-700" @click="detail = null">关闭</button>
        <h3 class="text-md font-semibold text-gray-800 mb-3">详情</h3>
        <div class="text-sm text-gray-700 space-y-2">
          <div><span class="text-gray-500">本地路径：</span>{{ getFolderPath() || '-' }}</div>
          <div><span class="text-gray-500">原始URL：</span>{{ detail.url || '-' }}</div>
          <div class="mt-3">
            <label class="block text-sm font-medium text-gray-700 mb-1">标题</label>
            <input v-model="editTitle" type="text" class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500" placeholder="标题" />
          </div>
          <div class="mt-3">
            <label class="block text-sm font-medium text-gray-700 mb-1">抖音标题</label>
            <input v-model="editDouyinTitle" type="text" class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500" placeholder="抖音标题（发布后可保存）" />
          </div>
          <div class="mt-3">
            <label class="block text-sm font-medium text-gray-700 mb-1">抖音链接</label>
            <input v-model="editDouyinUrl" type="text" class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500" placeholder="发布成功后的抖音链接" />
          </div>
          <div class="mt-3 flex gap-3">
            <button @click="saveFields" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm">保存</button>
            <button @click="detail = null" class="px-4 py-2 bg-gray-100 text-gray-600 rounded-lg hover:bg-gray-200 text-sm">关闭</button>
          </div>
        </div>
        <div class="mt-3">
          <pre class="bg-gray-900 text-gray-200 p-3 rounded-lg text-xs overflow-auto max-h-64">{{ detail }}</pre>
        </div>
      </div>
    </div>

    <div v-if="showTitlePreview" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="bg-white rounded-xl shadow-lg w-full max-w-xl mx-4 p-6 relative">
        <button class="absolute top-3 right-3 text-gray-500 hover:text-gray-700" @click="showTitlePreview = false">关闭</button>
        <h3 class="text-md font-semibold text-gray-800 mb-3">抖音标题</h3>
        <div class="text-sm text-gray-700 whitespace-pre-wrap break-all">{{ titlePreviewText || '-' }}</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useAppStore } from '../stores/app'
import { createDiscreteApi } from 'naive-ui'

const store = useAppStore()
const { message } = createDiscreteApi(['message'])

const items = ref([])
const detail = ref(null)
const editTitle = ref('')
const editDouyinUrl = ref('')
const editDouyinTitle = ref('')
const showTitlePreview = ref(false)
const titlePreviewText = ref('')
const shopOptions = ref([])
const filters = ref({
  shop_name: '',
  shop_profile_id: '',
  title_keyword: ''
})
const pagination = ref({
  page: 1,
  page_size: 20,
  total: 0
})
const createForm = ref({
  shop_name: '',
  sku: '',
  title: '',
  douyin_title: '',
  url: '',
  douyin_url: '',
  folder_path: '',
  json_path: ''
})
const loading = ref(false)

const totalPages = computed(() => Math.max(1, Math.ceil((pagination.value.total || 0) / pagination.value.page_size)))

function getFolderPath() {
  if (!detail.value) return ''
  if (detail.value.folder || detail.value.folder_path) return detail.value.folder || detail.value.folder_path
  const jp = detail.value.json_path || ''
  if (!jp) return ''
  const parts = jp.split(/[/\\]/)
  parts.pop()
  return parts.join('\\')
}

function truncateText(text, maxLen) {
  const s = text || ''
  if (s.length <= maxLen) return s
  return s.slice(0, maxLen) + '...'
}

function openTitlePreview(text) {
  titlePreviewText.value = text || ''
  showTitlePreview.value = true
}

async function loadShopOptions() {
  try {
    const shops = await store.fetchShops()
    shopOptions.value = Object.entries(shops || {})
      .map(([shop_id, item]) => ({ shop_id, shop_name: item.shop_name || '' }))
      .filter(item => item.shop_name)
  } catch (e) {
    shopOptions.value = []
  }
}

async function loadProducts() {
  loading.value = true
  try {
    const res = await store.fetchProductSummary({
      page: pagination.value.page,
      page_size: pagination.value.page_size,
      shop_name: filters.value.shop_name,
      shop_profile_id: filters.value.shop_profile_id,
      title_keyword: filters.value.title_keyword.trim()
    })
    items.value = res.items || []
    pagination.value.total = res.total || 0
    pagination.value.page = res.page || pagination.value.page
    pagination.value.page_size = res.page_size || pagination.value.page_size
  } catch (e) {
    message.error('加载失败: ' + e.message)
  } finally {
    loading.value = false
  }
}

function handleFilterChange() {
  const selected = shopOptions.value.find(item => (item.shop_id || item.shop_name) === filters.value.shop_profile_id)
  filters.value.shop_name = selected?.shop_name || ''
  pagination.value.page = 1
  loadProducts()
}

function changePage(page) {
  if (page < 1 || page > totalPages.value || page === pagination.value.page) return
  pagination.value.page = page
  loadProducts()
}

async function showDetail(item) {
  if (!item || !item.json_path) return
  try {
    const res = await store.fetchProductDetail(item.json_path)
    if (res.success) {
      detail.value = res.data
      editTitle.value = res.data.title || ''
      editDouyinTitle.value = res.data.douyin_title || ''
      editDouyinUrl.value = res.data.douyin_url || ''
    } else {
      message.error(res.message || '读取失败')
    }
  } catch (e) {
    message.error('读取失败: ' + e.message)
  }
}

async function saveFields() {
  if (!detail.value || !detail.value.json_path) return
  try {
    const jsonPath = detail.value.json_path || ''
    const res = await store.updateProductFields(jsonPath, editTitle.value, editDouyinTitle.value, editDouyinUrl.value)
    if (res.success) {
      detail.value = res.data
      message.success('已保存')
      await loadProducts()
    } else {
      message.error(res.message || '保存失败')
    }
  } catch (e) {
    message.error('保存失败: ' + e.message)
  }
}

async function importFromFolder() {
  const folder = await store.selectFolder()
  if (!folder) return
  try {
    const res = await store.importProductsFromFolder(folder)
    if (res.success) {
      message.success(`已导入 ${res.count} 条`)
      await loadProducts()
    } else {
      message.error(res.message || '导入失败')
    }
  } catch (e) {
    message.error('导入失败: ' + e.message)
  }
}

async function createRecord() {
  if (!createForm.value.json_path) {
    message.warning('请填写 json_path')
    return
  }
  try {
    const res = await store.createProductRecord(createForm.value)
    if (res.success) {
      message.success('已创建/更新')
      await loadProducts()
      createForm.value = { shop_name: '', sku: '', title: '', douyin_title: '', url: '', douyin_url: '', folder_path: '', json_path: '' }
    } else {
      message.error(res.message || '创建失败')
    }
  } catch (e) {
    message.error('创建失败: ' + e.message)
  }
}

async function deleteRecord(item) {
  if (!item || !item.json_path) return
  if (!confirm('确定删除该记录？')) return
  try {
    const res = await store.deleteProductRecord(item.json_path)
    if (res.success) {
      message.success('已删除')
      await loadProducts()
    } else {
      message.error(res.message || '删除失败')
    }
  } catch (e) {
    message.error('删除失败: ' + e.message)
  }
}

onMounted(async () => {
  await loadShopOptions()
  await loadProducts()
})
</script>