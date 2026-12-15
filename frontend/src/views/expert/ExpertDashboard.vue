<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import { useChatStore } from '../../stores/chatStore'
import { initialsOf, useCurrentAccount } from '../../composable/useCurrentAccount'
import { expertStudentService } from '../../services/expertStudentService'
import { expertLearningPathService } from '../../services/expertLearningPathService'
import { expertDashboardService } from '../../services/expertDashboardService'
import { notificationService } from '../../services/notificationService'
import FeatureGate from '../../components/common/FeatureGate.vue'
import { featureStateOf, isFeatureActive } from '../../composable/useFeatureState'
import { systemStatusStore } from '../../stores/systemStatusStore'

const router = useRouter()
const chatStore = useChatStore()
const { name: accountName } = useCurrentAccount()
const recentStudents = ref([])
const overview = ref(null)
const activities = ref([])
const studentTotal = ref(null)
const paths = ref([])

onMounted(async () => {
  await systemStatusStore.load()
  // Lộ trình đang bảo trì / tắt → API bị chặn, không gọi.
  const [studentsResult, pathsResult, overviewResult, notificationsResult] = await Promise.allSettled([
    expertStudentService.list({ skip: 0, limit: 5 }),
    isFeatureActive('expert.learning_paths') ? expertLearningPathService.list() : Promise.resolve([]),
    isFeatureActive('expert.content') ? expertDashboardService.overview() : Promise.resolve(null),
    notificationService.list(),
  ])
  if (studentsResult.status === 'fulfilled') {
    recentStudents.value = studentsResult.value?.data || []
    studentTotal.value = studentsResult.value?.pagination?.total ?? recentStudents.value.length
  }
  if (pathsResult.status === 'fulfilled') paths.value = pathsResult.value || []
  if (overviewResult.status === 'fulfilled') overview.value = overviewResult.value
  if (notificationsResult.status === 'fulfilled') activities.value = (notificationsResult.value || []).slice(0, 5)
})

const recentCategories = computed(() => overview.value?.recent_categories || [])

function timeAgo(value) {
  if (!value) return ''
  const minutes = Math.floor((Date.now() - new Date(value).getTime()) / 60000)
  if (minutes < 1) return 'Vừa xong'
  if (minutes < 60) return `${minutes} phút trước`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} giờ trước`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days} ngày trước`
  return new Date(value).toLocaleDateString('vi-VN')
}

function openActivity(activity) {
  if (activity.url) router.push(activity.url)
}

const standardReady = computed(() => paths.value.filter((path) => path.path_type === 'STANDARD' && path.main_topic_count > 0).length)
const personalActive = computed(() => paths.value.filter((path) => path.path_type === 'PERSONAL' && path.status === 'ACTIVE').length)
// Mỗi ô số liệu / thao tác nhanh gắn với một chức năng: Tắt → ẩn, Bảo trì → hiện "Đang bảo trì".
const stats = computed(() => [
  { feature: 'expert.content', label: 'Chủ đề quản lý', value: overview.value?.category_count ?? '—', note: `${overview.value?.lesson_count ?? 0} bài học`, icon: 'lessons', iconClass: 'bg-violet-50 text-violet-600' },
  { feature: 'expert.content', label: 'Từ vựng', value: overview.value?.vocabulary_count ?? '—', note: `${overview.value?.approved_vocabulary_count ?? 0} từ đã duyệt`, icon: 'book', iconClass: 'bg-sky-50 text-sky-600' },
  { feature: 'expert.students', label: 'Học viên phụ trách', value: studentTotal.value ?? '—', note: 'Được phân công', icon: 'users', iconClass: 'bg-blue-50 text-blue-600' },
  { feature: 'expert.learning_paths', label: 'Lộ trình chuẩn có nội dung', value: `${standardReady.value}/3`, note: 'Cơ bản · Trung bình · Cao cấp', icon: 'route', iconClass: 'bg-emerald-50 text-emerald-600' },
  { feature: 'expert.learning_paths', label: 'Lộ trình riêng đang áp dụng', value: personalActive.value, note: 'Tối đa 3 lộ trình / học viên', icon: 'target', iconClass: 'bg-rose-50 text-rose-600' },
]
  .map((stat) => ({ ...stat, state: featureStateOf(stat.feature) }))
  .filter((stat) => stat.state !== 'off'))

