<script setup>
import { computed, h, ref, watch } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NForm,
  NFormItem,
  NInput,
  NSelect,
  NSpace,
  NModal,
  NTabs,
  NTabPane,
  NTag,
  NText,
  NUpload,
  useMessage,
  useDialog,
} from 'naive-ui'
import { useAppStore } from '../stores/app'

const props = defineProps({
  shopId: String,
  shopName: String,
  show: Boolean,
})

const emit = defineEmits(['update:show'])

const store = useAppStore()
const message = useMessage()
const dialog = useDialog()

const loading = ref(false)
const saving = ref(false)
const activeTab = ref('info')
const contactTypes = [
  { label: '📱 手机号', value: 'mobile' },
  { label: '📞 座机', value: 'phone' },
  { label: '💬 QQ', value: 'qq' },
  { label: '👥 QQ群', value: 'qq_group' },
  { label: '微信号', value: 'wechat_id' },
  { label: '二维码', value: 'wechat_qr' },
  { label: '📧 邮箱', value: 'email' },
  { label: '📍 收货地址', value: 'address' },
  { label: '🏢 办公地址', value: 'business_address' },
  { label: '📌 其他', value: 'other' },
]

const form = ref({
  salesperson: '',
  min_order: '',
  shipping_type: '',
  payment_type: '',
  rating: 0,
  last_contact_at: '',
  contract_start: '',
  contract_end: '',
  remarks: '',
})

const contacts = ref([])
const contactSummary = ref({ total: 0, by_type: {} })
const editingContact = ref(null)
const showContactModal = ref(false)
const contactForm = ref({
  contact_type: 'mobile',
  contact_value: '',
  contact_image: '',
  contact_name: '',
  contact_position: '',
  is_primary: false,
})

const ratingOptions = [
  { label: '⭐', value: 1 },
  { label: '⭐⭐', value: 2 },
  { label: '⭐⭐⭐', value: 3 },
  { label: '⭐⭐⭐⭐', value: 4 },
  { label: '⭐⭐⭐⭐⭐', value: 5 },
]

const shippingOptions = [
  { label: '包邮', value: '包邮' },
  { label: '自提', value: '自提' },
  { label: '到付', value: '到付' },
]

const paymentOptions = [
  { label: '现结', value: '现结' },
  { label: '月结', value: '月结' },
]

const contactTypeIcon = {
  mobile: '📱',
  phone: '📞',
  qq: '💬',
  qq_group: '👥',
  wechat_id: '微',
  wechat_qr: '二维码',
  email: '📧',
  address: '📍',
  business_address: '🏢',
  other: '📌',
}

watch(() => props.show, async (val) => {
  if (val && props.shopId) {
    await loadDetails()
    await loadContacts()
  }
})

async function loadDetails() {
  loading.value = true
  try {
    const res = await fetch(`/api/shop-details/${props.shopId}`)
    const data = await res.json()
    if (data.data) {
      form.value = {
        salesperson: data.data.salesperson || '',
        min_order: data.data.min_order || '',
        shipping_type: data.data.shipping_type || '',
        payment_type: data.data.payment_type || '',
        rating: data.data.rating || 0,
        last_contact_at: data.data.last_contact_at || '',
        contract_start: data.data.contract_start || '',
        contract_end: data.data.contract_end || '',
        remarks: data.data.remarks || '',
      }
    } else {
      form.value = {
        salesperson: '',
        min_order: '',
        shipping_type: '',
        payment_type: '',
        rating: 0,
        last_contact_at: '',
        contract_start: '',
        contract_end: '',
        remarks: '',
      }
    }
  } catch (e) {
    message.error('加载详情失败')
  } finally {
    loading.value = false
  }
}

async function loadContacts() {
  try {
    const res = await fetch(`/api/shop-contacts/${props.shopId}`)
    const data = await res.json()
    contacts.value = data.contacts || []
    contactSummary.value = data.summary || { total: 0, by_type: {} }
  } catch (e) {
    console.error('加载联系方式失败', e)
  }
}

