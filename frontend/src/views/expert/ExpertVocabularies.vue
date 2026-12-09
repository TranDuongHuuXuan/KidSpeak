<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppPagination from '../../components/common/AppPagination.vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminModal from '../../components/admin/AdminModal.vue'
import { notifyExpert } from '../../services/expertService'
import { expertLessonService } from '../../services/expertLessonService'
import { expertVocabularyService } from '../../services/expertVocabularyService'
import { toast } from '../../composable/useToast'

const route = useRoute()
const router = useRouter()
// lessonId có thể rỗng khi vào từ menu "Từ vựng" → hiển thị bộ chọn bài học.
const lessonId = computed(() => Number(route.params.lessonId) || null)

const lesson = ref(null)
const myLessons = ref([])
const lessonsLoading = ref(false)
const vocabularies = ref([])
const pagination = ref(null)
const skip = ref(0)
const limit = ref(20)
const loading = ref(false)
const errorMessage = ref('')
const saving = ref(false)

// dialog: '' | 'create' | 'edit'
const dialog = ref('')
const editingVocab = ref(null)
const imageFile = ref(null)
const imagePreview = ref('')
const removeImage = ref(false)

const filters = reactive({ search: '', audio_status: '', approval_status: '' })

const form = reactive({
  word: '',
  pronunciation: '',
  order: 0,
})

// ── Helpers ──────────────────────────────────────────────────────────────────

function messageFrom(error) {
  return error?.message || 'Không thể xử lý yêu cầu.'
}

function clearPreview() {
  if (imagePreview.value.startsWith('blob:')) URL.revokeObjectURL(imagePreview.value)
  imagePreview.value = ''
}

function resetForm() {
  clearPreview()
  editingVocab.value = null
  imageFile.value = null
  removeImage.value = false
  form.word = ''
  form.pronunciation = ''
  form.order = 0
}

function audioBadge(status) {
  return {
    pending:    { text: 'Chờ tạo',    cls: 'bg-slate-100 text-slate-500' },
    generating: { text: 'Đang tạo',   cls: 'bg-blue-50 text-blue-700' },
    ready:      { text: 'Sẵn sàng',   cls: 'bg-emerald-50 text-emerald-700' },
    failed:     { text: 'Lỗi audio',  cls: 'bg-rose-50 text-rose-700' },
  }[status] || { text: 'Chờ tạo', cls: 'bg-slate-100 text-slate-500' }
}

function approvalBadge(status) {
  return {
    pending:  { text: 'Chờ duyệt', cls: 'bg-amber-50 text-amber-700' },
    approved: { text: 'Đã duyệt',  cls: 'bg-emerald-50 text-emerald-700' },
    rejected: { text: 'Bị từ chối', cls: 'bg-rose-50 text-rose-700' },
  }[status] || { text: 'Chờ duyệt', cls: 'bg-amber-50 text-amber-700' }
}

function formatDate(value) {
  return value ? new Intl.DateTimeFormat('vi-VN').format(new Date(value)) : '—'
}

// ── Data loading ─────────────────────────────────────────────────────────────

async function loadLesson() {
  if (!lessonId.value) {
    lesson.value = null
    return
  }
  try {
    const res = await expertLessonService.getLesson(lessonId.value)
    lesson.value = res.data || null
  } catch {
    lesson.value = null
  }
}

// Lưới chọn bài học: nhãn trạng thái duyệt + ảnh lỗi (link hết hạn / bị xoá) thì hiện ô thay thế.
const APPROVAL_BADGE = {
  approved: { label: 'Đã duyệt', tone: 'bg-emerald-50 text-emerald-700' },
  pending: { label: 'Chờ duyệt', tone: 'bg-amber-50 text-amber-700' },
  rejected: { label: 'Bị từ chối', tone: 'bg-rose-50 text-rose-700' },
}
const brokenImages = ref(new Set())
function markBroken(id) {
  brokenImages.value = new Set(brokenImages.value).add(id)
}

async function loadMyLessons() {
  lessonsLoading.value = true
  try {
    const params = { mine: true, limit: 100 }
    if (route.query.category_id) params.category_id = route.query.category_id
    const res = await expertLessonService.listLessons(params)
    myLessons.value = res.data || []
  } catch (error) {
    myLessons.value = []
    notifyExpert(messageFrom(error), 'error')
  } finally {
    lessonsLoading.value = false
  }
}

