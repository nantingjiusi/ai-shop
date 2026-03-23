<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const boardConfig = computed(() => store.boardConfig || {})
const feedback = ref('')
const feedbackType = ref('success')

const form = reactive({
  title: '',
  subtitle: '',
  todoText: ''
})

function fillForm() {
  form.title = boardConfig.value.title || ''
  form.subtitle = boardConfig.value.subtitle || ''
  form.todoText = (boardConfig.value.todoItems || []).map((item) => item.text).join('\n')
}

watch(boardConfig, fillForm, { immediate: true, deep: true })

function buildTodoItems(todoText) {
  return todoText
    .split('\n')
    .map((text) => text.trim())
    .filter(Boolean)
    .map((text, index) => ({
      id: `todo-${Date.now()}-${index}`,
      text,
      done: false
    }))
}

async function saveConfig() {
  const previousTodos = boardConfig.value.todoItems || []
  const nextTodos = buildTodoItems(form.todoText).map((item) => {
    const existed = previousTodos.find((todo) => todo.text === item.text)
    return existed ? { ...item, done: existed.done, id: existed.id } : item
  })

  try {
    await store.saveBoardConfig({
      ...boardConfig.value,
      title: form.title.trim() || '今日工作看板',
      subtitle: form.subtitle.trim() || '把每天必须完成的工作固定展示在左侧。',
      todoItems: nextTodos
    })
    feedbackType.value = 'success'
    feedback.value = '看板配置已保存'
  } catch (error) {
    feedbackType.value = 'error'
    feedback.value = `保存失败：${error?.message || '未知错误'}`
  }
}

async function resetConfig() {
  try {
    await store.resetBoardConfig()
    feedbackType.value = 'success'
    feedback.value = '看板配置已重置'
  } catch (error) {
    feedbackType.value = 'error'
    feedback.value = `重置失败：${error?.message || '未知错误'}`
  }
}
</script>

<template>
  <div class="board-config-page">
    <section class="board-config-shell">
      <header class="board-config-header">
        <div>
          <p class="board-config-header__eyebrow">看板配置</p>
          <h2>管理左侧 Todo 和顶部文案</h2>
          <p>看板右侧的统计数据直接从系统接口读取，不需要在这里维护。这里仅编辑标题、副标题和 Todo 列表。</p>
        </div>
        <div class="board-config-header__actions">
          <button class="button button--ghost" @click="resetConfig">恢复默认</button>
          <button class="button" @click="saveConfig">保存配置</button>
        </div>
      </header>

      <div v-if="feedback" class="feedback" :class="`feedback--${feedbackType}`">
        {{ feedback }}
      </div>

      <div class="board-config-grid">
        <section class="editor-card">
          <label class="field">
            <span>看板标题</span>
            <input v-model="form.title" type="text" placeholder="例如：今日工作看板">
          </label>

          <label class="field">
            <span>副标题</span>
            <textarea
              v-model="form.subtitle"
              rows="3"
              placeholder="例如：把每天必须完成的工作固定展示在左侧。"
            />
          </label>
        </section>

        <section class="editor-card">
          <label class="field field--stretch">
            <span>Todo 列表</span>
            <small>一行一个任务。保存后会同步到工作看板左侧，并保留已有任务的勾选状态。</small>
            <textarea
              v-model="form.todoText"
              rows="14"
              placeholder="例如：\n检查采集异常和告警\n处理待上传商品\n复盘今天的问题和修复项"
            />
          </label>
        </section>
      </div>
    </section>
  </div>
</template>

<style scoped>
.board-config-page {
  display: flex;
  flex-direction: column;
}

.board-config-shell {
  border-radius: 1.25rem;
  padding: 1.5rem;
  background: linear-gradient(180deg, #ffffff, #f8fbff);
  border: 1px solid #e2e8f0;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.06);
}

.board-config-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 1rem;
  margin-bottom: 1.25rem;
}

.board-config-header__eyebrow {
  margin: 0;
  font-size: 0.78rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #64748b;
}

.board-config-header h2 {
  margin: 0.3rem 0 0;
  color: #0f172a;
  font-size: 1.4rem;
}

.board-config-header p {
  margin: 0.45rem 0 0;
  color: #475569;
  line-height: 1.7;
}

.board-config-header__actions {
  display: flex;
  gap: 0.75rem;
}

.feedback {
  margin-bottom: 1rem;
  padding: 0.85rem 1rem;
  border-radius: 0.85rem;
  font-size: 0.92rem;
}

.feedback--success {
  background: #ecfdf5;
  color: #166534;
  border: 1px solid #bbf7d0;
}

.feedback--error {
  background: #fef2f2;
  color: #b91c1c;
  border: 1px solid #fecaca;
}

.board-config-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
  gap: 1rem;
}

.editor-card {
  padding: 1.2rem;
  border-radius: 1rem;
  background: #fff;
  border: 1px solid #e2e8f0;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.field + .field {
  margin-top: 1rem;
}

.field span {
  font-size: 0.9rem;
  font-weight: 600;
  color: #0f172a;
}

.field small {
  color: #64748b;
  line-height: 1.6;
}

.field input,
.field textarea {
  width: 100%;
  padding: 0.85rem 0.95rem;
  border-radius: 0.85rem;
  border: 1px solid #cbd5e1;
  background: #fff;
  color: #0f172a;
}

.field textarea {
  resize: vertical;
}

.field--stretch textarea {
  min-height: 320px;
}

.button {
  border: none;
  border-radius: 0.85rem;
  padding: 0.8rem 1rem;
  background: #2563eb;
  color: #fff;
  cursor: pointer;
}

.button--ghost {
  background: #e2e8f0;
  color: #0f172a;
}

@media (max-width: 960px) {
  .board-config-header,
  .board-config-grid {
    grid-template-columns: 1fr;
    display: grid;
  }

  .board-config-header__actions {
    margin-top: 0.25rem;
  }
}
</style>