const quickActions = computed(() => [
  { feature: 'expert.content', label: 'Tạo chủ đề mới', description: 'Soạn nội dung học tập', icon: 'plus', route: 'ExpertLessonCategories' },
  { feature: 'expert.content', label: 'Thêm từ vựng', description: 'Bổ sung từ mới vào chủ đề', icon: 'book', route: 'ExpertVocabulary' },
  { feature: 'expert.learning_paths', label: 'Xây dựng lộ trình', description: 'Sắp xếp các chủ đề học', icon: 'route', route: 'ExpertPaths' },
  { feature: 'expert.students', label: 'Xem tiến độ học viên', description: 'Theo dõi kết quả gần đây', icon: 'chart', route: 'ExpertProgress' },
]
  .map((action) => ({ ...action, state: featureStateOf(action.feature) }))
  .filter((action) => action.state !== 'off'))

function openRoute(action) {
  if (action.state !== 'active') return
  router.push({ name: action.route, query: action.query })
}
</script>

<template>
  <section class="space-y-6 p-4 sm:p-7 lg:p-8">
    <div class="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <p class="text-sm font-semibold text-blue-600">Không gian giảng viên</p>
        <h2 class="mt-1 text-2xl font-extrabold tracking-tight text-slate-800 sm:text-3xl">Chào {{ accountName }} 👋</h2>
        <p class="mt-2 text-sm leading-6 text-slate-500">Đây là tình hình học tập của các học viên bạn đang phụ trách.</p>
      </div>
    </div>

    <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      <article v-for="stat in stats" :key="stat.label" class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div class="flex items-start justify-between gap-3">
          <div><p class="text-sm font-medium text-slate-500">{{ stat.label }}</p><p v-if="stat.state === 'maintenance'" class="mt-3 text-base font-bold text-amber-700">🛠 Đang bảo trì</p><p v-else class="mt-3 text-3xl font-extrabold text-slate-800">{{ stat.value }}</p></div>
          <span class="flex h-11 w-11 items-center justify-center rounded-xl" :class="stat.iconClass"><AdminIcon :name="stat.icon" /></span>
        </div>
        <p class="mt-3 text-xs text-slate-400">{{ stat.note }}</p>
      </article>
    </div>

    <div class="grid gap-5 xl:grid-cols-[minmax(0,1.45fr)_minmax(280px,0.75fr)]">
      <FeatureGate feature="expert.students" title="Tiến độ học tập">
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div><h3 class="font-bold text-slate-800">Tiến độ học tập</h3><p class="mt-1 text-xs text-slate-400">Tỷ lệ hoàn thành trung bình theo tuần</p></div>
          <span class="rounded-lg bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700">6 tuần gần nhất</span>
        </div>
        <div class="mt-6 overflow-hidden">
          <svg viewBox="0 0 640 230" role="img" aria-label="Biểu đồ tiến độ học tập theo tuần" class="h-56 w-full overflow-visible">
            <defs><linearGradient id="expert-progress-area" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#2563eb" stop-opacity=".2" /><stop offset="100%" stop-color="#2563eb" stop-opacity="0" /></linearGradient></defs>
            <g stroke="#e2e8f0" stroke-dasharray="4 5"><path d="M40 25H620M40 75H620M40 125H620M40 175H620" /></g>
            <path d="M40 160 C85 149 105 145 155 139 S225 120 270 126 S335 91 385 105 S450 76 500 82 S565 42 620 38 V190 H40Z" fill="url(#expert-progress-area)" />
            <path d="M40 160 C85 149 105 145 155 139 S225 120 270 126 S335 91 385 105 S450 76 500 82 S565 42 620 38" fill="none" stroke="#2563eb" stroke-width="3" stroke-linecap="round" />
            <g fill="#fff" stroke="#2563eb" stroke-width="3"><circle cx="40" cy="160" r="4" /><circle cx="155" cy="139" r="4" /><circle cx="270" cy="126" r="4" /><circle cx="385" cy="105" r="4" /><circle cx="500" cy="82" r="4" /><circle cx="620" cy="38" r="4" /></g>
            <g fill="#94a3b8" font-size="11"><text x="34" y="215">Tuần 1</text><text x="147" y="215">Tuần 2</text><text x="262" y="215">Tuần 3</text><text x="376" y="215">Tuần 4</text><text x="487" y="215">Tuần 5</text><text x="592" y="215">Tuần 6</text></g>
          </svg>
        </div>
      </article>
      </FeatureGate>

      <FeatureGate feature="expert.students" title="Kết quả luyện tập">
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div class="flex items-start justify-between"><div><h3 class="font-bold text-slate-800">Kết quả luyện tập</h3><p class="mt-1 text-xs text-slate-400">Điểm trung bình học viên</p></div><AdminIcon name="chart" class="text-blue-600" /></div>
        <div class="mt-7 flex items-center justify-center">
          <div class="relative flex h-40 w-40 items-center justify-center rounded-full" :style="{ background: `conic-gradient(#2563eb 0% 78%, #e2e8f0 78% 100%)` }">
            <div class="flex h-32 w-32 flex-col items-center justify-center rounded-full bg-white"><span class="text-3xl font-extrabold text-slate-800">78%</span><span class="text-xs text-slate-400">điểm trung bình</span></div>
          </div>
        </div>
        <div class="mt-6 space-y-3">
          <div class="flex items-center justify-between text-sm"><span class="flex items-center gap-2 text-slate-500"><i class="h-2.5 w-2.5 rounded-full bg-blue-600"></i>Phát âm</span><strong class="text-slate-700">72 điểm</strong></div>
          <div class="flex items-center justify-between text-sm"><span class="flex items-center gap-2 text-slate-500"><i class="h-2.5 w-2.5 rounded-full bg-slate-200"></i>Từ vựng</span><strong class="text-slate-700">84 điểm</strong></div>
        </div>
      </article>
      </FeatureGate>
    </div>

    <div class="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(300px,0.8fr)]">
      <FeatureGate feature="expert.students" title="Học viên của bạn">
      <article class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
          <div><h3 class="font-bold text-slate-800">Học viên của bạn</h3><p class="mt-1 text-xs text-slate-400">Xếp cấp, quản lý lộ trình riêng và xem tiến độ</p></div>
          <RouterLink :to="{ name: 'ExpertStudents' }" class="text-xs font-semibold text-blue-600 hover:text-blue-700">Xem tất cả</RouterLink>
        </div>
        <div v-if="recentStudents.length" class="divide-y divide-slate-100">
          <div v-for="student in recentStudents" :key="student.id" class="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6">
            <div class="flex min-w-0 items-center gap-3"><span class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full bg-blue-100 text-xs font-bold text-blue-700"><img v-if="student.avatar_url" :src="student.avatar_url" alt="" class="h-full w-full object-cover" /><span v-else>{{ initialsOf(student.full_name) }}</span></span><div class="min-w-0"><p class="truncate text-sm font-semibold text-slate-700">{{ student.full_name }}</p><p class="mt-0.5 truncate text-xs text-slate-400">{{ student.email }}</p></div></div>
            <RouterLink :to="{ name: 'ExpertStudentProfile', params: { studentId: student.id } }" class="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:border-blue-200 hover:text-blue-700">Lộ trình & tiến độ</RouterLink>
          </div>
        </div>
        <div v-else class="px-6 py-10 text-center text-sm text-slate-500">Chưa có học viên được phân công.</div>
      </article>
      </FeatureGate>

      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div><h3 class="font-bold text-slate-800">Thao tác nhanh</h3><p class="mt-1 text-xs text-slate-400">Bắt đầu công việc thường dùng</p></div>
        <div class="mt-4 grid gap-2">
          <button
            v-for="action in quickActions"
            :key="action.label"
            type="button"
            class="flex items-center gap-3 rounded-xl border border-slate-100 p-3 text-left transition enabled:hover:border-blue-200 enabled:hover:bg-blue-50/50 disabled:cursor-not-allowed disabled:opacity-60"
            :disabled="action.state !== 'active'"
            :title="action.state === 'maintenance' ? 'Chức năng đang bảo trì' : undefined"
            @click="openRoute(action)"
          >
            <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-600"><AdminIcon :name="action.icon" :size="18" /></span>
            <span class="min-w-0 flex-1"><strong class="block text-sm text-slate-700">{{ action.label }}</strong><small class="mt-0.5 block text-xs text-slate-400">{{ action.description }}</small></span>
            <span v-if="action.state === 'maintenance'" class="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-700">Bảo trì</span>
            <AdminIcon v-else name="arrow" :size="16" class="text-slate-400" />
          </button>
        </div>
      </article>
    </div>

    <div class="grid gap-5 xl:grid-cols-2">
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div class="flex items-center justify-between gap-3"><div><h3 class="font-bold text-slate-800">Hoạt động gần đây</h3><p class="mt-1 text-xs text-slate-400">Cập nhật trong không gian giảng viên</p></div><AdminIcon name="clock" class="text-slate-400" /></div>
        <div v-if="activities.length" class="mt-5 space-y-4">
          <button v-for="activity in activities" :key="activity.id" type="button" class="flex w-full gap-3 text-left" :class="activity.url ? 'cursor-pointer' : 'cursor-default'" @click="openActivity(activity)">
            <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl" :class="activity.is_read ? 'bg-slate-100 text-slate-500' : 'bg-blue-50 text-blue-600'"><AdminIcon name="bell" :size="17" /></span>
            <span class="min-w-0 flex-1"><span class="block text-sm font-semibold text-slate-700">{{ activity.title }}</span><span class="mt-0.5 block truncate text-xs text-slate-400">{{ activity.content }}</span></span><span class="shrink-0 text-[11px] text-slate-400">{{ timeAgo(activity.created_at) }}</span>
          </button>
        </div>
        <p v-else class="mt-5 py-6 text-center text-sm text-slate-500">Chưa có hoạt động nào.</p>
      </article>
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <FeatureGate feature="expert.content" title="Chủ đề mới cập nhật">
        <div class="flex items-center justify-between gap-3"><div><h3 class="font-bold text-slate-800">Chủ đề mới cập nhật</h3><p class="mt-1 text-xs text-slate-400">Nội dung do bạn quản lý</p></div><RouterLink :to="{ name: 'ExpertLessonCategories' }" class="text-xs font-semibold text-blue-600">Quản lý</RouterLink></div>
        <div v-if="recentCategories.length" class="mt-4 space-y-3">
          <RouterLink v-for="topic in recentCategories" :key="topic.id" :to="{ name: 'ExpertLessons', query: { category_id: topic.id } }" class="flex items-center gap-3 rounded-xl bg-slate-50 p-3 hover:bg-blue-50/60">
            <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white text-blue-600"><AdminIcon name="lessons" :size="17" /></span>
            <span class="min-w-0 flex-1"><span class="block truncate text-sm font-semibold text-slate-700">{{ topic.name }}</span><span class="mt-0.5 block text-xs text-slate-400">{{ topic.lesson_count }} bài học · {{ topic.vocabulary_count }} từ vựng</span></span>
            <span class="shrink-0 text-[11px] text-slate-400">{{ timeAgo(topic.updated_at) }}</span>
          </RouterLink>
        </div>
        <p v-else class="mt-4 py-6 text-center text-sm text-slate-500">Chưa có chủ đề nào.</p>
        </FeatureGate>
        <RouterLink v-if="isFeatureActive('chat')" :to="{ name: 'ExpertMessages' }" class="mt-4 flex items-center justify-between rounded-xl border border-blue-100 bg-blue-50/70 px-4 py-3 text-sm font-semibold text-blue-700 hover:bg-blue-50">
          <span class="flex items-center gap-2"><AdminIcon name="message" :size="17" />{{ chatStore.unreadTotal }} tin nhắn chưa đọc</span><AdminIcon name="arrow" :size="16" />
        </RouterLink>
      </article>
    </div>
  </section>
</template>
