<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import PathTopicEditor from '../../components/expert/PathTopicEditor.vue'
import { initialsOf } from '../../composable/useCurrentAccount'
import { toast } from '../../composable/useToast'
import {
  LEVELS,
  MAX_PERSONAL_PATHS,
  expertLearningPathService as pathService,
  levelLabel,
} from '../../services/expertLearningPathService'
import { notifyExpert } from '../../services/expertService'
import { expertStudentService } from '../../services/expertStudentService'

const route = useRoute()
const studentId = computed(() => Number(route.params.studentId))

const student = ref(null)
const enrollments = ref([])
const personalPaths = ref([])
const loading = ref(false)
const errorMessage = ref('')

const entryLevel = ref('BASIC')
const assigning = ref(false)

const formOpen = ref(false)
const formSaving = ref(false)
const editingPath = ref(null)
const form = reactive({ title: '', description: '', goal: '', duration: '' })

const topicsPath = ref(null)
const openedProgress = ref(null)

const ENROLLMENT_STATUS = {
  NOT_STARTED: { label: 'Chưa bắt đầu', tone: 'bg-slate-100 text-slate-600' },
  IN_PROGRESS: { label: 'Đang học', tone: 'bg-blue-50 text-blue-700' },
  COMPLETED: { label: 'Hoàn thành', tone: 'bg-emerald-50 text-emerald-700' },
  SKIPPED: { label: 'Bỏ qua', tone: 'bg-slate-100 text-slate-500' },
  ARCHIVED: { label: 'Đã lưu trữ', tone: 'bg-slate-100 text-slate-400' },
  LOCKED: { label: 'Đang khóa', tone: 'bg-slate-50 text-slate-400' },
}
const TOPIC_STATUS = {
  COMPLETED: { label: 'Đã xong', tone: 'bg-emerald-50 text-emerald-700' },
  IN_PROGRESS: { label: 'Đang học', tone: 'bg-blue-50 text-blue-700' },
  NOT_STARTED: { label: 'Chưa học', tone: 'bg-slate-100 text-slate-500' },
}

const standardEnrollments = computed(() => enrollments.value.filter((e) => e.path_type === 'STANDARD' && e.status !== 'ARCHIVED'))
const levelAssigned = computed(() => standardEnrollments.value.length > 0)
const levelBar = computed(() => LEVELS.map((level) => {
  const enrollment = standardEnrollments.value.find((e) => e.level === level.value)
  return { ...level, enrollment, status: enrollment?.status || 'LOCKED' }
}))
const currentStandard = computed(() => {
  const active = standardEnrollments.value.filter((e) => ['NOT_STARTED', 'IN_PROGRESS'].includes(e.status))
  return active[active.length - 1] || standardEnrollments.value[standardEnrollments.value.length - 1] || null
})
const activePersonal = computed(() => personalPaths.value.filter((p) => p.status !== 'ARCHIVED'))
const archivedPersonal = computed(() => personalPaths.value.filter((p) => p.status === 'ARCHIVED'))
const canCreatePersonal = computed(() => activePersonal.value.length < MAX_PERSONAL_PATHS)
const progressOf = (pathId) => enrollments.value.find((e) => e.path_id === pathId)

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const [studentData, progress, personal] = await Promise.all([
      expertStudentService.get(studentId.value),
      pathService.studentProgress(studentId.value),
      pathService.list({ path_type: 'PERSONAL', student_id: studentId.value }),
    ])
    student.value = studentData
    enrollments.value = progress || []
    personalPaths.value = personal || []
    if (!openedProgress.value && currentStandard.value) openedProgress.value = currentStandard.value.path_id
  } catch (error) {
    errorMessage.value = error.message || 'Không thể tải hồ sơ học viên.'
  } finally {
    loading.value = false
  }
}

