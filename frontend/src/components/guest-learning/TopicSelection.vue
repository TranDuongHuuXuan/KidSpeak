<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { fetchGuestTopics } from '../../services/guestLearningService'
import { getGuestLessonProgress, getGuestPracticedCount } from '../../services/guestProgress'
import GuestSignupCta from './GuestSignupCta.vue'
import TopicCard from './TopicCard.vue'

const topics = ref([])
const quota = ref(null)
const loading = ref(true)
const errorMessage = ref('')
const practicedCount = ref(getGuestPracticedCount())

const freeTopics = computed(() => topics.value.filter((topic) => topic.free))
const lockedCount = computed(() => topics.value.length - freeTopics.value.length)
const progressOf = (topic) => getGuestLessonProgress(topic.id)

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await fetchGuestTopics()
    topics.value = data.topics
    quota.value = data.quota
  } catch (error) {
    console.error('Không thể tải chủ đề học thử.', error)
    errorMessage.value = 'Chưa tải được danh sách chủ đề. Bạn thử lại nhé!'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="bg-kids-bg px-5 py-12 sm:px-8 sm:py-16 lg:py-20">
    <div class="mx-auto max-w-screen-2xl">
      <div class="mx-auto max-w-3xl text-center">
        <p class="inline-flex rounded-full bg-kids-secondary/15 px-4 py-2 text-xs font-extrabold tracking-[0.12em] text-kids-text sm:text-sm">
          GÓC HỌC THỬ KIDSPEAK
        </p>
        <h1 class="mt-5 text-4xl font-extrabold leading-tight text-kids-text sm:text-5xl">
          Cùng bé khám phá thế giới phát âm!
        </h1>
        <p class="mt-5 text-base leading-7 text-kids-text/70 sm:text-lg">
          Nghe giọng đọc mẫu, đánh vần từng tiếng rồi ghi âm để máy chấm điểm âm đầu, vần và thanh điệu.
        </p>
        <div class="mt-5 flex flex-wrap items-center justify-center gap-2 text-sm font-semibold text-kids-text">
          <span class="inline-flex items-center gap-2 rounded-full border border-feedback-success/20 bg-feedback-success/10 px-4 py-2">
            ✅ Học thử miễn phí, không cần đăng nhập
          </span>
          <span v-if="quota" class="inline-flex items-center gap-2 rounded-full border border-kids-secondary/30 bg-white px-4 py-2">
            🎤 Còn {{ quota.remaining }}/{{ quota.limit }} lượt chấm hôm nay
          </span>
        </div>
      </div>

      <RouterLink
        :to="{ name: 'GuestListenChoose' }"
        class="mx-auto mt-8 flex max-w-4xl items-center gap-4 rounded-3xl border-2 border-kids-primary/60 bg-kids-primary/15 p-4 transition hover:-translate-y-0.5 hover:shadow-md sm:p-5"
      >
        <span class="text-4xl" aria-hidden="true">🎧</span>
        <span class="flex-1">
          <span class="block text-lg font-extrabold text-kids-text">Trò chơi: Nghe và chọn</span>
          <span class="mt-1 block text-sm leading-6 text-kids-text/75">Nghe một từ rồi chọn hình đúng giữa hai từ dễ nhầm: n/l, s/x, tr/ch, hỏi/ngã.</span>
        </span>
        <span class="hidden rounded-xl bg-kids-cta px-4 py-2 text-sm font-extrabold text-kids-text sm:inline-flex">Chơi ngay</span>
      </RouterLink>

      <GuestSignupCta
        v-if="practicedCount"
        class="mx-auto mt-8 max-w-4xl"
        compact
        :title="`Bé đã luyện ${practicedCount} từ rồi!`"
        message="Đăng ký miễn phí để lưu kết quả này vào tài khoản và mở khóa toàn bộ chủ đề."
      />

      <div v-if="loading" class="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4" aria-busy="true">
        <div v-for="n in 4" :key="n" class="h-80 animate-pulse rounded-3xl bg-white/70"></div>
      </div>
      <div v-else-if="errorMessage" class="mt-10 rounded-3xl border border-kids-text/10 bg-white p-10 text-center">
        <p class="font-semibold text-kids-text">{{ errorMessage }}</p>
        <button type="button" class="mt-4 rounded-xl bg-kids-secondary px-5 py-2.5 text-sm font-bold text-kids-text" @click="load">Thử lại</button>
      </div>
      <template v-else-if="topics.length">
        <div class="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
          <TopicCard
            v-for="(topic, index) in topics"
            :key="topic.id"
            :topic="topic"
            :index="index"
            :progress="progressOf(topic)"
          />
        </div>
        <GuestSignupCta
          v-if="lockedCount"
          class="mt-8"
          :title="`Còn ${lockedCount} chủ đề đang chờ bé khám phá`"
          message="Học sinh KidSpeak được luyện toàn bộ chủ đề, chấm điểm không giới hạn, theo dõi tiến độ và có lộ trình học riêng."
        />
      </template>
      <div v-else class="mt-10 rounded-3xl border border-kids-text/10 bg-white p-10 text-center">
        <p class="font-semibold text-kids-text">Chủ đề đang được chuẩn bị. Bạn hãy quay lại sau nhé.</p>
      </div>

      <div class="mt-10 text-center">
        <RouterLink to="/" class="text-sm font-semibold text-kids-text/70 underline decoration-kids-secondary underline-offset-4 hover:text-kids-text">
          Quay về trang chủ
        </RouterLink>
      </div>
    </div>
  </section>
</template>
