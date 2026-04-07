<script setup>
import { computed, h, onMounted, onUnmounted, ref } from 'vue'
import {
  NButton,
  NCard,
  NDataTable,
  NEmpty,
  NForm,
  NFormItem,
  NImage,
  NImageGroup,
  NInput,
  NInputNumber,
  NModal,
  NPagination,
  NSelect,
  NSpace,
  NTag,
  NThing,
  useDialog,
  useMessage,
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()

const loading = ref(false)
const exporting = ref(false)
const isMobile = ref(false)
const items = ref([])
const shopOptions = ref([])
const detailVisible = ref(false)
const detail = ref(null)

const mainImageVisible = ref(false)
const mainImages = ref([])
const mainImageIndex = ref(0)

const detailImageVisible = ref(false)
const detailImages = ref([])

const mergeSameSku = ref(true)
const expandedGroups = ref(new Set())

const displayItems = computed(() => {
  const result = []
  for (const item of items.value) {
    result.push(item)
    if (item._group_size > 1 && expandedGroups.value.has(item._group_key)) {
      for (const subItem of item._group_items || []) {
        if (subItem.id !== item.id) {
          result.push({ ...subItem, _isSubItem: true })
        }
      }
    }
  }
  return result
})

const filters = ref({
  shop_profile_id: '',
  sku_keyword: '',
  douyin_item_id_keyword: '',
  status: '',
  source_price_min: '',
  source_price_max: '',
})

const editForm = ref({
  title: '',
  douyin_title: '',
  douyin_url: '',
  douyin_item_id: '',
  status: 'active',
})

const pagination = ref({
  page: 1,
  pageSize: 10,
  total: 0,
})

const statusOptions = [
  { label: '全部状态', value: '' },
  { label: '上架中', value: 'active' },
  { label: '已下架', value: 'off_shelf' },
]

const shopSelectOptions = computed(() => [
  { label: '全部店铺', value: '' },
  ...shopOptions.value.map((shop) => ({
    label: shop.shop_name,
    value: shop.shop_id || shop.shop_name,
  })),
])

function handleResize() {
  if (typeof window === 'undefined') return
  isMobile.value = window.innerWidth <= 960
}

function resolveFolderPath(item) {
  if (!item) return ''
  if (item.folder_path || item.folder) return item.folder_path || item.folder
  const jsonPath = item.json_path || ''
  if (!jsonPath) return ''
  const normalized = jsonPath.replace(/\\/g, '/')
  const parts = normalized.split('/')
  parts.pop()
  return parts.join('/')
}

async function loadShopOptions() {
  try {
    const shops = await store.fetchShops()
    shopOptions.value = Object.entries(shops || {}).map(([shop_id, value]) => ({
      shop_id,
      shop_name: value.shop_name || shop_id,
    }))
  } catch {
    shopOptions.value = []
  }
}

async function loadProducts() {
  loading.value = true
  try {
    const selectedShop = shopOptions.value.find((item) => (item.shop_id || item.shop_name) === filters.value.shop_profile_id)
    const res = await store.fetchProductSummary({
      page: pagination.value.page,
      page_size: pagination.value.pageSize,
      shop_profile_id: filters.value.shop_profile_id,
      shop_name: selectedShop?.shop_name || '',
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status,
      source_price_min: filters.value.source_price_min,
      source_price_max: filters.value.source_price_max,
      merge_same_sku: mergeSameSku.value,
    })
    items.value = res.items || []
    pagination.value.total = Number(res.total || 0)
    pagination.value.page = Number(res.page || pagination.value.page)
    pagination.value.pageSize = Number(res.page_size || pagination.value.pageSize)
    expandedGroups.value = new Set()
  } catch (error) {
    message.error(`加载商品失败：${error.message}`)
  } finally {
    loading.value = false
  }
}

function toggleGroupExpand(key) {
  if (expandedGroups.value.has(key)) {
    expandedGroups.value.delete(key)
  } else {
    expandedGroups.value.add(key)
  }
  expandedGroups.value = new Set(expandedGroups.value)
}

function refreshList() {
  pagination.value.page = 1
  loadProducts()
}

function changePage(page) {
  const nextPage = Number(page || 1)
  if (nextPage < 1) return
  pagination.value.page = nextPage
  loadProducts()
}

function resetFilters() {
  filters.value = { shop_profile_id: '', sku_keyword: '', douyin_item_id_keyword: '', status: '' }
  refreshList()
}

async function copyId(id) {
  const text = String(id || '').trim()
  if (!text) {
    message.warning('当前没有可复制的抖音商品 ID')
    return
  }
  try {
    await navigator.clipboard.writeText(text)
    message.success(`已复制抖音商品 ID：${text}`)
  } catch {
    message.error('复制失败，请检查浏览器剪贴板权限')
  }
}

async function importFromFolder() {
  const folder = await store.selectFolder()
  if (!folder) return
  try {
    const res = await store.importProductsFromFolder(folder)
    if (res.success) {
      message.success(`成功导入 ${res.count} 条商品记录`)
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
      shop_profile_id: filters.value.shop_profile_id,
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status,
    })
    message.success(`导出成功：${filename}`)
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
      shop_profile_id: filters.value.shop_profile_id,
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status,
    })
    if (!res.success) {
      message.error('导出抖音 ID 失败')
      return
    }
    if (!res.content) {
      message.warning('当前筛选条件下没有可复制的抖音 ID')
      return
    }
    await navigator.clipboard.writeText(res.content)
    message.success(`已复制 ${res.count} 个抖音商品 ID`)
  } catch (error) {
    message.error(`导出抖音 ID 失败：${error.message}`)
  } finally {
    exporting.value = false
  }
}

