<script setup>
import { onMounted, ref, watch } from 'vue'
import AchievementBadgesCard from '../../components/student/achievements/AchievementBadgesCard.vue'
import AchievementSummaryCards from '../../components/student/achievements/AchievementSummaryCards.vue'
import LearningHistoryCard from '../../components/student/achievements/LearningHistoryCard.vue'
import PronunciationProgressCard from '../../components/student/achievements/PronunciationProgressCard.vue'
import TopicProgressCard from '../../components/student/achievements/TopicProgressCard.vue'
import { useCurrentAccount } from '../../composable/useCurrentAccount'
import { studentAchievementService } from '../../services/studentAchievementService'

// Trang "Thành tích của bé". Phần có API thật: bài học hoàn thành + tiến độ theo chủ đề.
// Phần chưa có API (từ đã luyện, chuỗi ngày, huy hiệu, biểu đồ phát âm, lịch sử) hiện trạng thái trống.
const { user } = useCurrentAccount()
const firstName = () => String(user.value?.full_name || '').trim().split(/\s+/).pop() || 'con'

const progress = ref(null)
const progressLoading = ref(true)
const progressError = ref('')

const summary = ref({ available: false, data: null })
const badges = ref({ available: false, data: null })
const activity = ref({ available: false, data: null })
const pronunciation = ref({ available: false, data: null })
const pronunciationRange = ref(7)
const pronunciationLoading = ref(false)
const extrasLoading = ref(true)

async function loadProgress() {
  progressLoading.value = true
  progressError.value = ''
  try {
    progress.value = await studentAchievementService.getLearningProgress()
  } catch (error) {
    progress.value = null
    progressError.value = error?.message || 'Chưa tải được tiến độ học tập. Con thử lại nhé!'
  } finally {
    progressLoading.value = false
  }
}

async function loadExtras() {
  extrasLoading.value = true
  const [s, b, a] = await Promise.allSettled([
    studentAchievementService.getSummary(),
    studentAchievementService.getBadges(),
    studentAchievementService.getActivity(84),
  ])
  summary.value = s.status === 'fulfilled' ? s.value : { available: false, data: null }
  badges.value = b.status === 'fulfilled' ? b.value : { available: false, data: null }
  activity.value = a.status === 'fulfilled' ? a.value : { available: false, data: null }
  extrasLoading.value = false
}

async function loadPronunciation() {
  pronunciationLoading.value = true
  try {
    pronunciation.value = await studentAchievementService.getPronunciationProgress(pronunciationRange.value)
  } catch {
    pronunciation.value = { available: false, data: null }
  } finally {
    pronunciationLoading.value = false
  }
}

watch(pronunciationRange, loadPronunciation)
onMounted(() => {
  loadProgress()
  loadExtras()
  loadPronunciation()
})
</script>

<template>
  <section class="mx-auto max-w-[1500px] space-y-6 p-4 sm:p-6 xl:p-8">
    <header class="relative isolate overflow-hidden rounded-[26px] bg-gradient-to-r from-amber-100 via-amber-50 to-violet-50 px-5 py-6 sm:px-8 sm:py-7">
      <div class="pointer-events-none absolute -right-8 -top-12 -z-10 h-44 w-44 rounded-full bg-white/60"></div>
      <div class="grid items-center gap-4 md:grid-cols-[minmax(0,1fr)_140px]">
        <div>
          <p class="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1.5 text-xs font-bold text-amber-800">🌟 Mỗi ngày một bước nhỏ</p>
          <h2 class="mt-3 text-2xl font-extrabold text-kids-text sm:text-3xl">Thành tích của bé</h2>
          <p class="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            {{ firstName() }} ơi, đây là những gì con đã cố gắng! Học đều đặn mỗi ngày quan trọng hơn điểm số thật cao.
          </p>
        </div>
        <div class="hidden justify-center md:flex" aria-hidden="true"><span class="text-7xl">🏆</span></div>
      </div>
    </header>

    <AchievementSummaryCards
      :completed-lessons="progress ? progress.completedLessons : null"
      :practiced-words="summary.available ? summary.data?.practiced_words : null"
      :streak-days="summary.available ? summary.data?.streak_days : null"
      :badges-earned="summary.available ? summary.data?.badges_earned : null"
      :loading="progressLoading && extrasLoading"
    />

    <div class="grid gap-5 lg:grid-cols-2">
      <PronunciationProgressCard
        v-model:range="pronunciationRange"
        :progress="pronunciation.data"
        :available="pronunciation.available"
        :loading="pronunciationLoading"
      />
      <AchievementBadgesCard :badges="badges.data || []" :available="badges.available" :loading="extrasLoading" />
    </div>

    <div class="grid gap-5 lg:grid-cols-2">
      <LearningHistoryCard :days="activity.data || []" :available="activity.available" :loading="extrasLoading" />
      <TopicProgressCard :categories="progress?.categories || []" :loading="progressLoading" :error-message="progressError" @retry="loadProgress" />
    </div>
  </section>
</template>
