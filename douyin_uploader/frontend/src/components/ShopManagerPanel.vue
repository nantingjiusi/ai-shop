<script setup>
import { computed, h, onMounted, ref } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NCheckbox,
  NDataTable,
  NEmpty,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NPagination,
  NSpace,
  NTag, NThing,
  useDialog,
  useMessage,
} from 'naive-ui'
import { useAppStore } from '../stores/app'
import ShopDetailsModal from './ShopDetailsModal.vue'

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()

const shops = ref({})
const loading = ref(false)
const saving = ref(false)
const editingVisible = ref(false)
const previewVisible = ref(false)
const testingTitleSource = ref(false)
const titleSourceTestResult = ref(null)
const detailsModalVisible = ref(false)
const detailsModalShopId = ref('')
const detailsModalShopName = ref('')
const shopContactSummaries = ref({})

const pagination = ref({ page: 1, pageSize: 10 })
const form = ref(createEmptyForm())

function createEmptyForm() {
  return {
    shop_id: '',
    shop_name: '',
    extra_prompt: '',
    title_prompt: '',
    require_menswear: false,
    required_keywords_text: '',
    attributes: [],
    remove_attribute_keys_text: '',
    attribute_key_mappings: [],
    title_source_configs: defaultTitleSourceConfigs(),
    title_source_test_json_path: '',
  }
}

function defaultTitleSourceConfigs() {
  return [
    { id: 'title', label: '标题', enabled: true, path: 'title' },
    { id: 'main_text', label: '主图文案', enabled: true, path: 'images.main[].text_cn' },
    { id: 'detail_text', label: '详情文案', enabled: true, path: 'images.detail[].text_cn' },
    { id: 'attributes', label: '属性描述', enabled: true, path: 'dom.attributes[]' },
  ]
}

function parseCommaText(text) {
  return (text || '').split(/[,\n，；;]/).map((item) => item.trim()).filter(Boolean)
}

function formatCommaText(list) {
  return (list || []).join('，')
}

function normalizeTitleSources(list) {
  const incoming = Array.isArray(list) ? list : []
  const map = Object.fromEntries(incoming.map((item) => [item.id, item]))
  return defaultTitleSourceConfigs().map((item) => ({
    ...item,
    enabled: map[item.id]?.enabled ?? item.enabled,
    path: map[item.id]?.path || item.path,
  }))
}

function cleanAttributes(list) {
  return (list || []).filter((item) => item.key && item.value)
}

function cleanMappings(list) {
  return (list || []).filter((item) => item.source_key && item.target_key)
}

function addAttrRow() { form.value.attributes.push({ key: '', value: '' }) }
function removeAttrRow(index) { form.value.attributes.splice(index, 1) }
function addMappingRow() { form.value.attribute_key_mappings.push({ source_key: '', target_key: '' }) }
function removeMappingRow(index) { form.value.attribute_key_mappings.splice(index, 1) }

const shopRows = computed(() =>
  Object.entries(shops.value || {}).map(([key, value]) => ({
    key,
    shop_id: value.shop_id || key,
    shop_name: value.shop_name || key,
    required_keywords: formatCommaText(value.required_keywords || []),
    require_menswear: value.require_menswear ? '是' : '否',
    attributes_count: Array.isArray(value.attributes) ? value.attributes.length : 0,
    mappings_count: Array.isArray(value.attribute_key_mappings) ? value.attribute_key_mappings.length : 0,
    title_sources_count: Array.isArray(value.title_source_configs) ? value.title_source_configs.filter((item) => item.enabled).length : 0,
  }))
)

const pagedRows = computed(() => {
  const start = (pagination.value.page - 1) * pagination.value.pageSize
  return shopRows.value.slice(start, start + pagination.value.pageSize)
})

const totalPages = computed(() => Math.max(1, Math.ceil(shopRows.value.length / pagination.value.pageSize)))

function changePage(page) {
  const nextPage = Number(page || 1)
  if (nextPage < 1 || nextPage > totalPages.value) return
  pagination.value.page = nextPage
}