async function backfillPrices() {
  try {
    const res = await store.backfillProductPrices({
      shop_profile_id: filters.value.shop_profile_id,
      sku_keyword: filters.value.sku_keyword.trim(),
      douyin_item_id_keyword: filters.value.douyin_item_id_keyword.trim(),
      status: filters.value.status,
    })
    if (res.success) {
      message.success(`回填完成：更新 ${res.updated} 条，跳过 ${res.skipped} 条，失败 ${res.failed} 条`)
      await loadProducts()
    } else {
      message.error('回填失败')
    }
  } catch (error) {
    message.error(`回填失败：${error.message}`)
  }
}

async function deleteItem(item) {
  if (!item?.json_path) {
    message.warning('缺少 json_path，无法删除')
    return
  }
  dialog.warning({
    title: `确认删除：${item.title || item.sku || item.id}`,
    content: '删除后将从商品库中移除该记录，是否继续？',
    positiveText: '确认',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        const res = await store.deleteProductRecord(item.json_path)
        if (res.success) {
          message.success('删除成功')
          if (detail.value?.json_path === item.json_path) {
            detailVisible.value = false
            detail.value = null
          }
          await loadProducts()
        } else {
          message.error(res.message || '删除失败')
        }
      } catch (error) {
        message.error(`删除失败：${error.message}`)
      }
    },
  })
}

async function showDetail(item) {
  if (!item?.json_path) return
  try {
    const res = await store.fetchProductDetail(item.json_path)
    if (!res.success) {
      message.error(res.message || '加载商品详情失败')
      return
    }
    detail.value = { ...item, ...res.data }
    editForm.value = {
      title: detail.value.title || '',
      douyin_title: detail.value.douyin_title || '',
      douyin_url: detail.value.douyin_url || '',
      douyin_item_id: detail.value.douyin_item_id || '',
      status: detail.value.status || detail.value.local_status || 'active',
    }
    detailVisible.value = true
  } catch (error) {
    message.error(`加载详情失败：${error.message}`)
  }
}

async function saveFields() {
  if (!detail.value?.json_path) return
  try {
    const res = await store.updateProductFields(detail.value.json_path, editForm.value.title, editForm.value.douyin_title, editForm.value.douyin_url, editForm.value.douyin_item_id, editForm.value.status)
    if (res.success) {
      message.success('保存成功')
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
      message.success(status === 'off_shelf' ? '已下架该商品' : '已恢复上架')
      if (detail.value?.json_path === item.json_path) {
        detail.value = { ...detail.value, ...res.data }
        editForm.value.status = status
      }
      await loadProducts()
    } else {
      message.error(res.message || '更新状态失败')
    }
  } catch (error) {
    message.error(`更新状态失败：${error.message}`)
  }
}

