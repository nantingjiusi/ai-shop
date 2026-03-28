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
import { marked } from 'marked'

const store = useKnowledgeStore()
const message = useMessage()
const dialog = useDialog()

const searchKeyword = ref('')
const currentNote = ref(null)
const dirty = ref(false)
const loading = ref(false)
const saving = ref(false)
const isEditing = ref(false)

const editForm = ref({
  title: '',
  content: '',
  tags: '',
  is_pinned: false,
})

const previewHtml = computed(() => {
  if (!editForm.value.content) return '<p style="color:#94a3b8">内容为空</p>'
  return marked(editForm.value.content)
})

const previewColClass = computed(() => {
  if (!currentNote.value && !editForm.value.content) return 'grid-cols-1'
  return isEditing.value ? 'grid-cols-2' : 'grid-cols-1'
})

async function loadNotes() {
  loading.value = true
  try {
    await store.fetchNotes({ keyword: searchKeyword.value })
  } finally {
    loading.value = false
  }
}

async function onSearch() {
  await loadNotes()
}

function createNewNote() {
  currentNote.value = null
  editForm.value = { title: '未命名笔记', content: '# 新笔记\n\n', tags: '', is_pinned: false }
  dirty.value = false
  isEditing.value = true
}

function selectNote(note) {
  currentNote.value = note
  editForm.value = {
    title: note.title,
    content: note.content || '',
    tags: note.tags,
    is_pinned: !!note.is_pinned,
  }
  dirty.value = false
  isEditing.value = false
}

function startEdit() {
  isEditing.value = true
}

