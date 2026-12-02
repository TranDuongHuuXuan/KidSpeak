<script setup>
import { ref, watch } from 'vue'
import AdminModal from '../admin/AdminModal.vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { formatSize, typeOf } from '../../data/learningResourceMock'

const props = defineProps({ modelValue: Boolean, resource: { type: Object, default: null } })
const emit = defineEmits(['update:modelValue', 'save'])

const name = ref('')
const file = ref(null)
const error = ref('')

watch(() => [props.modelValue, props.resource?.id], () => {
  if (props.modelValue && props.resource) {
    name.value = props.resource.name
    file.value = null
    error.value = ''
  }
})

function submit() {
  if (!name.value.trim()) return (error.value = 'Tên học liệu không được để trống.')
  emit('save', { id: props.resource.id, name: name.value.trim(), file: file.value })
  emit('update:modelValue', false)
}
</script>

<template>
  <AdminModal :model-value="modelValue" title="Cập nhật học liệu" size="max-w-lg" @update:model-value="emit('update:modelValue', $event)" @submit="submit">
    <div v-if="resource" class="space-y-4">
      <label class="block">
        <span class="text-sm font-semibold text-slate-700">Tên học liệu <span class="text-rose-500">*</span></span>
        <input v-model="name" type="text" maxlength="120" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
      </label>
      <div>
        <span class="text-sm font-semibold text-slate-700">Thay tệp (không bắt buộc)</span>
        <p class="mt-1 text-xs text-slate-500">Hiện tại: {{ resource.name }}{{ resource.ext ? `.${resource.ext}` : '' }} · {{ formatSize(resource.size) }}</p>
        <label class="mt-2 flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed border-slate-300 px-4 py-7 text-center transition hover:border-blue-400 hover:bg-blue-50/40">
          <AdminIcon name="upload" :size="26" class="text-blue-500" />
          <span v-if="file" class="text-sm font-semibold text-slate-700">{{ file.name }} · {{ formatSize(file.size) }}</span>
          <span v-else class="text-sm text-slate-500">Nhấn để chọn tệp thay thế</span>
          <input type="file" class="sr-only" :accept="typeOf(resource.type).accept" @change="file = $event.target.files?.[0] || null" />
        </label>
      </div>
      <p v-if="error" role="alert" class="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-600">{{ error }}</p>
    </div>
    <template #actions>
      <button type="submit" class="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700">Lưu thay đổi</button>
    </template>
  </AdminModal>
</template>