async function openFolder(item) {
  const folderPath = resolveFolderPath(item)
  if (!folderPath) {
    message.warning('未找到商品目录路径')
    return
  }
  try {
    const res = await store.openProductFolder(folderPath)
    if (!res.success) message.error(res.message || '打开目录失败')
  } catch (error) {
    message.error(`打开目录失败：${error.message}`)
  }
}

async function viewMainImages(item) {
  const folderPath = resolveFolderPath(item)
  if (!folderPath) {
    message.warning('未找到商品目录路径')
    return
  }
  try {
    const res = await store.fetchProductImages(folderPath)
    if (!res.success || !res.images?.length) {
      message.warning('未找到主图')
      return
    }
    mainImages.value = res.images
    mainImageIndex.value = 0
    mainImageVisible.value = true
  } catch (error) {
    message.error(`加载主图失败：${error.message}`)
  }
}

function prevMainImage() {
  if (mainImageIndex.value > 0) {
    mainImageIndex.value--
  }
}

function nextMainImage() {
  if (mainImageIndex.value < mainImages.value.length - 1) {
    mainImageIndex.value++
  }
}

async function viewDetailImages(item) {
  const folderPath = resolveFolderPath(item)
  if (!folderPath) {
    message.warning('未找到商品目录路径')
    return
  }
  try {
    const res = await store.fetchDetailImages(folderPath)
    if (!res.success || !res.images?.length) {
      message.warning('未找到详情图')
      return
    }
    detailImages.value = res.images
    detailImageVisible.value = true
  } catch (error) {
    message.error(`加载详情图失败：${error.message}`)
  }
}

