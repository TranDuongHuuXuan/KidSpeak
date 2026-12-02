<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import ResourceCard from '../../components/resources/ResourceCard.vue'
import ResourceCreateModal from '../../components/resources/ResourceCreateModal.vue'
import ResourceTypeIcon from '../../components/resources/ResourceTypeIcon.vue'
import ResourceUpdateModal from '../../components/resources/ResourceUpdateModal.vue'
import ResourceAttachModal from '../../components/resources/ResourceAttachModal.vue'
import ResourcePreviewModal from '../../components/resources/ResourcePreviewModal.vue'
import { TONE_CLASS } from '../../components/resources/resourceTheme'
import { RESOURCE_TYPES, describeTarget, typeOf } from '../../components/resources/resourceConfig'
import { learningResourceService } from '../../services/learningResourceService'
import { expertLessonService } from '../../services/expertLessonService'
import { toast } from '../../composable/useToast'

const STATUS_OPTIONS = [
  { value: 'unused', label: 'Chưa sử dụng' },
  { value: 'pending', label: 'Chờ duyệt' },
  { value: 'approved', label: 'Đã duyệt' },
  { value: 'rejected', label: 'Từ chối' },
]

const route = useRoute()
const router = useRouter()

// Loại đang mở lưu trên URL (?type=image) để tải lại trang vẫn giữ nguyên
const activeType = computed(() => (RESOURCE_TYPES.some((t) => t.key === route.query.type) ? route.query.type : null))
const activeMeta = computed(() => (activeType.value ? typeOf(activeType.value) : null))

// ── Số lượng theo loại (6 thẻ) ──────────────────────────────────────────────
const counts = ref({})
const countsLoaded = ref(false)

async function loadSummary() {
  try {
    counts.value = await learningResourceService.summary()
    countsLoaded.value = true
  } catch {
    countsLoaded.value = false
  }
}

// ── Danh sách theo loại + bộ lọc + phân trang ───────────────────────────────
const items = ref([])
const total = ref(0)
const skip = ref(0)
const limit = ref(12)
const loading = ref(false)
const errorMessage = ref('')
const keyword = ref('')
const statusFilter = ref('')
const categoryFilter = ref('')
const lessonFilter = ref('')
const categories = ref([])
const lessons = ref([])
const hasFilters = computed(() => Boolean(keyword.value.trim() || statusFilter.value || categoryFilter.value || lessonFilter.value))
let requestId = 0
let searchTimer = null

async function loadList() {
  if (!activeMeta.value) return
  const current = ++requestId
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await learningResourceService.list({
      resourceType: activeMeta.value.apiType,
      status: statusFilter.value,
      categoryId: categoryFilter.value,
      lessonId: lessonFilter.value,
      search: keyword.value.trim(),
      skip: skip.value,
      limit: limit.value,
    })
    if (current !== requestId) return
    items.value = result.items
    total.value = result.pagination?.total ?? result.items.length
  } catch (error) {
    if (current !== requestId) return
    items.value = []
    total.value = 0
    errorMessage.value = error?.message || 'Không thể tải danh sách học liệu.'
  } finally {
    if (current === requestId) loading.value = false
  }
}

async function loadCategories() {
  if (categories.value.length) return
  try {
    const response = await expertLessonService.listCategories({ skip: 0, limit: 100 })
    categories.value = response?.data || []
  } catch {
    categories.value = []
  }
}

async function loadLessons() {
  try {
    const params = { skip: 0, limit: 100 }
    if (categoryFilter.value) params.category_id = categoryFilter.value
    const response = await expertLessonService.listLessons(params)
    lessons.value = response?.data || []
  } catch {
    lessons.value = []
  }
}

function resetFilters() {
  keyword.value = ''
  statusFilter.value = ''
  categoryFilter.value = ''
  lessonFilter.value = ''
}

function reloadFromFirstPage() {
  skip.value = 0
  loadList()
}

