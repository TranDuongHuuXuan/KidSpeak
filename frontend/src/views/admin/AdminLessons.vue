<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import AdminBadge from '../../components/admin/AdminBadge.vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminModal from '../../components/admin/AdminModal.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import { adminLessonService } from '../../services/adminLessonService'
import { toast } from '../../composable/useToast'
import { adminLessonStore } from '../../stores/adminLessonStore'

const lessons = ref([])
const pagination = ref(null)
const skip = ref(0)
const limit = ref(20)
const loading = ref(false)
const errorMessage = ref('')
const selectedLesson = ref(null)
const detailLoading = ref(false)
const dialog = ref('')
const rejectionReason = ref('')
const saving = ref(false)
// Bộ lọc: mặc định "pending" (bài cần duyệt)
const statusFilter = ref('pending')
const emailFilter = ref('')
const statusTabs = [
  { value: 'pending', label: 'Chờ duyệt' },
  { value: 'approved', label: 'Đã duyệt' },
  { value: 'rejected', label: 'Từ chối' },
  { value: 'all', label: 'Tất cả' },
]
const listTitle = computed(() => ({
  pending: 'Bài học chờ duyệt',
  approved: 'Bài học đã duyệt',
  rejected: 'Bài học bị từ chối',
  all: 'Tất cả bài học',
}[statusFilter.value]))

function changeStatus(value) {
  statusFilter.value = value
  skip.value = 0
  loadLessons()
}

function changePage({ skip: nextSkip, limit: nextLimit }) {
  skip.value = nextSkip
  limit.value = nextLimit
  loadLessons()
}

let emailTimer = null
function onEmailInput() {
  clearTimeout(emailTimer)
  emailTimer = setTimeout(() => { skip.value = 0; loadLessons() }, 400)
}

function messageFrom(error) {
  return error?.response?.data?.detail || error?.message || 'Không thể xử lý yêu cầu.'
}

async function loadLessons() {
  loading.value = true
  errorMessage.value = ''
  try {
    const response = await adminLessonService.listPending({
      skip: skip.value,
      limit: limit.value,
      status: statusFilter.value,
      email: emailFilter.value,
    })
    const total = response.pagination?.total ?? 0
    // Trang hiện tại bị trống (vd: vừa duyệt bài cuối của trang) → lùi về trang cuối còn dữ liệu.
    if (!response.data?.length && skip.value > 0 && total > 0) {
      skip.value = Math.floor((total - 1) / limit.value) * limit.value
      loading.value = false
      return loadLessons()
    }
    lessons.value = response.data || []
    pagination.value = response.pagination || null
  } catch (error) {
    errorMessage.value = messageFrom(error)
  } finally {
    loading.value = false
  }
  adminLessonStore.refreshPendingCount()
}

// Phân trang từ vựng trong modal chi tiết (phía client — chi tiết bài học trả về đủ danh sách từ).
const vocabSkip = ref(0)
const vocabLimit = ref(10)
const vocabTotal = computed(() => selectedLesson.value?.vocabulary?.length || 0)
const pagedVocabulary = computed(() =>
  (selectedLesson.value?.vocabulary || []).slice(vocabSkip.value, vocabSkip.value + vocabLimit.value))
const vocabPendingCount = computed(() =>
  (selectedLesson.value?.vocabulary || []).filter((v) => v.approval_status === 'pending').length)
function changeVocabPage({ skip: nextSkip, limit: nextLimit }) {
  vocabSkip.value = nextSkip
  vocabLimit.value = nextLimit
}
// Sau khi tải lại chi tiết (duyệt / từ chối / tạo lại audio) giữ trang hiện tại nếu còn hợp lệ.
watch(vocabTotal, (total) => {
  if (vocabSkip.value >= total) vocabSkip.value = Math.max(0, Math.floor((total - 1) / vocabLimit.value) * vocabLimit.value)
})

async function openDetail(lesson) {
  selectedLesson.value = null
  vocabSkip.value = 0
  dialog.value = 'preview'
  detailLoading.value = true
  try {
    const response = await adminLessonService.getDetail(lesson.id)
    selectedLesson.value = response.data || null
  } catch (error) {
    toast.error(messageFrom(error))
    dialog.value = ''
  } finally {
    detailLoading.value = false
  }
}

