<template>
  <div class="task-manager">
    <h2 class="text-xl font-bold mb-4">任务队列管理</h2>
    
    <!-- 统计信息 -->
    <div class="stats-grid mb-6">
      <div class="stat-card">
        <div class="stat-value">{{ taskQueueStatus.pending || 0 }}</div>
        <div class="stat-label">待处理</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ taskQueueStatus.processing || 0 }}</div>
        <div class="stat-label">处理中</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ taskQueueStatus.failed || 0 }}</div>
        <div class="stat-label">失败</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ processedCount }}</div>
        <div class="stat-label">已完成</div>
      </div>
    </div>

    <!-- 操作按钮 -->
    <div class="actions mb-6">
      <button 
        @click="refreshData" 
        class="btn btn-primary mr-2"
        :disabled="loading"
      >
        {{ loading ? '刷新中...' : '刷新数据' }}
      </button>
      <button 
        @click="showAddDialog = true" 
        class="btn btn-success mr-2"
      >
        添加任务
      </button>
      <button 
        @click="showProcessedTasks = !showProcessedTasks" 
        class="btn btn-secondary mr-2"
      >
        {{ showProcessedTasks ? '隐藏已完成' : '显示已完成' }} ({{ processedCount }})
      </button>
      <button 
        @click="confirmClearQueue" 
        class="btn btn-danger mr-2"
      >
        清空队列
      </button>
      <button 
        @click="confirmResetAll" 
        class="btn btn-warning"
      >
        重置所有记录
      </button>
    </div>

    <!-- 待处理任务列表 -->
    <div class="task-section mb-6">
      <h3 class="text-lg font-semibold mb-3">
        待处理任务 ({{ pendingTasks.length }})
      </h3>
      <div v-if="pendingTasks.length === 0" class="empty-state">
        暂无待处理任务
      </div>
      <div v-else class="task-list">
        <div 
          v-for="task in pendingTasks" 
          :key="task.task_id"
          class="task-item"
          :class="{ 'processing': task.status === 'processing' }"
        >
          <div class="task-info">
            <div class="task-id">{{ task.task_id }}</div>
            <div class="task-details">
              <span v-if="task.shop_name" class="detail-tag">{{ task.shop_name }}</span>
              <span v-if="task.sku" class="detail-tag">SKU: {{ task.sku }}</span>
              <span v-if="task.title" class="detail-tag text-truncate">{{ task.title }}</span>
              <span class="detail-tag">¥{{ task.price }}</span>
            </div>
            <div class="task-meta">
              <span class="status-badge" :class="task.status">{{ task.status }}</span>
              <span class="time">{{ formatTime(task.created_at) }}</span>
            </div>
          </div>
          <div class="task-actions">
            <button 
              @click="removeTaskItem(task.task_id)" 
              class="btn btn-sm btn-danger"
              :disabled="task.status === 'processing'"
            >
              移除
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 失败任务列表 -->
    <div class="task-section mb-6">
      <h3 class="text-lg font-semibold mb-3">
        失败任务 ({{ failedTasks.length }})
        <button 
          @click="loadFailedTasks" 
          class="btn btn-sm btn-secondary ml-2"
          :disabled="loadingFailed"
        >
          {{ loadingFailed ? '加载中...' : '刷新' }}
        </button>
      </h3>
      <div v-if="failedTasks.length === 0" class="empty-state">
        暂无失败任务
      </div>
      <div v-else class="task-list">
        <div 
          v-for="task in failedTasks" 
          :key="task.task_id"
          class="task-item failed"
        >
          <div class="task-info">
            <div class="task-id">{{ task.task_id }}</div>
            <div class="task-details">
              <span v-if="task.shop_name" class="detail-tag">{{ task.shop_name }}</span>
              <span v-if="task.sku" class="detail-tag">SKU: {{ task.sku }}</span>
              <span v-if="task.title" class="detail-tag text-truncate">{{ task.title }}</span>
              <span class="detail-tag">¥{{ task.price }}</span>
            </div>
            <div class="task-meta">
              <span class="status-badge failed">failed</span>
              <span v-if="task.error" class="error-text" :title="task.error">{{ task.error.substring(0, 50) }}...</span>
              <span class="time">{{ formatTime(task.created_at) }}</span>
            </div>
          </div>
          <div class="task-actions">
            <button 
              @click="retryTask(task.task_id)" 
              class="btn btn-sm btn-success mr-2"
            >
              重新投递
            </button>
            <button 
              @click="removeFailedTask(task.task_id)" 
              class="btn btn-sm btn-danger"
            >
              移除
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 已完成任务列表 -->
    <div v-if="showProcessedTasks" class="task-section">
      <h3 class="text-lg font-semibold mb-3">
        已完成任务 ({{ processedTasksList.length }})
      </h3>
      <div v-if="processedTasksList.length === 0" class="empty-state">
        暂无已完成任务
      </div>
      <div v-else class="task-list">
        <div 
          v-for="task in processedTasksList" 
          :key="task.task_id"
          class="task-item completed"
        >
          <div class="task-info">
            <div class="task-id">{{ task.task_id }}</div>
            <div class="task-details">
              <span v-if="task.shop_name" class="detail-tag">{{ task.shop_name }}</span>
              <span v-if="task.sku" class="detail-tag">SKU: {{ task.sku }}</span>
              <span v-if="task.title" class="detail-tag text-truncate">{{ task.title }}</span>
            </div>
            <div class="task-meta">
              <span class="time">完成于: {{ formatTime(task.completed_at) }}</span>
            </div>
          </div>
          <div class="task-actions">
            <button 
              @click="resetProcessedItem(task)" 
              class="btn btn-sm btn-warning"
            >
              重新上传
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 添加任务对话框 -->
    <div v-if="showAddDialog" class="dialog-overlay" @click.self="showAddDialog = false">
      <div class="dialog dialog-large">
        <h3 class="dialog-title">批量添加任务到队列</h3>
        <div class="dialog-content">
          <p class="mb-2 text-sm text-gray-600">输入商品文件夹路径，每行一个：</p>
          <textarea 
            v-model="newTaskPaths" 
            rows="8" 
            class="input mb-3 font-mono text-sm"
            placeholder="例如：
