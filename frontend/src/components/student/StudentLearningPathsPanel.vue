<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import AdminIcon from '../admin/AdminIcon.vue'
import LevelUpCelebration from './LevelUpCelebration.vue'
import { getStudentLearningPaths } from '../../services/studentTopicService'
import { authStore } from '../../stores/authStore'
import { detectNewlyOpenedLevels, levelLabel, levelState } from '../../utils/learningPath'

// Phần "Lộ trình học tập" của trang Chủ đề: thẻ Học tiếp nào, tab theo giảng viên,
// thanh cấp độ (✅ ▶️ 🔒 ⏭️) và lộ trình riêng. Dữ liệu: GET /student/learning-paths.
const route = useRoute()
const overview = ref(null)
const loading = ref(true)
const errorMessage = ref('')
const activeExpertId = ref(null)
const celebrate = ref([])

const experts = computed(() => overview.value?.experts || [])
const activeExpert = computed(() => experts.value.find((e) => e.expert_id === activeExpertId.value) || experts.value[0] || null)
const continueCard = computed(() => overview.value?.continue_learning || null)

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    overview.value = await getStudentLearningPaths()
    // ?expert=<id> (ví dụ từ màn Đăng ký giáo viên → "Vào học ngay") chọn sẵn tab giảng viên đó.
    const requested = Number(route.query.expert)
    if (experts.value.some((e) => e.expert_id === requested)) activeExpertId.value = requested
    else if (!experts.value.some((e) => e.expert_id === activeExpertId.value)) activeExpertId.value = experts.value[0]?.expert_id ?? null
    celebrate.value = detectNewlyOpenedLevels(overview.value, authStore.user?.id)
  } catch (error) {
    errorMessage.value = error?.message || 'Chưa tải được lộ trình. Con thử lại nhé!'
  } finally {
    loading.value = false
  }
}

function pathLink(pathId, topicId) {
  return { name: 'StudentPathDetail', params: { pathId }, query: topicId ? { topic: topicId } : {} }
}

onMounted(load)
</script>