async function saveDetails() {
  saving.value = true
  try {
    await fetch(`/api/shop-details/${props.shopId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(form.value),
    })
    message.success('保存成功')
  } catch (e) {
    message.error('保存失败')
  } finally {
    saving.value = false
  }
}

function openAddContact() {
  editingContact.value = null
  contactForm.value = {
    contact_type: 'mobile',
    contact_value: '',
    contact_image: '',
    contact_name: '',
    contact_position: '',
    is_primary: false,
  }
  showContactModal.value = true
}

function openEditContact(contact) {
  editingContact.value = contact
  contactForm.value = {
    contact_type: contact.contact_type,
    contact_value: contact.contact_value,
    contact_image: contact.contact_image,
    contact_name: contact.contact_name,
    contact_position: contact.contact_position,
    is_primary: !!contact.is_primary,
  }
  showContactModal.value = true
}

async function saveContact() {
  if (!contactForm.value.contact_value && contactForm.value.contact_type !== 'wechat_qr') {
    message.warning('请输入联系方式')
    return
  }
  try {
    if (editingContact.value) {
      await fetch(`/api/shop-contacts/${editingContact.value.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ shop_id: props.shopId, ...contactForm.value }),
      })
      message.success('更新成功')
    } else {
      await fetch('/api/shop-contacts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ shop_id: props.shopId, ...contactForm.value }),
      })
      message.success('添加成功')
    }
    showContactModal.value = false
    await loadContacts()
  } catch (e) {
    message.error('保存失败')
  }
}

async function deleteContact(contact) {
  dialog.warning({
    title: '确认删除',
    content: '确定要删除这条联系方式吗？',
    positiveText: '确定',
    negativeText: '取消',
    async onPositiveClick() {
      try {
        await fetch(`/api/shop-contacts/${contact.id}`, { method: 'DELETE' })
        message.success('删除成功')
        await loadContacts()
      } catch (e) {
        message.error('删除失败')
      }
    },
  })
}

function close() {
  emit('update:show', false)
}

const summaryDisplay = computed(() => {
  const parts = []
  for (const [type, info] of Object.entries(contactSummary.value.by_type || {})) {
    parts.push(`${info.icon}${info.count}`)
  }
  return parts.length > 0 ? parts.join(' ') : '暂无'
})
</script>

