<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AdminIcon from '../../admin/AdminIcon.vue'
import { initialsOf } from '../../../composable/useCurrentAccount'
import { toast } from '../../../composable/useToast'
import { ENROLLMENT, isEndpointMissing, studentExpertService } from '../../../services/studentExpertService'
import EnrollmentConfirmDialog from './EnrollmentConfirmDialog.vue'
import ExpertCategoryList from './ExpertCategoryList.vue'
import ExpertLessonList from './ExpertLessonList.vue'
import ExpertLessonPreview from './ExpertLessonPreview.vue'
import ExpertReviewSection from './ExpertReviewSection.vue'
import StarRating from './StarRating.vue'
import { friendlyError } from './expertDirectoryFormat'

// Panel trượt từ phải: thông tin giảng viên → danh mục → bài học → xem trước bài học.
// Điều hướng nằm TRONG panel (không đổi route) nên danh sách phía sau giữ nguyên tìm kiếm / trang.
const props = defineProps({
  open: { type: Boolean, default: false },
  expert: { type: Object, default: null }, // bản tóm tắt từ danh sách — hiện ngay khi panel mở
})
const emit = defineEmits(['close', 'enrolled', 'rated'])

const detail = ref(null)
const loading = ref(false)
const errorMessage = ref('')
const endpointMissing = ref(false)

const view = ref('overview') // overview | category | lesson
const category = ref(null)
const lessons = ref([])
const lessonsLoading = ref(false)
const lessonsError = ref('')
const lesson = ref(null)
const lessonLoading = ref(false)
const lessonError = ref('')
const lessonForbidden = ref(false)

const confirmOpen = ref(false)
const submitting = ref(false)

const panel = ref(null)
const closeButton = ref(null)
let returnFocusTo = null

const info = computed(() => detail.value || props.expert || {})

// Học viên vừa gửi / sửa / xóa đánh giá → cập nhật điểm ở đầu khung và thẻ trong danh sách.
function onReviewSummary(summary) {
  const rating = { rating_average: summary.average, rating_count: summary.total }
  detail.value = { ...(detail.value || props.expert), ...rating }
  emit('rated', { expertId: info.value.id, ...rating })
}
const status = computed(() => info.value.enrollment_status || ENROLLMENT.NONE)
const inactive = computed(() => info.value.is_active === false)
const stats = computed(() => [
  { key: 'category_count', label: 'danh mục' },
  { key: 'lesson_count', label: 'bài học' },
  { key: 'student_count', label: 'học viên' },
].filter((item) => Number.isFinite(info.value[item.key])))

/** Nút hành động theo trạng thái đăng ký. */
const cta = computed(() => {
  if (inactive.value) return { label: 'Giảng viên tạm ngưng hoạt động', disabled: true, tone: 'muted' }
  if (status.value === ENROLLMENT.ENROLLED) return { label: 'Đã tham gia', disabled: true, tone: 'done' }
  if (status.value === ENROLLMENT.CANCELLED) {
    return info.value.can_reenroll === false
      ? { label: 'Không thể đăng ký lại', disabled: true, tone: 'muted' }
      : { label: 'Đăng ký lại', disabled: false, tone: 'primary', reenroll: true }
  }
  return { label: 'Đăng ký tham gia', disabled: false, tone: 'primary' }
})

async function loadDetail() {
  if (!props.expert?.id) return
  loading.value = true
  errorMessage.value = ''
  endpointMissing.value = false
  try {
    detail.value = await studentExpertService.get(props.expert.id)
  } catch (error) {
    detail.value = null
    endpointMissing.value = isEndpointMissing(error)
    errorMessage.value = friendlyError(error, 'Chưa tải được thông tin giảng viên.')
  } finally {
    loading.value = false
  }
}

async function openCategory(item) {
  category.value = item
  view.value = 'category'
  lessons.value = []
  lessonsError.value = ''
  lessonsLoading.value = true
  try {
    lessons.value = await studentExpertService.listCategoryLessons(props.expert.id, item.id) || []
  } catch (error) {
    lessonsError.value = isEndpointMissing(error)
      ? 'Danh sách bài học đang được kết nối máy chủ.'
      : friendlyError(error, 'Chưa tải được bài học.')
  } finally {
    lessonsLoading.value = false
  }
}

