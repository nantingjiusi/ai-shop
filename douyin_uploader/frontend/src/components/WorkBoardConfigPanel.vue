<script setup>
import { computed, reactive, ref, watch } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NForm,
  NFormItem,
  NGrid,
  NGridItem,
  NInput,
  NSpace
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const boardConfig = computed(() => store.boardConfig || {})
const saving = ref(false)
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

  saving.value = true
  try {
    await store.saveBoardConfig({
      ...boardConfig.value,
      title: form.title.trim() || '森畔货盘中台',
      subtitle: form.subtitle.trim() || '每日运营看板与待办事项总览。',
      todoItems: nextTodos
    })
    feedbackType.value = 'success'
    feedback.value = '看板配置已保存'
  } catch (error) {
    feedbackType.value = 'error'
    feedback.value = `保存失败：${error?.message || '未知错误'}`
  } finally {
    saving.value = false
  }
}

async function resetConfig() {
  saving.value = true
  try {
    await store.resetBoardConfig()
    feedbackType.value = 'success'
    feedback.value = '看板配置已重置'
  } catch (error) {
    feedbackType.value = 'error'
    feedback.value = `重置失败：${error?.message || '未知错误'}`
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <n-space vertical :size="16">
    <n-card :bordered="false">
      <n-space justify="space-between" align="start" :wrap="true">
        <div>
          <div class="config-eyebrow">看板配置</div>
          <div class="config-title">管理顶部文案和 Todo 列表</div>
          <div class="config-subtitle">
            看板右侧统计数据直接从系统接口读取，这里只维护标题、副标题和 Todo 列表。
          </div>
        </div>
        <n-space>
          <n-button secondary @click="resetConfig" :loading="saving">恢复默认</n-button>
          <n-button type="primary" @click="saveConfig" :loading="saving">保存配置</n-button>
        </n-space>
      </n-space>
    </n-card>

    <n-alert v-if="feedback" :type="feedbackType" :show-icon="true">
      {{ feedback }}
    </n-alert>

    <n-grid :cols="24" :x-gap="16" :y-gap="16" responsive="screen">
      <n-grid-item :span="24" :l-span="10">
        <n-card title="基础信息" :bordered="false">
          <n-form label-placement="top">
            <n-form-item label="看板标题">
              <n-input v-model:value="form.title" placeholder="例如：森畔货盘中台" />
            </n-form-item>
            <n-form-item label="副标题">
              <n-input
                v-model:value="form.subtitle"
                type="textarea"
                :rows="4"
                placeholder="例如：每日运营看板与待办事项总览。"
              />
            </n-form-item>
          </n-form>
        </n-card>
      </n-grid-item>

      <n-grid-item :span="24" :l-span="14">
        <n-card title="Todo 列表" :bordered="false">
          <n-space vertical :size="12">
            <n-alert type="info" :show-icon="false">
              一行一个任务。保存后会同步到工作看板，并保留同名任务已有的勾选状态。
            </n-alert>
            <n-input
              v-model:value="form.todoText"
              type="textarea"
              :rows="14"
              placeholder="例如：&#10;检查采集异常和告警&#10;处理待上传商品&#10;复盘今天的问题和修复项"
            />
          </n-space>
        </n-card>
      </n-grid-item>
    </n-grid>
  </n-space>
</template>

<style scoped>
.config-eyebrow {
  color: #64748b;
  font-size: 12px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  margin-bottom: 4px;
}

.config-title {
  color: #0f172a;
  font-size: 24px;
  font-weight: 700;
  line-height: 1.3;
}

.config-subtitle {
  margin-top: 4px;
  color: #475569;
  line-height: 1.7;
}

@media (max-width: 960px) {
  .config-title {
    font-size: 20px;
  }
}
</style>
