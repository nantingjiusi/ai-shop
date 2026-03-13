﻿<script setup>
import { ref, onMounted, watch } from 'vue'
import { useAppStore } from '../stores/app'

const store = useAppStore()

const selectedDir = ref('')
const searchQuery = ref('')
const loading = ref(false)

onMounted(async () => {
  await store.fetchJsonDirs()
  if (store.jsonDirs.length > 0) {
    selectedDir.value = store.jsonDirs[0].path
    await loadProducts()
  }
})

watch(selectedDir, async () => {
  await loadProducts()
})

async function loadProducts() {
  if (!selectedDir.value) return
  loading.value = true
  try {
    await store.fetchProducts(selectedDir.value)
  } finally {
    loading.value = false
  }
}

const filteredProducts = () => {
  if (!searchQuery.value) return store.products
  const query = searchQuery.value.toLowerCase()
  return store.products.filter(p =>
    p.title.toLowerCase().includes(query) ||
    p.name.toLowerCase().includes(query)
  )
}
</script>

<template>
  <div class="space-y-6">
    <div class="bg-white rounded-xl shadow-sm p-6">
      <h2 class="text-lg font-semibold text-gray-800 mb-4">商品列表</h2>

      <div class="flex gap-4 mb-6">
        <div class="flex-1">
          <label class="block text-sm font-medium text-gray-700 mb-2">数据目录</label>
          <select
            v-model="selectedDir"
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500"
          >
            <option v-for="dir in store.jsonDirs" :key="dir.path" :value="dir.path">
              {{ dir.name }} ({{ dir.count }}个商品)
            </option>
          </select>
        </div>
        <div class="flex-1">
          <label class="block text-sm font-medium text-gray-700 mb-2">搜索商品</label>
          <input
            v-model="searchQuery"
            type="text"
            placeholder="搜索标题或名称..."
            class="w-full px-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500"
          />
        </div>
      </div>

      <div v-if="loading" class="flex items-center justify-center py-12">
        <div class="animate-spin w-8 h-8 border-4 border-primary-500 border-t-transparent rounded-full"></div>
      </div>

      <div v-else-if="filteredProducts().length === 0" class="text-center py-12 text-gray-500">
        暂无商品数据
      </div>

      <div v-else class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        <div
          v-for="product in filteredProducts()"
          :key="product.name"
          class="border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow"
        >
          <h3 class="font-medium text-gray-800 truncate mb-2">{{ product.title }}</h3>
          <div class="space-y-1 text-sm text-gray-600">
            <div class="flex justify-between">
              <span>价格:</span>
              <span class="text-primary-600 font-medium">{{ product.price }}元</span>
            </div>
            <div class="flex justify-between">
              <span>尺码:</span>
              <span>{{ product.sizes?.slice(0, 5).join(', ') }}{{ product.sizes?.length > 5 ? '...' : '' }}</span>
            </div>
            <div class="flex justify-between">
              <span>图片:</span>
              <span>{{ product.main_count }}主图 + {{ product.detail_count }}详情图</span>
            </div>
          </div>
        </div>
      </div>

      <div v-if="!loading && filteredProducts().length > 0" class="mt-4 text-sm text-gray-500">
        共 {{ filteredProducts().length }} 个商品
      </div>
    </div>
  </div>
</template>
