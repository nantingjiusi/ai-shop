<script setup>
import { computed } from 'vue'
import { NCard, NText, NTag, NSpace, NButton, NEmpty } from 'naive-ui'

const props = defineProps({
  notes: {
    type: Array,
    default: () => [],
  },
  currentNoteId: {
    type: Number,
    default: null,
  },
})

const emit = defineEmits(['select', 'pin', 'delete', 'export'])

function formatDate(dateStr) {
  if (!dateStr) return ''
  const date = new Date(dateStr)
  return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
}
</script>

<template>
  <div class="knowledge-list">
    <NEmpty v-if="notes.length === 0" description="暂无笔记" />
    <div v-else class="notes-scroll">
      <NCard
        v-for="note in notes"
        :key="note.id"
        size="small"
        class="note-card"
        :class="{ 'note-card--active': note.id === currentNoteId }"
        @click="emit('select', note)"
      >
        <div class="note-header">
          <div class="note-title">
            <span v-if="note.is_pinned" class="pin-icon">📌</span>
            {{ note.title || '无标题' }}
          </div>
          <NSpace :size="4">
            <NButton size="tiny" quaternary @click.stop="emit('pin', note.id)">
              {{ note.is_pinned ? '📌' : '📍' }}
            </NButton>
          </NSpace>
        </div>
        <div class="note-meta">
          <NTag v-if="note.category" size="small" type="info">{{ note.category }}</NTag>
          <NTag v-if="note.tags" size="small" type="default">{{ note.tags }}</NTag>
          <span class="note-date">{{ formatDate(note.updated_at) }}</span>
          <span class="note-views">👁️ {{ note.view_count || 0 }}</span>
        </div>
        <div v-if="note.content" class="note-preview">
          {{ note.content.substring(0, 80) }}{{ note.content.length > 80 ? '...' : '' }}
        </div>
      </NCard>
    </div>
  </div>
</template>

<style scoped>
.knowledge-list {
  height: 100%;
}

.notes-scroll {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 100%;
  overflow-y: auto;
}

.note-card {
  cursor: pointer;
  border-radius: 12px;
  transition: all 0.2s ease;
}

.note-card:hover {
  border-color: #3b82f6;
}

.note-card--active {
  border-color: #3b82f6;
  background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
}

.note-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  margin-bottom: 8px;
}

.note-title {
  font-weight: 600;
  font-size: 14px;
  color: #0f172a;
  line-height: 1.4;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.pin-icon {
  margin-right: 4px;
}

.note-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  margin-bottom: 6px;
}

.note-date,
.note-views {
  font-size: 11px;
  color: #94a3b8;
}

.note-preview {
  font-size: 12px;
  color: #64748b;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
