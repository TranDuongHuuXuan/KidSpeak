<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import GuestSignupCta from './GuestSignupCta.vue'
import {
  ROUNDS_PER_GAME,
  buildRounds,
  fetchListenChooseGame,
  fetchWordAudioUrl,
  getBestScore,
  saveBestScore,
  starsFor,
} from '../../services/listenChooseService'
import { authStore } from '../../stores/authStore'

const groups = ref([])
const pairs = ref([])
const loading = ref(true)
const loadError = ref('')
const selectedGroups = ref([])

const phase = ref('intro') // 'intro' | 'playing' | 'done'
const rounds = ref([])
const index = ref(0)
const picked = ref(null) // key của từ bé chọn ở câu hiện tại
const correct = ref(0)
const streak = ref(0)
const bestStreak = ref(0)
const mistakes = ref([])
const best = ref(getBestScore())
const newRecord = ref(false)

const playing = ref(false)
const audioMessage = ref('')
let audio = null

const round = computed(() => rounds.value[index.value] || null)
const answered = computed(() => picked.value !== null)
const isCorrect = computed(() => answered.value && picked.value === round.value?.answer.key)
const groupOf = (key) => groups.value.find((group) => group.key === key)
const isLast = computed(() => index.value >= rounds.value.length - 1)
const stars = computed(() => starsFor(correct.value, rounds.value.length))
const isGuest = computed(() => !authStore.role)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await fetchListenChooseGame()
    groups.value = data.groups
    pairs.value = data.pairs
    selectedGroups.value = data.groups.map((group) => group.key)
  } catch (error) {
    console.error('Không thể tải trò chơi Nghe và chọn.', error)
    loadError.value = 'Chưa tải được trò chơi. Bạn thử lại nhé!'
  } finally {
    loading.value = false
  }
}

function toggleGroup(key) {
  const list = selectedGroups.value
  selectedGroups.value = list.includes(key) ? list.filter((item) => item !== key) : [...list, key]
}

function stopAudio() {
  if (audio) {
    audio.pause()
    audio = null
  }
  window.speechSynthesis?.cancel()
  playing.value = false
}

function speakWithDevice(text) {
  if (!('speechSynthesis' in window) || typeof SpeechSynthesisUtterance === 'undefined') return false
  const request = new SpeechSynthesisUtterance(text)
  request.lang = 'vi-VN'
  request.rate = 0.8
  request.onstart = () => { playing.value = true }
  request.onend = () => { playing.value = false }
  request.onerror = () => {
    playing.value = false
    audioMessage.value = 'Thiết bị chưa phát được giọng đọc tiếng Việt.'
  }
  window.speechSynthesis.speak(request)
  return true
}

/** Phát giọng đọc mẫu; máy chủ chưa có audio thì dùng giọng đọc của thiết bị. */
async function playWord(word = round.value?.answer) {
  if (!word) return
  stopAudio()
  audioMessage.value = ''
  playing.value = true
  try {
    const url = await fetchWordAudioUrl(word.key)
    const player = new Audio(url)
    audio = player
    player.onended = () => { if (audio === player) playing.value = false }
    await player.play()
  } catch {
    playing.value = false
    if (!speakWithDevice(word.text)) audioMessage.value = 'Chưa phát được âm thanh, bạn thử lại sau nhé.'
  }
}

function start() {
  rounds.value = buildRounds(pairs.value, selectedGroups.value, ROUNDS_PER_GAME)
  if (!rounds.value.length) return
  index.value = 0
  picked.value = null
  correct.value = 0
  streak.value = 0
  bestStreak.value = 0
  mistakes.value = []
  newRecord.value = false
  phase.value = 'playing'
  playWord()
}

function choose(word) {
  if (answered.value || !round.value) return
  picked.value = word.key
  if (word.key === round.value.answer.key) {
    correct.value += 1
    streak.value += 1
    bestStreak.value = Math.max(bestStreak.value, streak.value)
  } else {
    streak.value = 0
    mistakes.value.push({ answer: round.value.answer, picked: word, group: round.value.group })
  }
}

function next() {
  if (!answered.value) return
  if (isLast.value) {
    stopAudio()
    newRecord.value = saveBestScore(correct.value)
    best.value = getBestScore()
    phase.value = 'done'
    return
  }
  index.value += 1
  picked.value = null
  playWord()
}

function optionClass(word) {
  if (!answered.value) return 'border-kids-text/10 bg-white hover:-translate-y-1 hover:border-kids-secondary hover:shadow-md'
  if (word.key === round.value.answer.key) return 'border-feedback-success bg-feedback-success/10'
  if (word.key === picked.value) return 'border-feedback-error bg-feedback-error/10'
  return 'border-kids-text/10 bg-white opacity-60'
}

onMounted(load)
onBeforeUnmount(stopAudio)
</script>

