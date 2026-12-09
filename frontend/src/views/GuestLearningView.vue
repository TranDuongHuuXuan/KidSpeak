<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppHeader from '../components/common/AppHeader.vue'
import Footer from '../components/common/Footer.vue'
import FeatureMaintenancePanel from '../components/common/FeatureMaintenancePanel.vue'
import GuestSignupCta from '../components/guest-learning/GuestSignupCta.vue'
import PronunciationPractice from '../components/guest-learning/PronunciationPractice.vue'
import TopicSelection from '../components/guest-learning/TopicSelection.vue'
import { fetchGuestTopic } from '../services/guestLearningService'
import { FEATURE_STATES } from '../config/systemFeatures'
import { authStore } from '../stores/authStore'
import { systemStatusStore } from '../stores/systemStatusStore'

const route = useRoute()
const topicSlug = computed(() => route.params.topicSlug)
const topic = ref(null)
const loading = ref(false)
const state = ref('') // '' | 'locked' | 'not-found' | 'error'
const lockedTitle = ref('')
// Admin đặt «Học thử» ở trạng thái Bảo trì (hoặc cả hệ thống bảo trì) → hiện khối bảo trì thay nội dung.
const maintenance = computed(() => authStore.role !== 'ADMIN' && (
  systemStatusStore.featureState('guest.learning', 'GUEST') === FEATURE_STATES.MAINTENANCE
  || systemStatusStore.isSystemMaintenance(authStore.role)
))

async function loadTopic() {
  topic.value = null
  state.value = ''
  if (!topicSlug.value || maintenance.value) return
  loading.value = true
  try {
    topic.value = await fetchGuestTopic(topicSlug.value)
  } catch (error) {
    if (error?.code === 'TOPIC_LOCKED') {
      state.value = 'locked'
      lockedTitle.value = error.data?.title || ''
    } else if (error?.code === 'TOPIC_NOT_FOUND' || error?.status === 404 || error?.status === 422) {
      state.value = 'not-found'
    } else {
      console.error('Không thể tải chủ đề học thử.', error)
      state.value = 'error'
    }
  } finally {
    loading.value = false
  }
}

watch([topicSlug, maintenance], loadTopic, { immediate: true })
</script>

<template>
  <div class="min-h-screen w-full overflow-x-clip bg-kids-bg">
    <AppHeader />
    <main>
      <FeatureMaintenancePanel v-if="maintenance" feature="guest.learning" class="py-16" />
      <TopicSelection v-else-if="!topicSlug" />
      <div v-else-if="loading" class="mx-auto max-w-[1050px] space-y-4 px-4 py-10" aria-busy="true">
        <div class="h-24 animate-pulse rounded-3xl bg-white/70"></div>
        <div class="h-72 animate-pulse rounded-3xl bg-white/70"></div>
      </div>
      <PronunciationPractice v-else-if="topic" :key="topic.id" :topic="topic" />
      <section v-else class="bg-kids-bg px-5 py-20 text-center sm:px-8">
        <div class="mx-auto max-w-2xl rounded-3xl border border-kids-text/10 bg-white p-8 shadow-sm sm:p-12">
          <template v-if="state === 'locked'">
            <span class="text-5xl" aria-hidden="true">🔒</span>
            <h1 class="mt-5 text-3xl font-extrabold text-kids-text">{{ lockedTitle || 'Chủ đề dành cho học sinh' }}</h1>
            <p class="mt-3 text-sm leading-6 text-kids-text/70">Chủ đề này chưa nằm trong phần học thử. Bé đăng ký miễn phí để mở khóa nhé!</p>
            <GuestSignupCta class="mt-6 text-left" compact title="Mở khóa mọi chủ đề" message="Luyện toàn bộ từ vựng, chấm điểm không giới hạn và lưu tiến độ học." />
          </template>
          <template v-else>
            <span class="text-5xl" aria-hidden="true">{{ state === 'error' ? '😕' : '🔎' }}</span>
            <h1 class="mt-5 text-3xl font-extrabold text-kids-text">{{ state === 'error' ? 'Chưa tải được chủ đề' : 'Không tìm thấy chủ đề' }}</h1>
            <p class="mt-3 text-sm leading-6 text-kids-text/70">
              {{ state === 'error' ? 'Kết nối đang gặp trục trặc, bạn thử lại sau ít phút nhé.' : 'Chủ đề này chưa có trong danh sách học thử. Bé có thể chọn một chủ đề khác nhé.' }}
            </p>
            <button v-if="state === 'error'" type="button" class="mr-2 mt-6 inline-flex min-h-12 items-center rounded-xl border border-kids-text/15 px-6 text-sm font-bold text-kids-text" @click="loadTopic">Thử lại</button>
          </template>
          <RouterLink
            :to="{ name: 'GuestLearning' }"
            class="mt-6 inline-flex min-h-12 items-center justify-center rounded-xl bg-kids-secondary px-6 text-sm font-bold text-kids-text transition hover:brightness-95"
          >
            Quay lại danh sách chủ đề
          </RouterLink>
        </div>
      </section>
    </main>
    <Footer />
  </div>
</template>