async function assignLevel() {
  const label = levelLabel(entryLevel.value)
  const lower = LEVELS.slice(0, LEVELS.findIndex((l) => l.value === entryLevel.value)).map((l) => l.label)
  const note = lower.length ? ` Các cấp ${lower.join(', ')} sẽ được đánh dấu "Bỏ qua".` : ''
  if (!await toast.confirm(`Xếp ${student.value?.full_name} vào cấp ${label}?${note} Không thể đổi lại cấp đầu vào sau khi xếp.`, { title: 'Xác nhận xếp cấp', confirmText: 'Xếp cấp' })) return
  assigning.value = true
  try {
    enrollments.value = await pathService.assignLevel(studentId.value, entryLevel.value) || []
    openedProgress.value = currentStandard.value?.path_id || null
    notifyExpert(`Đã xếp học viên vào cấp ${label}.`)
  } catch (error) {
    notifyExpert(error.message || 'Không thể xếp cấp cho học viên.', 'error')
  } finally {
    assigning.value = false
  }
}

function openCreate() {
  if (!canCreatePersonal.value) return
  editingPath.value = null
  Object.assign(form, { title: '', description: '', goal: '', duration: '' })
  formOpen.value = true
}

function openEdit(path) {
  editingPath.value = path
  Object.assign(form, {
    title: path.title,
    description: path.description || '',
    goal: path.goal || '',
    duration: path.duration || '',
  })
  formOpen.value = true
}

async function savePath() {
  if (!form.title.trim()) {
    notifyExpert('Vui lòng nhập tên lộ trình.', 'error')
    return
  }
  const payload = {
    title: form.title.trim(),
    description: form.description.trim() || null,
    goal: form.goal.trim() || null,
    duration: form.duration ? Number(form.duration) : null,
  }
  formSaving.value = true
  try {
    if (editingPath.value) {
      await pathService.update(editingPath.value.id, payload)
      notifyExpert('Đã cập nhật lộ trình riêng.')
    } else {
      const created = await pathService.createPersonal({ ...payload, student_id: studentId.value })
      notifyExpert('Đã tạo lộ trình riêng (bản nháp). Hãy thêm chủ đề rồi kích hoạt.')
      topicsPath.value = created
    }
    formOpen.value = false
    await load()
  } catch (error) {
    notifyExpert(error.message || 'Không thể lưu lộ trình.', 'error')
  } finally {
    formSaving.value = false
  }
}

async function toggleActive(path) {
  const next = path.status === 'ACTIVE' ? 'DRAFT' : 'ACTIVE'
  if (next === 'ACTIVE' && !path.main_topic_count) {
    notifyExpert('Hãy thêm ít nhất một chủ đề chính trước khi kích hoạt.', 'error')
    return
  }
  try {
    await pathService.update(path.id, { status: next })
    notifyExpert(next === 'ACTIVE' ? 'Học viên đã có thể thấy lộ trình này.' : 'Đã chuyển lộ trình về bản nháp, học viên tạm thời không thấy.')
    await load()
  } catch (error) {
    notifyExpert(error.message || 'Không thể đổi trạng thái lộ trình.', 'error')
  }
}

async function archive(path) {
  if (!await toast.confirm(`Lưu trữ lộ trình "${path.title}"? Học viên sẽ không còn thấy lộ trình này.`, { title: 'Lưu trữ lộ trình', confirmText: 'Lưu trữ', tone: 'danger' })) return
  try {
    await pathService.archive(path.id)
    if (topicsPath.value?.id === path.id) topicsPath.value = null
    notifyExpert('Đã lưu trữ lộ trình riêng.')
    await load()
  } catch (error) {
    notifyExpert(error.message || 'Không thể lưu trữ lộ trình.', 'error')
  }
}

async function editTopics(path) {
  try {
    topicsPath.value = await pathService.get(path.id)
  } catch (error) {
    notifyExpert(error.message || 'Không thể tải chủ đề của lộ trình.', 'error')
  }
}

async function onTopicsSaved(updated) {
  topicsPath.value = updated
  await load()
}

watch(studentId, () => {
  openedProgress.value = null
  topicsPath.value = null
  load()
}, { immediate: true })
</script>

