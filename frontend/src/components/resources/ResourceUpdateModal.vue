<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AdminModal from '../admin/AdminModal.vue'
import AdminIcon from '../admin/AdminIcon.vue'
import ResourceThumb from './ResourceThumb.vue'
import { formatSize, typeOf } from './resourceConfig'

// Cập nhật học liệu: đổi tên và/hoặc thay file (cùng loại học liệu)
const props = defineProps({
  modelValue: Boolean,
  resource: { type: Object, default: null },
  saving: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'save'])

const name = ref('')
const file = ref(null)
const previewUrl = ref('')
const error = ref('')
const meta = computed(() => (props.resource ? typeOf(props.resource.type) : null))
const nameChanged = computed(() => !!props.resource && name.value.trim() !== props.resource.name)
const hasChanges = computed(() => nameChanged.value || !!file.value)

function clearPreview() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}

watch(() => [props.modelValue, props.resource?.id], () => {
  if (props.modelValue && props.resource) {
    name.value = props.resource.name
    file.value = null
    clearPreview()
    error.value = ''
  }
})
onBeforeUnmount(clearPreview)

function onFile(event) {
  const picked = event.target.files?.[0]
  event.target.value = ''
  if (!picked) return
  const ext = `.${picked.name.split('.').pop().toLowerCase()}`
  if (!meta.value.accept.split(',').includes(ext)) {
    error.value = `File không đúng định dạng ${meta.value.label.toLowerCase()} (${meta.value.hint}).`
    return
  }
  clearPreview()
  file.value = picked
  if (['image', 'video', 'audio'].includes(props.resource.type)) previewUrl.value = URL.createObjectURL(picked)
  error.value = ''
}

function removeFile() {
  file.value = null
  clearPreview()
}

function close(value) {
  if (!props.saving) emit('update:modelValue', value)
}

function submit() {
  if (props.saving) return
  if (!name.value.trim()) return (error.value = 'Tên học liệu không được để trống.')
  if (!hasChanges.value) return (error.value = 'Bạn chưa thay đổi tên hoặc chọn file mới.')
  error.value = ''
  emit('save', {
    id: props.resource.id,
    name: nameChanged.value ? name.value.trim() : undefined,
    file: file.value,
  })
}
</script>

<template>
  <AdminModal :model-value="modelValue" title="Cập nhật học liệu" size="max-w-xl" @update:model-value="close" @submit="submit">
    <div v-if="resource" class="space-y-4">
      <label class="block">
        <span class="text-sm font-semibold text-slate-700">Tên học liệu <span class="text-rose-500">*</span></span>
        <input v-model="name" type="text" maxlength="255" :disabled="saving" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100 disabled:bg-slate-50" />
      </label>

      <div>
        <span class="text-sm font-semibold text-slate-700">Thay file (không bắt buộc)</span>
        <div class="mt-2 grid gap-3 sm:grid-cols-2">
          <figure class="overflow-hidden rounded-xl border border-slate-200">
            <ResourceThumb :resource="resource" />
            <figcaption class="px-3 py-2 text-xs text-slate-500"><b class="text-slate-700">Hiện tại</b> · {{ formatSize(resource.size) }}</figcaption>
          </figure>

          <figure v-if="file" class="overflow-hidden rounded-xl border-2 border-blue-400">
            <div class="flex aspect-[16/10] items-center justify-center bg-slate-50">
              <img v-if="resource.type === 'image'" :src="previewUrl" alt="File mới" class="h-full w-full object-cover" />
              <video v-else-if="resource.type === 'video'" :src="previewUrl" controls class="h-full w-full bg-black"></video>
              <audio v-else-if="resource.type === 'audio'" :src="previewUrl" controls class="w-11/12"></audio>
              <AdminIcon v-else name="upload" :size="28" class="text-blue-500" />
            </div>
            <figcaption class="flex items-center gap-2 px-3 py-2 text-xs text-slate-500">
              <span class="min-w-0 flex-1 truncate"><b class="text-blue-700">Mới</b> · {{ file.name }} · {{ formatSize(file.size) }}</span>
              <button type="button" class="shrink-0 font-semibold text-rose-600 hover:underline" :disabled="saving" @click="removeFile">Bỏ</button>
            </figcaption>
          </figure>
          <label v-else class="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 px-4 py-6 text-center transition hover:border-blue-400 hover:bg-blue-50/40">
            <AdminIcon name="upload" :size="26" class="text-blue-500" />
            <span class="text-sm text-slate-500">Chọn file {{ meta.label.toLowerCase() }} mới</span>
            <span class="text-xs text-slate-400">{{ meta.hint }}</span>
            <input type="file" class="sr-only" :accept="meta.accept" :disabled="saving" @change="onFile" />
          </label>
        </div>
      </div>

      <p v-if="error" role="alert" class="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-600">{{ error }}</p>
    </div>
    <template #actions>
      <button type="submit" :disabled="saving || !hasChanges" class="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50">
        <span v-if="saving" class="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white"></span>
        {{ saving ? 'Đang lưu…' : 'Lưu thay đổi' }}
      </button>
    </template>
  </AdminModal>
</template>