const lessonItem = ref(null)
async function openLesson(item) {
  lessonItem.value = item
  view.value = 'lesson'
  lesson.value = null
  lessonError.value = ''
  lessonForbidden.value = false
  lessonLoading.value = true
  try {
    lesson.value = await studentExpertService.getLessonPreview(props.expert.id, item.id)
  } catch (error) {
    // 403 / 404 có lý do từ backend = bài riêng tư hoặc chưa duyệt → không lộ nội dung.
    lessonForbidden.value = error?.status === 403 || (error?.status === 404 && !isEndpointMissing(error))
    lessonError.value = isEndpointMissing(error)
      ? 'Xem trước bài học đang được kết nối máy chủ.'
      : friendlyError(error, 'Chưa tải được bài học.')
  } finally {
    lessonLoading.value = false
  }
}

function goBack() {
  view.value = view.value === 'lesson' ? 'category' : 'overview'
  nextTick(() => panel.value?.querySelector('[data-drawer-body]')?.scrollTo?.({ top: 0 }))
}

async function confirmEnroll() {
  if (submitting.value) return // chống gửi lặp
  submitting.value = true
  try {
    const result = await studentExpertService.enroll(props.expert.id)
    const nextStatus = result?.enrollment_status || ENROLLMENT.ENROLLED
    detail.value = { ...(detail.value || props.expert), enrollment_status: nextStatus }
    confirmOpen.value = false
    toast.success(`Con đã tham gia lớp của ${info.value.full_name}!`)
    emit('enrolled', { expertId: props.expert.id, enrollment_status: nextStatus })
  } catch (error) {
    confirmOpen.value = false
    toast.error(isEndpointMissing(error)
      ? 'Chức năng đăng ký đang được kết nối máy chủ. Con thử lại sau nhé!'
      : friendlyError(error, 'Chưa đăng ký được. Con thử lại nhé!'))
    if (error?.status === 409) loadDetail() // trạng thái đã đổi ở nơi khác → tải lại
  } finally {
    submitting.value = false
  }
}

function close() {
  if (submitting.value) return
  emit('close')
}

function onKey(event) {
  if (event.key === 'Escape' && props.open && !confirmOpen.value) close()
}

watch(() => props.open, async (isOpen) => {
  if (isOpen) {
    returnFocusTo = document.activeElement
    view.value = 'overview'
    detail.value = null
    loadDetail()
    window.addEventListener('keydown', onKey)
    await nextTick()
    closeButton.value?.focus()
  } else {
    window.removeEventListener('keydown', onKey)
    confirmOpen.value = false
    returnFocusTo?.focus?.()
  }
}, { immediate: true })

onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <Transition enter-active-class="transition-opacity duration-200" leave-active-class="transition-opacity duration-200" enter-from-class="opacity-0" leave-to-class="opacity-0">
      <div v-if="open" class="fixed inset-0 z-[70] bg-slate-950/40" aria-hidden="true" @click="close"></div>
    </Transition>
    <Transition
      enter-active-class="transition-transform duration-300 ease-out motion-reduce:transition-none"
      leave-active-class="transition-transform duration-200 ease-in motion-reduce:transition-none"
      enter-from-class="translate-x-full"
      leave-to-class="translate-x-full"
    >
      <aside
        v-if="open && expert"
        ref="panel"
        role="dialog"
        aria-modal="true"
        :aria-label="`Chi tiết giảng viên ${info.full_name}`"
        class="fixed inset-y-0 right-0 z-[80] flex w-full flex-col bg-kids-bg shadow-2xl sm:w-[85vw] md:w-[70vw] lg:w-[50vw] lg:min-w-[560px] lg:max-w-[880px]"
      >
        <header class="flex shrink-0 items-center justify-between gap-3 border-b border-amber-100 bg-white px-5 py-4">
          <p class="truncate text-sm font-bold text-slate-500">Giảng viên</p>
          <button ref="closeButton" type="button" class="rounded-xl p-2 text-slate-500 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-amber-200" aria-label="Đóng" @click="close">
            <AdminIcon name="close" :size="20" />
          </button>
        </header>

        <div data-drawer-body class="min-h-0 flex-1 space-y-6 overflow-y-auto px-5 py-5 sm:px-6">
          <template v-if="view === 'overview'">
            <!-- Thông tin giảng viên -->
            <section class="rounded-[22px] bg-gradient-to-r from-amber-100 via-amber-50 to-sky-50 p-5">
              <div class="flex flex-wrap items-center gap-4">
                <span class="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-3xl bg-white text-2xl font-extrabold text-amber-800 shadow-sm">
                  <img v-if="info.avatar_url" :src="info.avatar_url" :alt="`Ảnh đại diện ${info.full_name}`" class="h-full w-full object-cover" />
                  <span v-else aria-hidden="true">{{ initialsOf(info.full_name) }}</span>
                </span>
                <div class="min-w-0 flex-1">
                  <h2 class="text-2xl font-extrabold text-kids-text">{{ info.full_name }}</h2>
                  <p v-if="info.specialty" class="mt-0.5 font-bold text-kids-cta">{{ info.specialty }}</p>
                  <a v-if="info.email" :href="`mailto:${info.email}`" class="mt-1 inline-flex max-w-full items-center gap-1 text-sm text-slate-600 hover:text-sky-700"><AdminIcon name="message" :size="14" class="shrink-0" /><span class="truncate">{{ info.email }}</span></a>
                  <StarRating :value="info.rating_average ?? null" :count="info.rating_count || null" size="text-base" class="mt-1 flex" />
                  <ul v-if="stats.length" class="mt-2 flex flex-wrap gap-2">
                    <li v-for="item in stats" :key="item.key" class="rounded-full bg-white/80 px-2.5 py-1 text-xs font-bold text-sky-800">{{ info[item.key] }} {{ item.label }}</li>
                  </ul>
                </div>
              </div>
              <p v-if="info.bio" class="mt-4 whitespace-pre-line text-sm leading-6 text-slate-700">{{ info.bio }}</p>

              <div class="mt-4 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  class="inline-flex items-center gap-2 rounded-2xl px-5 py-3 text-sm font-extrabold transition focus-visible:outline-none focus-visible:ring-4"
                  :class="{
                    'bg-kids-cta text-white hover:bg-orange-600 focus-visible:ring-orange-200': cta.tone === 'primary',
                    'cursor-default bg-emerald-100 text-emerald-800': cta.tone === 'done',
                    'cursor-not-allowed bg-slate-100 text-slate-500': cta.tone === 'muted',
                  }"
                  :disabled="cta.disabled || loading"
                  @click="confirmOpen = true"
                >
                  <AdminIcon v-if="cta.tone === 'done'" name="check" :size="16" />{{ cta.label }}
                </button>
                <RouterLink v-if="status === ENROLLMENT.ENROLLED" :to="{ name: 'StudentTopics' }" class="rounded-2xl border border-sky-200 bg-white px-4 py-3 text-sm font-bold text-sky-800 hover:bg-sky-50" @click="close">Xem lộ trình học tập</RouterLink>
              </div>
            </section>

            <div v-if="loading" class="space-y-3" aria-busy="true">
              <div class="h-5 w-40 animate-pulse rounded bg-slate-100"></div>
              <div class="grid gap-3 sm:grid-cols-2"><div v-for="index in 4" :key="index" class="h-20 animate-pulse rounded-2xl bg-slate-100"></div></div>
            </div>
            <div v-else-if="endpointMissing" class="rounded-2xl border border-dashed border-sky-200 bg-white p-5 text-center text-sm text-slate-500" role="status">
              🛠️ Thông tin chi tiết và danh mục bài học đang được kết nối máy chủ.
            </div>
            <div v-else-if="errorMessage" class="rounded-2xl bg-rose-50 p-4 text-sm text-rose-700" role="alert">
              {{ errorMessage }} <button type="button" class="ml-1 font-bold underline" @click="loadDetail">Thử lại</button>
            </div>
            <ExpertCategoryList v-else :categories="detail?.categories || []" @select="openCategory" />

            <ExpertReviewSection v-if="info.id" :expert-id="info.id" :enrolled="status === ENROLLMENT.ENROLLED" @summary-change="onReviewSummary" />
          </template>

          <ExpertLessonList
            v-else-if="view === 'category' && category"
            :category="category"
            :lessons="lessons"
            :loading="lessonsLoading"
            :error-message="lessonsError"
            @back="goBack"
            @retry="openCategory(category)"
            @select="openLesson"
          />

          <ExpertLessonPreview
            v-else-if="view === 'lesson'"
            :lesson="lesson"
            :loading="lessonLoading"
            :error-message="lessonError"
            :forbidden="lessonForbidden"
            :back-label="category ? category.name : 'Quay lại'"
            @back="goBack"
            @retry="openLesson(lessonItem)"
          />
        </div>
      </aside>
    </Transition>

    <EnrollmentConfirmDialog
      v-if="confirmOpen"
      :expert-name="info.full_name || ''"
      :submitting="submitting"
      :reenroll="!!cta.reenroll"
      @confirm="confirmEnroll"
      @cancel="confirmOpen = false"
    />
  </Teleport>
</template>
