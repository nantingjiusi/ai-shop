<script setup>
const props = defineProps({
  modelValue: {
    type: String,
    default: '',
  },
})

const emit = defineEmits(['update:modelValue'])

function onInput(e) {
  emit('update:modelValue', e.target.value)
}
</script>

<template>
  <textarea
    class="md-textarea"
    :value="modelValue"
    @input="onInput"
    placeholder="使用 Markdown 记录你的心得..."
  ></textarea>
</template>

<style scoped>
.md-textarea {
  width: 100%;
  min-height: 400px;
  border: none;
  outline: none;
  resize: none;
  padding: 16px;
  font-family: 'Fira Code', 'Consolas', monospace;
  font-size: 14px;
  line-height: 1.8;
  background: #fff;
  color: #334155;
}

.md-textarea::placeholder {
  color: #94a3b8;
}
</style>
