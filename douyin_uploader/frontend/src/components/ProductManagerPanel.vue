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
        <h3 class="text-sm font-semibold text-gray-700 mb-2">手动新增 / 更新</h3>
        <div class="grid grid-cols-2 gap-3">
          <input v-model="createForm.shop_name" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="店铺名" />
          <input v-model="createForm.sku" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="货号 / SKU" />
          <input v-model="createForm.title" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="标题" />
          <input v-model="createForm.douyin_title" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="抖音标题" />
          <input v-model="createForm.url" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="原始 URL" />
          <input v-model="createForm.douyin_url" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="抖音链接" />
          <input v-model="createForm.folder_path" class="px-3 py-2 border border-gray-300 rounded-lg" placeholder="本地路径" />
          <input v-model="createForm.json_path" class="px-3 py-2 border border-gray-300 rounded-lg col-span-2" placeholder="json_path（必填）" />
        </div>
        <div class="mt-3">
          <button @click="createRecord" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm">
            保存到数据库
          </button>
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
          v-model="filters.sku_keyword"
          class="px-3 py-2 border border-gray-300 rounded-lg"
          placeholder="根据货号搜索"
          @keyup.enter="handleFilterChange"
        />
        <input
          v-model="filters.douyin_item_id_keyword"
          class="px-3 py-2 border border-gray-300 rounded-lg"
          placeholder="根据抖音商品ID搜索"
          @keyup.enter="handleFilterChange"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm table-fixed">
          <thead class="text-gray-500">
            <tr>
              <th class="text-left py-2 pr-4 w-16">序号</th>
              <th class="text-left py-2 pr-4 w-40">店铺</th>
              <th class="text-left py-2 pr-4 w-36">货号</th>
              <th class="text-left py-2 pr-4">抖音商品ID</th>
              <th class="text-left py-2 w-32">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(item, index) in items"
              :key="item.json_path"
              class="border-t hover:bg-gray-50 cursor-pointer"
              @click="showDetail(item)"
            >
              <td class="py-2 pr-4 text-gray-500">{{ (pagination.page - 1) * pagination.page_size + index + 1 }}</td>
              <td class="py-2 pr-4 text-gray-700 truncate">{{ item.shop_name || '-' }}</td>
              <td class="py-2 pr-4 text-gray-700 truncate">{{ item.sku || '-' }}</td>
              <td class="py-2 pr-4 text-gray-500 truncate">
                <button
                  v-if="item.douyin_item_id"
                  @click.stop="copyText(item.douyin_item_id, '抖音商品ID')"
                  class="text-left text-primary-600 hover:text-primary-700 underline underline-offset-2"
                >
                  {{ item.douyin_item_id }}
                </button>
                <span v-else>-</span>
              </td>
              <td class="py-2">
                <div class="flex gap-2">
                  <button
                    @click.stop="openFolder(item)"
                    class="px-2 py-1 bg-blue-100 text-blue-700 rounded text-xs disabled:opacity-50"
                    :disabled="!resolveFolderPath(item)"
                  >
                    打开路径
                  </button>
                  <button @click.stop="deleteRecord(item)" class="px-2 py-1 bg-red-100 text-red-700 rounded text-xs">
                    删除
                  </button>
                </div>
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
          <button class="px-3 py-1.5 text-sm bg-gray-100 rounded-lg disabled:opacity-50" :disabled="pagination.page <= 1 || loading" @click="changePage(pagination.page - 1)">
            上一页
          </button>
          <span class="text-sm text-gray-600">第 {{ pagination.page }} / {{ totalPages }} 页</span>
          <button class="px-3 py-1.5 text-sm bg-gray-100 rounded-lg disabled:opacity-50" :disabled="pagination.page >= totalPages || loading" @click="changePage(pagination.page + 1)">
            下一页
          </button>
        </div>
      </div>
    </div>

    <div v-if="detail" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="bg-white rounded-xl shadow-lg w-full max-w-3xl mx-4 p-6 relative">
        <button class="absolute top-3 right-3 text-gray-500 hover:text-gray-700" @click="detail = null">关闭</button>
        <h3 class="text-md font-semibold text-gray-800 mb-3">详情</h3>
        <div class="text-sm text-gray-700 space-y-2">
          <div class="flex items-center gap-2">
            <span class="text-gray-500">本地路径：</span>
            <span class="break-all">{{ getFolderPath() || '-' }}</span>
            <button
              @click="openFolder(detail)"
              class="px-2 py-1 bg-blue-100 text-blue-700 rounded text-xs disabled:opacity-50"
              :disabled="!getFolderPath()"
            >
              打开路径
            </button>
          </div>
          <div class="flex items-center gap-2">
            <span class="text-gray-500">抖音商品ID：</span>
            <span class="break-all">{{ detail.douyin_item_id || '-' }}</span>
            <button
              @click="copyText(detail.douyin_item_id, '抖音商品ID')"
              class="px-2 py-1 bg-gray-100 text-gray-700 rounded text-xs disabled:opacity-50"
              :disabled="!detail.douyin_item_id"
            >
              复制
            </button>
          </div>
          <div><span class="text-gray-500">原始 URL：</span>{{ detail.url || '-' }}</div>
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
          <div class="mt-3">
            <label class="block text-sm font-medium text-gray-700 mb-1">抖音商品ID</label>
            <input v-model="editDouyinItemId" type="text" class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500" placeholder="可手动补充或修改抖音商品ID" />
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
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { createDiscreteApi } from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const { message } = createDiscreteApi(['message'])

