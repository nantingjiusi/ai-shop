<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import axios from 'axios'
import {
  NAlert,
  NAvatar,
  NButton,
  NCard,
  NDataTable,
  NEmpty,
  NForm,
  NFormItem,
  NGrid,
  NGi,
  NInput,
  NProgress,
  NRadioButton,
  NRadioGroup,
  NSpace,
  NSwitch,
  NTag,
  NThing,
  useMessage
} from 'naive-ui'

const message = useMessage()
const api = axios.create({ baseURL: '/api' })

const mode = ref('folder')
const folderPath = ref('')
const linksInput = ref('')
const outputFolder = ref('17zwd_output')
const cookieInput = ref('')
const headless = ref(true)
const items = ref([])
const status = ref({
  running: false,
  current: 0,
  total: 0,
  logs: [],
  results: []
})

const isRunning = computed(() => status.value.running)
const progress = computed(() => {
  if (!status.value.total) return 0
  return Math.round((status.value.current / status.value.total) * 100)
})

const parsedLinks = computed(() =>
  linksInput.value
    .split('\n')
    .map((link) => link.trim())
    .filter((link) => link && (link.startsWith('http://') || link.startsWith('https://')))
)

const tableColumns = [
  { title: '店铺', key: 'shop_name', minWidth: 120, render: (row) => row.shop_name || '-' },
  { title: '货号', key: 'sku', minWidth: 120, render: (row) => row.sku || '-' },
  {
    title: '链接',
    key: 'url',
    minWidth: 280,
    render: (row) => row.url || '-'
  }
]

let ws = null

function connectWs() {
  if (ws) return
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${protocol}//${window.location.host}/ws/color-options`
  ws = new WebSocket(wsUrl)
  ws.onmessage = (event) => {
    status.value = JSON.parse(event.data)
  }
  ws.onclose = () => {
    ws = null
    setTimeout(connectWs, 3000)
  }
}

function disconnectWs() {
  if (ws) {
    ws.close()
    ws = null
  }
}

onMounted(connectWs)
onUnmounted(disconnectWs)

async function selectFolder(target = 'folder') {
  try {
    const res = await api.get('/scrape/select-folder')
    if (res.data.folder) {
      if (target === 'output') {
        outputFolder.value = res.data.folder
      } else {
        folderPath.value = res.data.folder
      }
    }
  } catch (error) {
    message.error(`选择文件夹失败: ${error.message}`)
  }
}

async function scanFolder() {
  if (!folderPath.value) {
    message.warning('请先选择文件夹')
    return
  }
  try {
    const res = await api.post('/color-options/scan-folder', null, { params: { folder_path: folderPath.value } })
    if (res.data?.items) {
      items.value = res.data.items
      message.success(`已识别 ${res.data.count} 个商品`)
    }
  } catch (error) {
    message.error(`扫描失败: ${error.message}`)
  }
}

async function startColorOptions() {
  if (mode.value === 'folder') {
    if (!folderPath.value) {
      message.warning('请先选择文件夹')
      return
    }
  } else if (parsedLinks.value.length === 0) {
    message.warning('请至少输入一个有效链接')
    return
  }

  try {
    let res
    if (mode.value === 'folder') {
      res = await api.post('/color-options/start', {
        folder_path: folderPath.value,
        cookie: cookieInput.value.trim(),
        headless: headless.value
      })
    } else {
      res = await api.post('/color-options/start-links', {
        links: parsedLinks.value,
        cookie: cookieInput.value.trim(),
        output_folder: outputFolder.value,
        headless: headless.value
      })
    }
    if (res.data.success) {
      message.success('颜色图任务已启动')
    } else {
      message.error(res.data.message || '启动失败')
    }
  } catch (error) {
    message.error(`启动失败: ${error.message}`)
  }
}

async function stopColorOptions() {
  try {
    await api.post('/color-options/stop')
    message.success('已发送停止请求')
  } catch (error) {
    message.error(`停止失败: ${error.message}`)
  }
}
</script>

