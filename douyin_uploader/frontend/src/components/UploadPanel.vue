﻿<script setup>
import { ref, computed, onMounted, watch } from "vue"
import { useAppStore } from '../stores/app'

const store = useAppStore()

const selectedDir = ref('')
const customDir = ref('')
const startIndex = ref(0)
const autoPublish = ref(true)
const uploading = ref(false)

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

onMounted(async () => {
  await store.fetchJsonDirs()
  if (store.jsonDirs.length > 0) {
    selectedDir.value = store.jsonDirs[0].path
  }
})

watch(
  () => store.config?.auto_publish,
  (val) => {
    if (val !== undefined) {
      autoPublish.value = !!val
    }
  },
  { immediate: true }
)

async function startUpload() {
  if (!selectedDir.value) {
    alert('请选择数据目录')
    return
  }

  uploading.value = true
  try {
    const result = await store.startUpload(selectedDir.value, parseInt(startIndex.value) || 0)
    if (!result.success) {
      alert(result.message || '启动失败')
    }
  } catch (e) {
    alert('错误: ' + e.message)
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
  await store.updateConfig("auto_publish", autoPublish.value)
}

const successCount = computed(() => {
  return store.uploadStatus.results.filter(r => r.result?.success).length
})

const failCount = computed(() => {
  return store.uploadStatus.results.filter(r => !r.result?.success).length
})
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">开始上传</h2>

      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">选择数据目录</label>
          <select
            v-model="selectedDir"
            :disabled="store.uploadStatus.running || store.uploadStatus.paused"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 disabled:bg-gray-100 mb-2"
          >
            <option value="">-- 选择已爬取的目录 --</option>
            <option v-for="dir in store.jsonDirs" :key="dir.path" :value="dir.path">
              {{ dir.name }} ({{ dir.count }}个商品)
            </option>
          </select>
          <div class="flex gap-2">
            <input
              v-model="customDir"
              type="text"
              placeholder="或手动输入目录路径"
              class="flex-1 px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500"
            />
            <button
              @click="selectDirectory"
              class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200"
            >
              选择文件夹
            </button>
            <button
              @click="useCustomDir"
              class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200"
            >
              使用此路径
            </button>
          </div>
          <p class="text-xs text-gray-500 mt-1">提示：目录应包含 info.json 文件</p>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">起始索引</label>
          <input
            v-model="startIndex"
            type="number"
            min="0"
            :disabled="store.uploadStatus.running || store.uploadStatus.paused"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 disabled:bg-gray-100"
          />
          <p class="text-xs text-gray-500 mt-1">从第几个商品开始上传（0 为第一个）</p>
        </div>

        <div>
          <label class="block text-sm font-medium text-gray-700 mb-2">发布模式</label>
          <div class="flex items-center gap-3">
            <label class="inline-flex items-center cursor-pointer select-none">
              <input
                type="checkbox"
                v-model="autoPublish"
                @change="updateAutoPublish"
                :disabled="store.uploadStatus.running || store.uploadStatus.paused"
                class="sr-only peer"
              />
              <div class="w-11 h-6 bg-gray-200 rounded-full peer peer-checked:bg-primary-600 transition-colors relative">
                <div class="absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full transition-transform peer-checked:translate-x-5"></div>
              </div>
            </label>
            <span class="text-sm text-gray-700">
              {{ autoPublish ? '自动发布（填完即发布并继续）' : '手动发布（填完后等待你点击发布）' }}
            </span>
          </div>
          <p class="text-xs text-gray-500 mt-1">手动发布模式下，发布完成后请点击“继续下一个商品”。</p>
        </div>

        <div class="flex gap-3">
          <button
            v-if="!store.uploadStatus.running && !store.uploadStatus.paused"
            @click="startUpload"
            :disabled="uploading || !selectedDir"
            class="px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
          >
            {{ uploading ? '准备中...' : '开始上传' }}
          </button>
          <button
            v-else-if="store.uploadStatus.running"
            @click="stopUpload"
            class="px-6 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700"
          >
            停止上传
          </button>
          <button
            v-else-if="store.uploadStatus.paused"
            @click="resumeUpload"
            class="px-6 py-2 bg-amber-600 text-white rounded-lg hover:bg-amber-700"
          >
            继续下一个商品
          </button>
        </div>
        <div v-if="store.uploadStatus.paused" class="text-sm text-amber-600">
          已暂停：请在抖音后台手动发布该商品，然后点击“继续下一个商品”。
        </div>
      </div>
    </div>

    <div v-if="store.uploadStatus.running || store.uploadStatus.total > 0" class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">上传进度</h2>

      <div class="mb-4">
        <div class="flex justify-between text-sm text-gray-600 mb-2">
          <span>进度: {{ store.uploadStatus.current }} / {{ store.uploadStatus.total }}</span>
          <span>{{ store.progress }}%</span>
        </div>
        <div class="w-full bg-gray-200 rounded-full h-3">
          <div
            class="bg-primary-600 h-3 rounded-full transition-all duration-300"
            :style="{ width: store.progress + '%' }"
          ></div>
        </div>
      </div>

      <div class="grid grid-cols-3 gap-4 mb-6">
        <div class="text-center p-4 bg-gray-50 rounded-lg">
          <div class="text-2xl font-bold text-gray-800">{{ store.uploadStatus.total }}</div>
          <div class="text-sm text-gray-500">总商品数</div>
        </div>
        <div class="text-center p-4 bg-green-50 rounded-lg">
          <div class="text-2xl font-bold text-green-600">{{ successCount }}</div>
          <div class="text-sm text-green-600">成功</div>
        </div>
        <div class="text-center p-4 bg-red-50 rounded-lg">
          <div class="text-2xl font-bold text-red-600">{{ failCount }}</div>
          <div class="text-sm text-red-600">失败</div>
        </div>
      </div>

      <div v-if="store.uploadStatus.results.length > 0">
        <h3 class="text-sm font-medium text-gray-700 mb-3">最近上传结果</h3>
        <div class="space-y-2 max-h-64 overflow-y-auto">
          <div
            v-for="(item, idx) in store.uploadStatus.results.slice().reverse()"
            :key="idx"
            class="flex items-center justify-between px-3 py-2 rounded-lg"
            :class="item.result?.success ? 'bg-green-50' : 'bg-red-50'"
          >
            <span class="text-sm truncate flex-1">{{ item.file }}</span>
            <span
              class="text-sm font-medium ml-2"
              :class="item.result?.success ? 'text-green-600' : 'text-red-600'"
            >
              {{ item.result?.success ? '成功' : '失败' }}
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
