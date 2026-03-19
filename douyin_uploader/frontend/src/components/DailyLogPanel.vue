<script setup>
import { computed, onMounted, ref } from 'vue'
import { createDiscreteApi } from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const { message } = createDiscreteApi(['message'])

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
    html.push(`<ul>${listItems.map(item => `<li>${renderInline(item)}</li>`).join('')}</ul>`)
    listItems = []
  }

  const flushOrderedList = () => {
    if (!orderedItems.length) return
    html.push(`<ol>${orderedItems.map(item => `<li>${renderInline(item)}</li>`).join('')}</ol>`)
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

const sortedLogs = computed(() => {
  return [...(store.dailyLogs || [])].sort((a, b) => b.date.localeCompare(a.date))
})

const previewHtml = computed(() => renderMarkdown(content.value))

async function loadLogList() {
  await store.fetchDailyLogs()
}

async function loadLog(date, { silent = false } = {}) {
  if (!silent && dirty.value) {
    const ok = window.confirm('当前日志还没有保存，确定切换吗？')
    if (!ok) return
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
  const ok = window.confirm(`确定删除 ${selectedDate.value} 的日志吗？`)
  if (!ok) return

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
  const existing = sortedLogs.value.find(item => item.date === selectedDate.value)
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
    <div class="bg-white rounded-xl shadow-sm p-6">
      <div class="flex items-center justify-between mb-4">
        <div>
          <h2 class="text-lg font-semibold text-gray-800">日志管理</h2>
          <p class="text-sm text-gray-500 mt-1">按天记录，内容直接保存为 Markdown 文件。</p>
        </div>
        <div class="flex gap-2">
          <button class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 text-sm" @click="createTodayLog">
            打开今日日志
          </button>
          <button class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm disabled:opacity-60" :disabled="saving" @click="saveLog">
            {{ saving ? '保存中...' : '保存日志' }}
          </button>
        </div>
      </div>

      <div class="grid grid-cols-1 xl:grid-cols-[280px_minmax(0,1fr)] gap-6">
        <aside class="border border-gray-200 rounded-xl p-4 bg-gray-50">
          <div class="mb-4">
            <label class="block text-sm font-medium text-gray-700 mb-2">日志日期</label>
            <input
              v-model="selectedDate"
              type="date"
              class="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
              @change="loadLog(selectedDate)"
            />
          </div>

          <div class="flex items-center justify-between mb-2">
            <h3 class="text-sm font-medium text-gray-700">历史日志</h3>
            <button class="text-xs text-red-600 hover:text-red-700" @click="removeLog">删除当前</button>
          </div>

          <div v-if="!sortedLogs.length" class="text-sm text-gray-400 py-8 text-center">
            还没有日志，先写第一篇吧。
          </div>

          <div v-else class="space-y-2 max-h-[560px] overflow-y-auto">
            <button
              v-for="item in sortedLogs"
              :key="item.date"
              class="w-full text-left p-3 rounded-lg border transition-colors"
              :class="item.date === selectedDate ? 'border-primary-500 bg-primary-50' : 'border-gray-200 bg-white hover:bg-gray-100'"
              @click="loadLog(item.date)"
            >
              <div class="text-sm font-medium text-gray-800">{{ item.date }}</div>
              <div class="text-xs text-gray-500 mt-1 truncate">{{ item.preview || '空日志' }}</div>
            </button>
          </div>
        </aside>

        <section class="space-y-4">
          <div class="flex items-center justify-between">
            <div class="text-sm text-gray-500">
              当前文件：<span class="font-medium text-gray-700">{{ selectedDate }}.md</span>
            </div>
            <div class="text-sm" :class="dirty ? 'text-orange-600' : 'text-emerald-600'">
              {{ dirty ? '有未保存改动' : '已保存' }}
            </div>
          </div>

          <div v-if="loading" class="rounded-xl border border-gray-200 bg-gray-50 p-6 text-sm text-gray-500">
            正在加载日志内容...
          </div>

          <div v-else class="grid grid-cols-1 2xl:grid-cols-2 gap-4">
            <div>
              <label class="block text-sm font-medium text-gray-700 mb-2">Markdown 编辑区</label>
              <textarea
                v-model="content"
                class="w-full min-h-[560px] px-4 py-3 border border-gray-300 rounded-xl font-mono text-sm leading-6 focus:ring-2 focus:ring-primary-500 focus:border-primary-500"
                placeholder="在这里写今天的日志，支持 Markdown。"
                @input="dirty = true"
              />
            </div>

            <div>
              <label class="block text-sm font-medium text-gray-700 mb-2">预览</label>
              <div class="markdown-preview min-h-[560px] border border-gray-200 rounded-xl bg-white px-6 py-4 overflow-y-auto" v-html="previewHtml" />
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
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
  background: #111827;
  color: #f9fafb;
  padding: 1rem;
  border-radius: 0.75rem;
  overflow-x: auto;
}

.markdown-preview :deep(pre code) {
  background: transparent;
  color: inherit;
  padding: 0;
}

.markdown-preview :deep(a) {
  color: #2563eb;
  text-decoration: underline;
}
</style>
