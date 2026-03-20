<template>
  <div class="space-y-6">
    <div class="rounded-xl bg-white p-6 shadow-sm">
      <div class="mb-4 flex items-center justify-between">
        <h2 class="text-lg font-semibold text-gray-800">商品管理</h2>
        <div class="flex gap-2">
          <button
            class="rounded-lg bg-gray-100 px-4 py-2 text-sm text-gray-700 hover:bg-gray-200"
            @click="importFromFolder"
          >
            扫描文件夹导入
          </button>
          <button
            class="rounded-lg bg-primary-600 px-4 py-2 text-sm text-white hover:bg-primary-700"
            :disabled="loading"
            @click="loadProducts"
          >
            {{ loading ? '加载中...' : '刷新列表' }}
          </button>
        </div>
      </div>

      <div class="mb-4 rounded-lg bg-gray-50 p-4">
        <h3 class="mb-2 text-sm font-semibold text-gray-700">手动新增 / 更新</h3>
        <div class="grid grid-cols-2 gap-3">
          <input v-model="createForm.shop_name" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="店铺名" />
          <input v-model="createForm.sku" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="货号 / SKU" />
          <input v-model="createForm.title" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="标题" />
          <input v-model="createForm.douyin_title" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="抖音标题" />
          <input v-model="createForm.url" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="原始 URL" />
          <input v-model="createForm.douyin_url" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="抖音链接" />
          <input v-model="createForm.douyin_item_id" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="抖音商品ID" />
          <select v-model="createForm.status" class="rounded-lg border border-gray-300 bg-white px-3 py-2">
            <option value="active">正常</option>
            <option value="off_shelf">已下架</option>
          </select>
          <input v-model="createForm.folder_path" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="本地路径" />
          <input v-model="createForm.json_path" class="col-span-2 rounded-lg border border-gray-300 px-3 py-2" placeholder="json_path（必填）" />
        </div>
        <div class="mt-3">
          <button class="rounded-lg bg-primary-600 px-4 py-2 text-sm text-white hover:bg-primary-700" @click="createRecord">
            保存到数据库
          </button>
        </div>
      </div>

      <div class="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
        <select v-model="filters.shop_profile_id" class="rounded-lg border border-gray-300 bg-white px-3 py-2" @change="handleFilterChange">
          <option value="">全部商家</option>
          <option v-for="shop in shopOptions" :key="shop.shop_id || shop.shop_name" :value="shop.shop_id || shop.shop_name">
            {{ shop.shop_name }}
          </option>
        </select>
        <input
          v-model="filters.sku_keyword"
          class="rounded-lg border border-gray-300 px-3 py-2"
          placeholder="根据货号搜索"
          @keyup.enter="handleFilterChange"
        />
        <input
          v-model="filters.douyin_item_id_keyword"
          class="rounded-lg border border-gray-300 px-3 py-2"
          placeholder="根据抖音商品ID搜索"
          @keyup.enter="handleFilterChange"
        />
        <select v-model="filters.status" class="rounded-lg border border-gray-300 bg-white px-3 py-2" @change="handleFilterChange">
          <option value="">全部状态</option>
          <option value="active">正常</option>
          <option value="off_shelf">已下架</option>
        </select>
      </div>

      <div class="overflow-x-auto">
        <table class="w-full table-fixed text-sm">
          <thead class="text-gray-500">
            <tr>
              <th class="w-16 py-2 pr-4 text-left">序号</th>
              <th class="w-40 py-2 pr-4 text-left">店铺</th>
              <th class="w-36 py-2 pr-4 text-left">货号</th>
              <th class="w-28 py-2 pr-4 text-left">状态</th>
              <th class="py-2 pr-4 text-left">抖音商品ID</th>
              <th class="w-44 py-2 text-left">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(item, index) in items"
              :key="item.json_path"
              class="cursor-pointer border-t hover:bg-gray-50"
              @click="showDetail(item)"
            >
              <td class="py-2 pr-4 text-gray-500">{{ (pagination.page - 1) * pagination.page_size + index + 1 }}</td>
              <td class="truncate py-2 pr-4 text-gray-700">{{ item.shop_name || '-' }}</td>
              <td class="truncate py-2 pr-4 text-gray-700">{{ item.sku || '-' }}</td>
              <td class="py-2 pr-4">
                <span
                  :class="item.status === 'off_shelf' ? 'bg-gray-200 text-gray-700' : 'bg-emerald-100 text-emerald-700'"
                  class="inline-flex rounded-full px-2 py-1 text-xs"
                >
                  {{ item.status === 'off_shelf' ? '已下架' : '正常' }}
                </span>
              </td>
              <td class="truncate py-2 pr-4 text-gray-500">
                <button
                  v-if="item.douyin_item_id"
                  class="text-left text-primary-600 underline underline-offset-2 hover:text-primary-700"
                  @click.stop="copyText(item.douyin_item_id, '抖音商品ID')"
                >
                  {{ item.douyin_item_id }}
                </button>
                <span v-else>-</span>
              </td>
              <td class="py-2">
                <div class="flex gap-2">
                  <button
                    class="rounded bg-blue-100 px-2 py-1 text-xs text-blue-700 disabled:opacity-50"
                    :disabled="!resolveFolderPath(item)"
                    @click.stop="openFolder(item)"
                  >
                    打开路径
                  </button>
                  <button
                    v-if="item.status === 'off_shelf'"
                    class="rounded bg-emerald-100 px-2 py-1 text-xs text-emerald-700"
                    @click.stop="setStatus(item, 'active')"
                  >
                    恢复上架
                  </button>
                  <button
                    v-else
                    class="rounded bg-amber-100 px-2 py-1 text-xs text-amber-700"
                    @click.stop="setStatus(item, 'off_shelf')"
                  >
                    本地下架
                  </button>
                  <button class="rounded bg-red-100 px-2 py-1 text-xs text-red-700" @click.stop="deleteRecord(item)">
                    删除
                  </button>
                </div>
              </td>
            </tr>
            <tr v-if="!items.length">
              <td colspan="6" class="py-8 text-center text-gray-400">暂无数据</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="mt-4 flex items-center justify-between">
        <div class="text-sm text-gray-500">共 {{ pagination.total }} 条</div>
        <div class="flex items-center gap-2">
          <button class="rounded-lg bg-gray-100 px-3 py-1.5 text-sm disabled:opacity-50" :disabled="pagination.page <= 1 || loading" @click="changePage(pagination.page - 1)">
            上一页
          </button>
          <span class="text-sm text-gray-600">第 {{ pagination.page }} / {{ totalPages }} 页</span>
          <button class="rounded-lg bg-gray-100 px-3 py-1.5 text-sm disabled:opacity-50" :disabled="pagination.page >= totalPages || loading" @click="changePage(pagination.page + 1)">
            下一页
          </button>
        </div>
      </div>
    </div>

    <div v-if="detail" class="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div class="relative mx-4 w-full max-w-3xl rounded-xl bg-white p-6 shadow-lg">
        <button class="absolute right-3 top-3 text-gray-500 hover:text-gray-700" @click="detail = null">关闭</button>
        <h3 class="mb-3 text-md font-semibold text-gray-800">详情</h3>
        <div class="space-y-2 text-sm text-gray-700">
          <div class="flex items-center gap-2">
            <span class="text-gray-500">状态：</span>
            <span
              :class="detail.status === 'off_shelf' ? 'bg-gray-200 text-gray-700' : 'bg-emerald-100 text-emerald-700'"
              class="inline-flex rounded-full px-2 py-1 text-xs"
            >
              {{ detail.status === 'off_shelf' ? '已下架' : '正常' }}
            </span>
          </div>
          <div class="flex items-center gap-2">
            <span class="text-gray-500">本地路径：</span>
            <span class="break-all">{{ getFolderPath() || '-' }}</span>
            <button
              class="rounded bg-blue-100 px-2 py-1 text-xs text-blue-700 disabled:opacity-50"
              :disabled="!getFolderPath()"
              @click="openFolder(detail)"
            >
              打开路径
            </button>
          </div>
          <div class="flex items-center gap-2">
            <span class="text-gray-500">抖音商品ID：</span>
            <span class="break-all">{{ detail.douyin_item_id || '-' }}</span>
            <button
              class="rounded bg-gray-100 px-2 py-1 text-xs text-gray-700 disabled:opacity-50"
              :disabled="!detail.douyin_item_id"
              @click="copyText(detail.douyin_item_id, '抖音商品ID')"
            >
              复制
            </button>
          </div>
          <div><span class="text-gray-500">原始 URL：</span>{{ detail.url || '-' }}</div>
          <div class="mt-3">
            <label class="mb-1 block text-sm font-medium text-gray-700">标题</label>
            <input v-model="editTitle" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-primary-500 focus:ring-2 focus:ring-primary-500" placeholder="标题" />
          </div>
          <div class="mt-3">
            <label class="mb-1 block text-sm font-medium text-gray-700">抖音标题</label>
            <input v-model="editDouyinTitle" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-primary-500 focus:ring-2 focus:ring-primary-500" placeholder="抖音标题（发布后可保存）" />
          </div>
          <div class="mt-3">
            <label class="mb-1 block text-sm font-medium text-gray-700">抖音链接</label>
            <input v-model="editDouyinUrl" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-primary-500 focus:ring-2 focus:ring-primary-500" placeholder="发布成功后的抖音链接" />
          </div>
          <div class="mt-3">
            <label class="mb-1 block text-sm font-medium text-gray-700">抖音商品ID</label>
            <input v-model="editDouyinItemId" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-primary-500 focus:ring-2 focus:ring-primary-500" placeholder="可手动补充或修改抖音商品ID" />
          </div>
          <div class="mt-3">
            <label class="mb-1 block text-sm font-medium text-gray-700">状态</label>
            <select v-model="editStatus" class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 focus:border-primary-500 focus:ring-2 focus:ring-primary-500">
              <option value="active">正常</option>
              <option value="off_shelf">已下架</option>
            </select>
          </div>
          <div class="mt-3 flex gap-3">
            <button class="rounded-lg bg-primary-600 px-4 py-2 text-sm text-white hover:bg-primary-700" @click="saveFields">保存</button>
            <button class="rounded-lg bg-gray-100 px-4 py-2 text-sm text-gray-600 hover:bg-gray-200" @click="detail = null">关闭</button>
          </div>
        </div>
        <div class="mt-3">
          <pre class="max-h-64 overflow-auto rounded-lg bg-gray-900 p-3 text-xs text-gray-200">{{ detail }}</pre>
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
const editStatus = ref('active')
const shopOptions = ref([])
const loading = ref(false)

