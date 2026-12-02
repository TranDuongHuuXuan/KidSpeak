<script setup>
import { computed, ref, watch } from 'vue'
import AdminModal from '../admin/AdminModal.vue'
import AdminIcon from '../admin/AdminIcon.vue'
import ResourceTypeIcon from './ResourceTypeIcon.vue'
import { TONE_CLASS } from './resourceTheme'
import { formatSize, typeOf } from '../../data/learningResourceMock'

// Form tạo kho học liệu: tên + loại (chọn sẵn theo mục đang mở, không đổi được) + file
const props = defineProps({
  modelValue: Boolean,
  type: { type: String, required: true },
  saving: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'create'])

const name = ref('')
const file = ref(null)
const error = ref('')
const meta = computed(() => typeOf(props.type))
const tone = computed(() => TONE_CLASS[meta.value.tone])

watch(() => props.modelValue, (open) => {
  if (open) {
    name.value = ''
    file.value = null
    error.value = ''
  }
})

function onFile(event) {
  const picked = event.target.files?.[0]
  event.target.value = ''
  if (!picked) return
  const ext = `.${picked.name.split('.').pop().toLowerCase()}`
  if (!meta.value.accept.split(',').includes(ext)) {
    error.value = `File không đúng định dạng ${meta.value.label.toLowerCase()} (${meta.value.hint}).`
    return
  }
  file.value = picked
  error.value = ''
  if (!name.value) name.value = picked.name.replace(/\.[^.]+$/, '')
}

function close(value) {
  if (!props.saving) emit('update:modelValue', value)
}

function submit() {
  if (props.saving) return
  if (!name.value.trim()) return (error.value = 'Vui lòng nhập tên kho học liệu.')
  if (!file.value) return (error.value = 'Vui lòng chọn file để tải lên.')
  emit('create', { name: name.value.trim(), resourceType: meta.value.apiType, file: file.value })
}
</script>

<template>
  <AdminModal :model-value="modelValue" title="Tạo kho học liệu" size="max-w-lg" @update:model-value="close" @submit="submit">
    <div class="space-y-4">
      <label class="block">
        <span class="text-sm font-semibold text-slate-700">Tên kho học liệu <span class="text-rose-500">*</span></span>
        <input v-model="name" type="text" maxlength="255" :disabled="saving" placeholder="VD: Hình ảnh con mèo" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-50" />
      </label>

      <div>
        <span class="text-sm font-semibold text-slate-700">Loại kho học liệu</span>
        <div class="mt-1.5 flex h-11 items-center gap-2.5 rounded-xl border border-slate-200 bg-slate-50 px-3" :title="`Đã chọn sẵn theo mục ${meta.label}`">
          <span class="flex h-7 w-7 items-center justify-center rounded-lg" :class="[tone.bg, tone.text]"><ResourceTypeIcon :type="type" :size="16" /></span>
          <span class="text-sm font-semibold text-slate-700">{{ meta.label }}</span>
          <AdminIcon name="lock" :size="14" class="ml-auto text-slate-400" />
        </div>
      </div>

      <div>
        <span class="text-sm font-semibold text-slate-700">File <span class="text-rose-500">*</span></span>
        <label class="mt-1.5 flex flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 py-7 text-center transition" :class="saving ? 'cursor-not-allowed border-slate-200 opacity-60' : 'cursor-pointer border-slate-300 hover:border-blue-400 hover:bg-blue-50/40'">
          <AdminIcon name="upload" :size="26" class="text-blue-500" />
          <span v-if="file" class="break-all text-sm font-semibold text-slate-700">{{ file.name }} · {{ formatSize(file.size) }}</span>
          <span v-else class="text-sm text-slate-500">Nhấn để chọn file {{ meta.label.toLowerCase() }}</span>
          <span class="text-xs text-slate-400">{{ meta.hint }}</span>
          <input type="file" class="sr-only" :accept="meta.accept" :disabled="saving" @change="onFile" />
        </label>
      </div>
      <p v-if="error" role="alert" class="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-600">{{ error }}</p>
    </div>
    <template #actions>
      <button type="submit" :disabled="saving" class="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">
        <span v-if="saving" class="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white"></span>
        {{ saving ? 'Đang tải lên…' : 'Tạo học liệu' }}
      </button>
    </template>
  </AdminModal>
</template>
