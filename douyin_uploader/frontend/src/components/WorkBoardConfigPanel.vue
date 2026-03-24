<script setup>
import { computed, reactive, ref, watch } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NSpace,
  NTag, NThing
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const boardConfig = computed(() => store.boardConfig || {})
const saving = ref(false)
const feedback = ref('')
const feedbackType = ref('success')
const basicModalVisible = ref(false)
const todoModalVisible = ref(false)

const basicForm = reactive({
  title: '',
  subtitle: ''
})

const todoForm = reactive({
  todoText: ''
})

const todoCount = computed(() => (boardConfig.value.todoItems || []).length)

function syncForms() {
  basicForm.title = boardConfig.value.title || ''
  basicForm.subtitle = boardConfig.value.subtitle || ''
  todoForm.todoText = (boardConfig.value.todoItems || []).map((item) => item.text).join('\n')
}

watch(boardConfig, syncForms, { immediate: true, deep: true })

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

async function saveBasicInfo() {
  saving.value = true
  try {
    await store.saveBoardConfig({
      ...boardConfig.value,
      title: basicForm.title.trim() || '森畔货盘中台',
      subtitle: basicForm.subtitle.trim() || '每日运营看板与待办事项总览。'
    })
    feedbackType.value = 'success'
    feedback.value = '基础信息已保存'
    basicModalVisible.value = false
  } catch (error) {
    feedbackType.value = 'error'
    feedback.value = `保存失败：${error?.message || '未知错误'}`
  } finally {
    saving.value = false
  }
}

async function saveTodoItems() {
  const previousTodos = boardConfig.value.todoItems || []
  const nextTodos = buildTodoItems(todoForm.todoText).map((item) => {
    const existed = previousTodos.find((todo) => todo.text === item.text)
    return existed ? { ...item, done: existed.done, id: existed.id } : item
  })

  saving.value = true
  try {
    await store.saveBoardConfig({
      ...boardConfig.value,
      todoItems: nextTodos
    })
    feedbackType.value = 'success'
    feedback.value = 'Todo 列表已保存'
    todoModalVisible.value = false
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
  <div class="space-y-6">
    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
      <NSpace justify="space-between" align="start" :wrap="true">
        <div>
<!--          <div class="text-2xl font-semibold text-slate-900">看板配置</div>-->
<!--          <div class="mt-1 text-sm text-slate-500">摘要卡管理看板内容</div>-->
<!--          <NThing title="看板配置" description="摘要卡管理看板内容" />-->

          <NThing>
            <template #header>
              <div class="text-2xl font-semibold text-slate-900">看板配置</div>
            </template>
            <template #description>
              <div class="text-sm text-slate-500">摘要卡管理看板内容。</div>
            </template>
          </NThing>
        </div>
        <NButton secondary :loading="saving" @click="resetConfig">恢复默认</NButton>
      </NSpace>
    </NCard>

    <NAlert v-if="feedback" :type="feedbackType" :show-icon="true">
      {{ feedback }}
    </NAlert>

    <div class="grid gap-4 lg:grid-cols-2">
      <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
        <NSpace vertical :size="14">
          <div>
            <div class="text-xs text-slate-500">基础信息</div>
            <div class="mt-1 text-xl font-semibold text-slate-900">{{ boardConfig.title || '森畔货盘中台' }}</div>
            <div class="mt-2 text-sm leading-6 text-slate-500">
              {{ boardConfig.subtitle || '每日运营看板与待办事项总览。' }}
            </div>
          </div>
          <div class="rounded-2xl bg-slate-50 p-4">
            <div class="text-xs text-slate-500">当前状态</div>
            <div class="mt-2 flex flex-wrap items-center gap-2">
              <NTag round type="info">标题已配置</NTag>
              <NTag round type="success">副标题已配置</NTag>
            </div>
          </div>
          <NButton type="primary" secondary @click="basicModalVisible = true">编辑基础信息</NButton>
        </NSpace>
      </NCard>

      <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
        <NSpace vertical :size="14">
          <div>
            <div class="text-xs text-slate-500">Todo 列表</div>
            <div class="mt-1 text-xl font-semibold text-slate-900">{{ todoCount }} 项任务</div>
            <div class="mt-2 flex flex-wrap gap-2">
              <NTag
                v-for="item in (boardConfig.todoItems || []).slice(0, 4)"
                :key="item.id"
                round
                size="small"
              >
                {{ item.text }}
              </NTag>
              <NTag v-if="todoCount > 4" round size="small" type="info">还有 {{ todoCount - 4 }} 项</NTag>
            </div>
          </div>
          <div class="rounded-2xl bg-slate-50 p-4">
            <div class="text-xs text-slate-500">维护方式</div>
            <div class="mt-2 text-sm leading-6 text-slate-500">
              一行一个任务，保存后会同步到工作看板，并保留同名任务原有的勾选状态。
            </div>
          </div>
          <NButton type="primary" secondary @click="todoModalVisible = true">编辑 Todo 列表</NButton>
        </NSpace>
      </NCard>
    </div>

    <NModal
      v-model:show="basicModalVisible"
      preset="card"
      title="编辑基础信息"
      :style="{ width: 'min(680px, calc(100vw - 32px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
    >
      <NForm label-placement="top">
        <NFormItem label="看板标题">
          <NInput v-model:value="basicForm.title" placeholder="例如：森畔货盘中台" />
        </NFormItem>
        <NFormItem label="副标题">
          <NInput
            v-model:value="basicForm.subtitle"
            type="textarea"
            :rows="4"
            placeholder="例如：每日运营看板与待办事项总览。"
          />
        </NFormItem>
      </NForm>
      <template #action>
        <NSpace justify="end">
          <NButton @click="basicModalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="saveBasicInfo">保存</NButton>
        </NSpace>
      </template>
    </NModal>

    <NModal
      v-model:show="todoModalVisible"
      preset="card"
      title="编辑 Todo 列表"
      :style="{ width: 'min(760px, calc(100vw - 32px))' }"
      content-style="max-height: calc(100vh - 140px); overflow: auto;"
    >
      <NAlert type="info" :show-icon="false" class="mb-4">
        一行一个任务。保存后会同步到工作看板，并保留同名任务已有的勾选状态。
      </NAlert>
      <NInput
        v-model:value="todoForm.todoText"
        type="textarea"
        :rows="14"
        placeholder="例如：&#10;检查采集异常和告警&#10;处理待上传商品&#10;复盘今天的问题和修复项"
      />
      <template #action>
        <NSpace justify="end">
          <NButton @click="todoModalVisible = false">取消</NButton>
          <NButton type="primary" :loading="saving" @click="saveTodoItems">保存</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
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