E:\\code\\ai-shop\\17zwd_output\\1_item_123456
E:\\code\\ai-shop\\17zwd_output\\2_item_123457
E:\\code\\ai-shop\\17zwd_output\\3_item_123458"
          ></textarea>
          <div class="flex gap-2 mb-3">
            <button @click="selectFolders" class="btn btn-secondary btn-sm">
              选择单个文件夹
            </button>
            <button @click="selectFoldersBatch" class="btn btn-secondary btn-sm">
              批量选择文件夹
            </button>
            <button @click="clearPaths" class="btn btn-secondary btn-sm">
              清空
            </button>
          </div>
          <div v-if="parsedPaths.length > 0" class="text-sm text-gray-600">
            已识别 {{ parsedPaths.length }} 个路径
          </div>
        </div>
        <div class="dialog-actions">
          <button @click="showAddDialog = false" class="btn btn-secondary mr-2">取消</button>
          <button 
            @click="addNewTasks" 
            class="btn btn-primary" 
            :disabled="parsedPaths.length === 0 || addingTasks"
          >
            {{ addingTasks ? '添加中...' : `添加 ${parsedPaths.length} 个任务` }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useAppStore } from '../stores/app.js'
import { createDiscreteApi } from 'naive-ui'

const store = useAppStore()
const { message } = createDiscreteApi(['message'])

const loading = ref(false)
const showProcessedTasks = ref(true)  // 默认显示已完成任务
const processedCount = ref(0)
const processedTasks = ref({})
const showAddDialog = ref(false)
const newTaskPaths = ref('')
const failedTasks = ref([])
const loadingFailed = ref(false)
const addingTasks = ref(false)

const parsedPaths = computed(() => {
  return newTaskPaths.value
    .split('\n')
    .map(p => p.trim())
    .filter(p => p.length > 0)
})

const taskQueueStatus = computed(() => store.taskQueueStatus || {})
const taskQueueTasks = computed(() => store.taskQueueTasks || [])

const pendingTasks = computed(() => {
  return taskQueueTasks.value.filter(t => t.status === 'pending' || t.status === 'processing')
})

const processedTasksList = computed(() => {
  return Object.entries(processedTasks.value).map(([task_id, info]) => ({
    task_id,
    ...info
  })).sort((a, b) => new Date(b.completed_at) - new Date(a.completed_at))
})

