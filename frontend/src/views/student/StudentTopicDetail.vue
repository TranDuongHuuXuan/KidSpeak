<script setup>
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import StudentVocabularyCard from '../../components/student/StudentVocabularyCard.vue'
import PracticeAttachments from '../../components/pronunciation/PracticeAttachments.vue'
import { fetchLessonResources, topicResources, wordResources } from '../../services/studentLessonResourceService'
import { toggleTopicFlag } from '../../services/studentProgressService'
import { getStudentTopicBySlug } from '../../services/studentTopicService'

const route = useRoute()
const router = useRouter()
const topic = ref(null)
const loading = ref(true)
const errorMessage = ref('')
const updateError = ref('')
// Tài liệu đính kèm: của chủ đề / bài học hiện thành mục riêng, của từ vựng hiện trong thẻ từ đó.
const resources = ref([])
const resourcesLoading = ref(false)
const resourcesError = ref('')
const topicAttachments = computed(() => topicResources(resources.value))
// Tính một lần cho mỗi từ (mảng giữ nguyên giữa các lần vẽ lại → trình phát đang mở không bị đóng).
const wordAttachments = computed(() => Object.fromEntries(
  (topic.value?.words || []).map((word) => [word.id, wordResources(resources.value, word.id)]),
))
const topicProgress = computed(() => topic.value?.progress || null)
// Từ tiếp theo: từ đầu tiên chưa hoàn thành; xong hết thì ôn lại từ đầu.
const nextWord = computed(() => topic.value?.words.find((word) => !word.completed) || topic.value?.words[0] || null)

async function loadTopic() {
  loading.value = true
  errorMessage.value = ''
  try {
    topic.value = await getStudentTopicBySlug(route.params.topicSlug)
    if (!topic.value) errorMessage.value = 'Không tìm thấy chủ đề hoặc chủ đề chưa được mở.'
    else loadResources()
  } catch (error) {
    console.error('Không thể tải chi tiết chủ đề.', error)
    errorMessage.value = 'Chưa tải được chủ đề. Con thử lại nhé!'
  } finally {
    loading.value = false
  }
}

async function loadResources() {
  const lessonId = topic.value?.slug
  if (!lessonId) return
  resourcesLoading.value = true
  resourcesError.value = ''
  try {
    const items = await fetchLessonResources(lessonId)
    if (topic.value?.slug === lessonId) resources.value = items
  } catch (error) {
    console.error('Không thể tải tài liệu đính kèm.', error)
    resources.value = []
    resourcesError.value = 'Chưa tải được tài liệu đính kèm.'
  } finally {
    resourcesLoading.value = false
  }
}

function startLearning(word = nextWord.value) {
  if (!topic.value || !word) return
  router.push({ name: 'StudentPronunciationPractice', params: { topicSlug: topic.value.slug, wordId: word.id } })
}

function updateFlag(flag) {
  if (!topic.value) return
  try {
    toggleTopicFlag(topic.value.slug, flag)
    topic.value = { ...topic.value, [flag === 'favorites' ? 'isFavorite' : 'isStarred']: !topic.value[flag === 'favorites' ? 'isFavorite' : 'isStarred'] }
  } catch (error) {
    console.error('Không thể cập nhật lựa chọn chủ đề.', error)
    updateError.value = 'Chưa cập nhật được lựa chọn chủ đề.'
  }
}

watch(() => route.params.topicSlug, loadTopic, { immediate: true })
</script>

