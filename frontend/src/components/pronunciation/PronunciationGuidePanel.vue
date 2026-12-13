<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { TONE_GUIDE, rhymeSpeech } from './toneGuide'

const props = defineProps({
  word: { type: Object, required: true },
})

// Tiếng đã được backend tách sẵn (âm đầu + vần + thanh) → luôn có nội dung, không cần nhập tay.
const syllables = computed(() => props.word.syllables || [])

// Lời dặn chuyên môn (nếu chuyên gia đã nhập) — chỉ hiện ô có nội dung, ô trống thì ẩn.
const expertNotes = computed(() => {
  const guide = props.word.pronunciationGuide || {}
  return [
    { key: 'initial', label: 'Âm đầu', text: guide.initial },
    { key: 'final', label: 'Phần vần', text: guide.final },
    { key: 'tone', label: 'Thanh điệu', text: guide.tone },
    { key: 'mouth', label: 'Khẩu hình', text: guide.mouthShape || guide.tongueAndLips },
  ].filter((note) => note.text)
})
const mistakes = computed(() => props.word.pronunciationGuide?.commonMistakes || [])

// ── Đọc mẫu từng khối ─────────────────────────────────────────────────────
// Ưu tiên audio của kho âm đánh vần trên server (cùng giọng với "Đọc đánh vần");
// mảnh chưa có audio hoặc phát lỗi → giọng tiếng Việt của thiết bị.
const playingKey = ref('')
const message = ref('')
let audio = null

function stop() {
  if (audio) {
    audio.onended = null
    audio.onerror = null
    audio.pause()
    audio = null
  }
  window.speechSynthesis?.cancel()
  playingKey.value = ''
}

function finish(key) {
  if (playingKey.value === key) playingKey.value = ''
}