async function approveLesson(lesson) {
  if (!await toast.confirm(`Phê duyệt bài học "${lesson.title}"?`, { title: 'Xác nhận phê duyệt', confirmText: 'Phê duyệt', tone: 'success' })) return
  saving.value = true
  try {
    await adminLessonService.approveLesson(lesson.id)
    toast.success(`Đã phê duyệt bài học "${lesson.title}". Hệ thống đang tạo audio tự động.`)
    dialog.value = ''
    await loadLessons()
  } catch (error) {
    toast.error(messageFrom(error))
  } finally {
    saving.value = false
  }
}

async function rejectLesson() {
  if (!selectedLesson.value || !rejectionReason.value.trim()) return
  saving.value = true
  try {
    await adminLessonService.rejectLesson(selectedLesson.value.id, rejectionReason.value.trim())
    toast.success('Đã từ chối bài học và gửi lý do cho Expert.')
    dialog.value = ''
    rejectionReason.value = ''
    await loadLessons()
  } catch (error) {
    toast.error(messageFrom(error))
  } finally {
    saving.value = false
  }
}

async function retryAudio() {
  if (!selectedLesson.value) return
  saving.value = true
  try {
    await adminLessonService.retryAudio(selectedLesson.value.id)
    toast.success('Đã yêu cầu tạo lại audio cho các từ bị lỗi.')
    const response = await adminLessonService.getDetail(selectedLesson.value.id)
    selectedLesson.value = response.data || selectedLesson.value
    await adminLessonStore.refreshPendingCount()
  } catch (error) {
    toast.error(messageFrom(error))
  } finally {
    saving.value = false
  }
}

function audioStatusBadge(status) {
  const map = {
    pending: { text: 'Chờ tạo', cls: 'bg-slate-100 text-slate-600' },
    generating: { text: 'Đang tạo', cls: 'bg-blue-50 text-blue-700' },
    ready: { text: 'Sẵn sàng', cls: 'bg-emerald-50 text-emerald-700' },
    failed: { text: 'Lỗi', cls: 'bg-rose-50 text-rose-700' },
  }
  return map[status] || map.pending
}

function approvalStatusBadge(status) {
  const map = {
    pending: { text: 'Chờ duyệt', cls: 'bg-amber-50 text-amber-700' },
    approved: { text: 'Đã duyệt', cls: 'bg-emerald-50 text-emerald-700' },
    rejected: { text: 'Từ chối', cls: 'bg-rose-50 text-rose-700' },
  }
  return map[status] || map.pending
}

const vocabApprovalBadge = approvalStatusBadge

function levelLabel(value) {
  return { BEGINNER: 'Cơ bản', INTERMEDIATE: 'Trung bình', ADVANCED: 'Nâng cao' }[value] || value
}