const tableColumns = [
  { title: '店铺名称', key: 'shop_name', ellipsis: { tooltip: true } },
  { title: '店铺 ID', key: 'shop_id', width: 140, ellipsis: { tooltip: true } },
  { title: '必含关键词', key: 'required_keywords', minWidth: 180, ellipsis: { tooltip: true } },
  { title: '男装限定', key: 'require_menswear', width: 80 },
  { title: '属性数量', key: 'attributes_count', width: 90, render: (row) => `${row.attributes_count} 条` },
  { title: '映射数量', key: 'mappings_count', width: 90, render: (row) => `${row.mappings_count} 条` },
  { title: '标题源', key: 'title_sources_count', width: 90, render: (row) => `${row.title_sources_count} 个` },
  { title: '联系方式', key: 'contacts', width: 180, render: (row) => formatContactSummary(shopContactSummaries[row.key]) },
  {
    title: '操作', key: 'actions', width: 220,
    render: (row) => h(NSpace, { size: 8 }, {
      default: () => [
        h(NButton, { size: 'small', secondary: true, type: 'info', onClick: () => selectShop(row.key) }, { default: () => '编辑' }),
        h(NButton, { size: 'small', secondary: true, type: 'warning', onClick: () => openDetailsModal(row.key) }, { default: () => '详情' }),
        h(NButton, { size: 'small', secondary: true, type: 'error', onClick: () => removeShop(row.key) }, { default: () => '删除' }),
      ],
    }),
  },
]

async function loadShops() {
  loading.value = true
  try {
    shops.value = await store.fetchShops()
    const maxPage = Math.max(1, Math.ceil(Object.keys(shops.value || {}).length / pagination.value.pageSize))
    if (pagination.value.page > maxPage) pagination.value.page = maxPage
    await loadContactSummaries()
  } catch (error) {
    message.error(`加载店铺失败：${error.message}`)
  } finally {
    loading.value = false
  }
}

async function loadContactSummaries() {
  const keys = Object.keys(shops.value || {})
  const summaries = {}
  for (const key of keys) {
    try {
      const res = await fetch(`/api/shop-contacts/${key}/summary`)
      const data = await res.json()
      summaries[key] = data.summary || { total: 0, by_type: {} }
    } catch (e) {
      summaries[key] = { total: 0, by_type: {} }
    }
  }
  shopContactSummaries.value = summaries
}

function openDetailsModal(shopKey) {
  detailsModalShopId.value = shopKey
  detailsModalShopName.value = shops.value[shopKey]?.shop_name || shopKey
  detailsModalVisible.value = true
}

function formatContactSummary(summary) {
  const parts = []
  for (const [type, info] of Object.entries(summary?.by_type || {})) {
    parts.push(`${info.icon}${info.count}`)
  }
  return parts.length > 0 ? parts.join(' ') : '暂无'
}

function openCreateModal() {
  form.value = createEmptyForm()
  titleSourceTestResult.value = null
  editingVisible.value = true
}

function selectShop(name) {
  const shop = shops.value[name]
  if (!shop) return
  form.value = {
    shop_id: shop.shop_id || '',
    shop_name: shop.shop_name || name,
    extra_prompt: shop.extra_prompt || '',
    title_prompt: shop.title_prompt || shop.extra_prompt || '',
    require_menswear: !!shop.require_menswear,
    required_keywords_text: formatCommaText(shop.required_keywords || []),
    attributes: Array.isArray(shop.attributes) ? shop.attributes.map((item) => ({ key: item.key || '', value: item.value || '' })) : [],
    remove_attribute_keys_text: formatCommaText(shop.remove_attribute_keys || []),
    attribute_key_mappings: Array.isArray(shop.attribute_key_mappings) ? shop.attribute_key_mappings.map((item) => ({ source_key: item.source_key || '', target_key: item.target_key || '' })) : [],
    title_source_configs: normalizeTitleSources(shop.title_source_configs),
    title_source_test_json_path: '',
  }
  titleSourceTestResult.value = null
  editingVisible.value = true
}

