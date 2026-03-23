<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const selectedDir = ref('')
const customDir = ref('')
const startIndex = ref(0)
const autoPublish = ref(true)
const uploading = ref(false)
const selectedStrategyId = ref(null)

const successCount = computed(() => {
  return store.uploadStatus.results.filter(item => item.result?.success).length
})

const failCount = computed(() => {
  return store.uploadStatus.results.filter(item => !item.result?.success).length
})

const progress = computed(() => {
  const total = Number(store.uploadStatus.total || 0)
  const current = Number(store.uploadStatus.current || 0)
  if (!total) return 0
  return Math.min(100, Math.round((current / total) * 100))
})

async function selectDirectory() {
  const folder = await store.selectFolder()
  if (folder) {
    selectedDir.value = folder
    customDir.value = folder
  }
}

function useCustomDir() {
  if (customDir.value.trim()) {
    selectedDir.value = customDir.value.trim()
  }
}

async function loadBaseData() {
  await store.fetchJsonDirs()
  await store.fetchPricingStrategies(true)
  if (!selectedDir.value && store.jsonDirs.length > 0) {
    selectedDir.value = store.jsonDirs[0].path
  }
  if (!selectedStrategyId.value && store.pricingStrategies.length > 0) {
    selectedStrategyId.value = store.pricingStrategies[0].id
  }
}

async function startUpload() {
  if (!selectedDir.value) {
    alert('请选择数据目录')
    return
  }
  if (!selectedStrategyId.value) {
    alert('请选择定价策略')
    return
  }

  uploading.value = true
  try {
    const result = await store.startUpload(
      selectedDir.value,
      parseInt(startIndex.value, 10) || 0,
      selectedStrategyId.value
    )
    if (!result.success) {
      alert(result.message || '启动上传失败')
    }
  } catch (error) {
    alert(`启动上传失败: ${error.message}`)
  } finally {
    uploading.value = false
  }
}

async function stopUpload() {
  await store.stopUpload()
}

async function resumeUpload() {
  await store.resumeUpload()
}

async function updateAutoPublish() {
  await store.updateConfig('auto_publish', autoPublish.value)
}

watch(
  () => store.config?.auto_publish,
  value => {
    if (value !== undefined) {
      autoPublish.value = !!value
    }
  },
  { immediate: true }
)

onMounted(async () => {
  await loadBaseData()
})
</script>