<template>
  <section class="space-y-6 p-4 sm:p-7 lg:p-8">
    <RouterLink :to="{ name: 'ExpertStudents' }" class="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500 hover:text-blue-700"><AdminIcon name="back" :size="15" />Danh sách học viên</RouterLink>

    <div v-if="errorMessage" class="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
      {{ errorMessage }} <button type="button" class="ml-1 font-semibold underline" @click="load">Thử lại</button>
    </div>

    <div v-else-if="loading && !student" class="space-y-3">
      <div v-for="index in 3" :key="index" class="h-24 animate-pulse rounded-2xl bg-slate-100"></div>
    </div>

    <template v-else-if="student">
      <!-- Thông tin học viên -->
      <header class="flex flex-wrap items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <span class="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-full bg-blue-100 text-base font-bold text-blue-700">
          <img v-if="student.avatar_url" :src="student.avatar_url" :alt="`Ảnh đại diện ${student.full_name}`" class="h-full w-full object-cover" />
          <span v-else>{{ initialsOf(student.full_name) }}</span>
        </span>
        <div class="min-w-0 flex-1">
          <h2 class="truncate text-xl font-extrabold text-slate-800">{{ student.full_name }}</h2>
          <p class="truncate text-sm text-slate-500">{{ student.email }} · Phụ trách từ {{ new Date(student.enrolled_at).toLocaleDateString('vi-VN') }}</p>
        </div>
        <RouterLink :to="{ name: 'ExpertMessages', query: { to: student.id } }" class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:border-blue-200 hover:text-blue-700"><AdminIcon name="message" :size="15" />Nhắn tin</RouterLink>
      </header>

      <!-- Cấp độ (lộ trình chuẩn) -->
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 class="font-bold text-slate-800">Cấp độ lộ trình chuẩn</h3>

        <div v-if="!levelAssigned" class="mt-4 space-y-4">
          <p class="text-sm text-slate-500">Học viên chưa được xếp cấp. Chọn cấp đầu vào phù hợp — các cấp thấp hơn sẽ được bỏ qua, các cấp cao hơn mở dần khi học viên hoàn thành.</p>
          <div role="radiogroup" aria-label="Cấp đầu vào" class="grid gap-3 sm:grid-cols-3">
            <label v-for="level in LEVELS" :key="level.value" class="flex cursor-pointer items-center gap-3 rounded-xl border p-4 transition" :class="entryLevel === level.value ? 'border-blue-500 bg-blue-50 ring-2 ring-blue-100' : 'border-slate-200 hover:border-blue-200'">
              <input v-model="entryLevel" type="radio" name="entry-level" :value="level.value" class="h-4 w-4 accent-blue-600" />
              <span class="text-sm font-semibold text-slate-700">{{ level.label }}</span>
            </label>
          </div>
          <button type="button" class="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60" :disabled="assigning" @click="assignLevel">{{ assigning ? 'Đang xếp cấp…' : 'Xếp cấp đầu vào' }}</button>
        </div>

        <div v-else class="mt-4 grid gap-3 sm:grid-cols-3">
          <button
            v-for="level in levelBar"
            :key="level.value"
            type="button"
            class="rounded-xl border p-4 text-left transition disabled:cursor-default"
            :class="openedProgress && level.enrollment?.path_id === openedProgress ? 'border-blue-500 ring-2 ring-blue-100' : 'border-slate-200 hover:border-blue-200'"
            :disabled="!level.enrollment"
            @click="openedProgress = level.enrollment?.path_id"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="text-sm font-bold text-slate-700">{{ level.label }}</span>
              <span class="rounded-full px-2 py-0.5 text-[10px] font-semibold" :class="ENROLLMENT_STATUS[level.status].tone">
                <AdminIcon v-if="level.status === 'LOCKED'" name="lock" :size="11" class="mr-0.5 inline" />{{ ENROLLMENT_STATUS[level.status].label }}
              </span>
            </div>
            <div class="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-100"><div class="h-full rounded-full bg-blue-500" :style="{ width: `${level.enrollment?.progress || 0}%` }"></div></div>
            <p class="mt-1.5 text-[11px] text-slate-400">
              {{ level.enrollment ? `${Math.round(level.enrollment.progress)}% · điểm TB ${level.enrollment.avg_score ?? '—'}` : 'Mở khi hoàn thành cấp trước' }}
            </p>
          </button>
        </div>
      </article>

      <!-- Lộ trình riêng -->
      <article class="rounded-2xl border border-slate-200 bg-white shadow-sm">
        <header class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <div>
            <h3 class="font-bold text-slate-800">Lộ trình riêng <span class="ml-1 rounded-full px-2 py-0.5 text-xs" :class="canCreatePersonal ? 'bg-slate-100 text-slate-600' : 'bg-amber-50 text-amber-700'">{{ activePersonal.length }}/{{ MAX_PERSONAL_PATHS }}</span></h3>
            <p class="mt-1 text-xs text-slate-500">Lộ trình dành riêng cho học viên này. Bản nháp chưa hiển thị với học viên.</p>
          </div>
          <button type="button" class="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50" :disabled="!canCreatePersonal" :title="canCreatePersonal ? '' : 'Đã đủ 3 lộ trình riêng. Hãy lưu trữ bớt một lộ trình.'" @click="openCreate"><AdminIcon name="plus" :size="15" />Tạo lộ trình riêng</button>
        </header>
        <div v-if="activePersonal.length" class="divide-y divide-slate-100">
          <div v-for="path in activePersonal" :key="path.id" class="flex flex-wrap items-center gap-3 px-5 py-4">
            <div class="min-w-0 flex-1">
              <p class="flex items-center gap-2 text-sm font-semibold text-slate-700">
                <span class="truncate">{{ path.title }}</span>
                <span class="shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold" :class="path.status === 'ACTIVE' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'">{{ path.status === 'ACTIVE' ? 'Đang áp dụng' : 'Bản nháp' }}</span>
              </p>
              <p class="mt-0.5 text-xs text-slate-400">{{ path.main_topic_count }} chủ đề chính · {{ path.topic_count - path.main_topic_count }} chủ đề thêm<template v-if="progressOf(path.id)"> · tiến độ {{ Math.round(progressOf(path.id).progress) }}%</template></p>
            </div>
            <div class="flex flex-wrap gap-1.5">
              <button type="button" class="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50" @click="openedProgress = path.id">Tiến độ</button>
              <button type="button" class="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50" @click="editTopics(path)">Chủ đề</button>
              <button type="button" class="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50" @click="openEdit(path)">Sửa</button>
              <button type="button" class="rounded-lg border px-2.5 py-1.5 text-xs font-semibold" :class="path.status === 'ACTIVE' ? 'border-slate-200 text-slate-600 hover:bg-slate-50' : 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'" @click="toggleActive(path)">{{ path.status === 'ACTIVE' ? 'Về nháp' : 'Kích hoạt' }}</button>
              <button type="button" class="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600" :aria-label="`Lưu trữ ${path.title}`" title="Lưu trữ" @click="archive(path)"><AdminIcon name="delete" :size="15" /></button>
            </div>
          </div>
        </div>
        <p v-else class="px-5 py-8 text-center text-sm text-slate-400">Chưa có lộ trình riêng nào.</p>
        <details v-if="archivedPersonal.length" class="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          <summary class="cursor-pointer font-semibold">Đã lưu trữ ({{ archivedPersonal.length }})</summary>
          <ul class="mt-2 space-y-1"><li v-for="path in archivedPersonal" :key="path.id">{{ path.title }}</li></ul>
        </details>
      </article>

      <div v-if="topicsPath" class="space-y-2">
        <div class="flex items-center justify-between">
          <p class="text-sm font-semibold text-slate-700">Soạn chủ đề: {{ topicsPath.title }}</p>
          <button type="button" class="text-xs font-semibold text-slate-500 hover:text-slate-700" @click="topicsPath = null">Đóng</button>
        </div>
        <PathTopicEditor :path="topicsPath" @saved="onTopicsSaved" />
      </div>

      <!-- Tiến độ theo lộ trình -->
      <article v-for="enrollment in enrollments.filter((e) => e.path_id === openedProgress)" :key="enrollment.enrollment_id" class="rounded-2xl border border-slate-200 bg-white shadow-sm">
        <header class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <div>
            <h3 class="font-bold text-slate-800">Tiến độ · {{ enrollment.title }}</h3>
            <p class="mt-1 text-xs text-slate-500">{{ enrollment.path_type === 'STANDARD' ? `Cấp ${levelLabel(enrollment.level)}` : 'Lộ trình riêng' }} · <span class="rounded-full px-2 py-0.5 font-semibold" :class="ENROLLMENT_STATUS[enrollment.status]?.tone">{{ ENROLLMENT_STATUS[enrollment.status]?.label }}</span></p>
          </div>
          <div class="flex gap-6 text-right">
            <div><p class="text-[11px] text-slate-400">Tiến độ</p><p class="text-lg font-extrabold text-slate-800">{{ Math.round(enrollment.progress) }}%</p></div>
            <div><p class="text-[11px] text-slate-400">Điểm TB</p><p class="text-lg font-extrabold text-slate-800">{{ enrollment.avg_score ?? '—' }}</p></div>
          </div>
        </header>
        <p v-if="!enrollment.has_topics" class="px-5 py-8 text-center text-sm text-slate-400">Lộ trình chưa có chủ đề chính — học viên đang thấy "Cô đang chuẩn bị nội dung".</p>
        <ol v-else class="divide-y divide-slate-100">
          <li v-for="topic in enrollment.topics" :key="topic.topic_id" class="flex flex-wrap items-center gap-3 px-5 py-3">
            <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg" :class="topic.is_optional ? 'bg-violet-50 text-violet-600' : topic.status === 'COMPLETED' ? 'bg-emerald-50 text-emerald-600' : topic.is_locked ? 'bg-slate-100 text-slate-400' : 'bg-blue-50 text-blue-700'">
              <AdminIcon :name="topic.is_optional ? 'star' : topic.status === 'COMPLETED' ? 'check' : topic.is_locked ? 'lock' : 'book'" :size="15" />
            </span>
            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-semibold" :class="topic.is_locked ? 'text-slate-400' : 'text-slate-700'">{{ topic.lesson_title }}</p>
              <p class="text-[11px] text-slate-400">{{ topic.completed_words }}/{{ topic.total_words }} từ đạt · điểm TB {{ topic.avg_score ?? '—' }}<template v-if="topic.is_optional"> · chủ đề thêm</template></p>
            </div>
            <span class="rounded-full px-2 py-0.5 text-[10px] font-semibold" :class="topic.is_locked ? 'bg-slate-100 text-slate-400' : TOPIC_STATUS[topic.status]?.tone">{{ topic.is_locked ? 'Đang khóa' : TOPIC_STATUS[topic.status]?.label }}</span>
          </li>
        </ol>
      </article>
    </template>

    <!-- Tạo / sửa lộ trình riêng -->
    <div v-if="formOpen" class="fixed inset-0 z-[60] flex items-center justify-center overflow-y-auto bg-slate-950/45 p-4" @click.self="formOpen = false">
      <form class="my-auto w-full max-w-lg rounded-2xl bg-white shadow-2xl" @submit.prevent="savePath">
        <div class="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div><h3 class="font-bold text-slate-800">{{ editingPath ? 'Sửa lộ trình riêng' : 'Tạo lộ trình riêng' }}</h3><p class="mt-1 text-xs text-slate-400">Cho học viên {{ student?.full_name }}</p></div>
          <button type="button" class="rounded-lg p-2 text-slate-400 hover:bg-slate-100" aria-label="Đóng" @click="formOpen = false"><AdminIcon name="close" /></button>
        </div>
        <div class="space-y-4 p-5">
          <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Tên lộ trình<span class="text-rose-500"> *</span>
            <input v-model="form.title" required maxlength="255" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400" />
          </label>
          <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Mô tả
            <textarea v-model="form.description" rows="3" class="w-full rounded-xl border border-slate-200 p-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400"></textarea>
          </label>
          <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Mục tiêu
            <textarea v-model="form.goal" rows="2" class="w-full rounded-xl border border-slate-200 p-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400"></textarea>
          </label>
          <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Thời lượng dự kiến (tuần)
            <input v-model="form.duration" type="number" min="1" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400" />
          </label>
        </div>
        <div class="flex justify-end gap-2 border-t border-slate-100 px-5 py-4">
          <button type="button" class="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50" @click="formOpen = false">Hủy</button>
          <button type="submit" :disabled="formSaving" class="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">{{ formSaving ? 'Đang lưu…' : editingPath ? 'Lưu thay đổi' : 'Tạo lộ trình' }}</button>
        </div>
      </form>
    </div>
  </section>
</template>