function speakWithDevice(key, text) {
  if (!('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') {
    playingKey.value = ''
    message.value = 'Thiết bị chưa hỗ trợ giọng đọc. Con bấm "Đọc đánh vần" ở trên nhé!'
    return
  }
  const request = new SpeechSynthesisUtterance(text)
  request.lang = 'vi-VN'
  request.rate = 0.75
  request.onend = () => finish(key)
  request.onerror = () => {
    playingKey.value = ''
    message.value = 'Chưa phát được giọng đọc. Con bấm "Đọc đánh vần" ở trên nhé!'
  }
  playingKey.value = key
  window.speechSynthesis.speak(request)
}

function speak(block) {
  if (!block?.say) return
  const { key, say, url } = block
  const wasPlaying = playingKey.value === key
  stop()
  message.value = ''
  if (wasPlaying) return // bấm lần nữa = dừng
  if (!url) {
    speakWithDevice(key, say)
    return
  }
  const current = new Audio(url)
  audio = current
  const fallback = () => {
    if (audio !== current) return // bé đã bấm khối khác
    audio = null
    speakWithDevice(key, say)
  }
  current.onended = () => finish(key)
  current.onerror = fallback
  playingKey.value = key
  current.play().catch(fallback)
}

function blocksOf(syllable, index) {
  const tone = TONE_GUIDE[syllable.tone] || TONE_GUIDE.ngang
  const urls = syllable.audio || {}
  return {
    initial: { key: `${index}-initial`, say: syllable.initialName, url: urls.initial },
    rhyme: { key: `${index}-rhyme`, say: rhymeSpeech(syllable), url: urls.rhyme },
    // Đọc tên thanh giống bước đánh vần ("huyền"), dùng chung mảnh với audio đánh vần.
    tone: { key: `${index}-tone`, say: syllable.toneName, url: urls.tone, ...tone },
    whole: { key: `${index}-whole`, say: syllable.text, url: urls.syllable },
  }
}

watch(() => props.word.id, () => {
  stop()
  message.value = ''
})
onBeforeUnmount(stop)
</script>

<template>
  <section class="rounded-3xl border border-amber-100 bg-white p-5 shadow-sm sm:p-6" aria-labelledby="pronunciation-guide-heading">
    <p class="text-xs font-extrabold uppercase tracking-wider text-sky-700">Danh mục 2</p>
    <h2 id="pronunciation-guide-heading" class="mt-1 text-lg font-extrabold text-kids-text">Hướng dẫn bé phát âm</h2>
    <p class="mt-1 flex items-center gap-1.5 text-sm font-semibold text-kids-text/70">
      <AdminIcon name="volume" :size="15" class="text-sky-600" />Bấm vào từng mảnh để nghe nhé!
    </p>

    <div v-if="syllables.length" class="mt-4 space-y-4">
      <article
        v-for="(syllable, index) in syllables"
        :key="`${syllable.text}-${index}`"
        class="rounded-2xl bg-kids-bg p-3 sm:p-4"
        data-test="syllable-row"
      >
        <template v-if="syllable.valid">
          <div class="flex flex-wrap items-stretch justify-center gap-2 sm:gap-3">
            <!-- Âm đầu -->
            <button
              v-if="syllable.initial"
              type="button"
              class="tile border-sky-200 bg-sky-100 text-sky-900"
              :class="{ 'tile-playing': playingKey === blocksOf(syllable, index).initial.key }"
              :aria-label="`Nghe âm đầu ${syllable.initialName}`"
              data-test="tile-initial"
              @click="speak(blocksOf(syllable, index).initial)"
            >
              <span class="text-3xl font-extrabold sm:text-4xl">{{ syllable.initial }}</span>
              <span class="text-xs font-bold opacity-80">{{ syllable.initialName }}</span>
            </button>
            <div v-else class="tile border-dashed border-sky-200 bg-white text-sky-400" data-test="tile-initial-empty">
              <span class="text-3xl font-extrabold sm:text-4xl">–</span>
              <span class="text-[11px] font-bold">không có</span>
            </div>

            <span class="self-center text-2xl font-extrabold text-kids-text/40" aria-hidden="true">+</span>

            <!-- Vần -->
            <button
              type="button"
              class="tile border-amber-200 bg-amber-100 text-amber-900"
              :class="{ 'tile-playing': playingKey === blocksOf(syllable, index).rhyme.key }"
              :aria-label="`Nghe vần ${blocksOf(syllable, index).rhyme.say}`"
              data-test="tile-rhyme"
              @click="speak(blocksOf(syllable, index).rhyme)"
            >
              <span class="text-3xl font-extrabold sm:text-4xl">{{ blocksOf(syllable, index).rhyme.say }}</span>
              <span class="text-xs font-bold opacity-80">vần</span>
            </button>

            <span class="self-center text-2xl font-extrabold text-kids-text/40" aria-hidden="true">+</span>

            <!-- Thanh điệu: đường vẽ thay cho chữ -->
            <button
              type="button"
              class="tile border-violet-200 bg-violet-100 text-violet-900"
              :class="{ 'tile-playing': playingKey === blocksOf(syllable, index).tone.key }"
              :aria-label="`Nghe thanh ${syllable.toneName}`"
              data-test="tile-tone"
              @click="speak(blocksOf(syllable, index).tone)"
            >
              <svg viewBox="0 0 48 32" class="h-9 w-14 sm:h-10 sm:w-16" aria-hidden="true">
                <path
                  :d="blocksOf(syllable, index).tone.path"
                  class="tone-line"
                  :class="{ 'tone-line-animate': playingKey === blocksOf(syllable, index).tone.key }"
                  pathLength="100"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
                <circle
                  v-if="blocksOf(syllable, index).tone.dot"
                  :cx="blocksOf(syllable, index).tone.dot.cx"
                  :cy="blocksOf(syllable, index).tone.dot.cy"
                  r="3.5"
                  fill="currentColor"
                />
              </svg>
              <span class="text-xs font-bold">{{ syllable.toneName }}</span>
            </button>

            <span class="self-center text-2xl font-extrabold text-kids-text/40" aria-hidden="true">=</span>

            <!-- Cả tiếng -->
            <button
              type="button"
              class="tile border-kids-cta/30 bg-white text-kids-text"
              :class="{ 'tile-playing': playingKey === blocksOf(syllable, index).whole.key }"
              :aria-label="`Nghe tiếng ${syllable.text}`"
              data-test="tile-whole"
              @click="speak(blocksOf(syllable, index).whole)"
            >
              <span class="text-3xl font-extrabold sm:text-4xl">{{ syllable.text }}</span>
              <AdminIcon name="volume" :size="15" class="text-kids-cta" />
            </button>
          </div>

          <p class="mt-3 text-center text-sm font-semibold text-violet-900" data-test="tone-hint">
            {{ blocksOf(syllable, index).tone.hint }}
          </p>
          <p class="mt-1 text-center text-xs font-semibold text-kids-text/60">{{ syllable.spelling.join(' – ') }}</p>
        </template>

        <!-- Tiếng không đúng cấu trúc tiếng Việt (tên riêng, từ mượn…) → nghe cả tiếng -->
        <div v-else class="flex justify-center">
          <button
            type="button"
            class="tile border-kids-cta/30 bg-white text-kids-text"
            :aria-label="`Nghe tiếng ${syllable.text}`"
            @click="speak({ key: `${index}-whole`, say: syllable.text, url: syllable.audio?.syllable })"
          >
            <span class="text-3xl font-extrabold">{{ syllable.text }}</span>
            <AdminIcon name="volume" :size="15" class="text-kids-cta" />
          </button>
        </div>
      </article>
    </div>

    <p v-else class="mt-4 rounded-2xl bg-kids-bg px-4 py-5 text-center text-sm font-semibold text-kids-text/70" data-test="guide-fallback">
      Con bấm "Đọc đánh vần" ở trên, nghe thật kỹ rồi nói theo nhé!
    </p>

    <p v-if="message" class="mt-3 text-center text-xs font-semibold text-feedback-warning" role="status">{{ message }}</p>

    <!-- Lời dặn của chuyên gia: chỉ hiện khi đã có dữ liệu -->
    <div v-if="expertNotes.length || mistakes.length" class="mt-4 grid gap-3 sm:grid-cols-2" data-test="expert-notes">
      <div v-for="note in expertNotes" :key="note.key" class="rounded-2xl border border-slate-100 p-4">
        <h3 class="flex items-center gap-2 text-sm font-extrabold text-kids-text"><AdminIcon name="star" :size="15" class="text-amber-500" />{{ note.label }}</h3>
        <p class="mt-1.5 text-sm leading-6 text-kids-text/80">{{ note.text }}</p>
      </div>
      <div v-if="mistakes.length" class="rounded-2xl border border-slate-100 p-4">
        <h3 class="flex items-center gap-2 text-sm font-extrabold text-kids-text"><AdminIcon name="sparkles" :size="15" class="text-amber-500" />Coi chừng nhầm nhé</h3>
        <ul class="mt-1.5 list-inside list-disc space-y-1 text-sm leading-6 text-kids-text/80"><li v-for="mistake in mistakes" :key="mistake">{{ mistake }}</li></ul>
      </div>
    </div>
  </section>
</template>

<style scoped>
.tile {
  display: flex;
  min-width: 4.5rem;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 0.25rem;
  border-width: 2px;
  border-radius: 1rem;
  padding: 0.6rem 0.9rem;
  transition: transform 150ms ease, box-shadow 150ms ease;
}
button.tile:hover { transform: translateY(-2px); box-shadow: 0 6px 14px -8px rgb(0 0 0 / 0.35); }
button.tile:active { transform: scale(0.96); }
button.tile:focus-visible { outline: 3px solid currentColor; outline-offset: 2px; }
.tile-playing { box-shadow: 0 0 0 3px currentColor; }

.tone-line { stroke-dasharray: 100; stroke-dashoffset: 0; }

@media (prefers-reduced-motion: no-preference) {
  .tile-playing { animation: tile-bounce 0.6s ease-in-out infinite alternate; }
  .tone-line-animate { animation: tone-draw 1.1s ease-out infinite; }
}

@keyframes tile-bounce { to { transform: translateY(-3px); } }
@keyframes tone-draw { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }
</style>