<template>
  <div class="space-y-6">
    <NGrid cols="1 xl:3" responsive="screen" :x-gap="16" :y-gap="16">
      <NGi :span="2">
        <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
          <NThing>
            <template #avatar>
              <NAvatar round :size="48" color="#ea580c">色</NAvatar>
            </template>
            <template #header>
              <div class="text-2xl font-semibold text-slate-900">颜色图专用爬取</div>
            </template>
            <template #description>
              <div class="text-sm text-slate-500">
                支持文件夹模式和链接模式，专门补采颜色图资源。
              </div>
            </template>
          </NThing>

          <div class="mt-6">
            <NRadioGroup v-model:value="mode" name="color-options-mode">
              <NSpace>
                <NRadioButton value="folder">文件夹模式</NRadioButton>
                <NRadioButton value="links">链接模式</NRadioButton>
              </NSpace>
            </NRadioGroup>
          </div>

          <NForm class="mt-6" label-placement="top">
            <template v-if="mode === 'folder'">
              <NFormItem label="目标文件夹（包含多个商品子目录）">
                <NInput
                  v-model:value="folderPath"
                  :disabled="isRunning"
                  placeholder="选择包含 info.json 的父目录"
                />
              </NFormItem>
              <NSpace wrap class="mb-4">
                <NButton secondary :disabled="isRunning" @click="selectFolder('folder')">浏览</NButton>
                <NButton secondary :disabled="isRunning" @click="scanFolder">扫描</NButton>
              </NSpace>
            </template>

            <template v-else>
              <NFormItem label="商品链接（每行一个）">
                <NInput
                  v-model:value="linksInput"
                  type="textarea"
                  :autosize="{ minRows: 6, maxRows: 10 }"
                  :disabled="isRunning"
                  placeholder="https://xt.17zwd.com/item/xxx"
                />
              </NFormItem>
              <NFormItem label="输出文件夹">
                <NInput
                  v-model:value="outputFolder"
                  :disabled="isRunning"
                  placeholder="17zwd_output"
                />
              </NFormItem>
              <NButton secondary :disabled="isRunning" @click="selectFolder('output')">选择输出目录</NButton>
            </template>

            <NGrid cols="1 l:2" responsive="screen" :x-gap="16">
              <NGi>
                <NFormItem label="Cookie（可选）">
                  <NInput
                    v-model:value="cookieInput"
                    :disabled="isRunning"
                    placeholder="需要登录时填写"
                  />
                </NFormItem>
              </NGi>
              <NGi>
                <NFormItem label="运行模式">
                  <div class="flex min-h-[40px] items-center justify-between rounded-2xl bg-slate-50 px-4 py-3">
                    <div>
                      <div class="text-sm font-medium text-slate-700">{{ headless ? '无头模式' : '可视化模式' }}</div>
                      <div class="text-xs text-slate-400">无头模式不会显示浏览器窗口</div>
                    </div>
                    <NSwitch v-model:value="headless" :disabled="isRunning" />
                  </div>
                </NFormItem>
              </NGi>
            </NGrid>

            <NSpace wrap>
              <NButton
                type="primary"
                :disabled="isRunning || (mode === 'folder' && !folderPath) || (mode === 'links' && parsedLinks.length === 0)"
                @click="startColorOptions"
              >
                开始爬取颜色图
              </NButton>
              <NButton type="error" secondary :disabled="!isRunning" @click="stopColorOptions">
                停止
              </NButton>
            </NSpace>
          </NForm>
        </NCard>
      </NGi>

      <NGi>
        <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm">
          <template #header>
            <div class="text-lg font-semibold text-slate-900">任务状态</div>
          </template>

          <NSpace vertical :size="16">
            <NAlert
              :type="isRunning ? 'success' : 'info'"
              :show-icon="false"
              class="rounded-2xl"
            >
              {{ isRunning ? `任务运行中：${status.current}/${status.total}` : '当前没有正在执行的颜色图任务' }}
            </NAlert>

            <div class="rounded-2xl bg-slate-50 p-4">
              <div class="mb-2 flex items-center justify-between text-sm text-slate-500">
                <span>任务进度</span>
                <span>{{ progress }}%</span>
              </div>
              <NProgress type="line" :percentage="progress" :height="12" border-radius="999px" />
            </div>

            <NTag round type="info">已识别商品 {{ items.length }} 个</NTag>
            <NTag round type="warning">有效链接 {{ parsedLinks.length }} 条</NTag>
          </NSpace>
        </NCard>
      </NGi>
    </NGrid>

    <NCard
      v-if="mode === 'folder' && items.length > 0"
      :bordered="false"
      size="large"
      class="rounded-3xl shadow-sm"
      title="已识别商品"
    >
      <template #header-extra>
        <NTag round type="info">{{ items.length }} 个</NTag>
      </template>
      <NDataTable
        :columns="tableColumns"
        :data="items"
        size="small"
        :pagination="{ pageSize: 10 }"
        scroll-x="720"
      />
    </NCard>

    <NCard :bordered="false" size="large" class="rounded-3xl shadow-sm" title="颜色图日志">
      <NEmpty v-if="(status.logs || []).length === 0" description="等待任务开始..." />
      <div
        v-else
        class="max-h-80 overflow-y-auto rounded-2xl bg-slate-950 px-4 py-4 font-mono text-sm text-slate-200"
      >
        <div v-for="(log, index) in status.logs || []" :key="index" class="mb-1 break-all">
          {{ log }}
        </div>
      </div>
    </NCard>
  </div>
</template>
