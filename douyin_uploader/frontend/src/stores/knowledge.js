import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useKnowledgeStore = defineStore('knowledge', () => {
  const notes = ref([])
  const categories = ref([])
  const currentNote = ref(null)
  const loading = ref(false)

  async function fetchNotes(params = {}) {
    loading.value = true
    try {
      const query = new URLSearchParams()
      if (params.category) query.set('category', params.category)
      if (params.keyword) query.set('keyword', params.keyword)

      const res = await fetch(`/api/knowledge/notes?${query}`)
      const data = await res.json()
      if (data.success) {
        notes.value = data.notes || []
        categories.value = data.categories || []
      }
    } finally {
      loading.value = false
    }
  }

  async function fetchNote(noteId) {
    const res = await fetch(`/api/knowledge/notes/${noteId}`)
    const data = await res.json()
    if (data.success) {
      currentNote.value = data.note
    }
    return data
  }

  async function createNote(noteData) {
    const res = await fetch('/api/knowledge/notes', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(noteData),
    })
    return await res.json()
  }

  async function updateNote(noteId, noteData) {
    const res = await fetch(`/api/knowledge/notes/${noteId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(noteData),
    })
    return await res.json()
  }

  async function deleteNote(noteId) {
    const res = await fetch(`/api/knowledge/notes/${noteId}`, { method: 'DELETE' })
    return await res.json()
  }

  async function togglePin(noteId) {
    const res = await fetch(`/api/knowledge/notes/${noteId}/pin`, { method: 'POST' })
    return await res.json()
  }

  async function exportNote(noteId) {
    const res = await fetch(`/api/knowledge/notes/${noteId}/export`)
    const data = await res.json()
    if (data.success) {
      const blob = new Blob([data.content], { type: 'text/markdown;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = data.filename
      a.click()
      URL.revokeObjectURL(url)
    }
  }

  async function createCategory(categoryData) {
    const res = await fetch('/api/knowledge/categories', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(categoryData),
    })
    return await res.json()
  }

  async function updateCategory(categoryId, categoryData) {
    const res = await fetch(`/api/knowledge/categories/${categoryId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(categoryData),
    })
    return await res.json()
  }

  async function deleteCategory(categoryId) {
    const res = await fetch(`/api/knowledge/categories/${categoryId}`, { method: 'DELETE' })
    return await res.json()
  }

  return {
    notes,
    categories,
    currentNote,
    loading,
    fetchNotes,
    fetchNote,
    createNote,
    updateNote,
    deleteNote,
    togglePin,
    exportNote,
    createCategory,
    updateCategory,
    deleteCategory,
  }
})
