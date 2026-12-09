<script setup>
/**
 * Luyện một chủ đề học thử: nghe mẫu (đọc thường / đánh vần) → ghép tiếng → ghi âm → AI chấm thật.
 * Dùng lại các khối của màn hình học sinh (components/pronunciation). Kết quả không lưu trên máy chủ;
 * điểm cao nhất mỗi từ + biên nhận được giữ trên trình duyệt để lưu vào tài khoản khi đăng ký.
 */
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useAudioRecorder } from '../../composable/useAudioRecorder'
import PronunciationFeedback from '../pronunciation/PronunciationFeedback.vue'
import PronunciationResultPanel from '../pronunciation/PronunciationResultPanel.vue'
import RecordingPanel from '../pronunciation/RecordingPanel.vue'
import VocabularyInfo from '../pronunciation/VocabularyInfo.vue'
import { scoreGuestWord } from '../../services/guestLearningService'
import { getGuestWordProgress, recordGuestResult } from '../../services/guestProgress'
import { buildSessionSummary } from '../../services/guestSessionSummary'
import GuestSessionSummary from './GuestSessionSummary.vue'
import GuestSignupCta from './GuestSignupCta.vue'
import SyllableBlocks from './SyllableBlocks.vue'
import TopicHeader from './TopicHeader.vue'
import WordNavigation from './WordNavigation.vue'

const props = defineProps({
  topic: { type: Object, required: true },
})

const currentIndex = ref(0)
const result = ref(null)
const scoring = ref(false)
const scoreError = ref('')
const quota = ref(props.topic.quota)
const progressVersion = ref(0) // tăng sau mỗi lượt chấm để đọc lại tiến độ trên trình duyệt

const currentWord = computed(() => props.topic.words[currentIndex.value])
const practicedIds = computed(() => {
  void progressVersion.value
  return props.topic.words.filter((word) => getGuestWordProgress(word.vocabularyId)).map((word) => word.id)
})
const allPracticed = computed(() => props.topic.words.length > 0 && practicedIds.value.length === props.topic.words.length)
// Phiếu tổng kết: đọc lại điểm đã lưu trên trình duyệt của các từ trong chủ đề.
const summary = computed(() => {
  void progressVersion.value
  return allPracticed.value ? buildSessionSummary(props.topic.words, (word) => getGuestWordProgress(word.vocabularyId)) : null
})
const quotaExhausted = computed(() => quota.value && quota.value.remaining <= 0)
const bestScore = computed(() => {
  void progressVersion.value
  return currentWord.value ? getGuestWordProgress(currentWord.value.vocabularyId)?.best ?? null : null
})

const {
  isRequesting,
  isRecording,
  isPlaying,
  duration,
  audioBlob,
  hasRecording,
  errorMessage: recordingError,
  startRecording,
  stopRecording,
  playRecording,
  reset: resetRecording,
} = useAudioRecorder()

watch(currentWord, () => {
  result.value = null
  scoreError.value = ''
  resetRecording()
})

async function confirmRecording() {
  if (!currentWord.value || !hasRecording.value || isRecording.value || scoring.value) return
  scoreError.value = ''
  scoring.value = true
  try {
    const scored = await scoreGuestWord(currentWord.value.vocabularyId, audioBlob.value)
    result.value = scored
    quota.value = scored.quota
    recordGuestResult({
      lessonId: props.topic.id,
      vocabularyId: currentWord.value.vocabularyId,
      word: currentWord.value.word,
      overall: scored.overall,
      receipt: scored.receipt,
      components: scored.components,
    })
    progressVersion.value += 1
  } catch (error) {
    console.error('Không thể chấm phát âm học thử.', error)
    if (error?.code === 'GUEST_QUOTA_EXCEEDED') quota.value = { ...quota.value, remaining: 0 }
    scoreError.value = error?.message || 'Chưa chấm được điểm. Bé thử lại nhé!'
  } finally {
    scoring.value = false
  }
}

function practiceAgain() {
  result.value = null
  scoreError.value = ''
  resetRecording()
}

