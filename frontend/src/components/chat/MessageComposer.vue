<script setup>
import { computed, inject, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import AttachmentPreview from './AttachmentPreview.vue'
import EmojiPicker from './EmojiPicker.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'
import { useAudioRecorder } from '../../composable/useAudioRecorder'
import { ACCEPTED_ATTACHMENTS, attachmentTypeOf, previewText, validateAttachmentFile } from '../../utils/chatFormat'

const MAX_LENGTH = 5000
const MAX_FILES = 5
const TYPING_THROTTLE_MS = 3000
const TYPING_IDLE_MS = 4000

const props = defineProps({
  disabled: { type: Boolean, default: false },
  disabledReason: { type: String, default: '' },
  replyTo: { type: Object, default: null },
  replyName: { type: String, default: '' },
  conversationId: { type: Number, required: true },
})
const emit = defineEmits(['send-text', 'send-files', 'cancel-reply', 'typing'])

const theme = inject(CHAT_THEME_KEY, CHAT_THEMES.admin)
const draft = ref('')
const files = ref([])
const error = ref('')
const showEmoji = ref(false)
const textarea = ref(null)
const fileInputs = { image: ref(null), audio: ref(null), file: ref(null) }
const emojiRoot = ref(null)
const recorder = useAudioRecorder()

const canSend = computed(() => !props.disabled && (draft.value.trim() || files.value.length))
const remaining = computed(() => MAX_LENGTH - draft.value.length)

// ── Typing indicator (throttle) ──────────────────────────────────────────────
let lastTypingSent = 0
let idleTimer
let isTyping = false

function stopTyping() {
  clearTimeout(idleTimer)
  if (isTyping) {
    isTyping = false
    lastTypingSent = 0
    emit('typing', false)
  }
}

function onInput() {
  autosize()
  if (!draft.value.trim()) {
    stopTyping()
    return
  }
  const now = Date.now()
  if (!isTyping || now - lastTypingSent > TYPING_THROTTLE_MS) {
    isTyping = true
    lastTypingSent = now
    emit('typing', true)
  }
  clearTimeout(idleTimer)
  idleTimer = setTimeout(stopTyping, TYPING_IDLE_MS)
}

function autosize() {
  const el = textarea.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`
}

// ── Files ────────────────────────────────────────────────────────────────────
function addFiles(list) {
  error.value = ''
  for (const file of list) {
    if (files.value.length >= MAX_FILES) {
      error.value = `Chỉ gửi tối đa ${MAX_FILES} file mỗi lần.`
      break
    }
    const problem = validateAttachmentFile(file)
    if (problem) {
      error.value = `${file.name}: ${problem}`
      continue
    }
    const type = attachmentTypeOf(file.name)
    files.value.push({
      key: `${file.name}-${file.size}-${file.lastModified}-${Math.random()}`,
      file,
      fileName: file.name,
      type,
      previewUrl: type === 'file' ? null : URL.createObjectURL(file),
    })
  }
}

function onFilePicked(event) {
  addFiles([...(event.target.files || [])])
  event.target.value = ''
}

function removeFile(key) {
  const index = files.value.findIndex((item) => item.key === key)
  if (index < 0) return
  if (files.value[index].previewUrl) URL.revokeObjectURL(files.value[index].previewUrl)
  files.value.splice(index, 1)
}

function clearFiles() {
  for (const item of files.value) if (item.previewUrl) URL.revokeObjectURL(item.previewUrl)
  files.value = []
}

function onPaste(event) {
  const pasted = [...(event.clipboardData?.files || [])]
  if (pasted.length) {
    event.preventDefault()
    addFiles(pasted)
  }
}

// ── Ghi âm ───────────────────────────────────────────────────────────────────
const RECORDING_EXTENSIONS = [['webm', 'webm'], ['ogg', 'ogg'], ['mp4', 'm4a'], ['aac', 'm4a'], ['wav', 'wav'], ['mpeg', 'mp3']]

watch(() => recorder.hasRecording.value, (ready) => {
  const blob = recorder.audioBlob.value
  if (!ready || !blob) return
  const mime = blob.type || 'audio/webm'
  const extension = RECORDING_EXTENSIONS.find(([key]) => mime.includes(key))?.[1] || 'webm'
  const stamp = new Date().toISOString().replace(/\D/g, '').slice(0, 14) // yyyyMMddHHmmss
  addFiles([new File([blob], `ghi-am-${stamp}.${extension}`, { type: mime.split(';')[0] })])
  recorder.reset()
})

function toggleRecording() {
  if (recorder.isRecording.value) recorder.stopRecording()
  else void recorder.startRecording()
}

function formatDuration(seconds) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

// ── Emoji ────────────────────────────────────────────────────────────────────
function insertEmoji(emoji) {
  const el = textarea.value
  const start = el?.selectionStart ?? draft.value.length
  const end = el?.selectionEnd ?? draft.value.length
  draft.value = draft.value.slice(0, start) + emoji + draft.value.slice(end)
  nextTick(() => {
    el?.focus()
    el?.setSelectionRange(start + emoji.length, start + emoji.length)
    autosize()
  })
}

function closeEmojiOnOutside(event) {
  if (emojiRoot.value && !emojiRoot.value.contains(event.target)) showEmoji.value = false
}
watch(showEmoji, (open) => {
  if (open) document.addEventListener('pointerdown', closeEmojiOnOutside)
  else document.removeEventListener('pointerdown', closeEmojiOnOutside)
})

// ── Gửi ──────────────────────────────────────────────────────────────────────
function submit() {
  if (!canSend.value) return
  const text = draft.value.trim()
  if (text.length > MAX_LENGTH) {
    error.value = `Tin nhắn tối đa ${MAX_LENGTH} ký tự.`
    return
  }
  if (files.value.length) {
    // Mỗi file là một tin; chú thích đi kèm file đầu tiên. Ảnh/âm thanh xem trước do store tự tạo lại.
    emit('send-files', files.value.map(({ file, fileName }) => ({ file, fileName })), text)
    clearFiles()
  } else {
    emit('send-text', text)
  }
  draft.value = ''
  error.value = ''
  stopTyping()
  nextTick(autosize)
}

function onKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}

function clearDraft() {
  draft.value = ''
  stopTyping()
  nextTick(() => {
    autosize()
    textarea.value?.focus()
  })
}

// Đổi hội thoại → bỏ nháp của hội thoại trước.
watch(() => props.conversationId, () => {
  stopTyping()
  draft.value = ''
  clearFiles()
  error.value = ''
  recorder.reset()
  nextTick(autosize)
})
watch(() => props.replyTo, (value) => { if (value) nextTick(() => textarea.value?.focus()) })

onBeforeUnmount(() => {
  stopTyping()
  clearFiles()
  document.removeEventListener('pointerdown', closeEmojiOnOutside)
})
</script>

<template>
  <div class="border-t bg-white p-3 sm:p-4" :class="theme.divider">
    <p v-if="disabled" class="rounded-xl bg-slate-50 px-4 py-3 text-center text-xs text-slate-500" role="status">
      <AdminIcon name="lock" :size="14" class="mr-1 inline" />{{ disabledReason || 'Bạn không thể gửi tin nhắn trong cuộc trò chuyện này.' }}
    </p>
    <form v-else class="space-y-2" @submit.prevent="submit">
      <div v-if="replyTo" class="flex items-start gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs">
        <span class="min-w-0 flex-1 border-l-2 border-slate-300 pl-2">
          <span class="font-semibold text-slate-700">Đang trả lời {{ replyName }}</span>
          <span class="block truncate text-slate-500">{{ previewText(replyTo, null) }}</span>
        </span>
        <button type="button" class="rounded p-1 text-slate-400 hover:bg-slate-200" aria-label="Hủy trả lời" @click="emit('cancel-reply')"><AdminIcon name="close" :size="14" /></button>
      </div>

      <AttachmentPreview v-if="files.length" :items="files" @remove="removeFile" />
      <p v-if="error || recorder.errorMessage.value" class="text-[11px] text-rose-600" role="alert">{{ error || recorder.errorMessage.value }}</p>

      <div v-if="recorder.isRecording.value" class="flex items-center gap-3 rounded-xl bg-rose-50 px-4 py-2.5 text-xs text-rose-700" role="status">
        <span class="h-2.5 w-2.5 animate-pulse rounded-full bg-rose-500"></span>
        Đang ghi âm {{ formatDuration(recorder.duration.value) }}
        <button type="button" class="ml-auto font-bold hover:underline" @click="recorder.stopRecording()">Dừng</button>
        <button type="button" class="text-rose-500 hover:underline" @click="recorder.reset()">Hủy</button>
      </div>

      <div class="flex items-end gap-1.5 sm:gap-2">
        <div class="flex shrink-0 items-center">
          <div ref="emojiRoot" class="relative">
            <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label="Chèn biểu tượng cảm xúc" :aria-expanded="showEmoji" @click="showEmoji = !showEmoji">
              <span class="text-lg leading-none" aria-hidden="true">😊</span>
            </button>
            <EmojiPicker v-if="showEmoji" class="absolute bottom-full left-0 z-30 mb-2" @select="insertEmoji" />
          </div>
          <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" title="Gửi ảnh" aria-label="Gửi ảnh" @click="fileInputs.image.value.click()"><AdminIcon name="image" :size="18" /></button>
          <button type="button" class="hidden rounded-lg p-2 text-slate-500 hover:bg-slate-100 sm:block" title="Gửi tệp âm thanh" aria-label="Gửi tệp âm thanh" @click="fileInputs.audio.value.click()"><AdminIcon name="volume" :size="18" /></button>
          <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" title="Gửi tài liệu PDF/DOCX" aria-label="Gửi tài liệu" @click="fileInputs.file.value.click()"><AdminIcon name="attach" :size="18" /></button>
          <button
            type="button"
            class="rounded-lg p-2 transition"
            :class="recorder.isRecording.value ? 'bg-rose-100 text-rose-600' : 'text-slate-500 hover:bg-slate-100'"
            :title="recorder.isRecording.value ? 'Dừng ghi âm' : 'Ghi âm'"
            :aria-label="recorder.isRecording.value ? 'Dừng ghi âm' : 'Ghi âm tin nhắn thoại'"
            :disabled="recorder.isRequesting.value"
            @click="toggleRecording"
          ><AdminIcon name="microphone" :size="18" /></button>
          <input :ref="fileInputs.image" type="file" class="hidden" multiple :accept="ACCEPTED_ATTACHMENTS.image.accept" @change="onFilePicked" />
          <input :ref="fileInputs.audio" type="file" class="hidden" multiple :accept="ACCEPTED_ATTACHMENTS.audio.accept" @change="onFilePicked" />
          <input :ref="fileInputs.file" type="file" class="hidden" multiple :accept="ACCEPTED_ATTACHMENTS.file.accept" @change="onFilePicked" />
        </div>

        <div class="relative min-w-0 flex-1">
          <textarea
            ref="textarea"
            v-model="draft"
            rows="1"
            :maxlength="MAX_LENGTH"
            class="block max-h-40 min-h-11 w-full resize-none rounded-xl border border-slate-200 bg-slate-50 py-3 pl-4 pr-9 text-[13px] leading-5 text-slate-800 outline-none transition focus:bg-white"
            :class="theme.focus"
            :placeholder="files.length ? 'Thêm chú thích (không bắt buộc)…' : 'Nhập tin nhắn… (Enter để gửi, Shift + Enter để xuống dòng)'"
            aria-label="Nội dung tin nhắn"
            @input="onInput"
            @keydown="onKeydown"
            @paste="onPaste"
            @blur="stopTyping"
          ></textarea>
          <button v-if="draft" type="button" class="absolute right-2 top-2.5 rounded p-1 text-slate-400 hover:bg-slate-200" aria-label="Xóa nội dung đang nhập" @click="clearDraft"><AdminIcon name="close" :size="14" /></button>
        </div>

        <button type="submit" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl transition disabled:cursor-not-allowed disabled:opacity-40" :class="theme.accent" :disabled="!canSend" aria-label="Gửi tin nhắn">
          <AdminIcon name="send" :size="17" />
        </button>
      </div>
      <p v-if="remaining < 200" class="text-right text-[10px]" :class="remaining < 0 ? 'text-rose-600' : 'text-slate-400'">Còn {{ remaining }} ký tự</p>
    </form>
  </div>
</template>