function selectLesson(event) {
  const id = Number(event.target.value)
  if (!id) {
    router.push({ name: 'ExpertVocabulary', query: route.query.category_id ? { category_id: route.query.category_id } : {} })
    return
  }
  router.push({ name: 'ExpertLessonVocabularies', params: { lessonId: id } })
}

async function loadVocabularies() {
  if (!lessonId.value) {
    vocabularies.value = []
    pagination.value = null
    return
  }
  loading.value = true
  errorMessage.value = ''
  const params = { skip: skip.value, limit: limit.value }
  if (filters.search.trim()) params.search = filters.search.trim()
  if (filters.audio_status) params.audio_status = filters.audio_status
  if (filters.approval_status) params.approval_status = filters.approval_status
  try {
    const res = await expertVocabularyService.list(lessonId.value, params)
    const total = res.pagination?.total ?? 0
    // Trang hiện tại bị trống (vd: vừa xóa từ cuối của trang) → lùi về trang cuối còn dữ liệu.
    if (!res.data?.length && skip.value > 0 && total > 0) {
      skip.value = Math.floor((total - 1) / limit.value) * limit.value
      loading.value = false
      return loadVocabularies()
    }
    vocabularies.value = res.data || []
    pagination.value = res.pagination || null
  } catch (error) {
    vocabularies.value = []
    errorMessage.value = messageFrom(error)
  } finally {
    loading.value = false
  }
}

async function loadPage() {
  skip.value = 0
  await Promise.all([loadLesson(), loadVocabularies()])
}

function changePage({ skip: nextSkip, limit: nextLimit }) {
  skip.value = nextSkip
  limit.value = nextLimit
  loadVocabularies()
}

function applyFilters() {
  skip.value = 0
  loadVocabularies()
}

// ── Image handling ────────────────────────────────────────────────────────────

function selectImage(event) {
  const file = event.target.files?.[0]
  if (!file) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
    notifyExpert('Chỉ hỗ trợ ảnh JPG, PNG hoặc WEBP.', 'error')
    event.target.value = ''
    return
  }
  if (file.size > 5 * 1024 * 1024) {
    notifyExpert('Ảnh không được vượt quá 5 MiB.', 'error')
    event.target.value = ''
    return
  }
  clearPreview()
  imageFile.value = file
  imagePreview.value = URL.createObjectURL(file)
  removeImage.value = false
}

function clearSelectedImage() {
  clearPreview()
  // Đang có ảnh mới chọn → bỏ ảnh mới, quay lại ảnh cũ.
  if (imageFile.value) {
    imageFile.value = null
    if (editingVocab.value?.image_url && !removeImage.value) imagePreview.value = editingVocab.value.image_url
    return
  }
  // Không có ảnh mới → đánh dấu xóa ảnh hiện tại (chỉ khi sửa).
  if (editingVocab.value?.image_url) removeImage.value = true
}

// ── CRUD ─────────────────────────────────────────────────────────────────────

function openCreate() {
  if (!lessonId.value) {
    notifyExpert('Vui lòng chọn bài học trước khi thêm từ vựng.', 'error')
    return
  }
  resetForm()
  const maxOrder = vocabularies.value.reduce((max, item) => Math.max(max, item.order || 0), 0)
  form.order = vocabularies.value.length ? maxOrder + 1 : 0
  dialog.value = 'create'
}

function openEdit(vocab) {
  resetForm()
  editingVocab.value = vocab
  form.word = vocab.word
  form.pronunciation = vocab.pronunciation || ''
  form.order = vocab.order
  imagePreview.value = vocab.image_url || ''
  dialog.value = 'edit'
}

function closeDialog() {
  dialog.value = ''
  resetForm()
}

async function saveVocabulary() {
  if (saving.value) return
  if (!form.word.trim()) {
    notifyExpert('Tên từ vựng không được để trống.', 'error')
    return
  }
  if (!Number.isInteger(Number(form.order)) || Number(form.order) < 0) {
    notifyExpert('Thứ tự hiển thị phải là số nguyên không âm.', 'error')
    return
  }
  saving.value = true
  const payload = {
    word: form.word.trim(),
    pronunciation: form.pronunciation.trim() || undefined,
    order: Number(form.order),
    image: imageFile.value,
  }
  try {
    if (editingVocab.value) {
      if (removeImage.value && !imageFile.value) payload.remove_image = true
      await expertVocabularyService.update(lessonId.value, editingVocab.value.id, payload)
      notifyExpert('Đã cập nhật từ vựng. Trạng thái: Chờ duyệt.')
    } else {
      await expertVocabularyService.create(lessonId.value, payload)
      notifyExpert('Đã thêm từ vựng. Trạng thái: Chờ duyệt.')
    }
    closeDialog()
    await loadVocabularies()
  } catch (error) {
    notifyExpert(messageFrom(error), 'error')
  } finally {
    saving.value = false
  }
}