watch(activeType, (type) => {
  resetFilters()
  items.value = []
  total.value = 0
  skip.value = 0
  if (type) {
    loadList()
    loadCategories()
    loadLessons()
  }
}, { immediate: true })

watch(statusFilter, reloadFromFirstPage)
watch(lessonFilter, reloadFromFirstPage)
watch(categoryFilter, () => {
  // Đổi chủ đề → danh sách bài học lọc theo chủ đề đó, bỏ bài học đã chọn
  lessonFilter.value = ''
  loadLessons()
  reloadFromFirstPage()
})
watch(keyword, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(reloadFromFirstPage, 350)
})

function onPage({ skip: nextSkip, limit: nextLimit }) {
  skip.value = nextSkip
  limit.value = nextLimit
  loadList()
}

function openType(key) {
  router.push({ query: { ...route.query, type: key } })
}

function backToTypes() {
  const { type: _type, ...rest } = route.query
  router.push({ query: rest })
}

onMounted(loadSummary)
onBeforeUnmount(() => clearTimeout(searchTimer))

// ── Tạo kho học liệu ─────────────────────────────────────────────────────────
const createOpen = ref(false)
const creating = ref(false)

async function onCreate(payload) {
  creating.value = true
  try {
    const created = await learningResourceService.create(payload)
    createOpen.value = false
    toast.success('Đã tạo học liệu', `“${created.name}” đã được thêm vào kho.`)
    resetFilters()
    skip.value = 0
    await Promise.all([loadList(), loadSummary()])
  } catch (error) {
    toast.error('Không thể tạo học liệu', error?.message || 'Vui lòng thử lại.')
  } finally {
    creating.value = false
  }
}

function replaceItem(updated) {
  items.value = items.value.map((item) => (item.id === updated.id ? updated : item))
}

// ── Đính kèm vào chủ đề / từ vựng (tạo yêu cầu duyệt) ──────────────────────
const attachTarget = ref(null)
const attachOpen = ref(false)

function openAttach(resource) {
  attachTarget.value = resource
  attachOpen.value = true
}

function onAttached(updated) {
  replaceItem(updated)
  const target = describeTarget(updated.latestUsage)
  if (updated.status === 'approved') {
    toast.success('Đã đính kèm học liệu', `“${updated.name}” → ${target}.`)
  } else {
    toast.success('Đã gửi yêu cầu duyệt', `“${updated.name}” → ${target}. Chờ Admin duyệt.`)
  }
}

// ── Xem file + mọi nơi đã đính kèm ──────────────────────────────────────────
const previewTarget = ref(null)
const previewOpen = ref(false)

function openPreview(resource) {
  previewTarget.value = resource
  previewOpen.value = true
}

// ── Gửi duyệt lại sau khi bị từ chối ────────────────────────────────────────
const resubmittingId = ref(null)

async function resubmit(resource) {
  const usage = resource.latestUsage
  if (!usage || resubmittingId.value) return
  resubmittingId.value = resource.id
  try {
    const updated = await learningResourceService.resubmit(usage.id)
    replaceItem(updated)
    toast.success('Đã gửi duyệt lại', `“${updated.name}” đang chờ Admin duyệt.`)
  } catch (error) {
    toast.error('Không thể gửi duyệt lại', error?.message || 'Vui lòng thử lại.')
  } finally {
    resubmittingId.value = null
  }
}

// ── Xóa học liệu (học liệu đã duyệt đính kèm chỉ còn thao tác này) ──────────
const removingId = ref(null)

