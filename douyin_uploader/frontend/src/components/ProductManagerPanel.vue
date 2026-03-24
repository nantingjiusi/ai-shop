<script setup>
import { computed, h, onMounted, onUnmounted, ref } from 'vue'
import {
  NButton,
  NCard,
  NDataTable,
  NEmpty,
  NForm,
  NFormItem,
  NGrid,
  NGridItem,
  NInput,
  NModal,
  NPagination,
  NSelect,
  NSpace,
  NTag,
  NThing,
  useDialog,
  useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()

const items = ref([])
const detailVisible = ref(false)
const detail = ref(null)
const editTitle = ref('')
const editDouyinTitle = ref('')
const editDouyinUrl = ref('')
const editDouyinItemId = ref('')
const editStatus = ref('active')
const shopOptions = ref([])
const loading = ref(false)
const exporting = ref(false)
const isMobile = ref(false)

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

const statusOptions = [
  { label: '全部状态', value: '' },
  { label: '正常', value: 'active' },
  { label: '已下架', value: 'off_shelf' }
]

const shopSelectOptions = computed(() => [
  { label: '全部商家', value: '' },
  ...shopOptions.value.map((shop) => ({
    label: shop.shop_name,
    value: shop.shop_id || shop.shop_name
  }))
])

function handleResize() {
  if (typeof window === 'undefined') return
  isMobile.value = window.innerWidth <= 960
}

function resolveFolderPath(item) {
  if (!item) return ''
  if (item.folder || item.folder_path) return item.folder || item.folder_path
  const jsonPath = item.json_path || ''
  if (!jsonPath) return ''
  const parts = jsonPath.split(/[/\\]/)
  parts.pop()
  return parts.join('\\')
}

function syncFilterShopName() {
  const selected = shopOptions.value.find((item) => (item.shop_id || item.shop_name) === filters.value.shop_profile_id)
  filters.value.shop_name = selected?.shop_name || ''
}

async function loadShopOptions() {
  try {
    const shops = await store.fetchShops()
    shopOptions.value = Object.entries(shops || {})
      .map(([shop_id, item]) => ({ shop_id, shop_name: item.shop_name || '' }))
      .filter((item) => item.shop_name)
  } catch {
    shopOptions.value = []
  }
}

async function loadProducts() {
  loading.value = true
  try {
    syncFilterShopName()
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
    message.error(`加载失败：${error.message}`)
  } finally {
    loading.value = false
  }
}

function handleFilterChange() {
  pagination.value.page = 1
  loadProducts()
}

function resetFilters() {
  filters.value = {
    shop_name: '',
    shop_profile_id: '',
    sku_keyword: '',
    douyin_item_id_keyword: '',
    status: ''
  }
  handleFilterChange()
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
    message.error(`导入失败：${error.message}`)
  }
}

async function exportExcel() {
  exporting.value = true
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
    message.error(`导出失败：${error.message}`)
  } finally {
    exporting.value = false
  }
}

async function exportDouyinIds() {
  exporting.value = true
  try {
    const res = await store.exportProductsDouyinIds({
      shop_name: filters.value.shop_name,
      shop_profile_id: filters.value.shop_profile_id,
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status
    })
    if (!res.success) {
      message.error('导出抖音商品 ID 失败')
      return
    }
    if (!res.content) {
      message.warning('当前筛选结果没有可导出的抖音商品 ID')
      return
    }
    await navigator.clipboard.writeText(res.content)
    message.success(`已复制 ${res.count} 个抖音商品 ID`)
  } catch (error) {
    message.error(`导出抖音商品 ID 失败：${error.message}`)
  } finally {
    exporting.value = false
  }
}

async function copyId(id) {
  const text = String(id || '').trim()
  if (!text) {
    message.warning('没有可复制的抖音商品 ID')
    return
  }
  try {
    await navigator.clipboard.writeText(text)
    message.success(`已复制抖音商品 ID：${text}`)
  } catch {
    message.error('复制失败，请检查浏览器剪贴板权限')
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
    message.error(`补全失败：${error.message}`)
  }
}