function cancelEdit() {
  if (currentNote.value) {
    editForm.value = {
      title: currentNote.value.title,
      content: currentNote.value.content || '',
      tags: currentNote.value.tags,
      is_pinned: !!currentNote.value.is_pinned,
    }
  }
  isEditing.value = false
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
    isEditing.value = false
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
  editForm.value = { title: '', content: '', tags: '', is_pinned: false }
  dirty.value = false
  isEditing.value = false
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
            <div class="text-sm text-slate-500">Markdown 笔记管理。</div>
          </template>
        </NThing>

        <NSpace wrap align="center">
          <NButton secondary @click="createNewNote">新建笔记</NButton>
          <NButton v-if="isEditing" @click="cancelEdit">取消</NButton>
          <NButton v-if="isEditing" type="primary" :loading="saving" @click="saveNote">保存</NButton>
          <NButton v-if="!isEditing" @click="startEdit">编辑</NButton>
          <NButton v-if="!isEditing" @click="exportNote">导出</NButton>
          <NButton v-if="!isEditing" type="error" ghost @click="deleteNote">删除</NButton>
        </NSpace>
      </div>

      <div class="knowledge-layout">
        <div class="knowledge-sidebar">
          <div class="sidebar-search">
            <NInput
              v-model:value="searchKeyword"
              placeholder="搜索笔记..."
              clearable
              @keyup.enter="onSearch"
            >
              <template #prefix>🔍</template>
            </NInput>
          </div>

          <div class="sidebar-list">
            <div class="text-sm font-medium text-slate-700 mb-2">笔记列表</div>
            <NEmpty v-if="!store.notes.length" description="还没有笔记" />

            <div v-else class="note-list-scroll">
              <NCard
                v-for="note in store.notes"
                :key="note.id"
                size="small"
                embedded
                class="note-item"
                :class="note.id === currentNote?.id ? 'note-item-active' : ''"
                @click="selectNote(note)"
              >
                <div class="flex items-center justify-between gap-2">
                  <div class="min-w-0 flex-1">
                    <div class="text-sm font-medium text-slate-800 truncate">{{ note.title }}</div>
                    <div class="text-xs text-slate-500 truncate">{{ note.updated_at?.substring(0, 10) }}</div>
                  </div>
                  <NTag v-if="note.is_pinned" size="tiny" type="warning">顶</NTag>
                </div>
              </NCard>
            </div>
          </div>
        </div>

        <div class="knowledge-content">
          <NAlert v-if="loading" type="info" :show-icon="false">加载中...</NAlert>

          <div v-else-if="!currentNote && !editForm.content" class="empty-state">
            <NEmpty description="选择一个笔记或新建笔记开始" />
          </div>

          <div v-else class="content-inner">
            <div class="content-header">
              <NInput
                v-model:value="editForm.title"
                placeholder="笔记标题..."
                :disabled="!isEditing"
                class="title-input"
              />
              <NTag :type="dirty ? 'warning' : 'success'" round>
                {{ dirty ? '有未保存' : '已保存' }}
              </NTag>
            </div>

            <div class="editor-preview-area" :class="previewColClass">
              <NCard v-if="isEditing" embedded class="content-card">
                <template #header>
                  <span class="text-sm font-medium text-slate-500">编辑</span>
                </template>
                <div class="content-body">
                  <NInput
                    v-model:value="editForm.content"
                    type="textarea"
                    :autosize="{ minRows: 20, maxRows: 40 }"
                    placeholder="在这里写笔记，支持 Markdown"
                    @update:value="dirty = true"
                  />
                </div>
              </NCard>

              <NCard embedded class="content-card">
                <template #header>
                  <span class="text-sm font-medium text-slate-500">预览</span>
                </template>
                <div class="content-body">
                  <div class="markdown-preview" v-html="previewHtml" />
                </div>
              </NCard>
            </div>
          </div>
        </div>
      </div>
    </NCard>
  </div>
</template>

<style scoped>
.knowledge-layout {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  gap: 20px;
  margin-top: 20px;
  min-height: 600px;
}

.knowledge-sidebar {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 600px;
  overflow: hidden;
}

.sidebar-search {
}

.sidebar-list {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.note-list-scroll {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.note-item {
  cursor: pointer;
  transition: all 0.15s;
}

.note-item:hover {
  background: #f1f5f9;
}

.note-item-active {
  background: #eff6ff !important;
  ring: 2px;
  ring-color: #3b82f6;
}

.knowledge-content {
  display: flex;
  flex-direction: column;
  min-height: 600px;
}

.content-inner {
  display: flex;
  flex-direction: column;
  gap: 16px;
  height: 100%;
}

.content-header {
  display: flex;
  align-items: center;
  gap: 12px;
}

.title-input {
  flex: 1;
}

.title-input :deep(input) {
  font-size: 18px;
  font-weight: 600;
}

.editor-preview-area {
  flex: 1;
  display: grid;
  gap: 16px;
  transition: grid-template-columns 0.2s;
}

.editor-preview-area.grid-cols-1 {
  grid-template-columns: 1fr;
}

.editor-preview-area.grid-cols-2 {
  grid-template-columns: 1fr 1fr;
}

.content-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.content-body {
  flex: 1;
  overflow-y: auto;
}

.markdown-preview {
  padding: 4px 0;
  line-height: 1.8;
  color: #334155;
}

.markdown-preview :deep(h1),
.markdown-preview :deep(h2),
.markdown-preview :deep(h3) {
  color: #111827;
  font-weight: 700;
  margin: 1rem 0 0.75rem;
}

.markdown-preview :deep(h1) { font-size: 1.5rem; }
.markdown-preview :deep(h2) { font-size: 1.25rem; }

.markdown-preview :deep(p),
.markdown-preview :deep(ul),
.markdown-preview :deep(ol),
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
}

.markdown-preview :deep(pre code) {
  background: transparent;
  color: inherit;
  padding: 0;
  display: block;
  font-family: 'Cascadia Code', 'Fira Code', Consolas, monospace;
  font-size: 13px;
}

.markdown-preview :deep(a) {
  color: #2563eb;
}

.empty-state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 400px;
}

@media (max-width: 960px) {
  .knowledge-layout {
    grid-template-columns: 1fr;
  }

  .knowledge-sidebar {
    height: auto;
    max-height: 320px;
  }

  .knowledge-content {
    min-height: auto;
  }

  .editor-preview-area.grid-cols-2 {
    grid-template-columns: 1fr;
  }
}
</style>
