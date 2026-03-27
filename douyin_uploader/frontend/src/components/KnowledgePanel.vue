<script setup>
import { ref, onMounted, computed } from 'vue'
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
  useMessage,
} from 'naive-ui'
import { useKnowledgeStore } from '../stores/knowledge'

const store = useKnowledgeStore()
const message = useMessage()
const dialog = useDialog()

const selectedCategory = ref(null)
const searchKeyword = ref('')
const currentNote = ref(null)
const dirty = ref(false)
const loading = ref(false)
const saving = ref(false)

const editForm = ref({
  title: '',
  content: '',
  category: '',
  tags: '',
  is_pinned: false,
})

const showCategoryModal = ref(false)
const categoryForm = ref({ name: '', color: '#3b82f6' })

const categoryOptions = computed(() => [
  { label: '全部', value: null },
  ...store.categories.map((c) => ({ label: c.name, value: c.name })),
])

const colorOptions = [
  { label: '蓝色', value: '#3b82f6' },
  { label: '绿色', value: '#10b981' },
  { label: '橙色', value: '#f59e0b' },
  { label: '红色', value: '#ef4444' },
  { label: '紫色', value: '#8b5cf6' },
  { label: '粉色', value: '#ec4899' },
]

const previewHtml = computed(() => renderMarkdown(editForm.value.content))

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

async function loadNotes() {
  loading.value = true
  try {
    await store.fetchNotes({
      category: selectedCategory.value,
      keyword: searchKeyword.value,
    })
  } finally {
    loading.value = false
  }
}

async function onSearch() {
  await loadNotes()
}

async function onCategoryChange(category) {
  selectedCategory.value = category
  await loadNotes()
}

function createNewNote() {
  currentNote.value = null
  editForm.value = { title: '未命名笔记', content: '# 新笔记\n\n', category: selectedCategory.value || '', tags: '', is_pinned: false }
  dirty.value = false
}

function selectNote(note) {
  currentNote.value = note
  editForm.value = {
    title: note.title,
    content: note.content || '',
    category: note.category,
    tags: note.tags,
    is_pinned: !!note.is_pinned,
  }
  dirty.value = false
}

async function saveNote() {
  if (!editForm.value.title.trim()) {
    message.warning('请输入笔记标题')
    return
  }
  saving.value = true
  try {
    if (currentNote.value) {
      await store.updateNote(currentNote.value.id, editForm.value)
      message.success('笔记已更新')
    } else {
      const result = await store.createNote(editForm.value)
      if (result.success) {
        currentNote.value = result.note
        message.success('笔记已创建')
      }
    }
    dirty.value = false
    await loadNotes()
  } catch (e) {
    message.error('保存失败')
  } finally {
    saving.value = false
  }
}

async function deleteNote() {
  if (!currentNote.value) return
  const confirmed = await new Promise((resolve) => {
    dialog.error({
      title: '确认删除',
      content: `确定要删除笔记「${currentNote.value.title}」吗？`,
      positiveText: '删除',
      negativeText: '取消',
      onPositiveClick: () => resolve(true),
      onNegativeClick: () => resolve(false),
      onClose: () => resolve(false)
    })
  })
  if (!confirmed) return

  await store.deleteNote(currentNote.value.id)
  message.success('笔记已删除')
  currentNote.value = null
  editForm.value = { title: '', content: '', category: '', tags: '', is_pinned: false }
  dirty.value = false
  await loadNotes()
}

async function togglePin(noteId) {
  await store.togglePin(noteId)
  message.success('置顶状态已切换')
  await loadNotes()
}

async function exportNote() {
  if (!currentNote.value) return
  await store.exportNote(currentNote.value.id)
  message.success('导出成功')
}

async function createCategory() {
  if (!categoryForm.value.name.trim()) {
    message.warning('请输入分类名称')
    return
  }
  await store.createCategory(categoryForm.value)
  message.success('分类已创建')
  showCategoryModal.value = false
  categoryForm.value = { name: '', color: '#3b82f6' }
  await loadNotes()
}

onMounted(async () => {
  await loadNotes()
  if (store.notes.length) {
    selectNote(store.notes[0])
  } else {
    createNewNote()
  }
})
</script>

