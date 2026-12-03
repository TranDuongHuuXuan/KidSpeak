<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import { getStudentLearningPath, getStudentPathTopic } from '../../services/studentTopicService'
import { levelLabel, topicState } from '../../utils/learningPath'

// Bản đồ một lộ trình: chủ đề chính nối thành con đường (mở lần lượt), chủ đề thêm dạng lưới (luôn mở).
const route = useRoute()
const router = useRouter()
const pathId = computed(() => Number(route.params.pathId))

const path = ref(null)
const loading = ref(true)
const errorMessage = ref('')
const errorStatus = ref(null)

const openedTopic = ref(null)
const topicLoading = ref(false)
const topicError = ref('')

const mainTopics = computed(() => path.value?.main_topics || [])
const extraTopics = computed(() => path.value?.extra_topics || [])
const completedCount = computed(() => mainTopics.value.filter((t) => t.status === 'COMPLETED').length)
const subtitle = computed(() => {
  if (!path.value) return ''
  return path.value.path_type === 'STANDARD' ? `Lộ trình cấp ${levelLabel(path.value.level)}` : 'Lộ trình riêng cho con'
})

async function load() {
  loading.value = true
  errorMessage.value = ''
  errorStatus.value = null
  try {
    path.value = await getStudentLearningPath(pathId.value)
    const topicId = Number(route.query.topic)
    if (topicId) {
      const topic = [...mainTopics.value, ...extraTopics.value].find((t) => t.topic_id === topicId)
      if (topic) openTopic(topic)
    }
  } catch (error) {
    path.value = null
    errorStatus.value = error?.status ?? null
    errorMessage.value = error?.message || 'Chưa tải được lộ trình. Con thử lại nhé!'
  } finally {
    loading.value = false
  }
}

async function openTopic(topic) {
  if (topic.status === 'LOCKED') {
    openedTopic.value = { locked: true, lesson_title: topic.lesson_title }
    return
  }
  openedTopic.value = { lesson_title: topic.lesson_title, vocabularies: [] }
  topicError.value = ''
  topicLoading.value = true
  router.replace({ query: { ...route.query, topic: topic.topic_id } })
  try {
    openedTopic.value = await getStudentPathTopic(pathId.value, topic.topic_id)
  } catch (error) {
    // Backend vẫn chặn (403) dù giao diện đã cho mở, ví dụ khi dữ liệu vừa đổi → tải lại bản đồ.
    topicError.value = error?.message || 'Chưa mở được chủ đề này.'
    if (error?.status === 403) load()
  } finally {
    topicLoading.value = false
  }
}

function closeTopic() {
  openedTopic.value = null
  router.replace({ query: { ...route.query, topic: undefined } })
}

watch(pathId, load, { immediate: true })
</script>