const filters = ref({
  shop_name: '',
  shop_profile_id: '',
  sku_keyword: '',
  douyin_item_id_keyword: '',
  status: ''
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
  douyin_item_id: '',
  status: 'active',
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
  } catch {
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
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status
    })
    items.value = res.items || []
    pagination.value.total = res.total || 0
    pagination.value.page = res.page || pagination.value.page
    pagination.value.page_size = res.page_size || pagination.value.page_size
  } catch (e) {
    message.error(`加载失败: ${e.message}`)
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
      detail.value = { ...item, ...res.data, status: res.data.status || res.data.local_status || item.status || 'active' }
      editTitle.value = res.data.title || ''
      editDouyinTitle.value = res.data.douyin_title || ''
      editDouyinUrl.value = res.data.douyin_url || ''
      editDouyinItemId.value = res.data.douyin_item_id || ''
      editStatus.value = res.data.status || res.data.local_status || item.status || 'active'
    } else {
      message.error(res.message || '读取失败')
    }
  } catch (e) {
    message.error(`读取失败: ${e.message}`)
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
      editDouyinItemId.value,
      editStatus.value
    )
    if (res.success) {
      detail.value = res.data
      message.success('已保存')
      await loadProducts()
    } else {
      message.error(res.message || '保存失败')
    }
  } catch (e) {
    message.error(`保存失败: ${e.message}`)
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
    message.error(`导入失败: ${e.message}`)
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
        douyin_item_id: '',
        status: 'active',
        folder_path: '',
        json_path: ''
      }
    } else {
      message.error(res.message || '创建失败')
    }
  } catch (e) {
    message.error(`创建失败: ${e.message}`)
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
    message.error(`删除失败: ${e.message}`)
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
    message.error(`打开路径失败: ${e.message}`)
  }
}

async function setStatus(item, status) {
  if (!item?.json_path) return
  const label = status === 'off_shelf' ? '本地下架' : '恢复上架'
  try {
    const res = await store.setProductStatus(item.json_path, status)
    if (res.success) {
      message.success(`${label}成功`)
      if (detail.value?.json_path === item.json_path) {
        detail.value = { ...detail.value, ...res.data }
        editStatus.value = res.status || status
      }
      await loadProducts()
    } else {
      message.error(res.message || `${label}失败`)
    }
  } catch (e) {
    message.error(`${label}失败: ${e.message}`)
  }
}

onMounted(async () => {
  await loadShopOptions()
  await loadProducts()
})
</script>