<template>
  <div class="space-y-6">
    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
      <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <NThing>
          <template #header>
            <div class="text-2xl font-semibold text-slate-900">知识库</div>
          </template>
          <template #description>
            <div class="text-sm text-slate-500">分类管理与笔记，支持 Markdown 格式。</div>
          </template>
        </NThing>

        <NSpace wrap>
          <NButton secondary @click="createNewNote">新建笔记</NButton>
          <NButton type="primary" :loading="saving" @click="saveNote">保存笔记</NButton>
        </NSpace>
      </div>

      <div class="daily-log-layout">
        <NCard embedded class="rounded-2xl daily-log-sidebar">
          <NSpace vertical :size="14" class="daily-log-sidebar-inner">
            <div>
              <label class="mb-2 block text-sm font-medium text-slate-700">搜索</label>
              <NInput
                v-model:value="searchKeyword"
                placeholder="搜索笔记..."
                clearable
                @keyup.enter="onSearch"
              >
                <template #prefix>🔍</template>
              </NInput>
            </div>

            <div>
              <label class="mb-2 block text-sm font-medium text-slate-700">分类</label>
              <NSelect
                v-model:value="selectedCategory"
                :options="categoryOptions"
                placeholder="选择分类"
                clearable
                @update:value="onCategoryChange"
              />
            </div>

            <div class="flex items-center justify-between">
              <div class="text-sm font-medium text-slate-700">笔记列表</div>
              <NButton size="tiny" quaternary @click="showCategoryModal = true">+分类</NButton>
            </div>

            <NEmpty v-if="!store.notes.length" description="还没有笔记，先写第一篇吧。" />

            <div v-else class="daily-log-history-scroll">
              <NSpace vertical :size="8">
                <NCard
                  v-for="note in store.notes"
                  :key="note.id"
                  size="small"
                  embedded
                  class="cursor-pointer rounded-2xl transition-all"
                  :class="note.id === currentNote?.id ? 'ring-2 ring-blue-500' : ''"
                  @click="selectNote(note)"
                >
                  <div class="space-y-1">
                    <div class="flex items-center justify-between">
                      <div class="text-sm font-medium text-slate-800 truncate">{{ note.title }}</div>
                      <NTag v-if="note.is_pinned" size="tiny" type="warning">顶</NTag>
                    </div>
                    <div class="truncate text-xs text-slate-500">{{ note.category || '未分类' }}</div>
                  </div>
                </NCard>
              </NSpace>
            </div>
          </NSpace>
        </NCard>

        <div class="space-y-4 min-w-0">
          <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <NInput
              v-model:value="editForm.title"
              placeholder="笔记标题..."
              class="note-title-input"
              @update:value="dirty = true"
            />
            <NTag :type="dirty ? 'warning' : 'success'" round>
              {{ dirty ? '有未保存改动' : '已保存' }}
            </NTag>
          </div>

          <NAlert v-if="loading" type="info" :show-icon="false" class="rounded-2xl">
            正在加载笔记内容...
          </NAlert>

          <div v-else class="editor-preview-grid">
            <NCard embedded class="rounded-2xl daily-log-panel">
              <template #header>Markdown 编辑区</template>
              <div class="daily-log-panel-body">
                <NInput
                  class="daily-log-editor-input"
                  v-model:value="editForm.content"
                  type="textarea"
                  :autosize="false"
                  placeholder="在这里写笔记，支持 Markdown。"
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

          <div class="flex items-center gap-3 pt-2">
            <NButton size="small" type="error" ghost @click="deleteNote">删除</NButton>
            <NButton size="small" @click="exportNote">导出</NButton>
          </div>
        </div>
      </div>
    </NCard>

    <NModal
      v-model:show="showCategoryModal"
      preset="card"
      title="新建分类"
      :style="{ width: '360px' }"
      :bordered="false"
    >
      <NSpace vertical :size="16">
        <NInput v-model:value="categoryForm.name" placeholder="请输入分类名称" />
        <NSelect v-model:value="categoryForm.color" :options="colorOptions" placeholder="选择颜色" />
      </NSpace>
      <template #footer>
        <NSpace justify="end">
          <NButton @click="showCategoryModal = false">取消</NButton>
          <NButton type="primary" @click="createCategory">创建</NButton>
        </NSpace>
      </template>
    </NModal>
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

.markdown-preview :deep(h1) { font-size: 1.5rem; }
.markdown-preview :deep(h2) { font-size: 1.25rem; }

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