function formatTime(isoString) {
  if (!isoString) return ''
  const date = new Date(isoString)
  return date.toLocaleString('zh-CN')
}

async function refreshData() {
  loading.value = true
  try {
    await store.fetchTaskQueueStatus()
    processedCount.value = await store.getProcessedCount()
    // 始终加载已完成任务数据（用于显示数量）
    processedTasks.value = await store.fetchProcessedTasks()
    // 同时加载失败任务
    await loadFailedTasks()
  } catch (e) {
    console.error('刷新数据失败:', e)
    message.error('刷新数据失败: ' + e.message)
  } finally {
    loading.value = false
  }
}

async function loadFailedTasks() {
  loadingFailed.value = true
  try {
    failedTasks.value = await store.fetchFailedTasks()
  } catch (e) {
    console.error('加载失败任务失败:', e)
    message.error('加载失败任务失败: ' + e.message)
  } finally {
    loadingFailed.value = false
  }
}

async function retryTask(taskId) {
  try {
    await store.retryFailedTask(taskId)
    message.success('任务已重新投递到队列')
    await loadFailedTasks()
    await store.fetchTaskQueueStatus()
  } catch (e) {
    message.error('重新投递失败: ' + e.message)
  }
}

async function removeFailedTask(taskId) {
  try {
    await store.removeTask(taskId)
    message.success('失败任务已移除')
    await loadFailedTasks()
  } catch (e) {
    message.error('移除失败: ' + e.message)
  }
}

async function removeTaskItem(taskId) {
  try {
    await store.removeTask(taskId)
    message.success('任务已移除')
  } catch (e) {
    message.error('移除失败: ' + e.message)
  }
}

async function resetProcessedItem(task) {
  try {
    console.log('重新上传任务:', task)
    
    // 1. 从已处理记录中移除
    await store.resetProcessedById(task.task_id)
    console.log('已从已处理记录中移除')
    
    // 2. 自动添加到队列
    if (task.folder_path) {
      console.log('尝试添加到队列，路径:', task.folder_path)
      const result = await store.addToQueue(task.folder_path)
      console.log('添加队列结果:', result)
      if (result.success) {
        message.success('已重置并添加到队列')
      } else {
        message.warning('已重置，但添加队列失败（可能已在队列中）')
      }
    } else {
      console.log('缺少 folder_path:', task)
      message.success('已重置，但缺少文件夹路径，请手动添加')
    }
    
    // 3. 刷新数据
    processedTasks.value = await store.fetchProcessedTasks()
    processedCount.value = await store.getProcessedCount()
    await store.fetchTaskQueueStatus()
  } catch (e) {
    console.error('重置失败:', e)
    message.error('重置失败: ' + e.message)
  }
}

async function confirmClearQueue() {
  try {
    await store.clearTaskQueue()
    message.success('队列已清空')
    await refreshData()
  } catch (e) {
    message.error('清空失败: ' + e.message)
  }
}

async function confirmResetAll() {
  try {
    await store.resetProcessedRecord()
    processedTasks.value = {}
    processedCount.value = 0
    message.success('所有记录已重置')
  } catch (e) {
    message.error('重置失败: ' + e.message)
  }
}

async function addNewTasks() {
  if (parsedPaths.value.length === 0) return
  
  addingTasks.value = true
  let successCount = 0
  let failCount = 0
  let skipCount = 0
  
  try {
    for (const folderPath of parsedPaths.value) {
      try {
        const result = await store.addToQueue(folderPath)
        if (result.success) {
          successCount++
        } else {
          skipCount++  // 已在队列中或已处理
        }
      } catch (e) {
        console.error(`添加失败 ${folderPath}:`, e)
        failCount++
      }
    }
    
    // 显示结果
    if (successCount > 0) {
      message.success(`成功添加 ${successCount} 个任务`)
    }
    if (skipCount > 0) {
      message.warning(`${skipCount} 个任务已在队列中或已处理，已跳过`)
    }
    if (failCount > 0) {
      message.error(`${failCount} 个任务添加失败`)
    }
    
    if (successCount > 0) {
      showAddDialog.value = false
      newTaskPaths.value = ''
      await refreshData()
    }
  } catch (e) {
    message.error('批量添加失败: ' + e.message)
  } finally {
    addingTasks.value = false
  }
}

