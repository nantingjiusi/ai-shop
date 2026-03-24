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
  NGrid,
  NGridItem,
  NInput,
  NModal,
  NPagination,
  NSpace,
  NTag,
  useDialog,
  useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app'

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

const pagination = ref({
  page: 1,
  pageSize: 8
})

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
    title_source_test_json_path: ''
  }
}

function defaultTitleSourceConfigs() {
  return [
    { id: 'title', label: '标题', enabled: true, path: 'title' },
    { id: 'main_text', label: '主图文字', enabled: true, path: 'images.main[].text_cn' },
    { id: 'detail_text', label: '详情图文字', enabled: true, path: 'images.detail[].text_cn' },
    { id: 'attributes', label: '属性', enabled: true, path: 'dom.attributes[]' }
  ]
}

function parseKeywords(text) {
  return (text || '')
    .split(/[，,\s]+/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function formatKeywords(list) {
  return (list || []).join(', ')
}

function cleanAttributes(attrs) {
  return (attrs || []).filter((item) => item.key && item.value)
}

function cleanMappings(mappings) {
  return (mappings || []).filter((row) => row.source_key && row.target_key)
}

function normalizeTitleSourceConfigs(configs) {
  const current = Array.isArray(configs) ? configs : []
  const incomingMap = Object.fromEntries(current.map((item) => [item.id, item]))
  return defaultTitleSourceConfigs().map((item) => ({
    ...item,
    enabled: incomingMap[item.id]?.enabled ?? item.enabled,
    path: incomingMap[item.id]?.path || item.path
  }))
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

const shopRows = computed(() =>
  Object.entries(shops.value || {}).map(([key, value]) => ({
    key,
    shop_id: value.shop_id || key,
    shop_name: value.shop_name || key,
    title_prompt: value.title_prompt || value.extra_prompt || '-',
    required_keywords: (value.required_keywords || []).join('、') || '-',
    require_menswear: value.require_menswear ? '是' : '否',
    attributes_count: Array.isArray(value.attributes) ? value.attributes.length : 0,
    mappings_count: Array.isArray(value.attribute_key_mappings) ? value.attribute_key_mappings.length : 0,
    title_sources_count: Array.isArray(value.title_source_configs)
      ? value.title_source_configs.filter((item) => item.enabled).length
      : 0
  }))
)

const pagedRows = computed(() => {
  const start = (pagination.value.page - 1) * pagination.value.pageSize
  return shopRows.value.slice(start, start + pagination.value.pageSize)
})

const totalPages = computed(() => Math.max(1, Math.ceil(shopRows.value.length / pagination.value.pageSize)))

const tableColumns = [
  { title: '店铺名称', key: 'shop_name', ellipsis: { tooltip: true } },
  { title: '店铺ID', key: 'shop_id', width: 140, ellipsis: { tooltip: true } },
  { title: '标题必含词', key: 'required_keywords', minWidth: 180, ellipsis: { tooltip: true } },
  { title: '男装', key: 'require_menswear', width: 80 },
  { title: '属性补充', key: 'attributes_count', width: 90, render: (row) => `${row.attributes_count} 项` },
  { title: '字段映射', key: 'mappings_count', width: 90, render: (row) => `${row.mappings_count} 项` },
  { title: '标题来源', key: 'title_sources_count', width: 90, render: (row) => `${row.title_sources_count} 项` },
  {
    title: '操作',
    key: 'actions',
    width: 170,
    render: (row) =>
      h(
        NSpace,
        { size: 8 },
        {
          default: () => [
            h(NButton, { size: 'small', secondary: true, type: 'info', onClick: () => selectShop(row.key) }, { default: () => '编辑' }),
            h(NButton, { size: 'small', secondary: true, type: 'error', onClick: () => removeShop(row.key) }, { default: () => '删除' })
          ]
        }
      )
  }
]

async function loadShops() {
  loading.value = true
  try {
    shops.value = await store.fetchShops()
    const maxPage = Math.max(1, Math.ceil(Object.keys(shops.value || {}).length / pagination.value.pageSize))
    if (pagination.value.page > maxPage) {
      pagination.value.page = maxPage
    }
  } catch (error) {
    message.error(`加载失败：${error.message}`)
  } finally {
    loading.value = false
  }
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
    required_keywords_text: formatKeywords(shop.required_keywords || []),
    attributes: Array.isArray(shop.attributes) ? shop.attributes.map((item) => ({ key: item.key || '', value: item.value || '' })) : [],
    remove_attribute_keys_text: formatKeywords(shop.remove_attribute_keys || []),
    attribute_key_mappings: Array.isArray(shop.attribute_key_mappings)
      ? shop.attribute_key_mappings.map((item) => ({ source_key: item.source_key || '', target_key: item.target_key || '' }))
      : [],
    title_source_configs: normalizeTitleSourceConfigs(shop.title_source_configs),
    title_source_test_json_path: ''
  }
  titleSourceTestResult.value = null
  editingVisible.value = true
}

async function saveShop() {
  if (!form.value.shop_name.trim()) {
    message.warning('请填写店铺名称')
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
      required_keywords: parseKeywords(form.value.required_keywords_text),
      attributes: cleanAttributes(form.value.attributes),
      remove_attribute_keys: parseKeywords(form.value.remove_attribute_keys_text),
      attribute_key_mappings: cleanMappings(form.value.attribute_key_mappings),
      title_source_configs: normalizeTitleSourceConfigs(form.value.title_source_configs)
    })
    message.success('商家配置已保存')
    editingVisible.value = false
    form.value = createEmptyForm()
    await loadShops()
  } catch (error) {
    message.error(`保存失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function removeShop(name) {
  dialog.warning({
    title: `删除商家配置：${name}`,
    content: '删除后无法恢复，确定继续吗？',
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        shops.value = await store.deleteShop(name)
        message.success('已删除')
        await loadShops()
      } catch (error) {
        message.error(`删除失败：${error.message}`)
      }
    }
  })
}

async function chooseTitleSourceJson() {
  try {
    const filePath = await store.selectInfoJson()
    if (filePath) {
      form.value.title_source_test_json_path = filePath
    }
  } catch (error) {
    message.error(`选择 info.json 失败：${error.message}`)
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
    previewVisible.value = true
    message.success('标题来源提取测试完成')
  } catch (error) {
    message.error(`测试提取失败：${error.message}`)
  } finally {
    testingTitleSource.value = false
  }
}

onMounted(() => {
  loadShops()
})
</script>

<template>
  <div class="shop-manager">
    <NCard :bordered="false" class="panel-card">
      <template #header>
        <div class="panel-header">
          <div>
            <div class="panel-kicker">商家管理</div>
            <h2 class="panel-title">已配置商家列表</h2>
            <div class="panel-subtitle">维护商家提示词、属性补充、标题来源与字段映射，统一在编辑弹窗里处理。</div>
          </div>
          <NSpace wrap>
            <NButton secondary @click="loadShops" :loading="loading">刷新列表</NButton>
            <NButton type="primary" @click="openCreateModal">新增商家</NButton>
          </NSpace>
        </div>
      </template>

      <NAlert type="info" :show-icon="false" class="mb-4 rounded-2xl">
        当前页面只保留列表与分页，复杂配置改为弹窗编辑，减少页面纵向堆叠，便于后续继续做响应式优化。
      </NAlert>

      <div class="desktop-table">
        <NDataTable
          :columns="tableColumns"
          :data="pagedRows"
          :loading="loading"
          :bordered="false"
          :single-line="false"
          size="small"
        />
      </div>

      <div class="mobile-list">
        <NCard v-for="row in pagedRows" :key="row.key" size="small" class="shop-item-card">
          <div class="shop-item">
            <div>
              <div class="shop-item__title">{{ row.shop_name }}</div>
              <div class="shop-item__meta">店铺ID：{{ row.shop_id }}</div>
              <div class="shop-item__meta">标题必含词：{{ row.required_keywords }}</div>
              <div class="shop-item__meta">男装：{{ row.require_menswear }}</div>
              <div class="shop-item__meta">属性补充：{{ row.attributes_count }} 项</div>
              <div class="shop-item__meta">字段映射：{{ row.mappings_count }} 项</div>
              <div class="shop-item__meta">标题来源：{{ row.title_sources_count }} 项</div>
            </div>
            <NSpace>
              <NButton size="small" secondary type="info" @click="selectShop(row.key)">编辑</NButton>
              <NButton size="small" secondary type="error" @click="removeShop(row.key)">删除</NButton>
            </NSpace>
          </div>
        </NCard>
        <NEmpty v-if="!pagedRows.length && !loading" description="暂无配置" />
      </div>

      <div class="pagination-bar">
        <div class="pagination-total">共 {{ shopRows.length }} 条</div>
        <NPagination
          v-model:page="pagination.page"
          :page-size="pagination.pageSize"
          :item-count="shopRows.length"
          :page-slot="5"
        />
      </div>
    </NCard>

    <NModal
      v-model:show="editingVisible"
      preset="card"
      :bordered="false"
      title="编辑商家配置"
      :style="{
        width: 'min(760px, calc(100vw - 40px))',
        maxHeight: 'calc(100vh - 48px)'
      }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
    >
      <NForm label-placement="top">
        <NGrid :cols="24" :x-gap="16" :y-gap="12" responsive="screen">
          <NGridItem :span="24" :m-span="14">
            <NFormItem label="店铺名称（shop_name）" size="small">
              <NInput v-model:value="form.shop_name" placeholder="例如：某某旗舰店" />
            </NFormItem>
          </NGridItem>
          <NGridItem :span="24" :m-span="10">
            <NFormItem label="标题强制包含“男装”" size="small">
              <NCheckbox v-model:checked="form.require_menswear">启用</NCheckbox>
            </NFormItem>
          </NGridItem>

          <NGridItem :span="24">
            <NFormItem label="标题必含词（逗号分隔，可多词）" size="small">
              <NInput v-model:value="form.required_keywords_text" placeholder="例如：男装，春季，新款" />
            </NFormItem>
          </NGridItem>

          <NGridItem :span="24">
            <NFormItem label="豆包补充提示词" size="small">
              <NInput v-model:value="form.extra_prompt" placeholder="例如：强调宽松版型、春季新款" />
            </NFormItem>
          </NGridItem>

          <NGridItem :span="24">
            <NFormItem label="商家标题提示词" size="small">
              <NInput
                v-model:value="form.title_prompt"
                type="textarea"
                :autosize="{ minRows: 4, maxRows: 8 }"
                placeholder="例如：更强调版型修饰、垂感面料、适合通勤男装风格"
              />
            </NFormItem>
          </NGridItem>
        </NGrid>

        <NCard size="small" class="sub-card" title="标题来源与字段路径">
          <template #header-extra>
            <span class="sub-card-extra">支持点号层级和数组展开，例如：images.main[].text_cn</span>
          </template>
          <div class="mapping-list">
            <div v-for="(row, idx) in form.title_source_configs" :key="row.id || idx" class="mapping-row title-source-row">
              <div class="mapping-check">
                <NCheckbox v-model:checked="row.enabled">{{ row.label }}</NCheckbox>
              </div>
              <NInput v-model:value="row.path" placeholder="填写 JSON key 路径" />
            </div>
          </div>
          <NAlert type="info" :show-icon="false" class="top-space">
            内置建议：标题用 `title`，主图文字用 `images.main[].text_cn`，详情图文字用 `images.detail[].text_cn`，属性用 `dom.attributes[]`。
          </NAlert>
        </NCard>

        <NCard size="small" class="sub-card top-space" title="标题来源路径测试">
          <NSpace justify="space-between" align="center" wrap>
            <span class="sub-card-extra">这里不依赖你先保存商家配置，直接按当前弹窗里的路径现场测试。</span>
            <NButton type="primary" @click="testTitleSource" :loading="testingTitleSource">测试提取</NButton>
          </NSpace>
          <div class="test-row top-space">
            <NInput v-model:value="form.title_source_test_json_path" placeholder="选择一个 info.json，查看每条路径能提取到什么" />
            <NButton secondary @click="chooseTitleSourceJson">选择文件</NButton>
          </div>
        </NCard>

        <NGrid :cols="24" :x-gap="16" :y-gap="16" responsive="screen" class="top-space">
          <NGridItem :span="24" :l-span="12">
            <NCard size="small" class="sub-card" title="属性补充">
              <template #header-extra>
                <NButton text type="primary" @click="addAttrRow">添加属性</NButton>
              </template>
              <NEmpty v-if="form.attributes.length === 0" description="暂无属性" />
              <div v-else class="mapping-list">
                <div v-for="(row, idx) in form.attributes" :key="idx" class="mapping-row">
                  <NInput v-model:value="row.key" placeholder="属性名" />
                  <NInput v-model:value="row.value" placeholder="属性值" />
                  <NButton text type="error" @click="removeAttrRow(idx)">删除</NButton>
                </div>
              </div>
            </NCard>
          </NGridItem>

          <NGridItem :span="24" :l-span="12">
            <NCard size="small" class="sub-card" title="字段映射">
              <template #header-extra>
                <NButton text type="primary" @click="addMappingRow">添加映射</NButton>
              </template>
              <NEmpty v-if="form.attribute_key_mappings.length === 0" description="暂无映射" />
              <div v-else class="mapping-list">
                <div v-for="(row, idx) in form.attribute_key_mappings" :key="idx" class="mapping-row">
                  <NInput v-model:value="row.source_key" placeholder="17 网属性名" />
                  <NInput v-model:value="row.target_key" placeholder="抖音属性名" />
                  <NButton text type="error" @click="removeMappingRow(idx)">删除</NButton>
                </div>
              </div>
              <NAlert type="info" :show-icon="false" class="top-space">
                上传填写前会按这里的映射替换属性名，只要 key 命中映射就会替换成目标 key。
              </NAlert>
            </NCard>
          </NGridItem>
        </NGrid>

        <NFormItem label="删除属性 Key（逗号分隔）" class="top-space" size="small">
          <NInput v-model:value="form.remove_attribute_keys_text" placeholder="例如：厚度，腰型，裤门襟" />
        </NFormItem>
      </NForm>

      <template #footer>
        <NSpace justify="end">
          <NButton secondary @click="editingVisible = false">关闭</NButton>
          <NButton type="primary" :loading="saving" @click="saveShop">保存商家配置</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal
      v-model:show="previewVisible"
      preset="card"
      title="标题来源测试结果"
      :bordered="false"
      :style="{
        width: 'min(720px, calc(100vw - 40px))',
        maxHeight: 'calc(100vh - 48px)'
      }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
    >
      <div v-if="titleSourceTestResult" class="preview-body">
        <div class="preview-meta">测试文件：{{ titleSourceTestResult.json_path }}</div>
        <div class="preview-list">
          <NCard v-for="item in titleSourceTestResult.items" :key="item.id" size="small" class="preview-item-card">
            <NSpace justify="space-between" align="center">
              <div class="preview-item-title">{{ item.label }}</div>
              <NTag :type="item.enabled ? 'success' : 'default'" round size="small">
                {{ item.enabled ? `已启用，提取 ${item.count} 条` : '未启用' }}
              </NTag>
            </NSpace>
            <div class="preview-item-path">路径：{{ item.path || '-' }}</div>
            <div v-if="item.values && item.values.length" class="preview-values">
              <div v-for="(value, idx) in item.values" :key="`${item.id}-${idx}`">{{ value }}</div>
            </div>
            <NEmpty v-else description="没有提取到内容" />
          </NCard>
        </div>

        <NCard size="small" class="preview-item-card">
          <div class="preview-item-title">汇总结果</div>
          <div v-if="titleSourceTestResult.combined && titleSourceTestResult.combined.length" class="preview-values">
            <div v-for="(value, idx) in titleSourceTestResult.combined" :key="`combined-${idx}`">{{ value }}</div>
          </div>
          <NEmpty v-else description="汇总后没有可用文本" />
        </NCard>
      </div>
    </NModal>
  </div>
</template>

<style scoped>
.shop-manager {
  width: 100%;
}

.panel-card,
.shop-item-card,
.preview-item-card {
  border-radius: 20px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
}

.panel-kicker {
  font-size: 12px;
  color: #64748b;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin-bottom: 6px;
}

.panel-title {
  margin: 0;
  font-size: 22px;
  line-height: 1.3;
  font-weight: 700;
  color: #0f172a;
}

.panel-subtitle {
  margin-top: 8px;
  font-size: 13px;
  color: #64748b;
}

.sub-card {
  background: #f8fafc;
}

.sub-card-extra {
  font-size: 12px;
  color: #64748b;
}

.top-space {
  margin-top: 16px;
}

.desktop-table {
  display: block;
}

.mobile-list {
  display: none;
}

.shop-item {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}

.shop-item__title {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}

.shop-item__meta {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.6;
  color: #64748b;
}

.pagination-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 16px;
}

.mapping-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.mapping-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
}

.title-source-row {
  grid-template-columns: minmax(0, 180px) minmax(0, 1fr);
}

.mapping-check {
  min-width: 0;
}

.test-row {
  display: flex;
  gap: 12px;
  align-items: center;
}

.test-row > :first-child {
  flex: 1;
}

.preview-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.preview-meta,
.preview-item-path {
  font-size: 12px;
  color: #64748b;
}

.preview-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.preview-item-title {
  font-size: 14px;
  font-weight: 700;
  color: #0f172a;
}

.preview-values {
  margin-top: 10px;
  border-radius: 12px;
  background: #f8fafc;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
  color: #334155;
  word-break: break-word;
}

@media (max-width: 960px) {
  .panel-title {
    font-size: 20px;
  }

  .desktop-table {
    display: none;
  }

  .mobile-list {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }

  .shop-item,
  .test-row {
    flex-direction: column;
    align-items: stretch;
  }
}

@media (max-width: 640px) {
  .mapping-row,
  .title-source-row {
    grid-template-columns: 1fr;
  }
}
</style>
