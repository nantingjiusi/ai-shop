<template>
  <div class="space-y-6">
    <div class="rounded-xl bg-white p-6 shadow-sm">
      <div class="mb-4 flex items-center justify-between">
        <h2 class="text-lg font-semibold text-gray-800">商品管理</h2>
        <div class="flex gap-2">
          <button class="rounded-lg bg-gray-100 px-4 py-2 text-sm text-gray-700 hover:bg-gray-200" @click="importFromFolder">
            扫描文件夹导入
          </button>
          <button class="rounded-lg bg-amber-500 px-4 py-2 text-sm text-white hover:bg-amber-600" @click="backfillPrices">
            补全价格字段
          </button>
          <button class="rounded-lg bg-indigo-600 px-4 py-2 text-sm text-white hover:bg-indigo-700" @click="exportDouyinIds">
            导出抖音ID
          </button>
          <button class="rounded-lg bg-emerald-600 px-4 py-2 text-sm text-white hover:bg-emerald-700" @click="exportExcel">
            导出 Excel
          </button>
          <button class="rounded-lg bg-primary-600 px-4 py-2 text-sm text-white hover:bg-primary-700" :disabled="loading" @click="loadProducts">
            {{ loading ? '加载中...' : '刷新列表' }}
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
        <input v-model="filters.sku_keyword" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="按货号搜索" @keyup.enter="handleFilterChange" />
        <input v-model="filters.douyin_item_id_keyword" class="rounded-lg border border-gray-300 px-3 py-2" placeholder="按抖音商品ID搜索" @keyup.enter="handleFilterChange" />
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
              <th class="w-20 py-2 pr-4 text-left">id</th>
              <th class="w-40 py-2 pr-4 text-left">店铺</th>
              <th class="w-36 py-2 pr-4 text-left">货号</th>
              <th class="w-32 py-2 pr-4 text-left">进货价</th>
              <th class="w-32 py-2 pr-4 text-left">抖音价格</th>
              <th class="w-32 py-2 pr-4 text-left">抖音商品ID</th>
              <th class="w-28 py-2 pr-4 text-left">状态</th>
              <th class="py-2 pr-4 text-left">标题</th>
              <th class="w-44 py-2 text-left">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in items" :key="item.json_path" class="border-t hover:bg-gray-50">
              <td class="py-2 pr-4 text-gray-500">{{ item.id }}</td>
              <td class="truncate py-2 pr-4 text-gray-700">{{ item.shop_name || '-' }}</td>
              <td class="truncate py-2 pr-4 text-gray-700">{{ item.sku || '-' }}</td>
              <td class="py-2 pr-4 text-gray-700">{{ item.source_price ?? '-' }}</td>
              <td class="py-2 pr-4 text-gray-700">{{ item.douyin_price ?? '-' }}</td>
              <td class="truncate py-2 pr-4 text-gray-500">
                <button
                  class="rounded px-2 py-1 text-left hover:bg-gray-100 hover:text-blue-600"
                  title="点击复制抖音商品ID"
                  @click="copyId(item.douyin_item_id)"
                >
                  {{ item.douyin_item_id || '-' }}
                </button>
              </td>
              <td class="py-2 pr-4">
                <span :class="item.status === 'off_shelf' ? 'bg-gray-200 text-gray-700' : 'bg-emerald-100 text-emerald-700'" class="inline-flex rounded-full px-2 py-1 text-xs">
                  {{ item.status === 'off_shelf' ? '已下架' : '正常' }}
                </span>
              </td>
              <td class="truncate py-2 pr-4 text-gray-700">{{ item.title || '-' }}</td>
              <td class="py-2">
                <div class="flex gap-2">
                  <button class="rounded bg-blue-100 px-2 py-1 text-xs text-blue-700" @click="showDetail(item)">详情</button>
                  <button class="rounded bg-gray-100 px-2 py-1 text-xs text-gray-700" @click="openFolder(item)">打开路径</button>
                  <button class="rounded bg-rose-100 px-2 py-1 text-xs text-rose-700" @click="deleteItem(item)">删除</button>
                  <button
                    v-if="item.status === 'off_shelf'"
                    class="rounded bg-emerald-100 px-2 py-1 text-xs text-emerald-700"
                    @click="setStatus(item, 'active')"
                  >
                    恢复上架
                  </button>
                  <button
                    v-else
                    class="rounded bg-amber-100 px-2 py-1 text-xs text-amber-700"
                    @click="setStatus(item, 'off_shelf')"
                  >
                    本地下架
                  </button>
                </div>
              </td>
            </tr>
            <tr v-if="!items.length">
              <td colspan="9" class="py-8 text-center text-gray-400">暂无数据</td>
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
        <h3 class="mb-4 text-lg font-semibold text-gray-800">商品详情</h3>
        <div class="space-y-3 text-sm text-gray-700">
          <div><span class="text-gray-500">id：</span>{{ detail.id || '-' }}</div>
          <div><span class="text-gray-500">店铺：</span>{{ detail.shop_name || '-' }}</div>
          <div><span class="text-gray-500">货号：</span>{{ detail.sku || '-' }}</div>
          <div><span class="text-gray-500">进货价：</span>{{ detail.source_price ?? '-' }}</div>
          <div><span class="text-gray-500">抖音价格：</span>{{ detail.douyin_price ?? '-' }}</div>
          <div><span class="text-gray-500">策略名称：</span>{{ detail.price_strategy_name || '-' }}</div>

          <div>
            <label class="mb-1 block text-sm font-medium text-gray-700">标题</label>
            <input v-model="editTitle" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2" />
          </div>
          <div>
            <label class="mb-1 block text-sm font-medium text-gray-700">抖音标题</label>
            <input v-model="editDouyinTitle" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2" />
          </div>
          <div>
            <label class="mb-1 block text-sm font-medium text-gray-700">抖音链接</label>
            <input v-model="editDouyinUrl" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2" />
          </div>
          <div>
            <label class="mb-1 block text-sm font-medium text-gray-700">抖音商品ID</label>
            <input v-model="editDouyinItemId" type="text" class="w-full rounded-lg border border-gray-300 px-3 py-2" />
          </div>
          <div>
            <label class="mb-1 block text-sm font-medium text-gray-700">状态</label>
            <select v-model="editStatus" class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2">
              <option value="active">正常</option>
              <option value="off_shelf">已下架</option>
            </select>
          </div>

          <div class="flex gap-3">
            <button class="rounded-lg bg-primary-600 px-4 py-2 text-sm text-white hover:bg-primary-700" @click="saveFields">保存</button>
            <button class="rounded-lg bg-gray-100 px-4 py-2 text-sm text-gray-600 hover:bg-gray-200" @click="detail = null">关闭</button>
          </div>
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
  } catch (error) {
    message.error(`加载失败: ${error.message}`)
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
  } catch (error) {
    message.error(`导入失败: ${error.message}`)
  }
}

