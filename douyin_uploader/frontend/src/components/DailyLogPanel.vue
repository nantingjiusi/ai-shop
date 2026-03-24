<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NEmpty,
  NInput,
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

const selectedDate = ref(formatDate(new Date()))
const content = ref('')
const loading = ref(false)
const saving = ref(false)
const dirty = ref(false)

function formatDate(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function escapeHtml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function renderInline(text) {
  let html = escapeHtml(text)
  html = html.replace(/&lt;br\s*\/?&gt;/gi, '<br>')
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>')
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
  html = html.replace(/\n/g, '<br>')
  return html
}

function renderMarkdown(source) {
  const lines = (source || '').split('\n')
  const html = []
  let inCodeBlock = false
  let codeLines = []
  let listItems = []
  let orderedItems = []
  let paragraph = []

  const flushParagraph = () => {
    if (!paragraph.length) return
    html.push(`<p>${renderInline(paragraph.join('<br>'))}</p>`)
    paragraph = []
  }

  const flushList = () => {
    if (!listItems.length) return
    html.push(`<ul>${listItems.map((item) => `<li>${renderInline(item)}</li>`).join('')}</ul>`)
    listItems = []
  }

  const flushOrderedList = () => {
    if (!orderedItems.length) return
    html.push(`<ol>${orderedItems.map((item) => `<li>${renderInline(item)}</li>`).join('')}</ol>`)
    orderedItems = []
  }

  const flushCodeBlock = () => {
    if (!codeLines.length) return
    html.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`)
    codeLines = []
  }

  for (const rawLine of lines) {
    const line = rawLine.replace(/\r$/, '')

    if (line.trim().startsWith('```')) {
      flushParagraph()
      flushList()
      flushOrderedList()
      if (inCodeBlock) {
        flushCodeBlock()
        inCodeBlock = false
      } else {
        inCodeBlock = true
      }
      continue
    }

    if (inCodeBlock) {
      codeLines.push(line)
      continue
    }

    if (!line.trim()) {
      flushParagraph()
      flushList()
      flushOrderedList()
      continue
    }

    const heading = line.match(/^(#{1,6})\s+(.*)$/)
    if (heading) {
      flushParagraph()
      flushList()
      flushOrderedList()
      const level = heading[1].length
      html.push(`<h${level}>${renderInline(heading[2])}</h${level}>`)
      continue
    }

    const blockquote = line.match(/^>\s?(.*)$/)
    if (blockquote) {
      flushParagraph()
      flushList()
      flushOrderedList()
      html.push(`<blockquote>${renderInline(blockquote[1])}</blockquote>`)
      continue
    }

    const list = line.match(/^[-*]\s+(.*)$/)
    if (list) {
      flushParagraph()
      flushOrderedList()
      listItems.push(list[1])
      continue
    }

    const orderedList = line.match(/^\d+\.\s+(.*)$/)
    if (orderedList) {
      flushParagraph()
      flushList()
      orderedItems.push(orderedList[1])
      continue
    }

    paragraph.push(line)
  }

  flushParagraph()
  flushList()
  flushOrderedList()
  if (inCodeBlock) {
    flushCodeBlock()
  }

  return html.join('')
}

const sortedLogs = computed(() => [...(store.dailyLogs || [])].sort((a, b) => b.date.localeCompare(a.date)))
const previewHtml = computed(() => renderMarkdown(content.value))

async function loadLogList() {
  await store.fetchDailyLogs()
}

async function loadLog(date, { silent = false } = {}) {
  if (!silent && dirty.value) {
    const confirmed = await new Promise((resolve) => {
      dialog.warning({
        title: '切换日志',
        content: '当前日志还没有保存，继续切换会丢失未保存内容，是否继续？',
        positiveText: '继续切换',
        negativeText: '取消',
        onPositiveClick: () => resolve(true),
        onNegativeClick: () => resolve(false),
        onClose: () => resolve(false)
      })
    })
    if (!confirmed) return
  }

  loading.value = true
  try {
    const res = await store.fetchDailyLogDetail(date)
    selectedDate.value = res.date
    content.value = res.content || ''
    dirty.value = false
  } catch (error) {
    message.error(`加载日志失败：${error.message}`)
  } finally {
    loading.value = false
  }
}

async function saveLog() {
  if (!selectedDate.value) {
    message.warning('请先选择日志日期')
    return
  }
  saving.value = true
  try {
    await store.saveDailyLog(selectedDate.value, content.value)
    dirty.value = false
    message.success('日志已保存')
  } catch (error) {
    message.error(`保存日志失败：${error.message}`)
  } finally {
    saving.value = false
  }
}

async function createTodayLog() {
  const today = formatDate(new Date())
  selectedDate.value = today
  await loadLog(today, { silent: true })
}

async function removeLog() {
  if (!selectedDate.value) {
    message.warning('请先选择要删除的日志')
    return
  }
  const confirmed = await new Promise((resolve) => {
    dialog.error({
      title: '删除日志',
      content: `确定删除 ${selectedDate.value} 的日志吗？`,
      positiveText: '删除',
      negativeText: '取消',
      onPositiveClick: () => resolve(true),
      onNegativeClick: () => resolve(false),
      onClose: () => resolve(false)
    })
  })
  if (!confirmed) return

  try {
    await store.deleteDailyLog(selectedDate.value)
    message.success('日志已删除')
    content.value = ''
    dirty.value = false
    const nextLog = sortedLogs.value[0]
    if (nextLog) {
      await loadLog(nextLog.date, { silent: true })
    }
  } catch (error) {
    message.error(`删除日志失败：${error.message}`)
  }
}

onMounted(async () => {
  await loadLogList()
  const existing = sortedLogs.value.find((item) => item.date === selectedDate.value)
  if (existing) {
    await loadLog(existing.date, { silent: true })
  } else {
    content.value = `# ${selectedDate.value} 工作日志\n\n- `
    dirty.value = false
  }
})
</script>

<template>
  <div class="space-y-6">
    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
      <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <NThing>
          <template #header>
            <div class="text-2xl font-semibold text-slate-900">日志管理</div>
          </template>
          <template #description>
            <div class="text-sm text-slate-500">按天记录工作内容，正文使用 Markdown 保存并实时预览。</div>
          </template>
        </NThing>

        <NSpace wrap>
          <NButton secondary @click="createTodayLog">打开今日日志</NButton>
          <NButton type="primary" :loading="saving" @click="saveLog">保存日志</NButton>
        </NSpace>
      </div>

      <div class="daily-log-layout">
        <NCard embedded class="rounded-2xl daily-log-sidebar">
          <NSpace vertical :size="14" class="daily-log-sidebar-inner">
            <div>
              <label class="mb-2 block text-sm font-medium text-slate-700">日志日期</label>
              <NInput v-model:value="selectedDate" type="date" @update:value="loadLog(selectedDate)" />
            </div>

            <div class="flex items-center justify-between">
              <div class="text-sm font-medium text-slate-700">历史日志</div>
              <NButton text type="error" @click="removeLog">删除当前</NButton>
            </div>

            <NEmpty v-if="!sortedLogs.length" description="还没有日志，先写第一篇吧。" />

            <div v-else class="daily-log-history-scroll">
              <NSpace vertical :size="8">
                <NCard
                  v-for="item in sortedLogs"
                  :key="item.date"
                  size="small"
                  embedded
                  class="cursor-pointer rounded-2xl transition-all"
                  :class="item.date === selectedDate ? 'ring-2 ring-blue-500' : ''"
                  @click="loadLog(item.date)"
                >
                  <div class="space-y-1">
                    <div class="text-sm font-medium text-slate-800">{{ item.date }}</div>
                    <div class="truncate text-xs text-slate-500">{{ item.preview || '空日志' }}</div>
                  </div>
                </NCard>
              </NSpace>
            </div>
          </NSpace>
        </NCard>

        <div class="space-y-4 min-w-0">
          <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div class="text-sm text-slate-500">
              当前文件：
              <span class="font-medium text-slate-700">{{ selectedDate }}.md</span>
            </div>
            <NTag :type="dirty ? 'warning' : 'success'" round>
              {{ dirty ? '有未保存改动' : '已保存' }}
            </NTag>
          </div>

          <NAlert v-if="loading" type="info" :show-icon="false" class="rounded-2xl">
            正在加载日志内容...
          </NAlert>

          <div v-else class="editor-preview-grid">
            <NCard embedded class="rounded-2xl daily-log-panel">
              <template #header>Markdown 编辑区</template>
              <div class="daily-log-panel-body">
                <NInput
                  class="daily-log-editor-input"
                  v-model:value="content"
                  type="textarea"
                  :autosize="false"
                  placeholder="在这里写今天的日志，支持 Markdown。"
                  @update:value="dirty = true"
                />
              </div>
            </NCard>

            <NCard embedded class="rounded-2xl daily-log-panel">
              <template #header>预览</template>
              <div class="daily-log-panel-body">
                <div class="markdown-preview" v-html="previewHtml" />
              </div>
            </NCard>
          </div>
        </div>
      </div>
    </NCard>
  </div>
</template>

<style scoped>
.daily-log-layout {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: 24px;
  margin-top: 24px;
}

.daily-log-sidebar {
  min-height: 620px;
}

.daily-log-sidebar-inner {
  height: 100%;
}

.daily-log-history-scroll {
  max-height: 520px;
  overflow-y: auto;
  padding-right: 4px;
}

.editor-preview-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.daily-log-panel {
  min-height: 620px;
}

.daily-log-panel-body {
  height: 560px;
  overflow-y: auto;
}

.daily-log-editor-input {
  height: 100%;
}

.daily-log-editor-input :deep(.n-input-wrapper),
.daily-log-editor-input :deep(.n-input__textarea),
.daily-log-editor-input :deep(textarea) {
  height: 100%;
}

.daily-log-editor-input :deep(textarea) {
  min-height: 100%;
  resize: none;
}

.markdown-preview {
  min-height: 100%;
  border-radius: 1rem;
  border: 1px solid #e2e8f0;
  background: #ffffff;
  padding: 1rem 1.25rem;
}

.markdown-preview :deep(h1),
.markdown-preview :deep(h2),
.markdown-preview :deep(h3),
.markdown-preview :deep(h4),
.markdown-preview :deep(h5),
.markdown-preview :deep(h6) {
  color: #111827;
  font-weight: 700;
  margin: 1rem 0 0.75rem;
}

.markdown-preview :deep(h1) {
  font-size: 1.5rem;
}

.markdown-preview :deep(h2) {
  font-size: 1.25rem;
}

.markdown-preview :deep(p),
.markdown-preview :deep(ul),
.markdown-preview :deep(blockquote),
.markdown-preview :deep(pre) {
  margin: 0.75rem 0;
  color: #374151;
  line-height: 1.75;
}

.markdown-preview :deep(ul) {
  padding-left: 1.25rem;
  list-style: disc;
}

.markdown-preview :deep(ol) {
  padding-left: 1.25rem;
  list-style: decimal;
  margin: 0.75rem 0;
  color: #374151;
  line-height: 1.75;
}

.markdown-preview :deep(blockquote) {
  border-left: 4px solid #93c5fd;
  background: #eff6ff;
  padding: 0.75rem 1rem;
  border-radius: 0.75rem;
}

.markdown-preview :deep(code) {
  background: #f3f4f6;
  color: #111827;
  border-radius: 0.375rem;
  padding: 0.15rem 0.35rem;
  font-size: 0.875em;
}

.markdown-preview :deep(pre) {
  background: linear-gradient(180deg, #0f172a, #111827);
  color: #e5eefc;
  padding: 1rem 1.1rem;
  border-radius: 0.9rem;
  overflow-x: auto;
  border: 1px solid rgba(148, 163, 184, 0.18);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04), 0 10px 24px rgba(15, 23, 42, 0.18);
  position: relative;
}

.markdown-preview :deep(pre code) {
  background: transparent;
  color: inherit;
  padding: 0;
  display: block;
  font-family: 'Cascadia Code', 'Fira Code', Consolas, 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.7;
  tab-size: 2;
}

.markdown-preview :deep(pre::before) {
  content: 'code';
  position: absolute;
  top: 10px;
  right: 12px;
  font-size: 11px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: rgba(226, 232, 240, 0.72);
}

.markdown-preview :deep(a) {
  color: #2563eb;
  text-decoration: underline;
}

@media (max-width: 1280px) {
  .editor-preview-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 960px) {
  .daily-log-layout {
    grid-template-columns: 1fr;
  }

  .daily-log-sidebar {
    min-height: auto;
  }

  .daily-log-history-scroll {
    max-height: 320px;
  }

  .daily-log-panel {
    min-height: auto;
  }

  .daily-log-panel-body {
    height: 420px;
  }
}
</style>
