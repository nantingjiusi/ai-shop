<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <div class="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <h2 class="text-lg font-semibold text-gray-800">材质告警记录</h2>
          <p class="mt-1 text-sm text-gray-500">
            这里会展示采集过程中落库的材质告警，方便按商品追溯问题。
          </p>
        </div>

        <div class="flex flex-col gap-3 sm:flex-row">
          <input
            v-model="keyword"
            type="text"
            class="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-primary-500 focus:outline-none"
            placeholder="搜索 商品ID / 货号 / 标题 / 告警内容"
            @keyup.enter="loadWarnings"
          />
          <button
            class="rounded-lg bg-gray-100 px-4 py-2 text-sm text-gray-700 hover:bg-gray-200"
            :disabled="loading"
            @click="loadWarnings"
          >
            {{ loading ? '加载中...' : '刷新记录' }}
          </button>
        </div>
      </div>

      <div class="mt-4 flex items-center justify-between text-sm text-gray-500">
        <span>共 {{ warnings.length }} 条记录</span>
        <span>默认展示最近 {{ limit }} 条</span>
      </div>

      <div v-if="warnings.length" class="mt-4 overflow-x-auto">
        <table class="min-w-full divide-y divide-gray-200 text-sm">
          <thead class="bg-gray-50">
            <tr>
              <th class="px-3 py-3 text-left font-medium text-gray-600">时间</th>
              <th class="px-3 py-3 text-left font-medium text-gray-600">17网商品ID</th>
              <th class="px-3 py-3 text-left font-medium text-gray-600">货号</th>
              <th class="px-3 py-3 text-left font-medium text-gray-600">标题</th>
              <th class="px-3 py-3 text-left font-medium text-gray-600">告警</th>
              <th class="px-3 py-3 text-left font-medium text-gray-600">原始材质</th>
              <th class="px-3 py-3 text-left font-medium text-gray-600">解析结果</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-gray-100 bg-white">
            <tr v-for="item in warnings" :key="item.id" class="align-top">
              <td class="px-3 py-3 text-gray-500 whitespace-nowrap">{{ formatTime(item.created_at) }}</td>
              <td class="px-3 py-3 text-gray-700 whitespace-nowrap">{{ item.item_id || '-' }}</td>
              <td class="px-3 py-3 text-gray-700 whitespace-nowrap">{{ item.sku || '-' }}</td>
              <td class="px-3 py-3 text-gray-700 min-w-[240px]">
                <div class="font-medium">{{ item.title || '-' }}</div>
                <div v-if="item.url" class="mt-1 break-all text-xs text-gray-400">{{ item.url }}</div>
              </td>
              <td class="px-3 py-3 min-w-[220px]">
                <div class="font-medium text-amber-700">{{ item.message || item.code || '-' }}</div>
                <div v-if="item.code" class="mt-1 text-xs text-gray-400">{{ item.code }}</div>
              </td>
              <td class="px-3 py-3 min-w-[220px] text-gray-700 break-all">
                {{ item.detail?.raw_text || '-' }}
              </td>
              <td class="px-3 py-3 min-w-[240px]">
                <div v-if="formatParsed(item.detail?.parsed)" class="whitespace-pre-wrap break-all text-gray-700">
                  {{ formatParsed(item.detail?.parsed) }}
                </div>
                <span v-else class="text-gray-400">-</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-else class="mt-6 rounded-lg border border-dashed border-gray-200 bg-gray-50 px-4 py-10 text-center text-sm text-gray-400">
        暂无材质告警记录
      </div>
    </div>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { createDiscreteApi } from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const { message } = createDiscreteApi(['message'])

const warnings = ref([])
const keyword = ref('')
const loading = ref(false)
const limit = 200

function formatTime(value) {
  if (!value) return '-'
  return String(value).replace('T', ' ').slice(0, 19)
}

function formatParsed(parsed) {
  if (!Array.isArray(parsed) || !parsed.length) return ''
  return parsed
    .map((item) => {
      const name = item?.name || ''
      const percent = item?.percent || ''
      return percent ? `${name} ${percent}%` : name
    })
    .filter(Boolean)
    .join('\n')
}

async function loadWarnings() {
  loading.value = true
  try {
    const res = await store.fetchScrapeWarnings({ limit, keyword: keyword.value })
    warnings.value = res.items || []
  } catch (e) {
    message.error(`加载材质告警失败: ${e.message}`)
  } finally {
    loading.value = false
  }
}

onMounted(loadWarnings)
</script>