const columns = [
  { title: 'id', key: 'id', width: 80 },
  { title: '店铺', key: 'shop_name', width: 150, ellipsis: { tooltip: true } },
  { title: 'SKU', key: 'sku', width: 140, render: (row) => {
    if (row._isSubItem) {
      return h('div', { style: 'padding-left: 24px; color: #666;' }, `↳ ${row.sku || '-'}`)
    }
    if (row._group_size > 1) {
      const isExpanded = expandedGroups.value.has(row._group_key)
      return h('div', { style: 'display: flex; align-items: center; gap: 4px;' }, [
        h(NButton, { text: true, type: 'primary', size: 'tiny', onClick: () => toggleGroupExpand(row._group_key) }, {
          icon: () => h('span', { style: `transform: rotate(${isExpanded ? 90 : 0}deg); transition: transform 0.2s; display: inline-block;` }, '▶')
        }),
        h('span', {}, row.sku || '-'),
        h(NTag, { size: 'tiny', type: 'warning' }, { default: () => `同款${row._group_size}` }),
      ])
    }
    return row.sku || '-'
  }},
  { title: '来源价', key: 'source_price', width: 90, render: (row) => row.source_price ?? '-' },
  { title: '抖音价', key: 'douyin_price', width: 90, render: (row) => row.douyin_price ?? '-' },
  { title: '抖音商品ID', key: 'douyin_item_id', width: 150, ellipsis: { tooltip: true }, render: (row) => row.douyin_item_id ? h(NButton, { text: true, type: 'primary', onClick: () => copyId(row.douyin_item_id) }, { default: () => row.douyin_item_id }) : '-' },
  { title: '状态', key: 'status', width: 100, render: (row) => h(NTag, { size: 'small', round: true, type: row.status === 'off_shelf' ? 'default' : 'success' }, { default: () => row.status === 'off_shelf' ? '已下架' : '上架中' }) },
  { title: '预览', key: 'preview', width: 70, render: (row) => {
    if (!row.preview_url) return null
    return h('div', { class: 'preview-clickable', onClick: () => viewMainImages(row) }, [
      h(NImage, {
        width: 50,
        height: 50,
        objectFit: 'cover',
        src: row.preview_url,
        previewDisabled: true,
      })
    ])
  }},
  { title: '标题', key: 'title', ellipsis: { tooltip: true } },
  { title: '操作', key: 'actions', width: 280, render: (row) => {
    if (row._isSubItem) {
      return h(NSpace, { size: 6, wrap: true }, { default: () => [
        h(NButton, { size: 'tiny', secondary: true, type: 'info', onClick: () => showDetail(row) }, { default: () => '详情' }),
        h(NButton, { size: 'tiny', secondary: true, onClick: () => viewDetailImages(row) }, { default: () => '详情图' }),
        h(NButton, { size: 'tiny', secondary: true, onClick: () => openFolder(row) }, { default: () => '目录' }),
        h(NButton, { size: 'tiny', secondary: true, type: row.status === 'off_shelf' ? 'success' : 'warning', onClick: () => setStatus(row, row.status === 'off_shelf' ? 'active' : 'off_shelf') }, { default: () => row.status === 'off_shelf' ? '上架' : '下架' }),
        h(NButton, { size: 'tiny', secondary: true, type: 'error', onClick: () => deleteItem(row) }, { default: () => '删除' }),
      ]})
    }
    return h(NSpace, { size: 6, wrap: true }, { default: () => [
      h(NButton, { size: 'tiny', secondary: true, type: 'info', onClick: () => showDetail(row) }, { default: () => '详情' }),
      h(NButton, { size: 'tiny', secondary: true, onClick: () => viewDetailImages(row) }, { default: () => '详情图' }),
      h(NButton, { size: 'tiny', secondary: true, onClick: () => openFolder(row) }, { default: () => '目录' }),
      h(NButton, { size: 'tiny', secondary: true, type: row.status === 'off_shelf' ? 'success' : 'warning', onClick: () => setStatus(row, row.status === 'off_shelf' ? 'active' : 'off_shelf') }, { default: () => row.status === 'off_shelf' ? '上架' : '下架' }),
      h(NButton, { size: 'tiny', secondary: true, type: 'error', onClick: () => deleteItem(row) }, { default: () => '删除' }),
    ]})
  }},
]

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
<!--            <div class="page-kicker">商品管理</div>-->
<!--            <h2 class="page-title">管理商品状态、价格与抖音信息</h2>-->
<!--            <NThing title="商品管理" description="管理商品状态、价格与抖音信息" />-->

            <NThing>
              <template #header>
                <div class="text-2xl font-semibold text-slate-900">商品管理</div>
              </template>
              <template #description>
                <div class="text-sm text-slate-500">管理商品状态、价格与抖音信息。</div>
              </template>
            </NThing>
          </div>
          <NSpace wrap class="action-toolbar">
            <NButton secondary @click="importFromFolder">导入目录</NButton>
            <NButton type="warning" @click="backfillPrices">价格回填</NButton>
            <NButton type="info" :loading="exporting" @click="exportDouyinIds">导出抖音 ID</NButton>
            <NButton type="success" :loading="exporting" @click="exportExcel">导出 Excel</NButton>
            <NButton type="primary" :loading="loading" @click="loadProducts">刷新</NButton>
          </NSpace>
        </div>
      </template>

      <NForm label-placement="top" class="filter-form">
        <div class="filter-toolbar">
          <NFormItem label="店铺" size="small" class="filter-field filter-field-shop">
            <NSelect v-model:value="filters.shop_profile_id" size="small" :options="shopSelectOptions" @update:value="refreshList" />
          </NFormItem>
          <NFormItem label="SKU" size="small" class="filter-field filter-field-sku">
            <NInput v-model:value="filters.sku_keyword" size="small" placeholder="输入 SKU 关键词" @keyup.enter="refreshList" />
          </NFormItem>
          <NFormItem label="抖音商品 ID" size="small" class="filter-field filter-field-douyin">
            <NInput v-model:value="filters.douyin_item_id_keyword" size="small" placeholder="输入抖音 ID 关键词" @keyup.enter="refreshList" />
          </NFormItem>
          <NFormItem label="状态" size="small" class="filter-field filter-field-status">
            <NSelect v-model:value="filters.status" size="small" :options="statusOptions" @update:value="refreshList" />
          </NFormItem>
          <NFormItem label="来源价区间" size="small" class="filter-field filter-field-price">
            <NSpace>
              <NInputNumber v-model:value="filters.source_price_min" size="small" placeholder="最低" :show-button="false" style="width: 80px" @keyup.enter="refreshList" />
              <span style="line-height: 24px">-</span>
              <NInputNumber v-model:value="filters.source_price_max" size="small" placeholder="最高" :show-button="false" style="width: 80px" @keyup.enter="refreshList" />
            </NSpace>
          </NFormItem>
          <NFormItem label="操作" size="small" class="filter-field filter-field-actions">
            <NSpace wrap>
              <NSwitch v-model:value="mergeSameSku" size="small" @update:value="refreshList">
                <template #checked>合并同款</template>
                <template #unchecked>显示全部</template>
              </NSwitch>
              <NButton size="small" type="primary" @click="refreshList">查询</NButton>
              <NButton size="small" secondary @click="resetFilters">重置</NButton>
            </NSpace>
          </NFormItem>
        </div>
      </NForm>

      <div v-if="!isMobile" class="table-wrap">
        <NDataTable :columns="columns" :data="displayItems" :loading="loading" :bordered="false" :single-line="false" size="small" :row-key="(row) => row.id" />
      </div>

      <div v-else class="mobile-list">
        <NCard v-for="item in items" :key="item.json_path" size="small" class="mobile-item-card">
          <NThing :title="item.title || '未命名商品'" :description="item.shop_name || '未知店铺'">
            <template #header-extra>
              <NTag :type="item.status === 'off_shelf' ? 'default' : 'success'" round size="small">{{ item.status === 'off_shelf' ? '已下架' : '上架中' }}</NTag>
            </template>
            <div class="mobile-item-meta">
              <div>id：{{ item.id || '-' }}</div>
              <div>SKU：{{ item.sku || '-' }}</div>
              <div>来源价：{{ item.source_price ?? '-' }}</div>
              <div>抖音价：{{ item.douyin_price ?? '-' }}</div>
              <div>抖音 ID：{{ item.douyin_item_id || '-' }}</div>
            </div>
            <NSpace wrap class="mobile-item-actions">
              <NButton size="small" secondary type="info" @click="showDetail(item)">详情</NButton>
              <NButton size="small" secondary @click="openFolder(item)">打开目录</NButton>
              <NButton size="small" secondary :type="item.status === 'off_shelf' ? 'success' : 'warning'" @click="setStatus(item, item.status === 'off_shelf' ? 'active' : 'off_shelf')">{{ item.status === 'off_shelf' ? '恢复上架' : '下架' }}</NButton>
              <NButton size="small" secondary type="error" @click="deleteItem(item)">删除</NButton>
            </NSpace>
          </NThing>
        </NCard>
        <NEmpty v-if="!items.length && !loading" description="暂无数据" />
      </div>

      <div class="pagination-bar">
        <div class="pagination-total">共 {{ pagination.total }} 条</div>
        <NPagination :page="pagination.page" :page-size="pagination.pageSize" :item-count="pagination.total" :page-slot="5" @update:page="changePage" />
      </div>
    </NCard>

    <NModal v-model:show="detailVisible" preset="card" title="商品详情" :bordered="false" :style="{ width: 'min(640px, calc(100vw - 40px))', maxHeight: 'calc(100vh - 48px)' }" content-style="max-height: calc(100vh - 140px); overflow: auto;">
      <NForm label-placement="top">
        <NFormItem label="id" size="small"><NInput :value="String(detail?.id || '-')" readonly /></NFormItem>
        <NFormItem label="店铺" size="small"><NInput :value="detail?.shop_name || '-'" readonly /></NFormItem>
        <NFormItem label="SKU" size="small"><NInput :value="detail?.sku || '-'" readonly /></NFormItem>
        <NFormItem label="商品标题" size="small"><NInput v-model:value="editForm.title" /></NFormItem>
        <NFormItem label="抖音标题" size="small"><NInput v-model:value="editForm.douyin_title" /></NFormItem>
        <NFormItem label="抖音商品 ID" size="small"><NInput v-model:value="editForm.douyin_item_id" /></NFormItem>
        <NFormItem label="状态" size="small"><NSelect v-model:value="editForm.status" :options="statusOptions.slice(1)" /></NFormItem>
        <NFormItem label="抖音链接" size="small"><NInput v-model:value="editForm.douyin_url" type="textarea" :autosize="{ minRows: 3, maxRows: 5 }" /></NFormItem>
        <NFormItem label="本地目录" size="small"><NInput :value="resolveFolderPath(detail) || '-'" readonly type="textarea" :autosize="{ minRows: 2, maxRows: 4 }" /></NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end" wrap>
          <NButton secondary @click="detailVisible = false">取消</NButton>
          <NButton secondary @click="openFolder(detail)">打开目录</NButton>
          <NButton type="primary" @click="saveFields">保存</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="mainImageVisible" :mask-closable="true" preset="card" title="商品主图" :bordered="false" :style="{ width: 'min(90vw, 1200px)', height: 'min(85vh, 800px)' }" content-style="height: calc(100% - 60px); display: flex; flex-direction: column; align-items: center; justify-content: center; background: #1a1a1a; padding: 20px;">
      <div class="main-image-viewer">
        <div class="main-image-container">
          <img v-if="mainImages.length > 0" :src="mainImages[mainImageIndex]" :alt="`主图 ${mainImageIndex + 1}`" class="main-image" />
          <div v-if="mainImages.length > 1" class="image-counter">{{ mainImageIndex + 1 }} / {{ mainImages.length }}</div>
        </div>
        <div v-if="mainImages.length > 1" class="main-image-nav">
          <NButton :disabled="mainImageIndex <= 0" @click="prevMainImage">上一张</NButton>
          <NButton :disabled="mainImageIndex >= mainImages.length - 1" @click="nextMainImage">下一张</NButton>
        </div>
      </div>
    </NModal>

    <NModal v-model:show="detailImageVisible" :mask-closable="true" preset="card" title="商品详情图" :bordered="false" :style="{ width: 'min(60vw, 800px)', height: 'min(90vh, 900px)' }" content-style="height: calc(100% - 60px); overflow-y: auto; padding: 16px;">
      <div class="detail-images">
        <img v-for="(img, idx) in detailImages" :key="idx" :src="img" :alt="`详情图 ${idx + 1}`" class="detail-image" />
      </div>
    </NModal>
  </div>
