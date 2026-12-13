<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import EnrolledExpertDialog from '../../components/student/teachers/EnrolledExpertDialog.vue'
import ExpertDetailDrawer from '../../components/student/teachers/ExpertDetailDrawer.vue'
import ExpertGrid from '../../components/student/teachers/ExpertGrid.vue'
import { RATING_FILTERS, friendlyError } from '../../components/student/teachers/expertDirectoryFormat'
import { ENROLLMENT, isEndpointMissing, studentExpertService } from '../../services/studentExpertService'

// "Đăng ký giáo viên học tập": lưới giảng viên + tìm kiếm + phân trang theo API.
// Từ khóa và trang lưu trên URL (?q=&page=) → mở/đóng panel hay tải lại trang đều không mất trạng thái.
const route = useRoute()
const router = useRouter()
const PAGE_SIZE_OPTIONS = [8, 12, 16] // bội số của 4 — lưới tối đa 4 cột / hàng

const experts = ref([])
const total = ref(0)
const limit = ref(8)
const loading = ref(false)
const errorMessage = ref('')
const endpointMissing = ref(false)
const searchInput = ref(String(route.query.q || ''))
const selected = ref(null)
const drawerOpen = ref(false)
// Giảng viên đã tham gia → hỏi "vào học ngay?" trước khi mở chi tiết.
const enrolledPrompt = ref(null)
// Lọc theo điểm đánh giá trung bình (?rating= trên URL, gửi lên API là min_rating).
const ratingFilter = ref(String(route.query.rating || ''))

const currentSearch = () => String(route.query.q || '')
const currentSkip = () => Math.max(0, (Number(route.query.page) || 1) - 1) * limit.value

let requestId = 0
async function load() {
  const id = ++requestId // bỏ kết quả của request cũ nếu người dùng gõ / chuyển trang nhanh
  loading.value = true
  errorMessage.value = ''
  endpointMissing.value = false
  try {
    const response = await studentExpertService.list({
      search: currentSearch(),
      minRating: Number(route.query.rating) || null,
      skip: currentSkip(),
      limit: limit.value,
    })
    if (id !== requestId) return
    experts.value = response?.data || []
    total.value = response?.pagination?.total ?? experts.value.length
  } catch (error) {
    if (id !== requestId) return
    experts.value = []
    total.value = 0
    endpointMissing.value = isEndpointMissing(error)
    errorMessage.value = friendlyError(error, 'Chưa tải được danh sách giảng viên. Con thử lại nhé!')
  } finally {
    if (id === requestId) loading.value = false
  }
}

function updateQuery(patch) {
  const query = { ...route.query, ...patch }
  Object.keys(query).forEach((key) => { if (query[key] === '' || query[key] == null) delete query[key] })
  router.replace({ query })
}

let searchTimer = null
watch(searchInput, (value) => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => updateQuery({ q: value.trim() || undefined, page: undefined }), 350)
})
onBeforeUnmount(() => clearTimeout(searchTimer))
watch(ratingFilter, (value) => updateQuery({ rating: value || undefined, page: undefined }))

function onPage({ skip, limit: nextLimit }) {
  const limitChanged = nextLimit !== limit.value
  limit.value = nextLimit
  const page = limitChanged ? 1 : Math.floor(skip / nextLimit) + 1
  updateQuery({ page: page > 1 ? String(page) : undefined })
  if (limitChanged && !route.query.page) load()
}

function openExpert(expert) {
  if (expert.enrollment_status === ENROLLMENT.ENROLLED) {
    enrolledPrompt.value = expert
    return
  }
  showDetail(expert)
}

function showDetail(expert) {
  enrolledPrompt.value = null
  selected.value = expert
  drawerOpen.value = true
}

// Vào học: trang Chủ đề học tập, chọn sẵn tab lộ trình của giảng viên này.
function goLearn(expert) {
  enrolledPrompt.value = null
  router.push({ name: 'StudentTopics', query: { expert: String(expert.id) } })
}

function onEnrolled({ expertId, enrollment_status: status }) {
  const item = experts.value.find((expert) => expert.id === expertId)
  if (item) item.enrollment_status = status
}