<template>
  <section class="mx-auto max-w-[1100px] space-y-6 p-4 sm:p-6 xl:p-8">
    <RouterLink :to="{ name: 'StudentTopics' }" class="inline-flex items-center gap-1.5 text-sm font-bold text-slate-500 hover:text-kids-cta"><AdminIcon name="back" :size="16" />Về trang chủ đề</RouterLink>

    <div v-if="loading" class="space-y-4">
      <div class="h-32 animate-pulse rounded-[26px] bg-white shadow-sm"></div>
      <div v-for="i in 4" :key="i" class="h-20 animate-pulse rounded-2xl bg-white shadow-sm"></div>
    </div>

    <div v-else-if="errorMessage" class="rounded-[26px] border border-amber-100 bg-white p-8 text-center shadow-sm" role="alert">
      <p class="text-5xl" aria-hidden="true">{{ errorStatus === 403 ? '🔒' : '🧭' }}</p>
      <p class="mt-3 font-extrabold text-kids-text">{{ errorMessage }}</p>
      <div class="mt-4 flex justify-center gap-2">
        <RouterLink :to="{ name: 'StudentTopics' }" class="rounded-xl bg-kids-primary px-4 py-2 text-sm font-extrabold text-kids-text">Về lộ trình của con</RouterLink>
        <button v-if="errorStatus !== 403 && errorStatus !== 404" type="button" class="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-bold text-slate-600" @click="load">Thử lại</button>
      </div>
    </div>

    <template v-else-if="path">
      <header class="relative isolate overflow-hidden rounded-[26px] bg-gradient-to-r from-amber-100 via-amber-50 to-sky-50 px-5 py-6 sm:px-8">
        <p class="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1.5 text-xs font-bold text-amber-800">🗺️ {{ subtitle }} · {{ path.expert_name }}</p>
        <h2 class="mt-3 text-2xl font-extrabold text-kids-text sm:text-3xl">{{ path.title }}</h2>
        <p v-if="path.description" class="mt-2 max-w-2xl text-sm leading-6 text-slate-600">{{ path.description }}</p>
        <p v-if="path.goal" class="mt-1 max-w-2xl text-xs text-slate-500">🎯 Mục tiêu: {{ path.goal }}</p>
        <div v-if="path.has_topics" class="mt-4 max-w-md">
          <div class="flex justify-between text-xs font-bold text-slate-600"><span>{{ completedCount }}/{{ mainTopics.length }} chủ đề</span><span>{{ Math.round(path.progress) }}%</span></div>
          <div class="mt-1.5 h-3 overflow-hidden rounded-full bg-white" role="progressbar" :aria-valuenow="Math.round(path.progress)" aria-valuemin="0" aria-valuemax="100" aria-label="Tiến độ lộ trình"><div class="h-full rounded-full bg-kids-secondary transition-all" :style="{ width: `${path.progress}%` }"></div></div>
        </div>
        <p v-if="path.status === 'COMPLETED'" class="mt-3 inline-flex rounded-full bg-emerald-100 px-3 py-1 text-xs font-extrabold text-emerald-700">🏆 Con đã hoàn thành lộ trình này!</p>
      </header>

      <!-- Bản đồ chủ đề chính -->
      <section aria-labelledby="map-heading">
        <h3 id="map-heading" class="text-lg font-extrabold text-kids-text">🗺️ Bản đồ chủ đề</h3>
        <div v-if="!path.has_topics" class="mt-3 rounded-2xl border border-dashed border-amber-200 bg-white p-8 text-center">
          <p class="text-4xl" aria-hidden="true">👩‍🏫</p>
          <p class="mt-2 font-extrabold text-kids-text">Cô đang chuẩn bị nội dung</p>
          <p class="mt-1 text-sm text-slate-500">Con quay lại sau nhé! Trong lúc chờ, con có thể học các chủ đề thêm bên dưới.</p>
        </div>
        <ol v-else class="relative mt-4 space-y-4 before:absolute before:bottom-6 before:left-7 before:top-6 before:border-l-4 before:border-dashed before:border-amber-200 sm:before:left-1/2 sm:before:-translate-x-1/2">
          <li v-for="(topic, index) in mainTopics" :key="topic.topic_id" class="relative flex sm:w-1/2" :class="index % 2 ? 'sm:ml-auto sm:pl-8' : 'sm:pr-8'">
            <button
              type="button"
              class="relative z-10 flex w-full items-center gap-3 rounded-2xl border-2 bg-white p-3 text-left shadow-sm transition"
              :class="[
                topic.topic_id === path.current_topic_id ? 'border-kids-cta ring-4 ring-orange-100' : 'border-transparent',
                topic.status === 'LOCKED' ? 'cursor-not-allowed opacity-60' : 'hover:-translate-y-0.5 hover:shadow-md',
              ]"
              :aria-label="`Chủ đề ${index + 1}: ${topic.lesson_title} — ${topicState(topic.status).text}`"
              @click="openTopic(topic)"
            >
              <span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-2xl" :class="topic.status === 'COMPLETED' ? 'bg-emerald-100' : topic.status === 'LOCKED' ? 'bg-slate-100' : 'bg-amber-100'" aria-hidden="true">{{ topicState(topic.status).icon }}</span>
              <span class="min-w-0 flex-1">
                <span class="block text-[11px] font-bold text-slate-400">Chặng {{ index + 1 }}</span>
                <span class="block truncate font-extrabold text-kids-text">{{ topic.lesson_title }}</span>
                <span class="block text-xs text-slate-500">{{ topic.status === 'LOCKED' ? 'Hoàn thành chặng trước để mở' : `${topic.completed_words}/${topic.total_words} từ · ${topicState(topic.status).text}` }}</span>
              </span>
              <span v-if="topic.topic_id === path.current_topic_id" class="shrink-0 rounded-full bg-kids-cta px-2.5 py-1 text-[10px] font-extrabold text-white">Con ở đây</span>
            </button>
          </li>
          <li class="relative flex justify-center pt-2" aria-hidden="true"><span class="z-10 rounded-full bg-white px-4 py-2 text-2xl shadow-sm">🏁</span></li>
        </ol>
      </section>

      <!-- Lưới chủ đề thêm -->
      <section v-if="extraTopics.length" aria-labelledby="extra-heading">
        <h3 id="extra-heading" class="text-lg font-extrabold text-kids-text">🌟 Chủ đề thêm</h3>
        <p class="mt-1 text-xs text-slate-500">Con học bất cứ lúc nào cũng được — không cần mở khóa!</p>
        <div class="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <button v-for="topic in extraTopics" :key="topic.topic_id" type="button" class="rounded-2xl border border-violet-100 bg-white p-4 text-left shadow-sm transition hover:-translate-y-0.5 hover:shadow-md" @click="openTopic(topic)">
            <span class="flex items-center justify-between"><span class="text-2xl" aria-hidden="true">{{ topic.status === 'COMPLETED' ? '✅' : '🌟' }}</span><span class="text-[11px] font-bold text-violet-600">{{ topic.completed_words }}/{{ topic.total_words }} từ</span></span>
            <span class="mt-2 block truncate font-extrabold text-kids-text">{{ topic.lesson_title }}</span>
          </button>
        </div>
      </section>
    </template>

    <!-- Chi tiết chủ đề -->
    <div v-if="openedTopic" class="fixed inset-0 z-[60] flex items-end justify-center bg-slate-950/45 p-0 sm:items-center sm:p-4" @click.self="closeTopic">
      <section role="dialog" aria-modal="true" aria-labelledby="topic-title" class="max-h-[85dvh] w-full max-w-lg overflow-y-auto rounded-t-[26px] bg-white p-6 shadow-2xl sm:rounded-[26px]">
        <div class="flex items-start justify-between gap-3">
          <h3 id="topic-title" class="text-xl font-extrabold text-kids-text">{{ openedTopic.lesson_title }}</h3>
          <button type="button" class="rounded-lg p-2 text-slate-400 hover:bg-slate-100" aria-label="Đóng" @click="closeTopic"><AdminIcon name="close" /></button>
        </div>
        <div v-if="openedTopic.locked" class="mt-4 rounded-2xl bg-slate-50 p-6 text-center">
          <p class="text-4xl" aria-hidden="true">🔒</p>
          <p class="mt-2 font-bold text-kids-text">Chủ đề này chưa mở</p>
          <p class="mt-1 text-sm text-slate-500">Con hoàn thành chặng trước để mở khóa nhé!</p>
        </div>
        <p v-else-if="topicError" class="mt-4 rounded-xl bg-rose-50 p-4 text-sm text-rose-700" role="alert">{{ topicError }}</p>
        <div v-else-if="topicLoading" class="mt-4 space-y-2"><div v-for="i in 4" :key="i" class="h-10 animate-pulse rounded-xl bg-slate-100"></div></div>
        <template v-else>
          <p class="mt-1 text-sm text-slate-500">{{ openedTopic.completed_words }}/{{ openedTopic.total_words }} từ đạt<template v-if="openedTopic.avg_score != null"> · điểm TB {{ Math.round(openedTopic.avg_score) }}</template></p>
          <p v-if="openedTopic.lesson_description" class="mt-2 text-sm text-slate-600">{{ openedTopic.lesson_description }}</p>
          <ul class="mt-4 grid grid-cols-2 gap-2">
            <li v-for="word in openedTopic.vocabularies" :key="word.id" class="rounded-xl bg-amber-50 px-3 py-2.5 text-center">
              <span class="block font-extrabold text-kids-text">{{ word.word }}</span>
              <span v-if="word.pronunciation" class="block text-[11px] text-slate-500">{{ word.pronunciation }}</span>
            </li>
          </ul>
          <p v-if="!openedTopic.vocabularies?.length" class="mt-4 text-center text-sm text-slate-400">Chủ đề chưa có từ vựng.</p>
          <p class="mt-5 rounded-xl bg-sky-50 p-3 text-xs leading-5 text-sky-800">🎤 Luyện phát âm theo lộ trình sẽ được mở khi hệ thống chấm điểm được kết nối. Con có thể đọc to từng từ cùng bố mẹ nhé!</p>
        </template>
      </section>
    </div>
  </section>
</template>