async function deleteItem(item) {
  if (!item?.json_path) {
    message.warning('缺少 json_path，无法删除')
    return
  }
  const name = item.title || item.sku || item.id || '该商品'
  dialog.warning({
    title: `删除商品：${name}`,
    content: '这会删除商品管理中的这条记录，确定继续吗？',
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await store.deleteProductRecord(item.json_path)
        if (res?.success) {
          message.success('删除成功')
          if (detail.value?.json_path === item.json_path) {
            detail.value = null
            detailVisible.value = false
          }
          await loadProducts()
        } else {
          message.error(res?.message || '删除失败')
        }
      } catch (error) {
        message.error(`删除失败：${error.message}`)
      }
    }
  })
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
      detailVisible.value = true
    } else {
      message.error(res.message || '读取失败')
    }
  } catch (error) {
    message.error(`读取失败：${error.message}`)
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
    message.error(`保存失败：${error.message}`)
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
    message.error(`操作失败：${error.message}`)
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
    message.error(`打开路径失败：${error.message}`)
  }
}

const columns = computed(() => [
  { title: 'id', key: 'id', width: 80 },
  { title: '店铺', key: 'shop_name', width: 140, ellipsis: { tooltip: true }, render: (row) => row.shop_name || '-' },
  { title: '货号', key: 'sku', width: 120, ellipsis: { tooltip: true }, render: (row) => row.sku || '-' },
  { title: '进货价', key: 'source_price', width: 100, render: (row) => row.source_price ?? '-' },
  { title: '抖音价格', key: 'douyin_price', width: 100, render: (row) => row.douyin_price ?? '-' },
  {
    title: '抖音商品ID',
    key: 'douyin_item_id',
    width: 150,
    ellipsis: { tooltip: true },
    render: (row) =>
      row.douyin_item_id
        ? h(
            NButton,
            { text: true, type: 'primary', onClick: () => copyId(row.douyin_item_id) },
            { default: () => row.douyin_item_id }
          )
        : '-'
  },
  {
    title: '状态',
    key: 'status',
    width: 100,
    render: (row) =>
      h(
        NTag,
        { type: row.status === 'off_shelf' ? 'default' : 'success', round: true, size: 'small' },
        { default: () => (row.status === 'off_shelf' ? '已下架' : '正常') }
      )
  },
  { title: '标题', key: 'title', ellipsis: { tooltip: true }, render: (row) => row.title || '-' },
  {
    title: '操作',
    key: 'actions',
    width: 240,
    render: (row) =>
      h(
        NSpace,
        { size: 6, wrap: true },
        {
          default: () => [
            h(NButton, { size: 'tiny', secondary: true, type: 'info', onClick: () => showDetail(row) }, { default: () => '详情' }),
            h(NButton, { size: 'tiny', secondary: true, onClick: () => openFolder(row) }, { default: () => '打开路径' }),
            h(NButton, { size: 'tiny', secondary: true, type: 'error', onClick: () => deleteItem(row) }, { default: () => '删除' }),
            h(
              NButton,
              {
                size: 'tiny',
                secondary: true,
                type: row.status === 'off_shelf' ? 'success' : 'warning',
                onClick: () => setStatus(row, row.status === 'off_shelf' ? 'active' : 'off_shelf')
              },
              { default: () => (row.status === 'off_shelf' ? '恢复上架' : '本地下架') }
            )
          ]
        }
      )
  }
])

onMounted(async () => {
  handleResize()
  window.addEventListener('resize', handleResize)
  await loadShopOptions()
  await loadProducts()
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
})
</script>