async function selectFolders() {
  try {
    const folder = await store.selectFolder()
    if (folder) {
      // 如果文本框为空，直接添加；否则换行后添加
      if (newTaskPaths.value) {
        newTaskPaths.value += '\n' + folder
      } else {
        newTaskPaths.value = folder
      }
    }
  } catch (e) {
    message.error('选择文件夹失败: ' + e.message)
  }
}

async function selectFoldersBatch() {
  try {
    const result = await store.selectFoldersBatch()
    if (result.folders && result.folders.length > 0) {
      // 将识别的文件夹添加到文本框
      const foldersText = result.folders.join('\n')
      if (newTaskPaths.value) {
        newTaskPaths.value += '\n' + foldersText
      } else {
        newTaskPaths.value = foldersText
      }
      message.success(`已识别 ${result.folders.length} 个商品文件夹，您可以删除不需要的`)
    } else {
      message.warning('未找到包含 info.json 的商品文件夹')
    }
  } catch (e) {
    message.error('批量选择文件夹失败: ' + e.message)
  }
}

function clearPaths() {
  newTaskPaths.value = ''
}

onMounted(() => {
  refreshData()
})
</script>

<style scoped>
.task-manager {
  padding: 20px;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

.stat-card {
  background: #f5f5f5;
  border-radius: 8px;
  padding: 16px;
  text-align: center;
}

.stat-value {
  font-size: 32px;
  font-weight: bold;
  color: #1890ff;
}

.stat-label {
  font-size: 14px;
  color: #666;
  margin-top: 4px;
}

.actions {
  display: flex;
  gap: 8px;
}

.task-section {
  background: #fff;
  border-radius: 8px;
  padding: 16px;
  border: 1px solid #e8e8e8;
}

.task-list {
  max-height: 400px;
  overflow-y: auto;
}

.task-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px;
  border-bottom: 1px solid #f0f0f0;
  transition: background 0.2s;
}

.task-item:hover {
  background: #f5f5f5;
}

.task-item.processing {
  background: #e6f7ff;
  border-left: 3px solid #1890ff;
}

.task-item.completed {
  opacity: 0.7;
}

.task-item.failed {
  background: #fff1f0;
  border-left: 3px solid #ff4d4f;
}

.error-text {
  font-size: 11px;
  color: #ff4d4f;
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task-info {
  flex: 1;
}

.task-id {
  font-weight: bold;
  font-size: 14px;
  margin-bottom: 4px;
}

.task-details {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 4px;
}

.detail-tag {
  font-size: 12px;
  color: #666;
  background: #f0f0f0;
  padding: 2px 8px;
  border-radius: 4px;
}

.detail-tag.text-truncate {
  max-width: 200px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task-meta {
  display: flex;
  gap: 12px;
  align-items: center;
}

.status-badge {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 4px;
  text-transform: uppercase;
}

.status-badge.pending {
  background: #fff7e6;
  color: #fa8c16;
}

.status-badge.processing {
  background: #e6f7ff;
  color: #1890ff;
}

.status-badge.failed {
  background: #fff1f0;
  color: #ff4d4f;
}

.time {
  font-size: 12px;
  color: #999;
}

.empty-state {
  text-align: center;
  padding: 40px;
  color: #999;
}

.btn {
  padding: 8px 16px;
  border-radius: 4px;
  border: none;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.2s;
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-primary {
  background: #1890ff;
  color: white;
}

.btn-secondary {
  background: #f0f0f0;
  color: #333;
}

.btn-danger {
  background: #ff4d4f;
  color: white;
}

.btn-success {
  background: #52c41a;
  color: white;
}

.btn-warning {
  background: #faad14;
  color: white;
}

.btn-sm {
  padding: 4px 12px;
  font-size: 12px;
}

.input {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  font-size: 14px;
}

.dialog-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.dialog {
  background: white;
  border-radius: 8px;
  padding: 24px;
  min-width: 400px;
  max-width: 90vw;
  max-height: 90vh;
  overflow-y: auto;
}

.dialog-large {
  min-width: 600px;
}

.dialog-content textarea {
  resize: vertical;
  min-height: 120px;
}

.dialog-title {
  font-size: 18px;
  font-weight: bold;
  margin-bottom: 16px;
}

.dialog-content {
  margin-bottom: 24px;
}

.dialog-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
