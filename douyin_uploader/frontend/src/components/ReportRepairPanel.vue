<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <div class="flex items-center justify-between mb-4">
        <div>
          <h2 class="text-lg font-semibold text-gray-800">报表修复</h2>
          <p class="text-sm text-gray-500 mt-1">用抖音导出的商品报表，补充本地商品缺失的抖音商品ID。</p>
        </div>
      </div>

      <div class="grid grid-cols-1 md:grid-cols-[1fr_auto_auto] gap-3 items-center">
        <input
          v-model="reportPath"
          class="px-3 py-2 border border-gray-300 rounded-lg"
          placeholder="选择抖音导出的 Excel 报表"
        />
        <button @click="selectReport" class="px-4 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 text-sm">
          选择报表
        </button>
        <button
          @click="runRepair"
          class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm disabled:opacity-50"
          :disabled="loading || !reportPath"
        >
          {{ loading ? '处理中...' : '开始补充ID' }}
        </button>
      </div>

      <div v-if="result" class="mt-6 rounded-lg border border-gray-200 bg-gray-50 p-4 space-y-4">
        <div>
          <div class="text-base font-semibold text-gray-800">修复结果</div>
          <div class="text-sm text-gray-500 mt-1">结果文件包含：统计、成功映射、本地未映射、报表无本地记录。</div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm text-gray-700">
          <div>报表原始行数：{{ result.summary?.report_row_count ?? 0 }}</div>
          <div>报表去重后商品数：{{ result.summary?.report_unique_count ?? 0 }}</div>
          <div>成功补充ID数量：{{ result.summary?.matched_count ?? 0 }}</div>
          <div>本地未映射ID数量：{{ result.summary?.local_unmatched_count ?? 0 }}</div>
          <div>抖音报表无本地记录数量：{{ result.summary?.report_unmatched_count ?? 0 }}</div>
        </div>

        <div class="space-y-2 text-sm text-gray-700">
          <div class="flex items-start gap-2">
            <span class="text-gray-500 shrink-0">源报表：</span>
            <span class="break-all">{{ result.report_path }}</span>
          </div>
          <div class="flex items-start gap-2">
            <span class="text-gray-500 shrink-0">结果文件：</span>
            <span class="break-all flex-1">{{ result.result_path }}</span>
          </div>
        </div>

        <div class="flex gap-2">
          <button @click="copyResultPath" class="px-3 py-2 bg-gray-100 text-gray-700 rounded-lg hover:bg-gray-200 text-sm">
            复制结果路径
          </button>
          <button @click="openResultFolder" class="px-3 py-2 bg-blue-100 text-blue-700 rounded-lg hover:bg-blue-200 text-sm">
            打开结果目录
          </button>
        </div>

        <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <div class="rounded-lg bg-white border border-gray-200 p-4">
            <div class="font-medium text-gray-800 mb-2">本地未映射（前20条）</div>
            <div v-if="(result.local_unmatched_preview || []).length" class="space-y-2 text-sm">
              <div v-for="(item, index) in result.local_unmatched_preview" :key="`local-${index}`" class="border-b border-gray-100 pb-2">
                <div>店铺：{{ item['本地店铺'] || '-' }}</div>
                <div>货号：{{ item['货号'] || '-' }}</div>
                <div>标题：{{ item['本地标题'] || item['本地抖音标题'] || '-' }}</div>
                <div class="text-gray-500">原因：{{ item['原因'] || '-' }}</div>
              </div>
            </div>
            <div v-else class="text-sm text-gray-400">没有本地未映射数据</div>
          </div>

          <div class="rounded-lg bg-white border border-gray-200 p-4">
            <div class="font-medium text-gray-800 mb-2">报表无本地记录（前20条）</div>
            <div v-if="(result.report_unmatched_preview || []).length" class="space-y-2 text-sm">
              <div v-for="(item, index) in result.report_unmatched_preview" :key="`report-${index}`" class="border-b border-gray-100 pb-2">
                <div>抖音商品ID：{{ item['抖音商品ID'] || '-' }}</div>
                <div>货号：{{ item['货号'] || '-' }}</div>
                <div>商品名称：{{ item['抖音商品名称'] || '-' }}</div>
                <div class="text-gray-500">原因：{{ item['原因'] || '-' }}</div>
              </div>
            </div>
            <div v-else class="text-sm text-gray-400">没有报表无本地记录数据</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { createDiscreteApi } from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const { message } = createDiscreteApi(['message'])

const reportPath = ref('')
const loading = ref(false)
const result = ref(null)

async function copyText(text, label) {
  if (!text) {
    message.warning(`没有可复制的${label}`)
    return
  }
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
    } else {
      const textarea = document.createElement('textarea')
      textarea.value = text
      textarea.style.position = 'fixed'
      textarea.style.opacity = '0'
      document.body.appendChild(textarea)
      textarea.focus()
      textarea.select()
      document.execCommand('copy')
      document.body.removeChild(textarea)
    }
    message.success(`已复制${label}`)
  } catch (e) {
    message.error(`复制${label}失败: ${e.message}`)
  }
}

async function selectReport() {
  const filePath = await store.selectFile()
  if (filePath) {
    reportPath.value = filePath
  }
}

async function runRepair() {
  if (!reportPath.value) {
    message.warning('请先选择抖音报表')
    return
  }
  loading.value = true
  try {
    const res = await store.repairDouyinIds(reportPath.value)
    if (res.success) {
      result.value = res
      message.success('补充抖音商品ID完成')
    } else {
      message.error(res.message || '补充抖音商品ID失败')
    }
  } catch (e) {
    message.error('补充抖音商品ID失败: ' + e.message)
  } finally {
    loading.value = false
  }
}

async function copyResultPath() {
  await copyText(result.value?.result_path || '', '结果路径')
}

async function openResultFolder() {
  const resultPath = result.value?.result_path || ''
  if (!resultPath) {
    message.warning('没有可打开的结果路径')
    return
  }
  try {
    const res = await store.openProductFolder(resultPath)
    if (!res.success) {
      message.error(res.message || '打开结果目录失败')
    }
  } catch (e) {
    message.error('打开结果目录失败: ' + e.message)
  }
}
</script>