<template>
  <div class="product-manager">
    <NCard :bordered="false" class="page-card">
      <template #header>
        <div class="page-header">
          <div>
            <div class="page-kicker">商品管理</div>
            <h2 class="page-title">维护商品库、同步抖音信息、处理上下架状态</h2>
          </div>
          <NSpace wrap>
            <NButton secondary @click="importFromFolder">扫描文件夹导入</NButton>
            <NButton type="warning" @click="backfillPrices">补全价格字段</NButton>
            <NButton type="info" @click="exportDouyinIds" :loading="exporting">导出抖音 ID</NButton>
            <NButton type="success" @click="exportExcel" :loading="exporting">导出 Excel</NButton>
            <NButton type="primary" @click="loadProducts" :loading="loading">刷新列表</NButton>
          </NSpace>
        </div>
      </template>

      <NForm label-placement="top" class="filter-form">
        <div class="filter-toolbar">
          <NFormItem label="商家" size="small" class="filter-field filter-field-shop">
            <NSelect v-model:value="filters.shop_profile_id" size="small" :options="shopSelectOptions" @update:value="handleFilterChange" />
          </NFormItem>
          <NFormItem label="货号" size="small" class="filter-field filter-field-sku">
            <NInput v-model:value="filters.sku_keyword" size="small" placeholder="按货号搜索" @keyup.enter="handleFilterChange" />
          </NFormItem>
          <NFormItem label="抖音商品 ID" size="small" class="filter-field filter-field-douyin">
            <NInput
              v-model:value="filters.douyin_item_id_keyword"
              size="small"
              placeholder="按抖音商品 ID 搜索"
              @keyup.enter="handleFilterChange"
            />
          </NFormItem>
          <NFormItem label="状态" size="small" class="filter-field filter-field-status">
            <NSelect v-model:value="filters.status" size="small" :options="statusOptions" @update:value="handleFilterChange" />
          </NFormItem>
          <NFormItem label="操作" size="small" class="filter-field filter-field-actions">
            <NSpace wrap>
              <NButton size="small" type="primary" @click="handleFilterChange">筛选</NButton>
              <NButton size="small" secondary @click="resetFilters">重置</NButton>
            </NSpace>
          </NFormItem>
        </div>
      </NForm>

      <div v-if="!isMobile" class="table-wrap">
        <NDataTable
          :columns="columns"
          :data="items"
          :loading="loading"
          :bordered="false"
          :single-line="false"
          size="small"
        />
      </div>

      <div v-else class="mobile-list">
        <NCard v-for="item in items" :key="item.json_path" size="small" class="mobile-item-card">
          <NThing :title="item.title || '未命名商品'" :description="item.shop_name || '未绑定商家'">
            <template #header-extra>
              <NTag :type="item.status === 'off_shelf' ? 'default' : 'success'" round size="small">
                {{ item.status === 'off_shelf' ? '已下架' : '正常' }}
              </NTag>
            </template>
            <div class="mobile-item-meta">
              <div>id：{{ item.id || '-' }}</div>
              <div>货号：{{ item.sku || '-' }}</div>
              <div>进货价：{{ item.source_price ?? '-' }}</div>
              <div>抖音价格：{{ item.douyin_price ?? '-' }}</div>
              <div>抖音商品 ID：{{ item.douyin_item_id || '-' }}</div>
            </div>
            <NSpace wrap class="mobile-item-actions">
              <NButton size="small" secondary type="info" @click="showDetail(item)">详情</NButton>
              <NButton size="small" secondary @click="openFolder(item)">打开路径</NButton>
              <NButton size="small" secondary type="error" @click="deleteItem(item)">删除</NButton>
              <NButton
                size="small"
                secondary
                :type="item.status === 'off_shelf' ? 'success' : 'warning'"
                @click="setStatus(item, item.status === 'off_shelf' ? 'active' : 'off_shelf')"
              >
                {{ item.status === 'off_shelf' ? '恢复上架' : '本地下架' }}
              </NButton>
            </NSpace>
          </NThing>
        </NCard>

        <NEmpty v-if="!items.length && !loading" description="暂无数据" />
      </div>

      <div class="pagination-bar">
        <div class="pagination-total">共 {{ pagination.total }} 条</div>
        <NPagination
          v-model:page="pagination.page"
          :page-size="pagination.page_size"
          :item-count="pagination.total"
          :page-slot="5"
          @update:page="changePage"
        />
      </div>
    </NCard>

    <NModal
      v-model:show="detailVisible"
      preset="card"
      title="商品详情"
      :bordered="false"
      :style="{
        width: 'min(640px, calc(100vw - 40px))',
        maxHeight: 'calc(100vh - 48px)'
      }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
    >
      <NForm label-placement="top">
        <NGrid :cols="24" :x-gap="16" :y-gap="12">
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="id" size="small">
              <NInput :value="detail?.id || '-'" readonly />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="店铺" size="small">
              <NInput :value="detail?.shop_name || '-'" readonly />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="货号" size="small">
              <NInput :value="detail?.sku || '-'" readonly />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="策略名称" size="small">
              <NInput :value="detail?.price_strategy_name || '-'" readonly />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="进货价" size="small">
              <NInput :value="String(detail?.source_price ?? '-')" readonly />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="抖音价格" size="small">
              <NInput :value="String(detail?.douyin_price ?? '-')" readonly />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24">
            <NFormItem label="标题" size="small">
              <NInput v-model:value="editTitle" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24">
            <NFormItem label="抖音标题" size="small">
              <NInput v-model:value="editDouyinTitle" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24">
            <NFormItem label="抖音链接" size="small">
              <NInput v-model:value="editDouyinUrl" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="抖音商品 ID" size="small">
              <NInput v-model:value="editDouyinItemId" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="12">
            <NFormItem label="状态" size="small">
              <NSelect
                v-model:value="editStatus"
                size="small"
                :options="[
                  { label: '正常', value: 'active' },
                  { label: '已下架', value: 'off_shelf' }
                ]"
              />
            </NFormItem>
          </NGridItem>
        </NGrid>
      </NForm>

      <template #footer>
        <NSpace justify="end">
          <NButton secondary @click="detailVisible = false">关闭</NButton>
          <NButton type="primary" @click="saveFields">保存</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<style scoped>