const items = ref([])
const detail = ref(null)
const editTitle = ref('')
const editDouyinTitle = ref('')
const editDouyinUrl = ref('')
const editDouyinItemId = ref('')
const shopOptions = ref([])
const loading = ref(false)

const filters = ref({
  shop_name: '',
  shop_profile_id: '',
  sku_keyword: '',
  douyin_item_id_keyword: ''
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

const totalPages = computed(() => Math.max(1, Math.ceil((pagination.value.total || 0) / pagination.value.page_size)))

function resolveFolderPath(item) {
  if (!item) return ''
  if (item.folder || item.folder_path) return item.folder || item.folder_path
  const jsonPath = item.json_path || ''
  if (!jsonPath) return ''
  const parts = jsonPath.split(/[/\\]/)
  parts.pop()
  return parts.join('\\')
}

function getFolderPath() {
  return resolveFolderPath(detail.value)
}

async function copyText(text, label = '内容') {
  if (!text) {
    message.warning(`没有可复制的${label}`)
    return
  }
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
    } else {
      const textarea = document.createElement('textarea')
      textarea.value = text
      textarea.style.position = 'fixed'
      textarea.style.opacity = '0'
      document.body.appendChild(textarea)
      textarea.focus()
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
    }
    message.success(`已复制${label}`)
  } catch (e) {
    message.error(`复制${label}失败: ${e.message}`)
  }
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
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim()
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
  if (!item?.json_path) return
  try {
    const res = await store.fetchProductDetail(item.json_path)
    if (res.success) {
      detail.value = res.data
      editTitle.value = res.data.title || ''
      editDouyinTitle.value = res.data.douyin_title || ''
      editDouyinUrl.value = res.data.douyin_url || ''
      editDouyinItemId.value = res.data.douyin_item_id || ''
    } else {
      message.error(res.message || '读取失败')
    }
  } catch (e) {
    message.error('读取失败: ' + e.message)
  }
}

async function saveFields() {
  if (!detail.value?.json_path) return
  try {
    const res = await store.updateProductFields(
      detail.value.json_path,
      editTitle.value,
      editDouyinTitle.value,
      editDouyinUrl.value,
      editDouyinItemId.value
    )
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
      message.success('已创建 / 更新')
      await loadProducts()
      createForm.value = {
        shop_name: '',
        sku: '',
        title: '',
        douyin_title: '',
        url: '',
        douyin_url: '',
        folder_path: '',
        json_path: ''
      }
    } else {
      message.error(res.message || '创建失败')
    }
  } catch (e) {
    message.error('创建失败: ' + e.message)
  }
}

async function deleteRecord(item) {
  if (!item?.json_path) return
  if (!confirm('确定删除该记录？')) return
  try {
    const res = await store.deleteProductRecord(item.json_path)
    if (res.success) {
      message.success('已删除')
      if (detail.value?.json_path === item.json_path) {
        detail.value = null
      }
      await loadProducts()
    } else {
      message.error(res.message || '删除失败')
    }
  } catch (e) {
    message.error('删除失败: ' + e.message)
  }
}

async function openFolder(item) {
  const folderPath = resolveFolderPath(item)
  if (!folderPath) {
    message.warning('未找到本地路径')
    return
  }
  try {
    const res = await store.openProductFolder(folderPath)
    if (!res.success) {
      message.error(res.message || '打开路径失败')
    }
  } catch (e) {
    message.error('打开路径失败: ' + e.message)
  }
}

onMounted(async () => {
  await loadShopOptions()
  await loadProducts()
})
</script>
