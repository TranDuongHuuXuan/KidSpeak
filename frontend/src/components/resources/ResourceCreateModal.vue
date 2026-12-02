<script setup>
import { computed, ref, watch } from 'vue'
import AdminModal from '../admin/AdminModal.vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { detectType, formatSize, typeOf } from '../../data/learningResourceMock'

// Modal tạo kho học liệu: chỉ gồm tên + upload file (loại tự nhận diện từ file)
const props = defineProps({ modelValue: Boolean, defaultType: { type: String, default: '' } })
const emit = defineEmits(['update:modelValue', 'create'])

const name = ref('')
const file = ref(null)
const error = ref('')
const accept = computed(() => (props.defaultType ? typeOf(props.defaultType).accept : ''))
const detected = computed(() => (file.value ? typeOf(detectType(file.value, props.defaultType || 'document')) : null))

watch(() => props.modelValue, (open) => {
  if (open) {
    name.value = ''
    file.value = null
    error.value = ''
  }
})

function onFile(event) {
  const picked = event.target.files?.[0]
  if (!picked) return
  file.value = picked
  error.value = ''
  if (!name.value) name.value = picked.name.replace(/\.[^.]+$/, '')
}

function submit() {
  if (!name.value.trim()) return (error.value = 'Vui lòng nhập tên học liệu.')
  if (!file.value) return (error.value = 'Vui lòng chọn tệp để tải lên.')
  emit('create', { name: name.value.trim(), type: detected.value.key, file: file.value })
  emit('update:modelValue', false)
}
</script>

<template>
  <AdminModal :model-value="modelValue" title="Tạo kho học liệu" size="max-w-lg" @update:model-value="emit('update:modelValue', $event)" @submit="submit">
    <div class="space-y-4">
      <label class="block">
        <span class="text-sm font-semibold text-slate-700">Tên học liệu <span class="text-rose-500">*</span></span>
        <input v-model="name" type="text" maxlength="120" placeholder="VD: Hình ảnh con mèo" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
      </label>
      <div>
        <span class="text-sm font-semibold text-slate-700">Tệp tải lên <span class="text-rose-500">*</span></span>
        <label class="mt-1.5 flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed border-slate-300 px-4 py-8 text-center transition hover:border-blue-400 hover:bg-blue-50/40">
          <AdminIcon name="upload" :size="28" class="text-blue-500" />
          <template v-if="file">
            <span class="text-sm font-semibold text-slate-700">{{ file.name }} · {{ formatSize(file.size) }}</span>
            <span class="rounded-md bg-blue-50 px-2 py-0.5 text-xs font-semibold text-blue-700">Loại: {{ detected.label }}</span>
          </template>
          <span v-else class="text-sm text-slate-500">Nhấn để chọn tệp<span v-if="defaultType"> ({{ typeOf(defaultType).label }})</span></span>
          <input type="file" class="sr-only" :accept="accept" @change="onFile" />
        </label>
      </div>
      <p v-if="error" role="alert" class="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-600">{{ error }}</p>
    </div>
    <template #actions>
      <button type="submit" class="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700">Tạo học liệu</button>
    </template>
  </AdminModal>
</template>
