<script setup>
import { ref } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NDescriptions,
  NDescriptionsItem,
  NEmpty,
  NInput,
  NThing,
  NSpace,
  NTag,
  useMessage
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const store = useAppStore()
const message = useMessage()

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
  } catch (error) {
    message.error(`复制${label}失败: ${error.message}`)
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
      message.success('补充抖音商品 ID 完成')
    } else {
      message.error(res.message || '补充抖音商品 ID 失败')
    }
  } catch (error) {
    message.error(`补充抖音商品 ID 失败: ${error.message}`)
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
  } catch (error) {
    message.error(`打开结果目录失败: ${error.message}`)
  }
}
</script>

<template>
  <div class="space-y-6">
    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
      <div class="space-y-4">
        <NThing>
          <template #header>
            <div class="text-2xl font-semibold text-slate-900">报表修复</div>
          </template>
          <template #description>
            <div class="text-sm text-slate-500">
              使用抖音导出的商品报表，为本地商品补齐缺失的抖音商品 ID。
            </div>
          </template>
        </NThing>


        <div class="grid grid-cols-1 gap-3 md:grid-cols-[1fr_auto_auto]">
          <NInput
            v-model:value="reportPath"
            placeholder="选择抖音导出的 Excel 报表"
          />
          <NButton secondary @click="selectReport">选择报表</NButton>
          <NButton type="primary" :loading="loading" :disabled="!reportPath" @click="runRepair">
            开始补充 ID
          </NButton>
        </div>
      </div>

      <NCard
        v-if="result"
        embedded
        class="mt-6 rounded-2xl"
      >
        <template #header>
          <div class="flex items-center gap-2">
            <span class="text-lg font-semibold text-slate-900">修复结果</span>
            <NTag round type="success">已完成</NTag>
          </div>
        </template>

        <NAlert type="info" :show-icon="false" class="rounded-2xl">
          结果文件包含统计、成功映射、本地未映射和报表无本地记录等信息，方便后续复核。
        </NAlert>

        <NDescriptions bordered size="small" class="mt-4" :column="2">
          <NDescriptionsItem label="报表原始行数">{{ result.summary?.report_row_count ?? 0 }}</NDescriptionsItem>
          <NDescriptionsItem label="报表去重商品数">{{ result.summary?.report_unique_count ?? 0 }}</NDescriptionsItem>
          <NDescriptionsItem label="成功补充 ID">{{ result.summary?.matched_count ?? 0 }}</NDescriptionsItem>
          <NDescriptionsItem label="本地未映射">{{ result.summary?.local_unmatched_count ?? 0 }}</NDescriptionsItem>
          <NDescriptionsItem label="报表无本地记录">{{ result.summary?.report_unmatched_count ?? 0 }}</NDescriptionsItem>
        </NDescriptions>

        <NDescriptions bordered size="small" class="mt-4" :column="1">
          <NDescriptionsItem label="源报表">{{ result.report_path }}</NDescriptionsItem>
          <NDescriptionsItem label="结果文件">{{ result.result_path }}</NDescriptionsItem>
        </NDescriptions>

        <NSpace wrap class="mt-4">
          <NButton secondary @click="copyResultPath">复制结果路径</NButton>
          <NButton secondary @click="openResultFolder">打开结果目录</NButton>
        </NSpace>

        <div class="mt-6 grid grid-cols-1 gap-4 xl:grid-cols-2">
          <NCard embedded class="rounded-2xl">
            <template #header>本地未映射（前 10 条）</template>
            <NEmpty
              v-if="!(result.local_unmatched_preview || []).length"
              description="没有本地未映射数据"
            />
            <NSpace v-else vertical :size="12">
              <NCard
                v-for="(item, index) in result.local_unmatched_preview"
                :key="`local-${index}`"
                size="small"
                embedded
                class="rounded-2xl"
              >
                <div class="space-y-1 text-sm text-slate-700">
                  <div>店铺：{{ item['本地店铺'] || '-' }}</div>
                  <div>货号：{{ item['货号'] || '-' }}</div>
                  <div>标题：{{ item['本地标题'] || item['本地抖音标题'] || '-' }}</div>
                  <div class="text-slate-500">原因：{{ item['原因'] || '-' }}</div>
                </div>
              </NCard>
            </NSpace>
          </NCard>

          <NCard embedded class="rounded-2xl">
            <template #header>报表无本地记录（前 10 条）</template>
            <NEmpty
              v-if="!(result.report_unmatched_preview || []).length"
              description="没有报表无本地记录数据"
            />
            <NSpace v-else vertical :size="12">
              <NCard
                v-for="(item, index) in result.report_unmatched_preview"
                :key="`report-${index}`"
                size="small"
                embedded
                class="rounded-2xl"
              >
                <div class="space-y-1 text-sm text-slate-700">
                  <div>抖音商品 ID：{{ item['抖音商品ID'] || '-' }}</div>
                  <div>货号：{{ item['货号'] || '-' }}</div>
                  <div>商品名称：{{ item['抖音商品名称'] || '-' }}</div>
                  <div class="text-slate-500">原因：{{ item['原因'] || '-' }}</div>
                </div>
              </NCard>
            </NSpace>
          </NCard>
        </div>
      </NCard>
    </NCard>
  </div>
</template>
