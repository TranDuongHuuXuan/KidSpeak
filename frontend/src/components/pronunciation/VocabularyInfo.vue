<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'

const props = defineProps({
  word: { type: Object, required: true },
  topicTitle: { type: String, required: true },
})

// Hai giọng đọc mẫu do hệ thống tạo (TTS phía máy chủ) cho mỗi từ:
//   - spelling: đọc đánh vần (vd "mờ e me huyền mè" …)
//   - normal:   đọc bình thường cả từ
// Chưa có file đọc thường → dùng giọng tổng hợp của thiết bị; chưa có file đánh vần → nút tạm khóa.
const voices = computed(() => [
  {
    key: 'spelling',
    label: 'Đọc đánh vần',
    hint: 'Nghe chậm từng âm',
    icon: 'book',
    url: props.word.spellingAudioUrl || null,
    tone: 'bg-amber-100 text-amber-900 hover:bg-amber-200',
  },
  {
    key: 'normal',
    label: 'Đọc bình thường',
    hint: 'Nghe cả từ',
    icon: 'volume',
    url: props.word.audioUrl || null,
    tone: 'bg-sky-100 text-sky-900 hover:bg-sky-200',
  },
])

const playing = ref('') // key của giọng đang phát
const message = ref('')
let audio = null

function stop() {
  if (audio) {
    audio.pause()
    audio = null
  }
  window.speechSynthesis?.cancel()
  playing.value = ''
}

function speakWithDevice(key) {
  if (!('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') {
    message.value = 'Thiết bị chưa hỗ trợ giọng đọc.'
    return
  }
  const request = new SpeechSynthesisUtterance(props.word.word)
  request.lang = 'vi-VN'
  request.onstart = () => { playing.value = key }
  request.onend = () => { if (playing.value === key) playing.value = '' }
  request.onerror = () => {
    playing.value = ''
    message.value = 'Không thể phát giọng đọc trên thiết bị này.'
  }
  window.speechSynthesis.speak(request)
}

function play(voice) {
  const wasPlaying = playing.value === voice.key
  stop()
  message.value = ''
  if (wasPlaying) return // bấm lần nữa = dừng

  if (!voice.url) {
    if (voice.key === 'normal') speakWithDevice(voice.key)
    return
  }
  audio = new Audio(voice.url)
  audio.onended = () => { if (playing.value === voice.key) playing.value = '' }
  audio.onerror = () => {
    playing.value = ''
    message.value = `Không phát được giọng ${voice.label.toLowerCase()}. Con thử lại nhé!`
  }
  playing.value = voice.key
  audio.play().catch(() => {
    playing.value = ''
    message.value = `Không phát được giọng ${voice.label.toLowerCase()}. Con thử lại nhé!`
  })
}

watch(() => props.word.id, () => {
  stop()
  message.value = ''
})
onBeforeUnmount(stop)
</script>

<template>
  <section class="rounded-3xl border border-amber-100 bg-white p-5 shadow-sm sm:p-6" aria-labelledby="vocabulary-info-heading">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <p class="text-xs font-extrabold uppercase tracking-wider text-sky-700">Từ vựng</p>
        <h2 id="vocabulary-info-heading" class="mt-1 text-lg font-extrabold text-kids-text">Thông tin từ vựng</h2>
      </div>
      <span class="rounded-full bg-amber-50 px-3 py-1 text-[11px] font-bold text-amber-800">{{ topicTitle }}</span>
    </div>

    <div class="mt-5 grid items-center gap-5 md:grid-cols-[minmax(190px,0.8fr)_minmax(0,1.2fr)]">
      <div class="flex h-48 items-center justify-center overflow-hidden rounded-2xl bg-kids-bg sm:h-56">
        <img v-if="word.images?.length" :src="word.images[0]" :alt="`Minh họa từ ${word.word}`" class="h-full w-full object-contain p-3" />
        <div v-else class="flex flex-col items-center text-slate-400"><AdminIcon name="image" :size="30" /><span class="mt-2 text-xs">Hình minh họa đang cập nhật</span></div>
      </div>

      <div class="text-center md:text-left">
        <p class="text-xs font-semibold text-slate-400">Từ chuẩn cần luyện</p>
        <h3 class="mt-1 text-4xl font-extrabold capitalize text-kids-text sm:text-5xl">{{ word.word }}</h3>
        <p class="mt-2 text-sm text-slate-500">{{ word.phonetic || 'Phiên âm đang được cập nhật' }}</p>

        <p class="mt-4 text-xs font-bold text-slate-500">Nghe giọng đọc mẫu</p>
        <div class="mt-2 grid gap-2 sm:grid-cols-2">
          <button
            v-for="voice in voices"
            :key="voice.key"
            type="button"
            class="flex min-h-14 items-center gap-3 rounded-2xl px-4 py-2 text-left transition disabled:cursor-not-allowed disabled:opacity-50"
            :class="voice.tone"
            :disabled="voice.key === 'spelling' && !voice.url"
            :aria-pressed="playing === voice.key"
            :aria-label="playing === voice.key ? `Dừng ${voice.label.toLowerCase()}` : `Nghe ${voice.label.toLowerCase()} từ ${word.word}`"
            @click="play(voice)"
          >
            <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/70">
              <AdminIcon :name="playing === voice.key ? 'close' : voice.icon" :size="18" />
            </span>
            <span class="min-w-0">
              <span class="block text-sm font-extrabold">{{ playing === voice.key ? 'Đang phát · Dừng' : voice.label }}</span>
              <span class="block text-[11px] font-medium opacity-75">{{ voice.key === 'spelling' && !voice.url ? 'Giọng đánh vần đang được chuẩn bị' : voice.hint }}</span>
            </span>
          </button>
        </div>
        <p v-if="!word.audioUrl" class="mt-2 text-[10px] text-slate-400">Chưa có file đọc mẫu — "Đọc bình thường" đang dùng giọng tổng hợp của thiết bị.</p>
        <p v-if="message" class="mt-2 text-xs text-rose-600" role="status">{{ message }}</p>
      </div>
    </div>
  </section>
</template>