function goTo(index) {
  currentIndex.value = Math.min(Math.max(0, index), props.topic.words.length - 1)
}

/** Từ phiếu tổng kết: về đúng từ cần luyện, kể cả khi đó là từ đang mở. */
function practiceWord(index) {
  goTo(index)
  practiceAgain()
}
</script>

<template>
  <div>
    <TopicHeader
      :topic="topic"
      :current-index="currentIndex"
      :total-words="topic.words.length"
      :practiced-count="practicedIds.length"
    />

    <div class="bg-kids-bg px-4 py-6 sm:px-8 sm:py-8 lg:px-12">
      <div class="mx-auto max-w-[1050px] space-y-5">
        <div class="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white px-4 py-3 text-sm shadow-sm">
          <span class="font-semibold text-kids-text/75">
            🎤 Lượt chấm thử hôm nay:
            <b class="text-kids-text">{{ quota?.remaining ?? 0 }}/{{ quota?.limit ?? 0 }}</b>
          </span>
          <span v-if="bestScore !== null" class="font-semibold text-kids-text/75">Điểm cao nhất từ này: <b class="text-kids-text">{{ bestScore }}</b></span>
        </div>

        <VocabularyInfo v-if="currentWord" :word="currentWord" :topic-title="topic.title" />
        <SyllableBlocks v-if="currentWord?.syllables.length" :syllables="currentWord.syllables" />

        <GuestSignupCta
          v-if="quotaExhausted && !result"
          title="Bé đã dùng hết lượt chấm thử hôm nay"
          message="Đăng ký miễn phí để luyện và chấm điểm không giới hạn. Kết quả học thử sẽ được lưu vào tài khoản."
        />
        <RecordingPanel
          v-else-if="currentWord"
          :is-requesting="isRequesting"
          :is-recording="isRecording"
          :is-playing="isPlaying"
          :has-recording="hasRecording"
          :confirmed="Boolean(result)"
          :scoring="scoring"
          :duration="duration"
          :error-message="recordingError || scoreError"
          confirmed-message="Máy đã chấm xong! Điểm cao nhất được giữ trên trình duyệt này để lưu vào tài khoản khi bé đăng ký."
          @start="startRecording"
          @stop="stopRecording"
          @play="playRecording"
          @retake="practiceAgain"
          @confirm="confirmRecording"
        />

        <template v-if="result">
          <PronunciationResultPanel :result="result" />
          <PronunciationFeedback :result="result" />
          <div class="flex flex-wrap justify-center gap-3">
            <button type="button" class="min-h-12 rounded-xl border border-kids-text/15 bg-white px-5 text-sm font-bold text-kids-text hover:bg-kids-bg" @click="practiceAgain">
              Luyện lại từ này
            </button>
            <button
              v-if="currentIndex < topic.words.length - 1"
              type="button"
              class="min-h-12 rounded-xl bg-kids-secondary px-5 text-sm font-extrabold text-kids-text hover:brightness-95"
              @click="goTo(currentIndex + 1)"
            >
              Từ tiếp theo →
            </button>
          </div>
        </template>

        <GuestSessionSummary
          v-if="summary"
          :summary="summary"
          :topic-title="topic.title"
          :locked-word-count="topic.lockedWordCount"
          @practice="practiceWord"
        />

        <WordNavigation
          :words="topic.words"
          :current-index="currentIndex"
          :practiced-ids="practicedIds"
          :locked-count="topic.lockedWordCount"
          @select="goTo"
          @previous="goTo(currentIndex - 1)"
          @next="goTo(currentIndex + 1)"
        />

        <p class="pb-2 text-center text-[11px] text-kids-text/50">
          Bản ghi chỉ được gửi tới máy chấm điểm rồi bỏ đi, không được lưu lại. Kết quả học thử được giữ trên trình duyệt này cho tới khi bé đăng ký.
          <RouterLink :to="{ name: 'GuestLearning' }" class="font-semibold underline">Xem chủ đề khác</RouterLink>
        </p>
      </div>
    </div>
  </div>
</template>