async function deleteVocabulary(vocab) {
  if (!await toast.confirm(
    `Xóa từ vựng "${vocab.word}"? Thao tác này không thể hoàn tác.`,
    { title: 'Xác nhận xóa', confirmText: 'Xóa', tone: 'danger' }
  )) return
  try {
    await expertVocabularyService.remove(lessonId.value, vocab.id)
    notifyExpert('Đã xóa từ vựng.')
    await loadVocabularies()
  } catch (error) {
    notifyExpert(messageFrom(error), 'error')
  }
}

const audioKinds = [
  { type: 'spelling', label: 'Đánh vần' },
  { type: 'normal', label: 'Đọc thường' },
]

async function retryAudio(vocab, audioType) {
  try {
    await expertVocabularyService.retryAudio(lessonId.value, vocab.id, audioType)
    notifyExpert('Đã yêu cầu tạo lại audio.')
    await loadVocabularies()
  } catch (error) {
    notifyExpert(messageFrom(error), 'error')
  }
}

// ── Xem trước tách tiếng (âm đầu + vần + thanh) ─────────────────────────────
const syllablePreview = ref(null) // { syllables[], warnings[] }
let syllableTimer = null
let syllableRequest = 0

const TONE_STYLE = {
  ngang: 'bg-slate-100 text-slate-600',
  huyen: 'bg-sky-50 text-sky-700',
  sac: 'bg-amber-50 text-amber-700',
  hoi: 'bg-violet-50 text-violet-700',
  nga: 'bg-pink-50 text-pink-700',
  nang: 'bg-emerald-50 text-emerald-700',
}

watch(
  () => (dialog.value ? form.word : ''),
  (word) => {
    clearTimeout(syllableTimer)
    const requestId = ++syllableRequest
    if (!word?.trim()) {
      syllablePreview.value = null
      return
    }
    syllableTimer = setTimeout(async () => {
      try {
        const response = await expertVocabularyService.analyzeSyllables(word.trim())
        if (requestId === syllableRequest) syllablePreview.value = response?.data || null
      } catch {
        if (requestId === syllableRequest) syllablePreview.value = null
      }
    }, 350)
  },
)

// ── Lifecycle ─────────────────────────────────────────────────────────────────
onMounted(() => {
  loadMyLessons()
  loadPage()
})
watch(lessonId, () => {
  closeDialog()
  loadPage()
})
watch(() => route.query.category_id, loadMyLessons)
onBeforeUnmount(() => {
  clearPreview()
  clearTimeout(syllableTimer)
})
</script>