async function saveShop() {
  if (!form.value.shop_name.trim()) {
    message.warning('请输入店铺名称')
    return
  }
  saving.value = true
  try {
    shops.value = await store.upsertShop({
      shop_id: form.value.shop_id || undefined,
      shop_name: form.value.shop_name.trim(),
      extra_prompt: form.value.extra_prompt || '',
      title_prompt: form.value.title_prompt || '',
      require_menswear: !!form.value.require_menswear,
      required_keywords: parseCommaText(form.value.required_keywords_text),
      attributes: cleanAttributes(form.value.attributes),
      remove_attribute_keys: parseCommaText(form.value.remove_attribute_keys_text),
      attribute_key_mappings: cleanMappings(form.value.attribute_key_mappings),
      title_source_configs: normalizeTitleSources(form.value.title_source_configs),
    })
    message.success('店铺保存成功')
    editingVisible.value = false
    await loadShops()
  } catch (error) {
    message.error(`保存店铺失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function removeShop(name) {
  dialog.warning({
    title: `确认删除店铺：${name}`,
    content: '删除后将移除该店铺配置，是否继续？',
    positiveText: '确认',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        shops.value = await store.deleteShop(name)
        message.success('删除成功')
        await loadShops()
      } catch (error) {
        message.error(`删除失败：${error.message}`)
      }
    },
  })
}

async function chooseTitleSourceJson() {
  try {
    const filePath = await store.selectInfoJson()
    if (filePath) form.value.title_source_test_json_path = filePath
  } catch (error) {
    message.error(`选择 info.json 失败：${error.message}`)
  }
}

async function testTitleSource() {
  if (!form.value.title_source_test_json_path.trim()) {
    message.warning('请先选择测试用 info.json')
    return
  }
  testingTitleSource.value = true
  try {
    titleSourceTestResult.value = await store.testTitleSourceExtraction(form.value.title_source_test_json_path.trim(), normalizeTitleSources(form.value.title_source_configs))
    previewVisible.value = true
    message.success('标题来源测试完成')
  } catch (error) {
    message.error(`测试失败：${error.message}`)
  } finally {
    testingTitleSource.value = false
  }
}

onMounted(loadShops)
</script>

<template>
  <div class="shop-manager">
    <NCard :bordered="false" class="panel-card">
      <template #header>
        <div class="panel-header">
          <div>
<!--            <div class="panel-kicker">店铺配置</div>-->
<!--            <h2 class="panel-title">店铺规则管理</h2>-->
<!--            <div class="panel-subtitle">维护不同店铺的标题生成、属性映射和筛选规则，提升上新一致性。</div>-->
<!--            <NThing title="商家管理" description="店铺规则管理、维护不同店铺的标题生成、属性映射和筛选规则，提升上新一致性" />-->
            <NThing>
              <template #header>
                <div class="text-2xl font-semibold text-slate-900">商家管理</div>
              </template>
              <template #description>
                <div class="text-sm text-slate-500">店铺规则管理、维护不同店铺的标题生成、属性映射和筛选规则，提升上新一致性。</div>
              </template>
            </NThing>
          </div>
          <NSpace wrap>
            <NButton secondary :loading="loading" @click="loadShops">刷新</NButton>
            <NButton type="primary" @click="openCreateModal">新建店铺</NButton>
          </NSpace>
        </div>
      </template>

      <NAlert type="info" :show-icon="false" class="mb-4 rounded-2xl">
        支持按店铺维度定义必含关键词、属性映射和标题来源路径，采集和上传环节会自动读取这些配置。
      </NAlert>

      <div class="desktop-table">
        <NDataTable :columns="tableColumns" :data="pagedRows" :loading="loading" :bordered="false" :single-line="false" size="small" />
      </div>

      <div class="mobile-list">
        <NCard v-for="row in pagedRows" :key="row.key" size="small" class="shop-item-card">
          <div class="shop-item">
            <div>
              <div class="shop-item__title">{{ row.shop_name }}</div>
              <div class="shop-item__meta">店铺 ID：{{ row.shop_id }}</div>
              <div class="shop-item__meta">必含关键词：{{ row.required_keywords || '未设置' }}</div>
              <div class="shop-item__meta">男装限定：{{ row.require_menswear }}</div>
              <div class="shop-item__meta">属性数量：{{ row.attributes_count }} 条</div>
              <div class="shop-item__meta">映射数量：{{ row.mappings_count }} 条</div>
              <div class="shop-item__meta">标题来源：{{ row.title_sources_count }} 个</div>
              <div class="shop-item__meta">联系方式：{{ formatContactSummary(shopContactSummaries[row.key]) }}</div>
            </div>
            <NSpace>
              <NButton size="small" secondary type="info" @click="selectShop(row.key)">编辑</NButton>
              <NButton size="small" secondary type="warning" @click="openDetailsModal(row.key)">详情</NButton>
              <NButton size="small" secondary type="error" @click="removeShop(row.key)">删除</NButton>
            </NSpace>
          </div>
        </NCard>
        <NEmpty v-if="!pagedRows.length && !loading" description="暂无店铺配置" />
      </div>

      <div class="pagination-bar">
        <div class="pagination-total">共 {{ shopRows.length }} 条</div>
        <NPagination :page="pagination.page" :page-size="pagination.pageSize" :item-count="shopRows.length" :page-slot="5" @update:page="changePage" />
      </div>
    </NCard>

    <NModal v-model:show="editingVisible" preset="card" title="编辑店铺配置" :bordered="false" :style="{ width: 'min(760px, calc(100vw - 40px))', maxHeight: 'calc(100vh - 48px)' }" content-style="max-height: calc(100vh - 140px); overflow: auto;">
      <NForm label-placement="top">
        <NFormItem label="店铺名称"><NInput v-model:value="form.shop_name" placeholder="请输入店铺名称" /></NFormItem>
        <NFormItem label="店铺 ID（可选）"><NInput v-model:value="form.shop_id" placeholder="不填时默认使用店铺名称" /></NFormItem>
        <NFormItem label="商品标题必含关键词"><NInput v-model:value="form.required_keywords_text" placeholder="多个关键词用逗号分隔" /></NFormItem>
        <NFormItem label="是否强制男装"><NCheckbox v-model:checked="form.require_menswear">是</NCheckbox></NFormItem>
        <NFormItem label="额外提示词"><NInput v-model:value="form.extra_prompt" placeholder="用于标题生成的补充要求" /></NFormItem>
        <NFormItem label="标题生成提示词"><NInput v-model:value="form.title_prompt" type="textarea" :autosize="{ minRows: 4, maxRows: 8 }" /></NFormItem>

        <NCard size="small" class="sub-card" title="标题来源配置">
          <div class="mapping-list">
            <div v-for="(row, idx) in form.title_source_configs" :key="row.id || idx" class="title-source-row">
              <NCheckbox v-model:checked="row.enabled">{{ row.label }}</NCheckbox>
              <NInput v-model:value="row.path" placeholder="填写 JSON 路径，例如 images.main[].text_cn" />
            </div>
          </div>
        </NCard>

        <NCard size="small" class="sub-card top-space" title="标题来源测试">
          <NSpace justify="space-between" align="center" wrap>
            <span class="sub-card-extra">选择一个商品 info.json 预览提取结果</span>
            <NButton type="primary" :loading="testingTitleSource" @click="testTitleSource">开始测试</NButton>
          </NSpace>
          <div class="test-row top-space">
            <NInput v-model:value="form.title_source_test_json_path" placeholder="请选择 info.json 文件路径" />
            <NButton secondary @click="chooseTitleSourceJson">选择文件</NButton>
          </div>
        </NCard>

        <NCard size="small" class="sub-card top-space" title="属性映射">
          <template #header-extra><NButton text type="primary" @click="addAttrRow">新增一行</NButton></template>
          <NEmpty v-if="form.attributes.length === 0" description="暂无属性配置" />
          <div v-else class="mapping-list">
            <div v-for="(row, idx) in form.attributes" :key="idx" class="mapping-row">
              <NInput v-model:value="row.key" placeholder="属性名" />
              <NInput v-model:value="row.value" placeholder="属性值" />
              <NButton text type="error" @click="removeAttrRow(idx)">删除</NButton>
            </div>
          </div>
        </NCard>

        <NCard size="small" class="sub-card top-space" title="字段键映射">
          <template #header-extra><NButton text type="primary" @click="addMappingRow">新增一行</NButton></template>
          <NEmpty v-if="form.attribute_key_mappings.length === 0" description="暂无键映射配置" />
          <div v-else class="mapping-list">
            <div v-for="(row, idx) in form.attribute_key_mappings" :key="idx" class="mapping-row">
              <NInput v-model:value="row.source_key" placeholder="17源字段键" />
              <NInput v-model:value="row.target_key" placeholder="目标字段键" />
              <NButton text type="error" @click="removeMappingRow(idx)">删除</NButton>
            </div>
          </div>
        </NCard>

        <NFormItem label="需忽略的属性 Key（逗号分隔）" class="top-space"><NInput v-model:value="form.remove_attribute_keys_text" placeholder="多个 key 用逗号分隔" /></NFormItem>
      </NForm>
      <template #footer>
        <NSpace justify="end" wrap>
          <NButton secondary @click="editingVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="saveShop">保存配置</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="previewVisible" preset="card" title="标题来源测试结果" :bordered="false" :style="{ width: 'min(720px, calc(100vw - 40px))', maxHeight: 'calc(100vh - 48px)' }" content-style="max-height: calc(100vh - 140px); overflow: auto;">
      <div v-if="titleSourceTestResult" class="preview-body">
        <div class="preview-meta">测试文件：{{ titleSourceTestResult.json_path }}</div>
        <div class="preview-list">
          <NCard v-for="item in titleSourceTestResult.items" :key="item.id" size="small" class="preview-item-card">
            <NSpace justify="space-between" align="center">
              <div class="preview-item-title">{{ item.label }}</div>
              <NTag :type="item.enabled ? 'success' : 'default'" round size="small">{{ item.enabled ? `已启用，提取 ${item.count} 条` : '未启用' }}</NTag>
            </NSpace>
            <div class="preview-item-path">路径：{{ item.path || '-' }}</div>
            <div v-if="item.values && item.values.length" class="preview-values">
              <div v-for="(value, idx) in item.values" :key="`${item.id}-${idx}`">{{ value }}</div>
            </div>
            <NEmpty v-else description="暂无提取内容" />
          </NCard>
        </div>
        <NCard size="small" class="preview-item-card">
          <div class="preview-item-title">合并结果</div>
          <div v-if="titleSourceTestResult.combined && titleSourceTestResult.combined.length" class="preview-values">
            <div v-for="(value, idx) in titleSourceTestResult.combined" :key="`combined-${idx}`">{{ value }}</div>
          </div>
          <NEmpty v-else description="当前配置未提取到内容" />
        </NCard>
      </div>
    </NModal>
  </div>

  <ShopDetailsModal
    :show="detailsModalVisible"
    :shop-id="detailsModalShopId"
    :shop-name="detailsModalShopName"
    @update:show="(val) => detailsModalVisible = val"
  />
</template>

<style scoped>
.shop-manager { width: 100%; }
.panel-card, .shop-item-card, .preview-item-card { border-radius: 20px; box-shadow: 0 12px 32px rgba(15,23,42,0.08); }
.panel-header { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }
.panel-kicker { font-size:12px; color:#64748b; letter-spacing:.08em; text-transform:uppercase; margin-bottom:6px; }
.panel-title { margin:0; font-size:22px; line-height:1.3; font-weight:700; color:#0f172a; }
.panel-subtitle { margin-top:8px; font-size:13px; color:#64748b; }
.sub-card { background:#f8fafc; }
.sub-card-extra { font-size:12px; color:#64748b; }
.top-space { margin-top:16px; }
.desktop-table { display:block; }
.mobile-list { display:none; }
.shop-item { display:flex; justify-content:space-between; gap:12px; }
.shop-item__title { font-size:16px; font-weight:600; color:#0f172a; }
.shop-item__meta { margin-top:6px; font-size:13px; color:#64748b; }
.mapping-list { display:flex; flex-direction:column; gap:12px; }
.mapping-row { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto; gap:12px; align-items:center; }
.title-source-row { display:grid; grid-template-columns:180px minmax(0,1fr); gap:12px; align-items:center; }
.test-row { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:12px; }
.preview-body { display:flex; flex-direction:column; gap:16px; }
.preview-meta, .preview-item-path { font-size:12px; color:#64748b; }
.preview-list { display:flex; flex-direction:column; gap:12px; }
.preview-item-title { font-size:14px; font-weight:600; color:#0f172a; }
.preview-values { margin-top:10px; display:flex; flex-direction:column; gap:8px; font-size:13px; color:#334155; word-break:break-all; }
.pagination-bar { margin-top:16px; display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }
.pagination-total { font-size:13px; color:#64748b; }
@media (max-width: 960px) {
  .desktop-table { display:none; }
  .mobile-list { display:flex; flex-direction:column; gap:12px; }
  .shop-item, .mapping-row, .title-source-row, .test-row { display:grid; grid-template-columns:1fr; }
}
</style>