</template>

<style scoped>
.product-manager { width: 100%; }
.page-card, .mobile-item-card { border-radius: 20px; box-shadow: 0 12px 32px rgba(15,23,42,0.08); }
.page-header { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }
.action-toolbar { justify-content:flex-end; }
.page-kicker { font-size:12px; color:#64748b; letter-spacing:.08em; text-transform:uppercase; margin-bottom:6px; }
.page-title { margin:0; font-size:22px; line-height:1.3; font-weight:700; color:#0f172a; }
.filter-form { margin-top: 16px; }
.filter-toolbar { display:flex; flex-wrap:wrap; gap:12px 16px; align-items:flex-end; }
.filter-field { margin-bottom:0; }
.filter-field-shop { min-width:180px; flex:1 1 180px; }
.preview-clickable { cursor: pointer; border-radius: 4px; overflow: hidden; }
.preview-clickable:hover { opacity: 0.8; }
.filter-field-sku { min-width:160px; flex:1 1 160px; }
.filter-field-douyin { min-width:200px; flex:1 1 220px; }
.filter-field-status { width:140px; flex:0 0 140px; }
.filter-field-actions { flex:0 0 auto; }
.table-wrap { margin-top:16px; }
.mobile-list { display:none; }
.mobile-item-meta { margin-top:12px; display:grid; gap:8px; font-size:13px; color:#475569; }
.mobile-item-actions { margin-top:12px; }
.pagination-bar { margin-top:16px; display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }
.pagination-total { font-size:13px; color:#64748b; }
@media (max-width: 960px) {
  .table-wrap { display:none; }
  .mobile-list { display:flex; flex-direction:column; gap:12px; margin-top:16px; }
  .filter-field, .filter-field-shop, .filter-field-sku, .filter-field-douyin, .filter-field-status, .filter-field-actions { width:100%; min-width:0; flex:1 1 100%; }
  .action-toolbar { justify-content:flex-start; }
  .action-toolbar :deep(.n-button), .mobile-item-actions :deep(.n-button) { width:100%; }
}
.main-image-viewer { display: flex; flex-direction: column; align-items: center; gap: 16px; height: 100%; width: 100%; overflow: hidden; }
.main-image-container { flex: 1; display: flex; align-items: center; justify-content: center; position: relative; width: 100%; max-height: 100%; overflow: hidden; }
.main-image { max-width: 100%; max-height: 100%; width: auto; height: auto; object-fit: contain; border-radius: 8px; }
.image-counter { position: absolute; bottom: 8px; left: 50%; transform: translateX(-50%); background: rgba(0,0,0,0.6); color: white; padding: 4px 12px; border-radius: 12px; font-size: 13px; }
.main-image-nav { flex-shrink: 0; }
.detail-images { display: flex; flex-direction: column; gap: 12px; width: 100%; }
.detail-image { width: 100%; border-radius: 8px; }
</style>