.product-manager {
  width: 100%;
}

.page-card,
.mobile-item-card {
  border-radius: 20px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
}

.page-header {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  flex-wrap: wrap;
}

.page-kicker {
  font-size: 12px;
  color: #64748b;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin-bottom: 6px;
}

.page-title {
  margin: 0;
  font-size: 24px;
  line-height: 1.3;
  font-weight: 700;
  color: #0f172a;
}

.filter-form {
  margin-bottom: 4px;
}

.filter-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: flex-end;
}

.filter-field {
  margin-bottom: 0;
}

.filter-field-shop {
  flex: 1 1 180px;
}

.filter-field-sku {
  flex: 1 1 180px;
}

.filter-field-douyin {
  flex: 1.2 1 220px;
}

.filter-field-status {
  flex: 0.8 1 140px;
}

.filter-field-actions {
  flex: 0 1 auto;
  min-width: 140px;
}

.table-wrap {
  margin-top: 4px;
}

.mobile-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 8px;
}

.mobile-item-meta {
  display: grid;
  gap: 6px;
  margin-top: 12px;
  font-size: 13px;
  color: #475569;
}

.mobile-item-actions {
  margin-top: 14px;
}

.pagination-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 16px;
}

.pagination-total {
  font-size: 13px;
  color: #64748b;
}

@media (max-width: 960px) {
  .page-title {
    font-size: 20px;
  }

  .filter-field,
  .filter-field-shop,
  .filter-field-sku,
  .filter-field-douyin,
  .filter-field-status,
  .filter-field-actions {
    flex: 1 1 100%;
    min-width: 0;
  }
}
</style>