function formatDate(value) {
  return value ? new Intl.DateTimeFormat('vi-VN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)) : '—'
}

// Bài đã duyệt: còn từ thiếu audio (lỗi / treo / dữ liệu cũ chưa có audio đánh vần)
const hasFailedAudio = computed(() => {
  const lesson = selectedLesson.value
  if (!lesson?.vocabulary?.length) return false
  const retryable = lesson.approval_status === 'approved'
    ? ['failed', 'generating', 'pending']
    : ['failed', 'generating']
  return lesson.vocabulary.some((v) =>
    retryable.includes(v.spelling_audio_status) || retryable.includes(v.normal_audio_status))
})

const audioKinds = [
  { type: 'spelling', label: 'Đánh vần' },
  { type: 'normal', label: 'Đọc thường' },
]

const retryingAudio = ref('')
async function retryVocabularyAudio(vocab, audioType) {
  if (!selectedLesson.value) return
  retryingAudio.value = `${vocab.id}-${audioType}`
  try {
    await adminLessonService.retryVocabularyAudio(selectedLesson.value.id, vocab.id, audioType)
    const response = await adminLessonService.getDetail(selectedLesson.value.id)
    selectedLesson.value = response.data || selectedLesson.value
    const updated = selectedLesson.value.vocabulary?.find((v) => v.id === vocab.id)
    if (updated?.[`${audioType}_audio_status`] === 'ready') toast.success(`Đã tạo lại audio cho "${vocab.word}".`)
    else toast.error(updated?.audio_error || 'Tạo lại audio chưa thành công.')
  } catch (error) {
    toast.error(messageFrom(error))
  } finally {
    retryingAudio.value = ''
  }
}

async function approveVocabulary(vocab) {
  if (!selectedLesson.value) return
  try {
    await adminLessonService.approveVocabulary(selectedLesson.value.id, vocab.id)
    toast.success(`Đã phê duyệt từ vựng "${vocab.word}".`)
    // Reload detail
    const response = await adminLessonService.getDetail(selectedLesson.value.id)
    selectedLesson.value = response.data || selectedLesson.value
    await syncPendingVocabulary()
  } catch (error) {
    toast.error(messageFrom(error))
  }
}

const rejectingVocab = ref(null)
const vocabRejectionReason = ref('')

function openRejectVocab(vocab) {
  rejectingVocab.value = vocab
  vocabRejectionReason.value = ''
  dialog.value = 'reject-vocab'
}

async function confirmRejectVocab() {
  if (!selectedLesson.value || !rejectingVocab.value || !vocabRejectionReason.value.trim()) return
  saving.value = true
  try {
    await adminLessonService.rejectVocabulary(selectedLesson.value.id, rejectingVocab.value.id, vocabRejectionReason.value.trim())
    toast.success(`Đã từ chối từ vựng "${rejectingVocab.value.word}".`)
    dialog.value = 'preview'
    const response = await adminLessonService.getDetail(selectedLesson.value.id)
    selectedLesson.value = response.data || selectedLesson.value
    await syncPendingVocabulary()
  } catch (error) {
    toast.error(messageFrom(error))
  } finally {
    saving.value = false
  }
}

// Cập nhật badge + nhãn "Cần duyệt từ vựng" của dòng bài học sau khi duyệt/từ chối từ.
async function syncPendingVocabulary() {
  const detail = selectedLesson.value
  if (detail) {
    const remaining = (detail.vocabulary || []).filter((v) => v.approval_status === 'pending').length
    const row = lessons.value.find((item) => item.id === detail.id)
    if (row) row.pending_vocabulary_count = detail.approval_status === 'approved' ? remaining : 0
  }
  await adminLessonStore.refreshPendingCount()
}

onMounted(loadLessons)
</script>

<template>
  <AdminPageShell title="Kiểm duyệt bài học" description="Xem trước nội dung Expert gửi, sau đó phê duyệt hoặc từ chối kèm lý do.">
    <div class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
        <div>
          <h2 class="font-bold text-slate-800">{{ listTitle }}</h2>
          <p class="mt-1 text-xs text-slate-500">{{ pagination?.total || 0 }} bài học</p>
        </div>
        <input
          v-model="emailFilter"
          type="search"
          placeholder="Tìm theo email Expert..."
          class="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:border-blue-400 sm:w-72"
          @input="onEmailInput"
        />
      </div>
      <div class="flex flex-wrap gap-2 border-b border-slate-100 px-5 py-3">
        <button
          v-for="tab in statusTabs"
          :key="tab.value"
          type="button"
          class="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold transition"
          :class="statusFilter === tab.value ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'"
          @click="changeStatus(tab.value)"
        >
          {{ tab.label }}
          <span
            v-if="tab.value === 'pending' && adminLessonStore.pendingCount > 0"
            class="rounded-full bg-rose-500 px-1.5 text-[11px] text-white"
          >
            {{ adminLessonStore.pendingCount }}
          </span>
          <span
            v-if="tab.value === 'approved' && adminLessonStore.pendingVocabularyLessonCount > 0"
            class="rounded-full bg-amber-500 px-1.5 text-[11px] text-white"
            title="Số bài học đã duyệt có từ vựng mới/chỉnh sửa đang chờ duyệt"
          >
            {{ adminLessonStore.pendingVocabularyLessonCount }}
          </span>
        </button>
      </div>

      <div v-if="errorMessage" role="alert" class="mx-5 my-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        <span>{{ errorMessage }}</span>
        <button type="button" class="font-semibold underline" @click="loadLessons">Thử lại</button>
      </div>

      <div v-if="loading" class="space-y-3 p-5">
        <div v-for="i in 5" :key="i" class="h-14 animate-pulse rounded-xl bg-slate-100"></div>
      </div>

      <div v-else-if="!lessons.length && !errorMessage" class="px-5 py-16 text-center">
        <AdminIcon name="check" :size="28" class="mx-auto text-slate-300" />
        <p class="mt-3 font-semibold text-slate-600">Không có bài học nào phù hợp</p>
        <p class="mt-1 text-sm text-slate-400">Thử đổi bộ lọc trạng thái hoặc email.</p>
      </div>

      <div v-else class="overflow-x-auto">
        <table class="w-full min-w-[900px] text-left text-sm">
          <thead class="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th class="px-5 py-3.5">Bài học</th>
              <th class="px-4 py-3.5">Danh mục</th>
              <th class="px-4 py-3.5">Expert</th>
              <th class="px-4 py-3.5">Mức độ</th>
              <th class="px-4 py-3.5">Trạng thái</th>
              <th class="px-4 py-3.5">Ngày tạo</th>
              <th class="px-5 py-3.5 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr
              v-for="lesson in lessons"
              :key="lesson.id"
              class="hover:bg-slate-50/70"
              :class="{ 'bg-amber-50/50': lesson.pending_vocabulary_count > 0 }"
            >
              <td class="px-5 py-4">
                <div class="flex items-center gap-3">
                  <img v-if="lesson.image" :src="lesson.image" :alt="lesson.title" class="h-10 w-10 rounded-lg object-cover" />
                  <span v-else class="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-blue-500"><AdminIcon name="book" :size="18" /></span>
                  <div class="max-w-[220px]">
                    <p class="truncate font-semibold text-slate-800">{{ lesson.title }}</p>
                    <p class="line-clamp-1 text-xs text-slate-400">{{ lesson.description || 'Chưa có mô tả.' }}</p>
                    <span v-if="lesson.pending_vocabulary_count > 0" class="mt-1 inline-flex items-center gap-1 rounded-md bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800" title="Expert đã thêm hoặc chỉnh sửa từ vựng sau khi bài được duyệt">
                      <span class="h-1.5 w-1.5 rounded-full bg-amber-500"></span>
                      Cần duyệt từ vựng · {{ lesson.pending_vocabulary_count }}
                    </span>
                  </div>
                </div>
              </td>
              <td class="px-4 py-4 text-slate-600">{{ lesson.category_name || '—' }}</td>
              <td class="px-4 py-4 text-slate-600">
                <p>{{ lesson.creator_name || '—' }}</p>
                <p v-if="lesson.creator_email" class="text-xs text-slate-400">{{ lesson.creator_email }}</p>
              </td>
              <td class="px-4 py-4"><span class="rounded-lg bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700">{{ levelLabel(lesson.level) }}</span></td>
              <td class="px-4 py-4">
                <span class="rounded-lg px-2.5 py-1 text-xs font-semibold" :class="approvalStatusBadge(lesson.approval_status).cls">
                  {{ approvalStatusBadge(lesson.approval_status).text }}
                </span>
              </td>
              <td class="whitespace-nowrap px-4 py-4 text-slate-500">{{ formatDate(lesson.created_at) }}</td>
              <td class="px-5 py-4">
                <div class="flex justify-end gap-1">
                  <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-blue-50 hover:text-blue-700" title="Xem chi tiết" @click="openDetail(lesson)">
                    <AdminIcon name="eye" :size="17" />
                  </button>
                  <template v-if="lesson.approval_status === 'pending'">
                    <button type="button" class="rounded-lg p-2 text-emerald-600 hover:bg-emerald-50" title="Phê duyệt" @click="approveLesson(lesson)">
                      <AdminIcon name="check" :size="18" />
                    </button>
                    <button type="button" class="rounded-lg p-2 text-rose-600 hover:bg-rose-50" title="Từ chối" @click="selectedLesson = lesson; rejectionReason = ''; dialog = 'reject'">
                      <AdminIcon name="close" :size="18" />
                    </button>
                  </template>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <AppPagination
        :skip="skip"
        :limit="limit"
        :total="pagination?.total || 0"
        :disabled="loading"
        item-label="bài học"
        @change="changePage"
      />
    </div>

    <!-- Detail modal -->
    <AdminModal :model-value="dialog === 'preview'" title="Chi tiết bài học" size="max-w-5xl" @update:model-value="dialog = ''">
      <div v-if="detailLoading" class="space-y-3 py-6">
        <div v-for="i in 4" :key="i" class="h-10 animate-pulse rounded-xl bg-slate-100"></div>
      </div>
      <div v-else-if="selectedLesson" class="space-y-5">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p class="text-xs font-semibold uppercase tracking-wide text-blue-600">{{ selectedLesson.category_name || '—' }}</p>
            <h3 class="mt-1 text-xl font-extrabold text-slate-800">{{ selectedLesson.title }}</h3>
            <p class="mt-1 text-sm text-slate-500">Expert: {{ selectedLesson.creator_name || '—' }} · {{ formatDate(selectedLesson.created_at) }}</p>
          </div>
          <span class="rounded-lg px-3 py-1.5 text-sm font-semibold" :class="approvalStatusBadge(selectedLesson.approval_status).cls">
            {{ approvalStatusBadge(selectedLesson.approval_status).text }}
          </span>
        </div>
        <div v-if="selectedLesson.image">
          <img :src="selectedLesson.image" :alt="selectedLesson.title" class="h-40 w-full rounded-xl bg-slate-50 object-contain sm:h-48" />
        </div>
        <dl class="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div class="rounded-xl bg-slate-50 px-3 py-2.5">
            <dt class="text-xs font-semibold uppercase tracking-wide text-slate-400">Mức độ</dt>
            <dd class="mt-1 text-sm font-semibold text-slate-700">{{ levelLabel(selectedLesson.level) }}</dd>
          </div>
          <div class="rounded-xl bg-slate-50 px-3 py-2.5">
            <dt class="text-xs font-semibold uppercase tracking-wide text-slate-400">Thứ tự</dt>
            <dd class="mt-1 text-sm font-semibold text-slate-700">{{ selectedLesson.order ?? '—' }}</dd>
          </div>
          <div class="rounded-xl bg-slate-50 px-3 py-2.5">
            <dt class="text-xs font-semibold uppercase tracking-wide text-slate-400">Xuất bản</dt>
            <dd class="mt-1 text-sm font-semibold text-slate-700">{{ selectedLesson.is_published ? 'Có' : 'Không' }}</dd>
          </div>
          <div class="rounded-xl bg-slate-50 px-3 py-2.5">
            <dt class="text-xs font-semibold uppercase tracking-wide text-slate-400">Kích hoạt</dt>
            <dd class="mt-1 text-sm font-semibold text-slate-700">{{ selectedLesson.is_active ? 'Đang hoạt động' : 'Chưa kích hoạt' }}</dd>
          </div>
          <div class="rounded-xl bg-slate-50 px-3 py-2.5">
            <dt class="text-xs font-semibold uppercase tracking-wide text-slate-400">Cập nhật</dt>
            <dd class="mt-1 text-sm font-semibold text-slate-700">{{ formatDate(selectedLesson.updated_at) }}</dd>
          </div>
          <div class="rounded-xl bg-slate-50 px-3 py-2.5">
            <dt class="text-xs font-semibold uppercase tracking-wide text-slate-400">Duyệt lúc</dt>
            <dd class="mt-1 text-sm font-semibold text-slate-700">{{ formatDate(selectedLesson.approved_at) }}</dd>
          </div>
        </dl>
        <div>
          <h4 class="text-sm font-bold text-slate-700">Mô tả</h4>
          <p class="mt-1 text-sm leading-6 text-slate-500">{{ selectedLesson.description || 'Chưa có mô tả.' }}</p>
        </div>
        <div v-if="selectedLesson.rejection_reason" class="rounded-xl border border-rose-200 bg-rose-50 p-3">
          <h4 class="text-sm font-bold text-rose-700">Lý do từ chối trước đó</h4>
          <p class="mt-1 text-sm text-rose-600">{{ selectedLesson.rejection_reason }}</p>
        </div>
        <div v-if="selectedLesson.vocabulary?.length">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <h4 class="text-sm font-bold text-slate-700">
              Từ vựng ({{ vocabTotal }} từ<template v-if="vocabPendingCount"> · <span class="text-amber-700">{{ vocabPendingCount }} chờ duyệt</span></template>)
            </h4>
            <button v-if="hasFailedAudio" type="button" class="rounded-lg bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-700 hover:bg-amber-100" :disabled="saving" @click="retryAudio">
              {{ saving ? 'Đang tạo lại…' : 'Tạo audio còn thiếu' }}
            </button>
          </div>
          <div class="mt-2 overflow-hidden rounded-xl border border-slate-200">
            <div class="overflow-x-auto">
              <table class="w-full min-w-[640px] table-fixed text-sm">
                <colgroup><col class="w-[38%]" /><col class="w-[37%]" /><col class="w-[25%]" /></colgroup>
                <thead class="bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                  <tr>
                    <th class="px-4 py-2.5 text-left">Từ vựng</th>
                    <th class="px-4 py-2.5 text-left">Audio</th>
                    <th class="px-4 py-2.5 text-left">Duyệt từ vựng</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-slate-100">
                  <tr v-for="vocab in pagedVocabulary" :key="vocab.id" class="align-top">
                    <td class="px-4 py-3">
                      <div class="flex items-start gap-3">
                        <img v-if="vocab.image_url" :src="vocab.image_url" :alt="vocab.word" loading="lazy" class="h-12 w-12 shrink-0 rounded-lg bg-slate-50 object-cover" />
                        <span v-else class="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-slate-50 text-slate-300"><AdminIcon name="image" :size="18" /></span>
                        <div class="min-w-0">
                          <p class="truncate font-semibold text-slate-800" :title="vocab.word">
                            <span class="mr-1 text-xs font-normal text-slate-400">#{{ vocab.order }}</span>{{ vocab.word }}
                          </p>
                          <p v-if="vocab.pronunciation" class="truncate font-mono text-xs text-slate-500">{{ vocab.pronunciation }}</p>
                          <p class="mt-0.5 text-xs text-slate-400">Tạo {{ formatDate(vocab.created_at) }}</p>
                        </div>
                      </div>
                    </td>
                    <td class="px-4 py-3">
                      <div class="space-y-1.5">
                        <div v-for="kind in audioKinds" :key="kind.type" class="flex flex-wrap items-center gap-1.5">
                          <span class="w-[68px] shrink-0 text-xs font-medium text-slate-500">{{ kind.label }}</span>
                          <span class="rounded-lg px-2 py-0.5 text-xs font-semibold" :class="audioStatusBadge(vocab[`${kind.type}_audio_status`]).cls">
                            {{ audioStatusBadge(vocab[`${kind.type}_audio_status`]).text }}
                          </span>
                          <audio
                            v-if="vocab[`${kind.type}_audio_status`] === 'ready' && vocab[`${kind.type}_audio_url`]"
                            controls
                            :src="vocab[`${kind.type}_audio_url`]"
                            class="h-7 w-full max-w-[180px]"
                            preload="none"
                          ></audio>
                          <button
                            v-else-if="vocab[`${kind.type}_audio_status`] === 'failed'"
                            type="button"
                            class="rounded px-2 py-0.5 text-xs font-semibold text-amber-700 hover:bg-amber-50 disabled:opacity-50"
                            :disabled="!!retryingAudio"
                            @click="retryVocabularyAudio(vocab, kind.type)"
                          >
                            {{ retryingAudio === `${vocab.id}-${kind.type}` ? 'Đang tạo…' : 'Thử lại' }}
                          </button>
                        </div>
                        <p v-if="vocab.tts_provider || vocab.audio_generated_at" class="text-xs text-slate-400">
                          {{ vocab.tts_provider }}<template v-if="vocab.tts_provider && vocab.audio_generated_at"> · </template><template v-if="vocab.audio_generated_at">{{ formatDate(vocab.audio_generated_at) }}</template>
                        </p>
                        <p v-if="vocab.audio_error" class="line-clamp-2 text-xs text-rose-600" :title="vocab.audio_error">{{ vocab.audio_error }}</p>
                      </div>
                    </td>
                    <td class="px-4 py-3">
                      <span class="inline-flex rounded-lg px-2 py-0.5 text-xs font-semibold" :class="vocabApprovalBadge(vocab.approval_status).cls">
                        {{ vocabApprovalBadge(vocab.approval_status).text }}
                      </span>
                      <div class="mt-1.5 flex flex-wrap gap-1">
                        <button
                          v-if="vocab.approval_status !== 'approved'"
                          type="button"
                          class="rounded-lg border border-emerald-200 px-2 py-0.5 text-xs font-semibold text-emerald-700 hover:bg-emerald-50"
                          @click="approveVocabulary(vocab)"
                        >Duyệt</button>
                        <button
                          v-if="vocab.approval_status !== 'rejected'"
                          type="button"
                          class="rounded-lg border border-rose-200 px-2 py-0.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                          @click="openRejectVocab(vocab)"
                        >Từ chối</button>
                      </div>
                      <p v-if="vocab.approval_status === 'rejected' && vocab.rejection_reason" class="mt-1 line-clamp-2 text-xs text-rose-500" :title="vocab.rejection_reason">{{ vocab.rejection_reason }}</p>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <AppPagination
              v-if="vocabTotal > 5"
              :skip="vocabSkip"
              :limit="vocabLimit"
              :total="vocabTotal"
              :page-size-options="[5, 10, 20]"
              item-label="từ vựng"
              @change="changeVocabPage"
            />
          </div>
        </div>
        <p v-else class="text-sm text-slate-400">Bài học này chưa có từ vựng.</p>
      </div>
      <p v-else class="py-8 text-center text-sm text-slate-400">Không tải được chi tiết bài học.</p>
      <template #actions>
        <button type="button" class="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-600" @click="dialog = ''">Đóng</button>
        <template v-if="selectedLesson?.approval_status === 'pending'">
          <button type="button" class="rounded-xl border border-rose-200 px-4 py-2.5 text-sm font-semibold text-rose-700 hover:bg-rose-50" @click="rejectionReason = ''; dialog = 'reject'">Từ chối</button>
          <button type="button" class="rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700" :disabled="saving" @click="approveLesson(selectedLesson)">Phê duyệt</button>
        </template>
      </template>
    </AdminModal>

    <!-- Reject lesson modal -->
    <AdminModal :model-value="dialog === 'reject'" title="Từ chối bài học" @update:model-value="dialog = ''">
      <p class="mb-3 text-sm text-slate-600">Nhập lý do từ chối bài học <strong>{{ selectedLesson?.title }}</strong> để Expert chỉnh sửa lại.</p>
      <textarea v-model.trim="rejectionReason" required rows="4" class="w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-blue-500" placeholder="Nêu rõ nội dung cần bổ sung hoặc chỉnh sửa..." />
      <template #actions>
        <button type="button" class="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold" @click="dialog = ''">Hủy</button>
        <button type="button" class="rounded-xl bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50" :disabled="saving || !rejectionReason.trim()" @click="rejectLesson">{{ saving ? 'Đang lưu…' : 'Xác nhận từ chối' }}</button>
      </template>
    </AdminModal>

    <!-- Reject vocabulary modal -->
    <AdminModal :model-value="dialog === 'reject-vocab'" title="Từ chối từ vựng" @update:model-value="dialog = 'preview'">
      <p class="mb-3 text-sm text-slate-600">Nhập lý do từ chối từ vựng <strong>{{ rejectingVocab?.word }}</strong>. Expert sẽ thấy lý do này và có thể chỉnh sửa lại.</p>
      <textarea v-model.trim="vocabRejectionReason" required rows="3" class="w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-blue-500" placeholder="Nêu lý do để Expert sửa lại từ vựng này..." />
      <template #actions>
        <button type="button" class="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold" @click="dialog = 'preview'">Hủy</button>
        <button type="button" class="rounded-xl bg-rose-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50" :disabled="saving || !vocabRejectionReason.trim()" @click="confirmRejectVocab">{{ saving ? 'Đang lưu…' : 'Xác nhận từ chối' }}</button>
      </template>
    </AdminModal>
  </AdminPageShell>
</template>
