<script setup>
import { ref, computed, onMounted, onUnmounted, watch, h } from 'vue'
import {
  NButton,
  NCard,
  NDataTable,
  NForm,
  NFormItem,
  NGrid,
  NGridItem,
  NInput,
  NInputNumber,
  NModal,
  NTag,
  NSelect,
  NSpace,
  NSpin,
  NProgress,
  NText,
  NUpload,
  useMessage,
  useDialog
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const message = useMessage()

const fileList = ref([])
const uploading = ref(false)
const processing = ref(false)
const currentRecordId = ref(null)
const filePath = ref('')
const headers = ref([])
const previewData = ref([])
const totalRows = ref(0)

const config = ref({
  headerRow: 1,
  titleColumn: '',
  dataColumns: [],
  prompt: '',
  originalFilename: '',
  testMode: false,
  maxTitleLength: 60,
  maxLengthAction: 'truncate'
})

const columnOptions = ref([])

const downloadPath = ref('')
const failedIndices = ref([])
const lastErrors = ref([])
const processRecords = ref([])
const processLogs = ref([])
const showPromptModal = ref(false)
const editingPromptRecordId = ref(null)
const editingPromptValue = ref('')
const logPage = ref(0)

async function loadProcessRecords() {
  try {
    const res = await store.fetchExcelProcessRecords()
    if (res.records) {
      processRecords.value = res.records
    }
  } catch (e) {
    console.error('[Excel] Failed to load records:', e)
  }
}

const recordColumns = [
  { title: '时间', key: 'created_at', width: 180 },
  { title: '文件名', key: 'original_filename', ellipsis: { tooltip: true } },
  {
    title: '状态',
    key: 'status_text',
    width: 80,
    render(row) {
      const colors = {
        '完成': 'success',
        '部分成功': 'warning',
        '已停止': 'warning',
        '运行中': 'info',
        '错误': 'error'
      }
      const type = colors[row.status_text] || 'default'
      return h(NTag, { type, size: 'small', bordered: false }, () => row.status_text)
    }
  },
  {
    title: '成功',
    key: 'success_rows',
    width: 60,
    render(row) {
      return h('span', { style: { color: row.success_rows > 0 ? '#18a058' : '#666' } }, row.success_rows)
    }
  },
  {
    title: '失败',
    key: 'failed_rows',
    width: 60,
    render(row) {
      return h('span', { style: { color: row.failed_rows > 0 ? '#d03050' : '#666' } }, row.failed_rows)
    }
  },
  {
    title: '游标',
    key: 'cursor',
    width: 80,
    render(row) {
      const cursor = row.cursor || 0
      return h('span', {
        style: { cursor: 'pointer', color: '#1890ff' },
        title: '点击设置起始行',
        onClick: () => startEditCursor(row)
      }, cursor > 0 ? `从${cursor + 1}行` : '-')
    }
  },
  {
    title: '提示词',
    key: 'prompt',
    ellipsis: { tooltip: true },
    render(row) {
      return h('span', {
        style: { cursor: 'pointer', color: '#1890ff' },
        title: '点击编辑: ' + (row.prompt || ''),
        onClick: () => startEditPrompt(row)
      }, row.prompt ? row.prompt.substring(0, 30) + (row.prompt.length > 30 ? '...' : '') : '-')
    }
  },
  {
    title: '操作',
    key: 'actions',
    width: 220,
    render(row) {
      const buttons = []
      if (row.status_text === '已停止' || row.status_text === '错误' || row.status_text === '部分成功') {
        buttons.push(
          h(NButton, {
            size: 'tiny',
            type: 'warning',
            style: { marginRight: '8px' },
            onClick: () => handleContinueProcess(row.id, row.cursor)
          }, () => '继续处理')
        )
      }
      if (row.output_path) {
        buttons.push(
          h(NButton, {
            size: 'tiny',
            type: 'primary',
            style: { marginRight: '8px' },
            onClick: () => handleRecordDownload(row.output_path)
          }, () => '下载')
        )
      }
      buttons.push(
        h(NButton, {
          size: 'tiny',
          type: 'error',
          onClick: () => handleDeleteRecord(row.id)
        }, () => '删除')
      )
      return buttons.length > 0 ? h(NSpace, { size: 'small' }, () => buttons) : h(NText, { depth: 3 }, () => '-')
    }
  }
]

const progressPercent = computed(() => {
  if (!store.excelProcessorStatus.total) return 0
  return Math.round((store.excelProcessorStatus.current / store.excelProcessorStatus.total) * 100)
})

onMounted(async () => {
  await store.connectExcelProcessorWs()
  await loadProcessRecords()
  try {
    const status = await store.fetchExcelProcessorStatus()
    console.log('[Excel] Status loaded:', status)
    if (status.output_path) {
      downloadPath.value = status.output_path
      failedIndices.value = status.failed_indices || []
    }
    if (status.file_path && status.total > 0) {
      filePath.value = status.file_path
      totalRows.value = status.total_rows || status.total
      processing.value = status.running
      headers.value = status.headers || []
      previewData.value = status.preview_data || []
      columnOptions.value = (status.headers || []).map(h => ({ label: h, value: h }))
      config.value.headerRow = status.header_row || 1
      config.value.titleColumn = status.title_column || ''
      config.value.dataColumns = status.data_columns || []
      config.value.prompt = status.prompt || ''
    }
  } catch (e) {
    console.error('[Excel] Failed to load status:', e)
  }
})

onUnmounted(() => {
  store.disconnectExcelProcessorWs()
})

async function handleFileChange(options) {
  const file = options.file.file
  if (!file) return

  uploading.value = true
  try {
    const res = await store.uploadExcel(file, config.value.headerRow)
    if (res.success) {
      filePath.value = res.file_path
      config.value.originalFilename = res.original_filename || file.name
      headers.value = res.headers
      previewData.value = res.preview
      totalRows.value = res.total_rows
      columnOptions.value = res.headers.map((h) => ({ label: h, value: h }))
      await store.updateExcelProcessorStatus({
        file_path: res.file_path,
        headers: res.headers,
        preview_data: res.preview,
        total_rows: res.total_rows
      })
      message.success(`上传成功，共 ${res.total_rows} 行数据`)
    }
  } catch (error) {
    message.error(`上传失败：${error.message}`)
  } finally {
    uploading.value = false
  }
}

function handleClearFile() {
  filePath.value = ''
  totalRows.value = 0
  headers.value = []
  previewData.value = []
  columnOptions.value = []
  config.value.headerRow = 1
  config.value.titleColumn = ''
  config.value.dataColumns = []
  config.value.prompt = ''
  config.value.originalFilename = ''
  fileList.value = []
}

async function handleHeaderRowChange(val) {
  config.value.headerRow = val
  if (!filePath.value) return
  try {
    const res = await store.refreshPreview(filePath.value, val)
    if (res.success) {
      headers.value = res.headers
      previewData.value = res.preview
      totalRows.value = res.total_rows
      columnOptions.value = res.headers.map((h) => ({ label: h, value: h }))
      await store.updateExcelProcessorStatus({
        header_row: val,
        headers: res.headers,
        preview_data: res.preview,
        total_rows: res.total_rows
      })
    }
  } catch (error) {
    message.error(`刷新预览失败：${error.message}`)
  }
}

async function handleProcess() {
  if (!filePath.value) {
    message.warning('请先上传文件')
    return
  }
  if (!config.value.titleColumn) {
    message.warning('请选择标题列')
    return
  }
  if (!config.value.dataColumns || config.value.dataColumns.length === 0) {
    message.warning('请选择数据列')
    return
  }
  if (!config.value.prompt) {
    message.warning('请输入提示词')
    return
  }

  processing.value = true
  failedIndices.value = []
  lastErrors.value = []
  downloadPath.value = ''
  try {
    await store.connectExcelProcessorWs()
    const res = await store.processExcel({
      file_path: filePath.value,
      original_filename: config.value.originalFilename,
      header_row: config.value.headerRow,
      title_column: config.value.titleColumn,
      data_columns: config.value.dataColumns,
      prompt: config.value.prompt,
      test_mode: config.value.testMode,
      max_title_length: config.value.maxTitleLength,
      max_length_action: config.value.maxLengthAction
    })
    if (!res.success) {
      message.warning(res.message || '启动任务失败')
      processing.value = false
    } else if (res.record_id) {
      currentRecordId.value = res.record_id
    }
  } catch (error) {
    message.error(`处理失败：${error.message}`)
    processing.value = false
  }
}

async function handleStop() {
  try {
    await store.stopExcelProcessor()
    message.info('已发送停止信号')
  } catch (error) {
    message.error(`停止失败：${error.message}`)
  }
}

watch(() => store.excelProcessorStatus, (status) => {
  if (status.record_id && status.record_id !== currentRecordId.value) {
    currentRecordId.value = status.record_id
  }
  if (status.logs) {
    processLogs.value = status.logs
  }
  if (!status.running && processing.value) {
    processing.value = false
    loadProcessRecords()
    if (status.output_path) {
      downloadPath.value = status.output_path
      const failed = status.failed_indices || []
      const completed = status.completed_indices || []
      if (failed.length > 0) {
        failedIndices.value = failed
        message.warning(`处理完成！成功 ${completed.length} 条，失败 ${failed.length} 条`)
      } else {
        message.success(`处理完成！已处理 ${completed.length} 条`)
      }
    }
  }
}, { deep: true })

async function handleRetryFailed() {
  if (!filePath.value || failedIndices.value.length === 0) {
    message.warning('没有失败行需要重试')
    return
  }

  processing.value = true
  try {
    const res = await store.retryFailedExcel({
      file_path: filePath.value,
      header_row: config.value.headerRow,
      title_column: config.value.titleColumn,
      data_columns: config.value.dataColumns,
      prompt: config.value.prompt,
      failed_indices: failedIndices.value,
      record_id: currentRecordId.value
    })
    if (res.success) {
      message.info('重试任务已启动')
    }
  } catch (error) {
    message.error(`重试失败：${error.message}`)
    processing.value = false
  }
}

async function handleContinueProcess(recordId, cursor = null) {
  try {
    const record = processRecords.value.find(r => r.id === recordId)
    if (record) {
      config.value.testMode = record.test_mode || false
      config.value.maxTitleLength = record.max_title_length || 60
      config.value.maxLengthAction = record.max_length_action || 'truncate'
      config.value.prompt = record.prompt || ''
      filePath.value = record.file_path || ''
      config.value.originalFilename = record.original_filename || ''
    }
    await store.continueExcelProcess(recordId, cursor)
    processing.value = true
    await loadProcessRecords()
    message.info('继续处理任务已启动')
  } catch (error) {
    message.error(`继续处理失败：${error.message}`)
  }
}

function startEditPrompt(row) {
  editingPromptRecordId.value = row.id
  editingPromptValue.value = row.prompt || ''
  showPromptModal.value = true
}

const showCursorModal = ref(false)
const editingCursorRecordId = ref(null)
const editingCursorValue = ref(0)

function startEditCursor(row) {
  editingCursorRecordId.value = row.id
  editingCursorValue.value = row.cursor || 0
  showCursorModal.value = true
}

async function handleSaveCursor() {
  if (!editingCursorRecordId.value) return
  try {
    await store.updateExcelCursor(editingCursorRecordId.value, editingCursorValue.value)
    await loadProcessRecords()
    showCursorModal.value = false
    editingCursorRecordId.value = null
    message.success('游标已保存')
  } catch (error) {
    message.error(`保存失败：${error.message}`)
  }
}

async function handleSavePrompt() {
  if (!editingPromptRecordId.value) return
  try {
    await store.updateRecordPrompt(editingPromptRecordId.value, editingPromptValue.value)
    await loadProcessRecords()
    showPromptModal.value = false
    editingPromptRecordId.value = null
    message.success('提示词已保存')
  } catch (error) {
    message.error(`保存失败：${error.message}`)
  }
}

async function handleDownload() {
  if (!downloadPath.value) {
    message.warning('没有可下载的文件')
    return
  }
  try {
    await store.downloadExcel(downloadPath.value)
    message.success('下载已开始')
  } catch (error) {
    message.error(`下载失败：${error.message}`)
  }
}

async function handleRecordDownload(path) {
  if (!path) {
    message.warning('没有可下载的文件')
    return
  }
  try {
    await store.downloadExcel(path)
    message.success('下载已开始')
  } catch (error) {
    message.error(`下载失败：${error.message}`)
  }
}

async function handleDeleteRecord(recordId) {
  try {
    await store.deleteExcelRecord(recordId)
    message.success('记录已删除')
    loadProcessRecords()
  } catch (error) {
    message.error(`删除失败：${error.message}`)
  }
}
</script>

<template>
  <div class="excel-processor">
    <NGrid :cols="24" :x-gap="16" :y-gap="16" responsive="screen">
      <NGridItem :span="24" :xl-span="12">
        <NCard title="上传Excel文件">
          <div v-if="filePath && !fileList.length" class="upload-info">
            <NTag type="success">已加载: {{ config.originalFilename || filePath.split(/[/\\]/).pop() }}</NTag>
            <NTag type="info" style="margin-left: 8px;">{{ totalRows }} 行</NTag>
            <NButton size="tiny" style="margin-left: 12px;" @click="handleClearFile">清除</NButton>
          </div>
          <NUpload
            v-else
            v-model:file-list="fileList"
            :max="1"
            accept=".xlsx,.xls"
            @change="handleFileChange"
          >
            <NButton>选择文件</NButton>
          </NUpload>
          <NSpin :show="uploading" description="上传中...">
            <div v-if="totalRows > 0" class="upload-info">
              <NTag type="success">已上传 {{ totalRows }} 行数据</NTag>
            </div>
          </NSpin>
        </NCard>
      </NGridItem>

      <NGridItem :span="24" :xl-span="12">
        <NCard title="数据预览">
          <NDataTable
            v-if="previewData.length > 0"
            :columns="columnOptions.map(h => ({ title: h.label, key: h.value }))"
            :data="previewData"
            :bordered="true"
            size="small"
            :max-height="300"
          />
          <NEmpty v-else description="请先上传文件" />
        </NCard>
      </NGridItem>

      <NGridItem :span="24">
        <NCard title="处理配置">
          <NForm label-placement="left" :label-width="100">
            <NGrid :cols="24" :x-gap="16">
              <NGridItem :span="24" :m-span="8">
                <NFormItem label="表头行号">
                  <NInputNumber v-model:value="config.headerRow" :min="1" :max="10" @update:value="handleHeaderRowChange" />
                </NFormItem>
              </NGridItem>
              <NGridItem :span="24" :m-span="8">
                <NFormItem label="标题列">
                  <NSelect v-model:value="config.titleColumn" :options="columnOptions" placeholder="选择标题列" />
                </NFormItem>
              </NGridItem>
              <NGridItem :span="24" :m-span="8">
                <NFormItem label="数据列">
                  <NSelect v-model:value="config.dataColumns" :options="columnOptions" multiple placeholder="选择数据列" />
                </NFormItem>
              </NGridItem>
            </NGrid>
            <NFormItem label="提示词">
              <NInput
                v-model:value="config.prompt"
                type="textarea"
                :autosize="{ minRows: 3, maxRows: 6 }"
                placeholder="输入提示词，例如：生成一个30字以内的抖音商品标题"
              />
            </NFormItem>
            <NGrid :cols="24" :x-gap="16">
              <NGridItem :span="24" :m-span="8">
                <NFormItem label="内容最大长度">
                  <NInputNumber v-model:value="config.maxTitleLength" :min="-1" :max="500" placeholder="-1表示不限制" />
                  <span style="margin-left: 8px; color: #888; font-size: 12px;">-1=不限制</span>
                </NFormItem>
              </NGridItem>
              <NGridItem :span="24" :m-span="16">
                <NFormItem label="超长处理">
                  <NSelect v-model:value="config.maxLengthAction" :options="[
                    { label: '截断', value: 'truncate' },
                    { label: '重试', value: 'retry' }
                  ]" />
                </NFormItem>
              </NGridItem>
            </NGrid>
            <NFormItem label="调试模式">
              <NSwitch v-model:value="config.testMode" />
              <span style="margin-left: 8px; color: #888;">开启后不调用AI，直接返回原数据</span>
            </NFormItem>
            <NSpace justify="end">
            <NButton v-if="processing" type="error" @click="handleStop">停止</NButton>
            <NButton type="primary" :loading="processing" @click="handleProcess" :disabled="!filePath">开始处理</NButton>
            <NButton v-if="failedIndices.length > 0" type="warning" :loading="processing" @click="handleRetryFailed">
              重试失败({{ failedIndices.length }})
            </NButton>
            <NButton v-if="downloadPath" type="success" @click="handleDownload">下载结果</NButton>
            <NButton v-if="downloadPath" @click="handleClearFile">开始新任务</NButton>
          </NSpace>
          </NForm>
          <NProgress
            v-if="processing"
            type="line"
            :percentage="progressPercent"
            :indicator-text="`${store.excelProcessorStatus.current || 0} / ${store.excelProcessorStatus.total || 0}`"
            processing
          />
          <div v-if="processing && store.excelProcessorStatus.current_title" class="current-item">
            正在处理：{{ store.excelProcessorStatus.current_title.substring(0, 50) }}...
          </div>
          <div class="process-logs">
            <div v-if="processLogs.length === 0" class="log-placeholder">等待开始处理...</div>
            <div v-for="(log, idx) in processLogs.slice(-20)" :key="idx" class="log-item">
              <span class="log-time">{{ log.time }}</span>
              <span class="log-message">{{ log.message }}</span>
            </div>
          </div>
        </NCard>
      </NGridItem>

      <NGridItem :span="24">
        <NCard title="处理记录">
          <template #header-extra>
            <NButton size="small" @click="loadProcessRecords">刷新</NButton>
          </template>
          <NDataTable
            v-if="processRecords.length > 0"
            :columns="recordColumns"
            :data="processRecords.map(r => ({
              ...r,
              created_at: r.created_at ? new Date(r.created_at).toLocaleString() : '',
              status_text: r.status === 'completed' ? '完成' : r.status === 'running' ? '运行中' : r.status === 'stopped' ? '已停止' : '错误'
            }))"
            :bordered="true"
            size="small"
            :max-height="250"
            :pagination="{ pageSize: 10 }"
          />
          <NEmpty v-else description="暂无处理记录" />
        </NCard>
      </NGridItem>
    </NGrid>

    <NModal v-model:show="showCursorModal" preset="card" title="设置起始行（游标）" style="width: 400px;">
      <NFormItem label="从第几行开始处理（0表示从头开始）">
        <NInputNumber v-model:value="editingCursorValue" :min="0" :max="99999" />
      </NFormItem>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="showCursorModal = false">取消</NButton>
          <NButton type="primary" @click="handleSaveCursor">保存</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal v-model:show="showPromptModal" preset="card" title="编辑提示词" style="width: 600px;">
      <NInput
        v-model:value="editingPromptValue"
        type="textarea"
        placeholder="请输入提示词..."
        :autosize="{ minRows: 4, maxRows: 10 }"
      />
      <template #footer>
        <NSpace justify="end">
          <NButton @click="showPromptModal = false">取消</NButton>
          <NButton type="primary" @click="handleSavePrompt">保存</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<style scoped>
.excel-processor {
  padding: 16px;
}
.upload-info {
  margin-top: 12px;
}
.process-logs {
  margin-top: 12px;
  max-height: 150px;
  overflow-y: auto;
  background: #1a1a2e;
  color: #eee;
  padding: 8px;
  border-radius: 4px;
  font-size: 12px;
  font-family: monospace;
}
.log-item {
  padding: 2px 0;
}
.log-time {
  color: #888;
  margin-right: 8px;
}
.log-message {
  color: #0f0;
}
.log-placeholder {
  color: #666;
  text-align: center;
  padding: 20px;
}
</style>