async function exportExcel() {
  try {
    const filename = await store.exportProductsExcel({
      shop_name: filters.value.shop_name,
      shop_profile_id: filters.value.shop_profile_id,
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status
    })
    message.success(`已导出 ${filename}`)
  } catch (error) {
    message.error(`导出失败: ${error.message}`)
  }
}

async function exportDouyinIds() {
  try {
    const res = await store.exportProductsDouyinIds({
      shop_name: filters.value.shop_name,
      shop_profile_id: filters.value.shop_profile_id,
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status
    })
    if (!res.success) {
      message.error('导出抖音ID失败')
      return
    }
    if (!res.content) {
      message.warning('当前筛选结果没有可导出的抖音商品ID')
      return
    }
    window.prompt(`已生成 ${res.count} 个抖音商品ID，请复制下面内容`, res.content)
  } catch (error) {
    message.error(`导出抖音ID失败: ${error.message}`)
  }
}

async function copyId(id) {
  const text = String(id || '').trim()
  if (!text) {
    message.warning('没有可复制的抖音商品ID')
    return
  }
  try {
    await navigator.clipboard.writeText(text)
    message.success(`已复制抖音商品ID：${text}`)
  } catch {
    window.prompt('请复制这个抖音商品ID', text)
  }
}

async function backfillPrices() {
  try {
    const res = await store.backfillProductPrices({
      shop_name: filters.value.shop_name,
      shop_profile_id: filters.value.shop_profile_id,
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status
    })
    if (res.success) {
      message.success(`补全完成：更新 ${res.updated} 条，跳过 ${res.skipped} 条，失败 ${res.failed} 条`)
      await loadProducts()
    } else {
      message.error('补全失败')
    }
  } catch (error) {
    message.error(`补全失败: ${error.message}`)
  }
}

async function deleteItem(item) {
  if (!item?.json_path) {
    message.warning('缺少 json_path，无法删除')
    return
  }
  const name = item.title || item.sku || item.id || '该商品'
  if (!window.confirm(`确认删除“${name}”吗？这会删除商品管理里的这条记录。`)) {
    return
  }
  try {
    const res = await store.deleteProductRecord(item.json_path)
    if (res?.success) {
      message.success('删除成功')
      if (detail.value?.json_path === item.json_path) {
        detail.value = null
      }
      await loadProducts()
    } else {
      message.error(res?.message || '删除失败')
    }
  } catch (error) {
    message.error(`删除失败: ${error.message}`)
  }
}

async function showDetail(item) {
  if (!item?.json_path) return
  try {
    const res = await store.fetchProductDetail(item.json_path)
    if (res.success) {
      detail.value = { ...item, ...res.data, status: res.data.status || res.data.local_status || item.status || 'active' }
      editTitle.value = detail.value.title || ''
      editDouyinTitle.value = detail.value.douyin_title || ''
      editDouyinUrl.value = detail.value.douyin_url || ''
      editDouyinItemId.value = detail.value.douyin_item_id || ''
      editStatus.value = detail.value.status || 'active'
    } else {
      message.error(res.message || '读取失败')
    }
  } catch (error) {
    message.error(`读取失败: ${error.message}`)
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
      message.success('已保存')
      detail.value = { ...detail.value, ...res.data }
      await loadProducts()
    } else {
      message.error(res.message || '保存失败')
    }
  } catch (error) {
    message.error(`保存失败: ${error.message}`)
  }
}

async function setStatus(item, status) {
  if (!item?.json_path) return
  try {
    const res = await store.setProductStatus(item.json_path, status)
    if (res.success) {
      message.success(status === 'off_shelf' ? '已标记下架' : '已恢复上架')
      await loadProducts()
      if (detail.value?.json_path === item.json_path) {
        detail.value = { ...detail.value, ...res.data }
        editStatus.value = status
      }
    } else {
      message.error(res.message || '操作失败')
    }
  } catch (error) {
    message.error(`操作失败: ${error.message}`)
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
  } catch (error) {
    message.error(`打开路径失败: ${error.message}`)
  }
}

onMounted(async () => {
  await loadShopOptions()
  await loadProducts()
})
</script>
