<script setup>
import { computed, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { formatFileSize } from '../../utils/chatFormat'
import { useChatStore } from '../../stores/chatStore'

const props = defineProps({
  attachment: { type: Object, required: true },
  mine: { type: Boolean, default: false },
  pending: { type: Boolean, default: false },
})
const emit = defineEmits(['open-image'])

const store = useChatStore()
const url = ref(props.attachment.url)
const refreshed = ref(false)
const loadError = ref(false)
const downloading = ref(false)

watch(() => props.attachment.url, (value) => {
  url.value = value
  refreshed.value = false
  loadError.value = false
})

const isImage = computed(() => props.attachment.file_type === 'image')
const isAudio = computed(() => props.attachment.file_type === 'audio')
const fileLabel = computed(() => (props.attachment.file_name.split('.').pop() || 'FILE').toUpperCase())

/** Link presigned hết hạn (30 phút) → xin link mới một lần rồi tải lại. */
async function refreshUrl() {
  if (props.pending || refreshed.value || !props.attachment.id) {
    loadError.value = true
    return
  }
  refreshed.value = true
  try {
    url.value = await store.attachmentUrl(props.attachment.id)
  } catch {
    loadError.value = true
  }
}

async function download() {
  if (!props.attachment.id || downloading.value) return
  downloading.value = true
  try {
    const link = document.createElement('a')
    link.href = await store.attachmentUrl(props.attachment.id, true)
    link.rel = 'noopener'
    document.body.appendChild(link)
    link.click()
    link.remove()
  } catch {
    loadError.value = true
  } finally {
    downloading.value = false
  }
}
</script>

<template>
  <div class="max-w-full">
    <template v-if="isImage">
      <button
        v-if="url && !loadError"
        type="button"
        class="block overflow-hidden rounded-xl bg-slate-100"
        :aria-label="`Xem ảnh ${attachment.file_name}`"
        @click="emit('open-image', { url, name: attachment.file_name, id: attachment.id })"
      >
        <img :src="url" :alt="attachment.file_name" class="max-h-64 w-auto max-w-full object-contain sm:max-h-72" loading="lazy" @error="refreshUrl" />
      </button>
      <p v-else class="flex items-center gap-2 rounded-xl bg-slate-100 px-3 py-2 text-xs text-slate-500"><AdminIcon name="image" :size="16" /> Không tải được ảnh</p>
    </template>

    <div v-else-if="isAudio" class="w-64 max-w-full">
      <audio v-if="url && !loadError" :src="url" controls preload="metadata" class="h-10 w-full" @error="refreshUrl">
        Trình duyệt không hỗ trợ phát âm thanh.
      </audio>
      <p v-else class="text-xs text-slate-500">Không phát được âm thanh.</p>
      <p class="mt-1 truncate text-[10px] opacity-70">{{ attachment.file_name }} · {{ formatFileSize(attachment.file_size) }}</p>
    </div>

    <div v-else class="flex w-64 max-w-full items-center gap-3 rounded-xl p-2.5" :class="mine ? 'bg-white/15' : 'bg-slate-50'">
      <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[10px] font-extrabold" :class="fileLabel === 'PDF' ? 'bg-rose-100 text-rose-700' : 'bg-blue-100 text-blue-700'">{{ fileLabel }}</span>
      <span class="min-w-0 flex-1">
        <span class="block truncate text-xs font-semibold">{{ attachment.file_name }}</span>
        <span class="text-[10px] opacity-70">{{ formatFileSize(attachment.file_size) }}</span>
      </span>
      <button
        v-if="!pending"
        type="button"
        class="rounded-lg p-2 transition"
        :class="mine ? 'hover:bg-white/20' : 'text-slate-500 hover:bg-slate-200'"
        :aria-label="`Tải xuống ${attachment.file_name}`"
        :disabled="downloading"
        @click="download"
      ><AdminIcon name="upload" :size="16" class="rotate-180" /></button>
    </div>

    <button
      v-if="!pending && attachment.id && (isImage || isAudio)"
      type="button"
      class="mt-1 text-[10px] underline-offset-2 opacity-70 hover:underline"
      @click="download"
    >Tải xuống</button>
  </div>
</template>