<template>
  <section aria-labelledby="learning-paths-heading" class="space-y-5">
    <div>
      <p class="text-xs font-bold uppercase tracking-wider text-kids-cta">Bước nhỏ, tiến bộ lớn</p>
      <h3 id="learning-paths-heading" class="mt-1 text-xl font-extrabold text-kids-text">🎯 Lộ trình học tập dành cho con</h3>
    </div>

    <div v-if="loading" class="space-y-4">
      <div class="h-32 animate-pulse rounded-2xl bg-white shadow-sm"></div>
      <div class="h-40 animate-pulse rounded-2xl bg-white shadow-sm"></div>
    </div>

    <div v-else-if="errorMessage" class="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm text-rose-700" role="alert">
      <span>{{ errorMessage }}</span><button type="button" class="font-bold underline" @click="load">Thử lại</button>
    </div>

    <div v-else-if="!experts.length" class="rounded-2xl border border-dashed border-amber-200 bg-white p-6 text-center text-sm text-slate-500">
      Con chưa có giảng viên phụ trách. Khi được phân công, lộ trình học sẽ xuất hiện ở đây nhé!
    </div>

    <template v-else>
      <!-- Học tiếp nào -->
      <RouterLink
        v-if="continueCard"
        :to="pathLink(continueCard.path_id, continueCard.topic_id)"
        class="group flex flex-col gap-4 rounded-[24px] bg-gradient-to-r from-sky-400 to-sky-500 p-5 text-white shadow-md transition hover:-translate-y-0.5 hover:shadow-lg sm:flex-row sm:items-center sm:p-6"
      >
        <span class="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white/20 text-4xl" aria-hidden="true">🚀</span>
        <div class="min-w-0 flex-1">
          <p class="text-xs font-bold uppercase tracking-wider text-white/80">Học tiếp nào</p>
          <h4 class="mt-1 truncate text-xl font-extrabold">{{ continueCard.lesson_title }}</h4>
          <p class="mt-1 truncate text-xs text-white/85">
            {{ continueCard.path_title }}<template v-if="experts.length > 1"> · {{ continueCard.expert_name }}</template>
            · {{ continueCard.completed_words }}/{{ continueCard.total_words }} từ
          </p>
          <div class="mt-2 h-2 overflow-hidden rounded-full bg-white/25"><div class="h-full rounded-full bg-white" :style="{ width: `${continueCard.progress}%` }"></div></div>
        </div>
        <span class="inline-flex shrink-0 items-center justify-center gap-1 rounded-2xl bg-kids-primary px-5 py-3 text-sm font-extrabold text-kids-text transition group-hover:bg-amber-300">Học ngay <AdminIcon name="arrow" :size="16" /></span>
      </RouterLink>

      <!-- Tab theo giảng viên -->
      <div v-if="experts.length > 1" role="tablist" aria-label="Giảng viên" class="flex gap-2 overflow-x-auto pb-1">
        <button
          v-for="expert in experts"
          :key="expert.expert_id"
          type="button"
          role="tab"
          :aria-selected="activeExpert?.expert_id === expert.expert_id"
          class="whitespace-nowrap rounded-full border px-4 py-2 text-sm font-bold transition"
          :class="activeExpert?.expert_id === expert.expert_id ? 'border-kids-cta bg-orange-50 text-kids-cta' : 'border-slate-200 bg-white text-slate-500 hover:bg-slate-50'"
          @click="activeExpertId = expert.expert_id"
        >👩‍🏫 {{ expert.expert_name }}</button>
      </div>

      <article v-if="activeExpert" class="space-y-5 rounded-2xl border border-amber-100 bg-white p-5 shadow-sm">
        <p v-if="experts.length === 1" class="text-xs font-semibold text-slate-500">👩‍🏫 Giảng viên: {{ activeExpert.expert_name }}</p>

        <div v-if="!activeExpert.level_assigned" class="rounded-2xl bg-amber-50 p-5 text-center">
          <p class="text-3xl" aria-hidden="true">🧩</p>
          <p class="mt-2 font-extrabold text-kids-text">Giảng viên đang chọn cấp độ phù hợp cho con</p>
          <p class="mt-1 text-xs text-slate-500">Con quay lại sau một chút nhé!</p>
        </div>

        <template v-else>
          <!-- Thanh cấp độ -->
          <ol class="grid grid-cols-3 gap-2 sm:gap-3" aria-label="Cấp độ">
            <li v-for="(level, index) in activeExpert.levels" :key="level.level" class="relative">
              <component
                :is="level.status === 'LOCKED' || !level.path_id ? 'div' : 'RouterLink'"
                :to="level.status === 'LOCKED' ? undefined : pathLink(level.path_id)"
                class="flex h-full flex-col items-center rounded-2xl border-2 p-3 text-center transition"
                :class="[
                  level.level === activeExpert.current_level ? 'border-kids-cta bg-orange-50' : 'border-slate-100 bg-slate-50',
                  level.status === 'LOCKED' ? 'opacity-60' : 'hover:border-kids-primary',
                ]"
                :aria-label="`Cấp ${levelLabel(level.level)}: ${levelState(level.status).text}`"
              >
                <span class="text-2xl" aria-hidden="true">{{ levelState(level.status).icon }}</span>
                <span class="mt-1 text-sm font-extrabold text-kids-text">{{ levelLabel(level.level) }}</span>
                <span class="text-[11px] font-semibold text-slate-500">{{ levelState(level.status).text }}</span>
                <span v-if="['IN_PROGRESS', 'NOT_STARTED'].includes(level.status)" class="mt-1 text-[11px] font-bold text-kids-cta">{{ Math.round(level.progress) }}%</span>
              </component>
              <span v-if="index < activeExpert.levels.length - 1" class="absolute -right-2 top-1/2 hidden -translate-y-1/2 text-slate-300 sm:block" aria-hidden="true">›</span>
            </li>
          </ol>

          <!-- Lộ trình cấp hiện tại -->
          <div v-if="activeExpert.current_path" class="rounded-2xl border border-sky-100 bg-sky-50/60 p-4">
            <div class="flex flex-wrap items-start justify-between gap-3">
              <div class="min-w-0">
                <p class="text-[11px] font-bold uppercase tracking-wide text-sky-700">Cấp {{ levelLabel(activeExpert.current_path.level) }}</p>
                <h4 class="mt-0.5 font-extrabold text-kids-text">{{ activeExpert.current_path.title }}</h4>
              </div>
              <RouterLink :to="pathLink(activeExpert.current_path.path_id)" class="rounded-xl bg-kids-primary px-4 py-2 text-xs font-extrabold text-kids-text transition hover:bg-amber-400">Xem bản đồ</RouterLink>
            </div>
            <template v-if="activeExpert.current_path.has_topics">
              <div class="mt-3 flex justify-between text-xs text-slate-500"><span>{{ activeExpert.current_path.completed_topics }}/{{ activeExpert.current_path.total_topics }} chủ đề</span><span>{{ Math.round(activeExpert.current_path.progress) }}%</span></div>
              <div class="mt-1.5 h-2.5 overflow-hidden rounded-full bg-white" role="progressbar" :aria-valuenow="Math.round(activeExpert.current_path.progress)" aria-valuemin="0" aria-valuemax="100" :aria-label="`Tiến độ ${activeExpert.current_path.title}`"><div class="h-full rounded-full bg-kids-secondary" :style="{ width: `${activeExpert.current_path.progress}%` }"></div></div>
            </template>
            <p v-else class="mt-3 rounded-xl bg-white p-3 text-center text-sm font-semibold text-slate-500">👩‍🏫 Cô đang chuẩn bị nội dung. Con quay lại sau nhé!</p>
          </div>
          <p v-else class="rounded-2xl bg-emerald-50 p-4 text-center text-sm font-bold text-emerald-700">🏆 Con đã hoàn thành tất cả các cấp. Tuyệt vời!</p>
        </template>

        <!-- Lộ trình riêng -->
        <div v-if="activeExpert.personal_paths.length">
          <h4 class="text-sm font-extrabold text-kids-text">💝 Lộ trình riêng cho con</h4>
          <div class="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            <RouterLink v-for="path in activeExpert.personal_paths" :key="path.path_id" :to="pathLink(path.path_id)" class="rounded-2xl border border-violet-100 bg-violet-50/50 p-4 transition hover:-translate-y-0.5 hover:shadow-md">
              <div class="flex items-center justify-between gap-2">
                <h5 class="truncate font-extrabold text-kids-text">{{ path.title }}</h5>
                <span v-if="path.status === 'COMPLETED'" aria-label="Đã hoàn thành">✅</span>
              </div>
              <p class="mt-1 text-xs text-slate-500">{{ path.completed_topics }}/{{ path.total_topics }} chủ đề</p>
              <div class="mt-2 h-2 overflow-hidden rounded-full bg-white"><div class="h-full rounded-full bg-violet-400" :style="{ width: `${path.progress}%` }"></div></div>
            </RouterLink>
          </div>
        </div>
      </article>
    </template>

    <LevelUpCelebration v-if="celebrate.length" :levels="celebrate" @close="celebrate = []" />
  </section>
</template>