<template>
  <NModal
    :show="show"
    preset="card"
    :title="`商家详情 - ${shopName}`"
    :style="{ width: 'min(700px, calc(100vw - 40px))', maxHeight: 'calc(100vh - 48px)' }"
    content-style="max-height: calc(100vh - 140px); overflow: auto;"
    :bordered="false"
    @update:show="(val) => emit('update:show', val)"
  >
    <NTabs v-model:value="activeTab" type="line" animated>
      <NTabPane name="info" tab="基本信息">
        <NForm label-placement="top" :disabled="loading">
          <NGrid :cols="2" :x-gap="16">
            <NGridItem>
              <NFormItem label="业务员/对接人">
                <NInput v-model:value="form.salesperson" placeholder="请输入业务员姓名" />
              </NFormItem>
            </NGridItem>
            <NGridItem>
              <NFormItem label="起订量">
                <NInput v-model:value="form.min_order" placeholder="如：10件起" />
              </NFormItem>
            </NGridItem>
            <NGridItem>
              <NFormItem label="发货方式">
                <NSelect v-model:value="form.shipping_type" :options="shippingOptions" placeholder="选择发货方式" />
              </NFormItem>
            </NGridItem>
            <NGridItem>
              <NFormItem label="结算方式">
                <NSelect v-model:value="form.payment_type" :options="paymentOptions" placeholder="选择结算方式" />
              </NFormItem>
            </NGridItem>
            <NGridItem>
              <NFormItem label="供应商评级">
                <NSelect v-model:value="form.rating" :options="ratingOptions" placeholder="选择评级" />
              </NFormItem>
            </NGridItem>
            <NGridItem>
              <NFormItem label="最后联系时间">
                <NInput v-model:value="form.last_contact_at" placeholder="YYYY-MM-DD" />
              </NFormItem>
            </NGridItem>
            <NGridItem>
              <NFormItem label="合作开始日期">
                <NInput v-model:value="form.contract_start" placeholder="YYYY-MM-DD" />
              </NFormItem>
            </NGridItem>
            <NGridItem>
              <NFormItem label="合作结束日期">
                <NInput v-model:value="form.contract_end" placeholder="YYYY-MM-DD" />
              </NFormItem>
            </NGridItem>
          </NGrid>
          <NFormItem label="备注">
            <NInput v-model:value="form.remarks" type="textarea" :rows="3" placeholder="其他备注信息" />
          </NFormItem>
        </NForm>
        <div class="form-actions">
          <NButton type="primary" :loading="saving" @click="saveDetails">保存基本信息</NButton>
        </div>
      </NTabPane>

      <NTabPane name="contacts" tab="联系方式">
        <div class="contacts-header">
          <NSpace align="center">
            <NText depth="3">联系方式</NText>
            <NTag type="info" size="small">{{ summaryDisplay }}</NTag>
          </NSpace>
          <NButton type="primary" size="small" @click="openAddContact">添加联系方式</NButton>
        </div>

        <div v-if="contacts.length === 0" class="contacts-empty">
          <NText depth="3">暂无联系方式，点击上方按钮添加</NText>
        </div>

        <div v-else class="contacts-list">
          <NCard
            v-for="contact in contacts"
            :key="contact.id"
            size="small"
            class="contact-item"
          >
            <NSpace justify="space-between" align="center">
              <NSpace align="center" :size="12">
                <NTag type="default" size="small">{{ contactTypeIcon[contact.contact_type] || '📌' }}</NTag>
                <div>
                  <div class="contact-value">{{ contact.contact_value || '（二维码图片）' }}</div>
                  <div class="contact-meta">
                    {{ contact.contact_name }}{{ contact.contact_position ? ` - ${contact.contact_position}` : '' }}
                  </div>
                </div>
              </NSpace>
              <NSpace :size="8">
                <NTag v-if="contact.is_primary" type="success" size="small">主</NTag>
                <NButton size="small" secondary type="info" @click="openEditContact(contact)">编辑</NButton>
                <NButton size="small" secondary type="error" @click="deleteContact(contact)">删除</NButton>
              </NSpace>
            </NSpace>
          </NCard>
        </div>
      </NTabPane>
    </NTabs>

    <template #footer>
      <NSpace justify="end">
        <NButton @click="close">关闭</NButton>
      </NSpace>
    </template>
  </NModal>

  <NModal
    v-model:show="showContactModal"
    preset="card"
    :title="editingContact ? '编辑联系方式' : '添加联系方式'"
    :style="{ width: '400px' }"
    :bordered="false"
  >
    <NForm label-placement="top">
      <NFormItem label="联系方式类型">
        <NSelect v-model:value="contactForm.contact_type" :options="contactTypes" />
      </NFormItem>
      <NFormItem v-if="contactForm.contact_type !== 'wechat_qr'" label="联系方式">
        <NInput v-model:value="contactForm.contact_value" :placeholder="contactForm.contact_type === 'wechat_qr' ? '可上传二维码图片' : '请输入联系方式'" />
      </NFormItem>
      <NFormItem label="二维码图片URL">
        <NInput v-model:value="contactForm.contact_image" placeholder="微信二维码图片地址" />
      </NFormItem>
      <NFormItem label="联系人姓名">
        <NInput v-model:value="contactForm.contact_name" placeholder="请输入联系人姓名" />
      </NFormItem>
      <NFormItem label="联系人职位">
        <NInput v-model:value="contactForm.contact_position" placeholder="如：老板、客服" />
      </NFormItem>
      <NFormItem label="主联系方式">
        <NSelect
          v-model:value="contactForm.is_primary"
          :options="[{ label: '是', value: true }, { label: '否', value: false }]"
        />
      </NFormItem>
    </NForm>
    <template #footer>
      <NSpace justify="end">
        <NButton @click="showContactModal = false">取消</NButton>
        <NButton type="primary" @click="saveContact">保存</NButton>
      </NSpace>
    </template>
  </NModal>
</template>

<style scoped>
.form-actions {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}

.contacts-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

.contacts-empty {
  text-align: center;
  padding: 32px;
}

.contacts-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.contact-item {
  border-radius: 12px;
}

.contact-value {
  font-weight: 500;
  color: #0f172a;
}

.contact-meta {
  font-size: 12px;
  color: #64748b;
  margin-top: 2px;
}
</style>