async function removeResource(resource) {
  if (removingId.value) return
  const confirmed = await toast.confirm(
    `Xóa “${resource.name}”? Học liệu sẽ bị gỡ khỏi mọi chủ đề / từ vựng đã đính kèm và không thể khôi phục.`,
    { title: 'Xóa học liệu', confirmText: 'Xóa', tone: 'danger' },
  )
  if (!confirmed) return
  removingId.value = resource.id
  try {
    await learningResourceService.remove(resource.id)
    toast.success('Đã xóa học liệu', `“${resource.name}” đã được xóa.`)
    // Trang hiện tại hết mục → lùi một trang
    if (items.value.length === 1 && skip.value > 0) skip.value = Math.max(0, skip.value - limit.value)
    await Promise.all([loadList(), loadSummary()])
  } catch (error) {
    toast.error('Không thể xóa học liệu', error?.message || 'Vui lòng thử lại.')
  } finally {
    removingId.value = null
  }
}

// ── Cập nhật tên / thay file ────────────────────────────────────────────────
const updateTarget = ref(null)
const updateOpen = ref(false)
const updating = ref(false)

async function onSave({ id, name, file }) {
  updating.value = true
  try {
    const { item, message } = await learningResourceService.update(id, { name, file })
    replaceItem(item)
    updateOpen.value = false
    toast.success('Đã cập nhật học liệu', message || `“${item.name}” đã được lưu.`)
  } catch (error) {
    toast.error('Không thể cập nhật học liệu', error?.message || 'Vui lòng thử lại.')
  } finally {
    updating.value = false
  }
}

function openUpdate(resource) {
  updateTarget.value = resource
  updateOpen.value = true
}
</script>