<template>
  <section class="mx-auto max-w-[1200px] space-y-6 p-4 sm:p-6 xl:p-8">
    <div class="flex items-center gap-2 text-xs font-semibold text-slate-400">
      <RouterLink :to="{ name: 'StudentTopics' }" class="hover:text-sky-700">Chủ đề học tập</RouterLink>
      <AdminIcon name="arrow" :size="13" />
      <span class="truncate text-slate-600">{{ topic?.title || 'Chi tiết chủ đề' }}</span>
    </div>

    <div v-if="loading" class="h-72 animate-pulse rounded-3xl bg-white shadow-sm" role="status">Đang tải chủ đề...</div>
    <div v-else-if="errorMessage" class="rounded-3xl border border-rose-100 bg-white p-8 text-center shadow-sm" role="alert">
      <p class="text-lg font-extrabold text-kids-text">Chưa mở được chủ đề</p><p class="mt-2 text-sm text-slate-500">{{ errorMessage }}</p>
      <RouterLink :to="{ name: 'StudentTopics' }" class="mt-5 inline-flex rounded-xl bg-kids-primary px-4 py-2.5 text-sm font-bold text-kids-text">Quay lại danh sách</RouterLink>
    </div>

    <template v-else-if="topic && topicProgress">
      <article class="overflow-hidden rounded-3xl border border-amber-100 bg-white shadow-sm">
        <div class="grid md:grid-cols-[minmax(240px,0.8fr)_minmax(0,1.2fr)]">
          <div class="min-h-56 bg-kids-bg md:min-h-full"><img v-if="topic.image" :src="topic.image" :alt="topic.imageAlt" class="h-full max-h-80 w-full object-cover md:max-h-full" /><div v-else class="flex h-full min-h-56 items-center justify-center text-amber-300"><AdminIcon name="image" :size="48" /></div></div>
          <div class="p-5 sm:p-7 lg:p-9">
            <div class="flex flex-wrap gap-2"><span class="rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">{{ topic.level }}</span><span v-if="topic.categoryName" class="rounded-full bg-sky-50 px-3 py-1 text-xs font-bold text-sky-700">{{ topic.categoryName }}</span><span v-if="topic.creatorName" class="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-600">Giáo viên: {{ topic.creatorName }}</span></div>
            <h2 class="mt-4 text-2xl font-extrabold text-kids-text sm:text-3xl">{{ topic.title }}</h2>
            <p v-if="topic.description" class="mt-3 text-sm leading-6 text-slate-600">{{ topic.description }}</p>
            <div class="mt-5 flex flex-wrap gap-x-5 gap-y-2 text-xs font-semibold text-slate-500"><span>{{ topic.wordCount }} từ vựng</span><span>{{ topic.progress.completed }} từ đã học</span><span>{{ topic.progress.progress }}% tiến độ</span><span v-if="topic.progress.averageScore !== null">Điểm TB {{ Math.round(topic.progress.averageScore) }}/100</span></div>
            <div class="mt-3 h-2.5 overflow-hidden rounded-full bg-slate-100" role="progressbar" :aria-valuenow="topic.progress.progress" aria-valuemin="0" aria-valuemax="100" :aria-label="`Tiến độ ${topic.title}`"><div class="h-full rounded-full bg-gradient-to-r from-kids-primary to-kids-cta" :style="{ width: `${topic.progress.progress}%` }"></div></div>
            <p v-if="updateError" class="mt-3 text-xs text-rose-600" role="alert">{{ updateError }}</p>
            <div class="mt-5 flex flex-wrap gap-2">
              <button type="button" class="inline-flex min-h-11 items-center gap-2 rounded-xl bg-kids-cta px-4 text-sm font-extrabold text-white transition hover:bg-orange-600 disabled:opacity-50" :disabled="!nextWord" @click="startLearning()"><AdminIcon name="play" :size="16" />{{ topic.progress.status === 'not-started' ? 'Bắt đầu học' : topic.progress.status === 'completed' ? 'Ôn tập chủ đề' : 'Tiếp tục học' }}</button>
              <button type="button" class="inline-flex min-h-11 items-center gap-2 rounded-xl border px-3 text-xs font-bold transition" :class="topic.isFavorite ? 'border-rose-200 bg-rose-50 text-rose-700' : 'border-slate-200 text-slate-600 hover:bg-rose-50'" :aria-pressed="topic.isFavorite" @click="updateFlag('favorites')"><AdminIcon name="heart" :size="16" />{{ topic.isFavorite ? 'Đã yêu thích' : 'Yêu thích' }}</button>
              <button type="button" class="inline-flex min-h-11 items-center gap-2 rounded-xl border px-3 text-xs font-bold transition" :class="topic.isStarred ? 'border-amber-200 bg-amber-50 text-amber-800' : 'border-slate-200 text-slate-600 hover:bg-amber-50'" :aria-pressed="topic.isStarred" @click="updateFlag('starred')"><AdminIcon name="star" :size="16" />{{ topic.isStarred ? 'Đã ưu tiên' : 'Đánh dấu sao' }}</button>
            </div>
          </div>
        </div>
      </article>

      <PracticeAttachments
        :items="topicAttachments"
        eyebrow="Giáo viên gửi kèm"
        title="Tài liệu đính kèm của chủ đề"
        empty-text="Giáo viên chưa đính kèm tài liệu nào cho chủ đề này."
        :loading="resourcesLoading"
        :error="resourcesError"
        @retry="loadResources"
      />

      <section aria-labelledby="vocabulary-heading">
        <div class="mb-4 flex flex-wrap items-end justify-between gap-3"><div><p class="text-xs font-bold uppercase tracking-wider text-sky-700">Học từng từ một</p><h3 id="vocabulary-heading" class="mt-1 text-xl font-extrabold text-kids-text">Từ vựng trong chủ đề</h3></div><span class="text-xs text-slate-400">{{ topic.words.length }} từ</span></div>
        <div v-if="topic.words.length" class="space-y-3">
          <StudentVocabularyCard v-for="(word, index) in topic.words" :key="word.id" :word="word" :number="index + 1" :completed="word.completed" :score="word.lastScore" :attachments="wordAttachments[word.id]" @practice="startLearning" />
        </div>
        <div v-else class="rounded-2xl border border-dashed border-amber-200 bg-white p-8 text-center text-sm text-slate-500">Chủ đề chưa có từ vựng. Con quay lại sau nhé!</div>
      </section>
    </template>
  </section>
</template>