<template>
  <section class="space-y-5 p-4 sm:p-7 lg:p-8">
    <!-- Breadcrumb -->
    <nav class="flex items-center gap-2 text-sm text-slate-500" aria-label="Breadcrumb">
      <RouterLink :to="{ name: 'ExpertLessons' }" class="font-semibold text-blue-600 hover:text-blue-700">Quản lý bài học</RouterLink>
      <template v-if="lessonId">
        <span>/</span>
        <span class="max-w-[200px] truncate font-medium text-slate-700">{{ lesson?.title || `Bài học #${lessonId}` }}</span>
      </template>
      <span>/</span>
      <span class="text-slate-400">Từ vựng</span>
    </nav>

    <!-- Header -->
    <header class="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <p class="text-sm font-semibold text-blue-600">{{ lesson?.category_name || 'Quản lý từ vựng' }}</p>
        <h1 class="mt-1 text-2xl font-extrabold text-slate-800 sm:text-3xl">
          {{ lessonId ? (lesson?.title || `Bài học #${lessonId}`) : 'Từ vựng' }}
        </h1>
        <p class="mt-2 text-sm text-slate-500">Thêm, sửa, xóa từ vựng của bài học. Audio phát âm mẫu sẽ được tạo khi bài học được duyệt.</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <label class="min-w-[220px]">
          <span class="sr-only">Chọn bài học</span>
          <select
            :value="lessonId || ''"
            :disabled="lessonsLoading"
            class="h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-700"
            aria-label="Chọn bài học"
            @change="selectLesson"
          >
            <option value="">{{ lessonsLoading ? 'Đang tải bài học…' : '— Chọn bài học —' }}</option>
            <option v-if="lessonId && !myLessons.some(l => l.id === lessonId)" :value="lessonId">
              {{ lesson?.title || `Bài học #${lessonId}` }}
            </option>
            <option v-for="item in myLessons" :key="item.id" :value="item.id">{{ item.title }}</option>
          </select>
        </label>
        <button
          type="button"
          class="inline-flex h-11 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
          :disabled="!lessonId"
          @click="openCreate"
        >
          <AdminIcon name="plus" :size="18" /> Thêm từ vựng
        </button>
      </div>
    </header>

    <!-- No lesson selected: lưới bài học có ảnh -->
    <section v-if="!lessonId" aria-labelledby="lesson-grid-heading" class="space-y-4">
      <div class="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h3 id="lesson-grid-heading" class="font-bold text-slate-800">Chọn một bài học để quản lý từ vựng</h3>
          <p class="mt-1 text-xs text-slate-500">{{ lessonsLoading ? 'Đang tải bài học…' : `${myLessons.length} bài học` }}</p>
        </div>
      </div>

      <div v-if="lessonsLoading && !myLessons.length" class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <div v-for="index in 8" :key="index" class="overflow-hidden rounded-2xl border border-slate-200 bg-white">
          <div class="aspect-[4/3] animate-pulse bg-slate-100"></div>
          <div class="space-y-2 p-4"><div class="h-4 w-3/4 animate-pulse rounded bg-slate-100"></div><div class="h-3 w-1/2 animate-pulse rounded bg-slate-100"></div></div>
        </div>
      </div>

      <div v-else-if="!myLessons.length" class="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-16 text-center">
        <AdminIcon name="book" :size="28" class="mx-auto text-slate-300" />
        <p class="mt-3 font-semibold text-slate-600">Bạn chưa có bài học nào</p>
        <RouterLink :to="{ name: 'ExpertLessons' }" class="mt-1 inline-block text-sm font-semibold text-blue-600 hover:text-blue-700">Tạo bài học</RouterLink>
      </div>

      <ul v-else class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <li v-for="item in myLessons" :key="item.id">
          <RouterLink
            :to="{ name: 'ExpertLessonVocabularies', params: { lessonId: item.id } }"
            class="group flex h-full flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-md focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-200"
          >
            <div class="relative aspect-[4/3] overflow-hidden bg-slate-50">
              <img
                v-if="item.image && !brokenImages.has(item.id)"
                :src="item.image"
                :alt="`Ảnh minh hoạ bài học ${item.title}`"
                loading="lazy"
                class="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                @error="markBroken(item.id)"
              />
              <div v-else class="flex h-full w-full items-center justify-center text-slate-300" aria-hidden="true">
                <AdminIcon name="image" :size="36" />
              </div>
              <span
                class="absolute left-2 top-2 rounded-full px-2 py-0.5 text-[10px] font-semibold shadow-sm"
                :class="APPROVAL_BADGE[item.approval_status]?.tone || 'bg-white/90 text-slate-600'"
              >{{ APPROVAL_BADGE[item.approval_status]?.label || item.approval_status }}</span>
            </div>
            <div class="flex flex-1 flex-col p-4">
              <p class="line-clamp-2 font-semibold text-slate-800 group-hover:text-blue-700">{{ item.title }}</p>
              <p class="mt-1 truncate text-xs text-slate-500">{{ item.category_name || 'Chưa có chủ đề' }}</p>
              <span class="mt-auto inline-flex items-center gap-1 pt-3 text-xs font-semibold text-blue-600">Quản lý từ vựng <AdminIcon name="arrow" :size="13" /></span>
            </div>
          </RouterLink>
        </li>
      </ul>
    </section>

    <template v-else>

    <!-- Lesson approval warning -->
    <div
      v-if="lesson && lesson.approval_status !== 'approved'"
      class="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-700"
      role="alert"
    >
      <AdminIcon name="clock" :size="18" class="mt-0.5 shrink-0" />
      <div>
        <p class="font-semibold">
          Bài học chưa được Admin duyệt
          <span v-if="lesson.approval_status === 'rejected'" class="text-rose-700">(Bị từ chối)</span>
        </p>
        <p class="mt-0.5 text-xs">
          Từ vựng sẽ hiển thị sau khi bài học được phê duyệt và kích hoạt.
          <span v-if="lesson.rejection_reason" class="block mt-1">Lý do từ chối: <em>{{ lesson.rejection_reason }}</em></span>
        </p>
      </div>
    </div>

    <!-- Filters -->
    <form
      class="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-4"
      @submit.prevent="applyFilters"
    >
      <label class="sm:col-span-2">
        <span class="sr-only">Tìm kiếm</span>
        <input
          v-model="filters.search"
          type="search"
          placeholder="Tìm từ vựng…"
          class="h-10 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-blue-500"
        />
      </label>
      <select
        v-model="filters.approval_status"
        aria-label="Lọc theo trạng thái duyệt"
        class="h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-700"
      >
        <option value="">Mọi trạng thái duyệt</option>
        <option value="pending">Chờ duyệt</option>
        <option value="approved">Đã duyệt</option>
        <option value="rejected">Bị từ chối</option>
      </select>
      <div class="flex gap-2">
        <select
          v-model="filters.audio_status"
          aria-label="Lọc theo audio"
          class="h-10 flex-1 rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-700"
        >
          <option value="">Mọi audio</option>
          <option value="pending">Chờ tạo</option>
          <option value="generating">Đang tạo</option>
          <option value="ready">Sẵn sàng</option>
          <option value="failed">Lỗi</option>
        </select>
        <button type="submit" class="rounded-xl bg-slate-800 px-3 text-sm font-semibold text-white">Lọc</button>
      </div>
    </form>

    <!-- Error -->
    <div
      v-if="errorMessage"
      role="alert"
      class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
    >
      <span>{{ errorMessage }}</span>
      <button type="button" class="font-semibold underline" @click="loadVocabularies">Thử lại</button>
    </div>

    <!-- Table card -->
    <div class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div class="flex items-center justify-between border-b border-slate-100 px-5 py-4">
        <div>
          <h2 class="font-bold text-slate-800">Danh sách từ vựng</h2>
          <p class="mt-1 text-xs text-slate-500">{{ pagination?.total || 0 }} từ vựng</p>
        </div>
      </div>

      <!-- Skeleton -->
      <div v-if="loading" class="space-y-3 p-5" aria-live="polite">
        <div v-for="i in 5" :key="i" class="h-14 animate-pulse rounded-xl bg-slate-100"></div>
      </div>

      <!-- Empty -->
      <div v-else-if="!vocabularies.length && !errorMessage" class="px-5 py-16 text-center">
        <AdminIcon name="book" :size="28" class="mx-auto text-slate-300" />
        <p class="mt-3 font-semibold text-slate-600">Chưa có từ vựng nào</p>
        <p class="mt-1 text-sm text-slate-400">Nhấn "Thêm từ vựng" để bắt đầu.</p>
      </div>

      <!-- Data table -->
      <div v-else class="overflow-x-auto">
        <table class="w-full min-w-[1000px] text-left text-sm">
          <thead class="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
            <tr>
              <th class="px-5 py-3">Từ vựng</th>
              <th class="px-4 py-3">Phiên âm</th>
              <th class="px-4 py-3">Hình ảnh</th>
              <th class="px-4 py-3">Audio</th>
              <th class="px-4 py-3">Thứ tự</th>
              <th class="px-4 py-3">Trạng thái duyệt</th>
              <th class="px-4 py-3">Ngày tạo</th>
              <th class="px-5 py-3 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="vocab in vocabularies" :key="vocab.id" class="hover:bg-slate-50/70">
              <!-- Word -->
              <td class="px-5 py-3.5">
                <p class="font-semibold text-slate-800">{{ vocab.word }}</p>
                <p class="mt-0.5 text-xs text-slate-400">#{{ vocab.id }}</p>
              </td>

              <!-- IPA -->
              <td class="px-4 py-3.5 text-slate-500 font-mono text-xs">{{ vocab.pronunciation || '—' }}</td>

              <!-- Image -->
              <td class="px-4 py-3.5">
                <img
                  v-if="vocab.image_url"
                  :src="vocab.image_url"
                  :alt="vocab.word"
                  class="h-10 w-10 rounded-lg object-cover"
                />
                <span v-else class="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-100 text-slate-400">
                  <AdminIcon name="image" :size="16" />
                </span>
              </td>

              <!-- Audio -->
              <td class="px-4 py-3.5">
                <div class="flex flex-col gap-1.5">
                  <div v-for="kind in audioKinds" :key="kind.type" class="flex flex-wrap items-center gap-1.5">
                    <span class="w-[68px] text-xs font-medium text-slate-500">{{ kind.label }}</span>
                    <span
                      class="w-fit rounded-lg px-2 py-0.5 text-xs font-semibold"
                      :class="audioBadge(vocab[`${kind.type}_audio_status`]).cls"
                    >
                      {{ audioBadge(vocab[`${kind.type}_audio_status`]).text }}
                    </span>
                    <audio
                      v-if="vocab[`${kind.type}_audio_status`] === 'ready' && vocab[`${kind.type}_audio_url`]"
                      controls
                      :src="vocab[`${kind.type}_audio_url`]"
                      class="h-7 w-32"
                      preload="none"
                    ></audio>
                    <button
                      v-else-if="vocab[`${kind.type}_audio_status`] === 'failed'"
                      type="button"
                      class="w-fit rounded px-2 py-0.5 text-xs font-semibold text-amber-700 hover:bg-amber-50"
                      @click="retryAudio(vocab, kind.type)"
                    >
                      Tạo lại
                    </button>
                  </div>
                  <p v-if="vocab.audio_error && vocab.audio_status === 'failed'" class="text-xs text-rose-500 max-w-[180px] truncate" :title="vocab.audio_error">{{ vocab.audio_error }}</p>
                </div>
              </td>

              <!-- Order -->
              <td class="px-4 py-3.5 text-slate-500">{{ vocab.order }}</td>

              <!-- Approval status -->
              <td class="px-4 py-3.5">
                <div class="flex flex-col gap-1">
                  <span
                    class="w-fit rounded-lg px-2.5 py-1 text-xs font-semibold"
                    :class="approvalBadge(vocab.approval_status).cls"
                  >
                    {{ approvalBadge(vocab.approval_status).text }}
                  </span>
                  <p
                    v-if="vocab.approval_status === 'rejected' && vocab.rejection_reason"
                    class="max-w-[180px] truncate text-xs text-rose-500"
                    :title="vocab.rejection_reason"
                  >
                    {{ vocab.rejection_reason }}
                  </p>
                </div>
              </td>

              <!-- Date -->
              <td class="whitespace-nowrap px-4 py-3.5 text-slate-400">{{ formatDate(vocab.created_at) }}</td>

              <!-- Actions -->
              <td class="px-5 py-3.5">
                <div class="flex justify-end gap-1">
                  <button
                    type="button"
                    class="rounded-lg p-2 text-slate-500 hover:bg-blue-50 hover:text-blue-700"
                    :aria-label="`Sửa ${vocab.word}`"
                    title="Chỉnh sửa"
                    @click="openEdit(vocab)"
                  >
                    <AdminIcon name="edit" :size="17" />
                  </button>
                  <button
                    type="button"
                    class="rounded-lg p-2 text-slate-500 hover:bg-rose-50 hover:text-rose-700"
                    :aria-label="`Xóa ${vocab.word}`"
                    title="Xóa"
                    @click="deleteVocabulary(vocab)"
                  >
                    <AdminIcon name="delete" :size="17" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Pagination -->
      <AppPagination
        :skip="skip"
        :limit="limit"
        :total="pagination?.total || 0"
        :disabled="loading"
        item-label="từ vựng"
        @change="changePage"
      />
    </div>
    </template>

    <!-- Create / Edit modal -->
    <AdminModal
      :model-value="dialog === 'create' || dialog === 'edit'"
      :title="dialog === 'edit' ? 'Chỉnh sửa từ vựng' : 'Thêm từ vựng'"
      size="max-w-xl"
      @update:model-value="closeDialog"
      @submit="saveVocabulary"
    >
      <div class="space-y-4">
        <p class="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700">
          Từ vựng
          <template v-if="dialog === 'create'">mới</template>
          <template v-else>đã chỉnh sửa</template>
          sẽ có trạng thái <strong>Chờ duyệt</strong> cho đến khi Admin phê duyệt.
        </p>

        <!-- Rejection reason (edit mode, rejected vocab) -->
        <div
          v-if="dialog === 'edit' && editingVocab?.approval_status === 'rejected' && editingVocab?.rejection_reason"
          class="rounded-xl border border-rose-200 bg-rose-50 p-3"
        >
          <p class="text-xs font-semibold text-rose-700">Lý do bị từ chối:</p>
          <p class="mt-1 text-sm text-rose-600">{{ editingVocab.rejection_reason }}</p>
        </div>

        <label class="block text-sm font-semibold text-slate-700">
          Từ vựng <span class="text-rose-500">*</span>
          <input
            v-model.trim="form.word"
            required
            maxlength="200"
            class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 font-normal outline-none focus:border-blue-500"
            placeholder="Nhập từ vựng..."
          />
        </label>

        <!-- Xem trước cách bé được hướng dẫn đánh vần -->
        <div v-if="syllablePreview?.syllables?.length" class="rounded-xl border border-slate-200 bg-slate-50 p-3">
          <p class="text-xs font-semibold text-slate-500">Tách tiếng để hướng dẫn bé</p>
          <div class="mt-2 flex flex-wrap gap-2">
            <div
              v-for="(syllable, index) in syllablePreview.syllables"
              :key="`${syllable.text}-${index}`"
              class="rounded-lg border bg-white px-2.5 py-1.5"
              :class="syllable.valid ? 'border-slate-200' : 'border-amber-300'"
            >
              <p class="text-base font-bold text-slate-800">{{ syllable.text }}</p>
              <div v-if="syllable.valid" class="mt-1 flex flex-wrap items-center gap-1 text-[11px] font-semibold">
                <span v-if="syllable.initial" class="rounded bg-blue-50 px-1.5 py-0.5 text-blue-700" title="Âm đầu">{{ syllable.initial }}</span>
                <span class="rounded bg-orange-50 px-1.5 py-0.5 text-orange-700" title="Vần">{{ syllable.rhyme }}</span>
                <span class="rounded px-1.5 py-0.5" :class="TONE_STYLE[syllable.tone]" title="Thanh điệu">thanh {{ syllable.tone_name }}</span>
              </div>
              <p class="mt-1 text-[11px] text-slate-500">{{ syllable.spelling.join(' – ') }}</p>
            </div>
          </div>
          <p v-for="warning in syllablePreview.warnings" :key="warning" class="mt-2 text-xs text-amber-700">⚠ {{ warning }}</p>
        </div>

        <label class="block text-sm font-semibold text-slate-700">
          Thứ tự hiển thị
          <input
            v-model.number="form.order"
            type="number"
            min="0"
            step="1"
            class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 font-normal outline-none focus:border-blue-500"
          />
        </label>

        <div>
          <label class="block text-sm font-semibold text-slate-700">Hình ảnh minh họa</label>
          <input
            type="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            class="mt-2 block w-full text-sm text-slate-500 file:mr-3 file:rounded-lg file:border-0 file:bg-blue-50 file:px-3 file:py-2 file:font-semibold file:text-blue-700"
            @change="selectImage"
          />
          <div v-if="imagePreview" class="mt-3 flex items-center gap-3">
            <img :src="imagePreview" alt="Ảnh xem trước" class="h-16 w-16 rounded-xl object-cover" />
            <button type="button" class="text-xs font-semibold text-rose-600 hover:text-rose-700" @click="clearSelectedImage">
              {{ imageFile ? 'Bỏ ảnh đã chọn' : 'Xóa ảnh hiện tại' }}
            </button>
          </div>
          <p v-else-if="removeImage" class="mt-2 text-xs text-rose-600">Ảnh hiện tại sẽ bị xóa khi lưu.</p>
          <p v-else class="mt-1 text-xs text-slate-400">JPG, PNG, WEBP · tối đa 5 MiB</p>
        </div>
      </div>

      <template #actions>
        <!-- Nút "Hủy" đã có sẵn trong AdminModal -->
        <button
          type="button"
          class="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50"
          :disabled="saving"
          @click="saveVocabulary"
        >
          {{ saving ? 'Đang lưu…' : (dialog === 'edit' ? 'Cập nhật' : 'Thêm từ vựng') }}
        </button>
      </template>
    </AdminModal>
  </section>
</template>