function onRated({ expertId, rating_average: average, rating_count: count }) {
  const item = experts.value.find((expert) => expert.id === expertId)
  if (item) Object.assign(item, { rating_average: average, rating_count: count })
}

watch(() => [route.query.q, route.query.page, route.query.rating], load, { immediate: true })
</script>

<template>
  <section class="mx-auto max-w-[1500px] space-y-6 p-4 sm:p-6 xl:p-8">
    <section class="relative isolate overflow-hidden rounded-[26px] bg-gradient-to-r from-sky-100 via-amber-50 to-amber-100 px-5 py-6 sm:px-8 sm:py-7" aria-labelledby="teacher-directory-title">
      <div class="grid items-center gap-4 md:grid-cols-[minmax(0,1fr)_150px]">
        <div>
          <p class="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-1.5 text-xs font-bold text-sky-800"><AdminIcon name="education" :size="15" />Chọn người đồng hành cùng con</p>
          <h2 id="teacher-directory-title" class="mt-3 text-2xl font-extrabold text-kids-text sm:text-3xl">Đăng ký giáo viên học tập</h2>
          <p class="mt-2 max-w-2xl text-sm leading-6 text-slate-600">Xem giảng viên, khám phá danh mục và bài học của họ, rồi đăng ký tham gia lớp để nhận lộ trình học riêng.</p>
        </div>
        <div class="hidden justify-center md:flex" aria-hidden="true"><span class="text-7xl">👩‍🏫</span></div>
      </div>
    </section>

    <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <label class="flex min-h-11 w-full items-center gap-2 rounded-2xl border border-slate-200 bg-white px-3 text-slate-400 shadow-sm focus-within:border-sky-400 sm:max-w-md">
        <AdminIcon name="search" :size="17" />
        <input v-model="searchInput" type="search" class="min-w-0 flex-1 bg-transparent text-sm text-kids-text outline-none placeholder:text-slate-400" placeholder="Tìm giảng viên theo tên..." aria-label="Tìm giảng viên theo tên" />
        <button v-if="searchInput" type="button" class="rounded p-1 text-slate-400 hover:text-rose-600" aria-label="Xóa tìm kiếm" @click="searchInput = ''"><AdminIcon name="close" :size="15" /></button>
      </label>
      <div class="flex items-center gap-3">
        <label class="flex min-h-11 items-center gap-2 rounded-2xl border border-slate-200 bg-white px-3 shadow-sm focus-within:border-amber-400">
          <span class="text-xs font-semibold text-slate-500">Đánh giá</span>
          <select v-model="ratingFilter" class="bg-transparent py-2 text-sm font-bold text-kids-text outline-none" aria-label="Lọc theo đánh giá">
            <option v-for="option in RATING_FILTERS" :key="option.value" :value="option.value">{{ option.label }}</option>
          </select>
        </label>
        <p v-if="!loading && !errorMessage" class="whitespace-nowrap text-xs font-semibold text-slate-500">{{ total }} giảng viên</p>
      </div>
    </div>

    <ExpertGrid
      :experts="experts"
      :loading="loading"
      :error-message="errorMessage"
      :endpoint-missing="endpointMissing"
      :search="currentSearch()"
      :skeleton-count="limit"
      @open="openExpert"
      @retry="load"
      @clear-search="searchInput = ''"
    />

    <div v-if="total > 0 && !errorMessage" class="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <AppPagination :skip="currentSkip()" :limit="limit" :total="total" :page-size-options="PAGE_SIZE_OPTIONS" item-label="giảng viên" :disabled="loading" @change="onPage" />
    </div>

    <ExpertDetailDrawer :open="drawerOpen" :expert="selected" @close="drawerOpen = false" @enrolled="onEnrolled" @rated="onRated" />
    <EnrolledExpertDialog
      v-if="enrolledPrompt"
      :expert-name="enrolledPrompt.full_name"
      @learn="goLearn(enrolledPrompt)"
      @detail="showDetail(enrolledPrompt)"
      @cancel="enrolledPrompt = null"
    />
  </section>
</template>