<template>
  <div class="space-y-6">
    <div class="rounded-xl bg-white p-6 shadow-sm">
      <h2 class="mb-4 text-lg font-semibold text-gray-800">开始上传</h2>

      <div class="space-y-4">
        <div>
          <label class="mb-2 block text-sm font-medium text-gray-700">选择数据目录</label>
          <select
            v-model="selectedDir"
            :disabled="store.uploadStatus.running || store.uploadStatus.paused"
            class="mb-2 w-full rounded-lg border border-gray-300 px-4 py-2 focus:ring-2 focus:ring-primary-500 disabled:bg-gray-100"
          >
            <option value="">请选择已采集目录</option>
            <option v-for="dir in store.jsonDirs" :key="dir.path" :value="dir.path">
              {{ dir.name }}（{{ dir.count }} 个商品）
            </option>
          </select>
          <div class="flex gap-2">
            <input
              v-model="customDir"
              type="text"
              placeholder="或手动输入目录路径"
              class="flex-1 rounded-lg border border-gray-300 px-4 py-2 focus:ring-2 focus:ring-primary-500"
            />
            <button
              class="rounded-lg bg-gray-100 px-4 py-2 text-gray-700 hover:bg-gray-200"
              @click="selectDirectory"
            >
              选择文件夹
            </button>
            <button
              class="rounded-lg bg-gray-100 px-4 py-2 text-gray-700 hover:bg-gray-200"
              @click="useCustomDir"
            >
              使用此路径
            </button>
          </div>
        </div>

        <div>
          <label class="mb-2 block text-sm font-medium text-gray-700">定价策略</label>
          <select
            v-model="selectedStrategyId"
            :disabled="store.uploadStatus.running || store.uploadStatus.paused"
            class="w-full rounded-lg border border-gray-300 px-4 py-2 focus:ring-2 focus:ring-primary-500 disabled:bg-gray-100"
          >
            <option :value="null">请选择定价策略</option>
            <option v-for="item in store.pricingStrategies" :key="item.id" :value="item.id">
              {{ item.name }}（加价 {{ item.percentage }}%，固定 {{ item.fixed_fee }}，最低利润 {{ item.min_profit }}）
            </option>
          </select>
        </div>

        <div>
          <label class="mb-2 block text-sm font-medium text-gray-700">起始索引</label>
          <input
            v-model="startIndex"
            type="number"
            min="0"
            :disabled="store.uploadStatus.running || store.uploadStatus.paused"
            class="w-full rounded-lg border border-gray-300 px-4 py-2 focus:ring-2 focus:ring-primary-500 disabled:bg-gray-100"
          />
          <p class="mt-1 text-xs text-gray-500">从第几个商品开始上传，0 表示第一个。</p>
        </div>

        <div>
          <label class="mb-2 block text-sm font-medium text-gray-700">发布模式</label>
          <div class="flex items-center gap-3">
            <label class="inline-flex cursor-pointer items-center select-none">
              <input
                v-model="autoPublish"
                type="checkbox"
                class="peer sr-only"
                :disabled="store.uploadStatus.running || store.uploadStatus.paused"
                @change="updateAutoPublish"
              />
              <div class="relative h-6 w-11 rounded-full bg-gray-200 transition-colors peer-checked:bg-primary-600">
                <div class="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-white transition-transform peer-checked:translate-x-5"></div>
              </div>
            </label>
            <span class="text-sm text-gray-700">
              {{ autoPublish ? '自动发布' : '手动发布' }}
            </span>
          </div>
        </div>

        <div class="flex gap-3">
          <button
            v-if="!store.uploadStatus.running && !store.uploadStatus.paused"
            class="rounded-lg bg-primary-600 px-6 py-2 text-white hover:bg-primary-700 disabled:opacity-50"
            :disabled="uploading || !selectedDir || !selectedStrategyId"
            @click="startUpload"
          >
            {{ uploading ? '启动中...' : '开始上传' }}
          </button>
          <button
            v-else-if="store.uploadStatus.running"
            class="rounded-lg bg-red-600 px-6 py-2 text-white hover:bg-red-700"
            @click="stopUpload"
          >
            停止上传
          </button>
          <button
            v-else
            class="rounded-lg bg-amber-600 px-6 py-2 text-white hover:bg-amber-700"
            @click="resumeUpload"
          >
            继续下一个商品
          </button>
        </div>
      </div>
    </div>

    <div v-if="store.uploadStatus.running || store.uploadStatus.total > 0" class="rounded-xl bg-white p-6 shadow-sm">
      <h2 class="mb-4 text-lg font-semibold text-gray-800">上传进度</h2>

      <div class="mb-4">
        <div class="mb-2 flex justify-between text-sm text-gray-600">
          <span>进度：{{ store.uploadStatus.current }} / {{ store.uploadStatus.total }}</span>
          <span>{{ progress }}%</span>
        </div>
        <div class="h-3 w-full rounded-full bg-gray-200">
          <div class="h-3 rounded-full bg-primary-600 transition-all duration-300" :style="{ width: `${progress}%` }"></div>
        </div>
      </div>

      <div class="mb-6 grid grid-cols-3 gap-4">
        <div class="rounded-lg bg-gray-50 p-4 text-center">
          <div class="text-2xl font-bold text-gray-800">{{ store.uploadStatus.total }}</div>
          <div class="text-sm text-gray-500">总商品数</div>
        </div>
        <div class="rounded-lg bg-green-50 p-4 text-center">
          <div class="text-2xl font-bold text-green-600">{{ successCount }}</div>
          <div class="text-sm text-green-600">成功</div>
        </div>
        <div class="rounded-lg bg-red-50 p-4 text-center">
          <div class="text-2xl font-bold text-red-600">{{ failCount }}</div>
          <div class="text-sm text-red-600">失败</div>
        </div>
      </div>

      <div v-if="store.uploadStatus.results.length > 0">
        <h3 class="mb-3 text-sm font-medium text-gray-700">最近上传结果</h3>
        <div class="max-h-64 space-y-2 overflow-y-auto">
          <div
            v-for="(item, index) in store.uploadStatus.results.slice().reverse()"
            :key="index"
            class="flex items-center justify-between rounded-lg px-3 py-2"
            :class="item.result?.success ? 'bg-green-50' : 'bg-red-50'"
          >
            <span class="flex-1 truncate text-sm">{{ item.file }}</span>
            <span class="ml-2 text-sm font-medium" :class="item.result?.success ? 'text-green-600' : 'text-red-600'">
              {{ item.result?.success ? '成功' : '失败' }}
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