<template>
  <section class="bg-kids-bg px-5 py-12 sm:px-8 sm:py-16">
    <div class="mx-auto max-w-3xl">
      <div class="text-center">
        <p class="inline-flex rounded-full bg-kids-secondary/15 px-4 py-2 text-xs font-extrabold tracking-[0.12em] text-kids-text sm:text-sm">
          TRÒ CHƠI HỌC THỬ
        </p>
        <h1 class="mt-5 text-4xl font-extrabold leading-tight text-kids-text sm:text-5xl">Nghe và chọn</h1>
        <p class="mt-4 text-base leading-7 text-kids-text/70">
          Bé nghe kỹ một từ rồi chọn hình đúng giữa hai từ nghe rất giống nhau nhé!
        </p>
      </div>

      <div v-if="loading" class="mt-10 h-72 animate-pulse rounded-3xl bg-white/70" aria-busy="true"></div>

      <div v-else-if="loadError" class="mt-10 rounded-3xl border border-kids-text/10 bg-white p-10 text-center">
        <p class="font-semibold text-kids-text">{{ loadError }}</p>
        <button type="button" class="mt-4 rounded-xl bg-kids-secondary px-5 py-2.5 text-sm font-bold text-kids-text" @click="load">Thử lại</button>
      </div>

      <!-- Chọn nhóm âm -->
      <div v-else-if="phase === 'intro'" class="mt-10 rounded-3xl border border-kids-text/10 bg-white p-6 shadow-sm sm:p-8">
        <h2 class="text-lg font-extrabold text-kids-text">Bé muốn luyện phân biệt</h2>
        <div class="mt-4 grid gap-3 sm:grid-cols-2">
          <button
            v-for="group in groups"
            :key="group.key"
            type="button"
            class="flex min-h-14 items-center gap-3 rounded-2xl border-2 px-4 text-left font-bold text-kids-text transition"
            :class="selectedGroups.includes(group.key) ? 'border-kids-secondary bg-kids-secondary/10' : 'border-kids-text/10 bg-white'"
            :aria-pressed="selectedGroups.includes(group.key)"
            @click="toggleGroup(group.key)"
          >
            <span class="flex h-6 w-6 items-center justify-center rounded-md border-2 border-kids-secondary text-sm" aria-hidden="true">
              {{ selectedGroups.includes(group.key) ? '✓' : '' }}
            </span>
            {{ group.title }}
          </button>
        </div>
        <p v-if="best" class="mt-5 text-sm font-semibold text-kids-text/70">🏆 Kỷ lục của bé: {{ best }}/{{ ROUNDS_PER_GAME }} câu đúng</p>
        <button
          type="button"
          class="mt-6 inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-kids-cta px-6 text-base font-extrabold text-kids-text shadow-sm transition hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-50"
          :disabled="!selectedGroups.length || !pairs.length"
          @click="start"
        >
          ▶ Bắt đầu chơi ({{ ROUNDS_PER_GAME }} câu)
        </button>
        <p v-if="!selectedGroups.length" class="mt-2 text-center text-sm text-kids-text/60">Chọn ít nhất một nhóm âm nhé.</p>
      </div>

      <!-- Đang chơi -->
      <div v-else-if="phase === 'playing' && round" class="mt-10 rounded-3xl border border-kids-text/10 bg-white p-6 shadow-sm sm:p-8">
        <div class="flex flex-wrap items-center justify-between gap-2 text-sm font-bold text-kids-text/70">
          <span>Câu {{ index + 1 }}/{{ rounds.length }} · {{ groupOf(round.group)?.title }}</span>
          <span>✅ {{ correct }} <span v-if="streak >= 2" class="ml-2 text-kids-cta">🔥 {{ streak }} câu liền</span></span>
        </div>
        <div class="mt-2 h-2 overflow-hidden rounded-full bg-kids-text/10" role="progressbar" :aria-valuenow="index + 1" aria-valuemin="1" :aria-valuemax="rounds.length">
          <div class="h-full rounded-full bg-kids-secondary transition-all" :style="{ width: `${((index + (answered ? 1 : 0)) / rounds.length) * 100}%` }"></div>
        </div>

        <div class="mt-6 text-center">
          <button
            type="button"
            class="inline-flex min-h-14 items-center gap-3 rounded-full bg-kids-primary px-7 text-lg font-extrabold text-kids-text shadow-sm transition hover:brightness-95"
            :aria-label="playing ? 'Đang đọc' : 'Nghe lại từ'"
            @click="playWord()"
          >
            <span aria-hidden="true">{{ playing ? '🔊' : '🔈' }}</span> {{ playing ? 'Đang đọc...' : 'Nghe lại' }}
          </button>
          <p v-if="audioMessage" class="mt-2 text-sm font-semibold text-feedback-error" role="alert">{{ audioMessage }}</p>
        </div>

        <div class="mt-6 grid grid-cols-2 gap-4">
          <button
            v-for="word in round.options"
            :key="word.key"
            type="button"
            class="flex flex-col items-center gap-2 rounded-3xl border-4 p-5 transition"
            :class="optionClass(word)"
            :disabled="answered"
            :aria-label="`Chọn ${word.meaning}`"
            @click="choose(word)"
          >
            <span class="text-6xl sm:text-7xl" aria-hidden="true">{{ word.emoji }}</span>
            <span class="text-2xl font-extrabold text-kids-text">{{ word.text }}</span>
            <span class="text-sm text-kids-text/60">{{ word.meaning }}</span>
          </button>
        </div>

        <div v-if="answered" class="mt-6 rounded-2xl p-4" :class="isCorrect ? 'bg-feedback-success/10' : 'bg-feedback-error/10'" aria-live="polite">
          <p class="font-extrabold text-kids-text">
            {{ isCorrect ? '🎉 Đúng rồi!' : `😅 Chưa đúng — từ vừa đọc là «${round.answer.text}» (${round.answer.meaning}).` }}
          </p>
          <p v-if="!isCorrect" class="mt-2 text-sm leading-6 text-kids-text/75">💡 {{ groupOf(round.group)?.hint }}</p>
          <div v-if="!isCorrect" class="mt-3 flex flex-wrap gap-2">
            <button
              v-for="word in round.options"
              :key="word.key"
              type="button"
              class="rounded-xl border border-kids-text/15 bg-white px-3 py-1.5 text-sm font-bold text-kids-text"
              @click="playWord(word)"
            >
              🔈 Nghe «{{ word.text }}»
            </button>
          </div>
          <button
            type="button"
            class="mt-4 inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-kids-cta px-6 text-base font-extrabold text-kids-text transition hover:brightness-95"
            @click="next"
          >
            {{ isLast ? 'Xem kết quả' : 'Câu tiếp theo →' }}
          </button>
        </div>
      </div>

      <!-- Kết quả -->
      <div v-else-if="phase === 'done'" class="mt-10 rounded-3xl border border-kids-text/10 bg-white p-6 text-center shadow-sm sm:p-8">
        <p class="text-5xl" :aria-label="`${stars} sao`">
          <span v-for="n in 3" :key="n" :class="n <= stars ? '' : 'opacity-20 grayscale'" aria-hidden="true">⭐</span>
        </p>
        <h2 class="mt-4 text-3xl font-extrabold text-kids-text">Bé đúng {{ correct }}/{{ rounds.length }} câu</h2>
        <p class="mt-2 text-sm font-semibold text-kids-text/70">
          <span v-if="newRecord">🏆 Kỷ lục mới!</span>
          <span v-else-if="best">🏆 Kỷ lục: {{ best }}/{{ ROUNDS_PER_GAME }}</span>
          <span v-if="bestStreak >= 2"> · 🔥 {{ bestStreak }} câu đúng liên tiếp</span>
        </p>

        <div v-if="mistakes.length" class="mt-6 text-left">
          <h3 class="text-base font-extrabold text-kids-text">Ôn lại các từ bé chọn nhầm</h3>
          <ul class="mt-3 space-y-2">
            <li v-for="(item, i) in mistakes" :key="i" class="flex flex-wrap items-center gap-2 rounded-2xl bg-kids-bg p-3 text-sm text-kids-text">
              <span aria-hidden="true">{{ item.answer.emoji }}</span>
              <strong>{{ item.answer.text }}</strong>
              <span class="text-kids-text/60">(bé chọn «{{ item.picked.text }}»)</span>
              <button type="button" class="ml-auto rounded-lg border border-kids-text/15 bg-white px-3 py-1 font-bold" @click="playWord(item.answer)">🔈 Nghe</button>
            </li>
          </ul>
        </div>

        <div class="mt-6 flex flex-wrap justify-center gap-3">
          <button type="button" class="inline-flex min-h-12 items-center rounded-xl bg-kids-cta px-6 font-extrabold text-kids-text transition hover:brightness-95" @click="start">Chơi lại</button>
          <button type="button" class="inline-flex min-h-12 items-center rounded-xl border border-kids-text/15 px-6 font-bold text-kids-text" @click="phase = 'intro'">Đổi nhóm âm</button>
        </div>
        <GuestSignupCta
          v-if="isGuest"
          class="mt-8 text-left"
          compact
          title="Bé muốn luyện nói những từ này?"
          message="Đăng ký miễn phí để ghi âm, được máy chấm phát âm và theo dõi tiến bộ mỗi ngày."
        />
      </div>

      <div class="mt-10 text-center">
        <RouterLink :to="{ name: 'GuestLearning' }" class="text-sm font-semibold text-kids-text/70 underline decoration-kids-secondary underline-offset-4 hover:text-kids-text">
          Quay lại góc học thử
        </RouterLink>
      </div>
    </div>
  </section>
</template>