<template>
  <section class="space-y-6 p-4 sm:p-7 lg:p-8">
    <header class="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div class="min-w-0">
        <p class="text-sm font-semibold text-blue-600">Tương tác &amp; học liệu</p>
        <h1 class="mt-1 text-2xl font-extrabold text-slate-800 sm:text-3xl">Kho học liệu</h1>
        <p class="mt-2 text-sm text-slate-500">
          {{ activeMeta ? `Quản lý ${activeMeta.label.toLowerCase()} dùng cho bài học và từ vựng.` : 'Chọn một loại học liệu để xem và tạo mới.' }}
        </p>
      </div>
      <!-- Chỉ hiện khi đã chọn 1 trong 6 loại -->
      <button v-if="activeMeta" type="button" class="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700" @click="createOpen = true">
        <AdminIcon name="plus" :size="18" /> Tạo kho học liệu
      </button>
    </header>

    <!-- Màn chính: 6 loại -->
    <div v-if="!activeMeta" class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      <button
        v-for="type in RESOURCE_TYPES"
        :key="type.key"
        type="button"
        class="group flex items-center gap-4 rounded-2xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-md"
        @click="openType(type.key)"
      >
        <span class="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl" :class="[TONE_CLASS[type.tone].bg, TONE_CLASS[type.tone].text]"><ResourceTypeIcon :type="type.key" :size="30" /></span>
        <span class="min-w-0 flex-1">
          <span class="block text-lg font-bold text-slate-800">{{ type.label }}</span>
          <span class="mt-0.5 block text-sm text-slate-500">{{ countsLoaded ? `${counts[type.apiType] || 0} học liệu` : '— học liệu' }}</span>
          <span v-if="type.needsApproval" class="mt-1.5 inline-block rounded-md bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">Cần Admin duyệt</span>
        </span>
        <AdminIcon name="arrow" :size="18" class="text-slate-300 transition group-hover:text-blue-500" />
      </button>
    </div>

    <!-- Danh sách theo loại -->
    <template v-else>
      <div class="flex flex-wrap items-center gap-3">
        <button type="button" class="inline-flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-600 hover:bg-slate-50" @click="backToTypes"><AdminIcon name="back" :size="16" /> Tất cả loại</button>
        <h2 class="flex items-center gap-2 text-lg font-bold text-slate-800">
          <span class="flex h-9 w-9 items-center justify-center rounded-lg" :class="[TONE_CLASS[activeMeta.tone].bg, TONE_CLASS[activeMeta.tone].text]"><ResourceTypeIcon :type="activeType" :size="20" /></span>
          {{ activeMeta.label }} <span class="text-sm font-medium text-slate-400">({{ total }})</span>
        </h2>
      </div>

      <div class="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 xl:grid-cols-[minmax(0,1.4fr)_repeat(3,minmax(0,1fr))_auto]">
        <label class="relative">
          <span class="sr-only">Tìm theo tên</span>
          <AdminIcon name="search" :size="16" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input v-model="keyword" type="search" placeholder="Tìm theo tên học liệu…" class="h-10 w-full rounded-xl border border-slate-200 bg-white pl-9 pr-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
        </label>
        <label>
          <span class="sr-only">Trạng thái</span>
          <select v-model="statusFilter" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-blue-400">
            <option value="">Tất cả trạng thái</option>
            <option v-for="option in STATUS_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
          </select>
        </label>
        <label>
          <span class="sr-only">Chủ đề</span>
          <select v-model="categoryFilter" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-blue-400">
            <option value="">Tất cả chủ đề</option>
            <option v-for="category in categories" :key="category.id" :value="category.id">{{ category.name }}</option>
          </select>
        </label>
        <label>
          <span class="sr-only">Bài học</span>
          <select v-model="lessonFilter" class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-blue-400">
            <option value="">{{ lessons.length ? 'Tất cả bài học' : 'Chưa có bài học' }}</option>
            <option v-for="lesson in lessons" :key="lesson.id" :value="lesson.id">{{ lesson.title }}</option>
          </select>
        </label>
        <button type="button" class="h-10 rounded-xl border border-slate-200 px-4 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-40" :disabled="!hasFilters" @click="resetFilters">Xóa lọc</button>
      </div>

      <div v-if="errorMessage" role="alert" class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
        <span>{{ errorMessage }}</span>
        <button type="button" class="font-semibold underline" @click="loadList">Thử lại</button>
      </div>

      <div v-if="loading && !items.length" class="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6" aria-live="polite">
        <div v-for="index in 6" :key="index" class="h-56 animate-pulse rounded-xl bg-slate-100"></div>
      </div>
      <div v-else-if="!items.length && !errorMessage" class="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-16 text-center">
        <span class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400"><ResourceTypeIcon :type="activeType" :size="26" /></span>
        <p class="mt-3 font-semibold text-slate-600">{{ hasFilters ? 'Không tìm thấy học liệu phù hợp' : `Chưa có ${activeMeta.label.toLowerCase()} nào` }}</p>
        <p class="mt-1 text-sm text-slate-400">{{ hasFilters ? 'Thử thay đổi bộ lọc.' : 'Bấm “Tạo kho học liệu” để tải lên học liệu đầu tiên.' }}</p>
      </div>
      <div v-else-if="items.length" class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div class="grid grid-cols-2 gap-3 p-3 transition-opacity sm:grid-cols-3 sm:p-4 md:grid-cols-4 xl:grid-cols-6" :class="loading && 'opacity-60'">
          <ResourceCard v-for="item in items" :key="item.id" :resource="item" :busy="resubmittingId === item.id || removingId === item.id" @attach="openAttach" @update="openUpdate" @resubmit="resubmit" @remove="removeResource" @view="openPreview" />
        </div>
        <AppPagination :skip="skip" :limit="limit" :total="total" :page-size-options="[12, 24, 48]" item-label="học liệu" :disabled="loading" @change="onPage" />
      </div>
    </template>

    <ResourceCreateModal v-if="activeMeta" v-model="createOpen" :type="activeType" :saving="creating" @create="onCreate" />
    <ResourceUpdateModal v-model="updateOpen" :resource="updateTarget" :saving="updating" @save="onSave" />
    <ResourceAttachModal v-model="attachOpen" :resource="attachTarget" @attached="onAttached" />
    <ResourcePreviewModal v-model="previewOpen" :resource="previewTarget" />
  </section>
</template>
