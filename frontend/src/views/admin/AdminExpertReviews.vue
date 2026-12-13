<script setup>
// Admin kiểm duyệt đánh giá giảng viên: lọc, ẩn / hiện (kèm lý do, học viên được báo), xóa hẳn.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import { toast } from '../../composable/useToast'
import StarRating from '../../components/student/teachers/StarRating.vue'
import { adminExpertReviewService } from '../../services/expertReviewService'

const STATUS_TABS = [
  { value: 'all', label: 'Tất cả' },
  { value: 'visible', label: 'Đang hiển thị' },
  { value: 'hidden', label: 'Đã ẩn' },
]

const items = ref([])
const totals = ref({ all: 0, visible: 0, hidden: 0 })
const total = ref(0)
const skip = ref(0)
const limit = ref(20)
const status = ref('all')
const rating = ref('')
const search = ref('')
const loading = ref(false)
const errorMessage = ref('')
// Thao tác đang mở trên một dòng: { id, type: 'hide' | 'delete', reason }
const action = ref(null)
const busyId = ref(null)

const formatDate = (value) => (value ? new Date(value).toLocaleString('vi-VN') : '')

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await adminExpertReviewService.list({
      status: status.value, rating: rating.value, search: search.value, skip: skip.value, limit: limit.value,
    })
    items.value = data?.items || []
    total.value = data?.pagination?.total ?? items.value.length
    totals.value = data?.totals || totals.value
  } catch (error) {
    items.value = []
    errorMessage.value = error?.message || 'Chưa tải được danh sách đánh giá.'
  } finally {
    loading.value = false
  }
}

function resetAndLoad() {
  skip.value = 0
  action.value = null
  load()
}

let searchTimer = null
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(resetAndLoad, 350)
})
watch([status, rating], resetAndLoad)
onBeforeUnmount(() => clearTimeout(searchTimer))

function onPage({ skip: nextSkip, limit: nextLimit }) {
  skip.value = nextLimit !== limit.value ? 0 : nextSkip
  limit.value = nextLimit
  load()
}

function openAction(review, type) {
  action.value = action.value?.id === review.id && action.value.type === type ? null : { id: review.id, type, reason: '' }
}

async function setHidden(review, hidden) {
  busyId.value = review.id
  try {
    await adminExpertReviewService.setHidden(review.id, hidden, hidden ? action.value?.reason || '' : '')
    toast.success(hidden ? 'Đã ẩn đánh giá và báo cho học viên.' : 'Đã hiện lại đánh giá.')
    action.value = null
    await load()
  } catch (error) {
    toast.error(error?.message || 'Chưa cập nhật được đánh giá.')
  } finally {
    busyId.value = null
  }
}

async function remove(review) {
  busyId.value = review.id
  try {
    await adminExpertReviewService.remove(review.id)
    toast.success('Đã xóa đánh giá.')
    action.value = null
    if (items.value.length === 1 && skip.value > 0) skip.value = Math.max(0, skip.value - limit.value)
    await load()
  } catch (error) {
    toast.error(error?.message || 'Chưa xóa được đánh giá.')
  } finally {
    busyId.value = null
  }
}

onMounted(load)
</script>

<template>
  <AdminPageShell title="Đánh giá giảng viên" description="Nhận xét học viên gửi cho giảng viên. Ẩn nhận xét không phù hợp (học viên được báo kèm lý do) hoặc xóa hẳn.">
    <template #actions>
      <button type="button" class="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50" :disabled="loading" @click="load">Làm mới</button>
    </template>

    <div class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div class="flex flex-col gap-3 border-b border-slate-100 p-4 lg:flex-row lg:items-center lg:justify-between">
        <div class="flex flex-wrap rounded-xl border border-slate-200 p-1" role="group" aria-label="Trạng thái">
          <button
            v-for="tab in STATUS_TABS"
            :key="tab.value"
            type="button"
            class="rounded-lg px-3 py-1.5 text-sm font-semibold transition"
            :class="status === tab.value ? 'bg-admin-cta text-white' : 'text-slate-600 hover:bg-slate-50'"
            :aria-pressed="status === tab.value"
            @click="status = tab.value"
          >{{ tab.label }} ({{ totals[tab.value] ?? 0 }})</button>
        </div>
        <div class="flex flex-col gap-2 sm:flex-row">
          <select v-model="rating" class="h-10 rounded-xl border border-slate-200 px-3 text-sm text-slate-700" aria-label="Lọc theo số sao">
            <option value="">Mọi số sao</option>
            <option v-for="star in [5, 4, 3, 2, 1]" :key="star" :value="String(star)">{{ star }} sao</option>
          </select>
          <label class="flex h-10 items-center gap-2 rounded-xl border border-slate-200 px-3 text-slate-400 sm:w-64">
            <AdminIcon name="search" :size="16" />
            <input v-model="search" class="min-w-0 flex-1 text-sm text-slate-700 outline-none" placeholder="Tìm trong nhận xét..." aria-label="Tìm trong nhận xét" />
          </label>
        </div>
      </div>

      <p v-if="errorMessage" class="m-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-700" role="alert">{{ errorMessage }} <button type="button" class="ml-1 font-bold underline" @click="load">Thử lại</button></p>

      <div class="overflow-x-auto">
        <table class="w-full min-w-[860px] text-left text-sm">
          <thead class="bg-slate-50 text-[11px] font-bold uppercase tracking-wide text-slate-500">
            <tr>
              <th class="px-4 py-3">Học viên</th>
              <th class="px-4 py-3">Giảng viên</th>
              <th class="px-4 py-3">Đánh giá</th>
              <th class="px-4 py-3">Thời gian</th>
              <th class="px-4 py-3">Trạng thái</th>
              <th class="px-4 py-3 text-right">Thao tác</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading && !items.length"><td colspan="6" class="px-4 py-8 text-center text-slate-400">Đang tải...</td></tr>
            <tr v-else-if="!items.length"><td colspan="6" class="px-4 py-8 text-center text-slate-500" data-test="admin-reviews-empty">Không có đánh giá nào phù hợp.</td></tr>
            <template v-for="review in items" :key="review.id">
              <tr class="border-t border-slate-100 align-top" data-test="admin-review-row">
                <td class="px-4 py-3">
                  <p class="font-semibold text-slate-800">{{ review.author_name }}</p>
                  <p class="text-xs text-slate-500">{{ review.author_email }}</p>
                </td>
                <td class="px-4 py-3 text-slate-700">{{ review.expert_name }}</td>
                <td class="max-w-md px-4 py-3">
                  <StarRating :value="review.rating" />
                  <p v-if="review.comment" class="mt-1 whitespace-pre-line text-slate-600">{{ review.comment }}</p>
                  <p v-else class="mt-1 text-xs italic text-slate-400">Không có nhận xét</p>
                </td>
                <td class="px-4 py-3 text-xs text-slate-500">{{ formatDate(review.created_at) }}<template v-if="review.updated_at"><br />Sửa: {{ formatDate(review.updated_at) }}</template></td>
                <td class="px-4 py-3">
                  <span v-if="review.is_hidden" class="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-bold text-slate-600" :title="review.hidden_reason || ''">Đã ẩn</span>
                  <span v-else class="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-700">Hiển thị</span>
                  <p v-if="review.is_hidden && review.hidden_reason" class="mt-1 max-w-[160px] text-xs text-slate-500">{{ review.hidden_reason }}</p>
                </td>
                <td class="px-4 py-3 text-right">
                  <div class="inline-flex gap-1">
                    <button v-if="review.is_hidden" type="button" class="rounded-lg px-2.5 py-1.5 text-xs font-bold text-emerald-700 hover:bg-emerald-50 disabled:opacity-50" :disabled="busyId === review.id" @click="setHidden(review, false)">Hiện lại</button>
                    <button v-else type="button" class="rounded-lg px-2.5 py-1.5 text-xs font-bold text-amber-700 hover:bg-amber-50" :disabled="busyId === review.id" @click="openAction(review, 'hide')">Ẩn</button>
                    <button type="button" class="rounded-lg px-2.5 py-1.5 text-xs font-bold text-rose-600 hover:bg-rose-50" :disabled="busyId === review.id" @click="openAction(review, 'delete')">Xóa</button>
                  </div>
                </td>
              </tr>
              <tr v-if="action?.id === review.id" class="bg-slate-50/80">
                <td colspan="6" class="px-4 py-3">
                  <form v-if="action.type === 'hide'" class="flex flex-col gap-2 sm:flex-row sm:items-center" @submit.prevent="setHidden(review, true)">
                    <input v-model="action.reason" maxlength="500" class="h-10 flex-1 rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-admin-cta" placeholder="Lý do ẩn (gửi kèm thông báo cho học viên, không bắt buộc)" aria-label="Lý do ẩn" />
                    <button type="submit" class="rounded-xl bg-amber-500 px-4 py-2 text-sm font-bold text-white hover:bg-amber-600 disabled:opacity-50" :disabled="busyId === review.id">Xác nhận ẩn</button>
                    <button type="button" class="rounded-xl px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-white" @click="action = null">Hủy</button>
                  </form>
                  <div v-else class="flex flex-wrap items-center gap-2">
                    <p class="flex-1 text-sm text-slate-700">Xóa hẳn đánh giá của <b>{{ review.author_name }}</b>? Thao tác này không hoàn tác được.</p>
                    <button type="button" class="rounded-xl bg-rose-600 px-4 py-2 text-sm font-bold text-white hover:bg-rose-700 disabled:opacity-50" :disabled="busyId === review.id" @click="remove(review)">Xóa đánh giá</button>
                    <button type="button" class="rounded-xl px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-white" @click="action = null">Hủy</button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <AppPagination v-if="total > 0" :skip="skip" :limit="limit" :total="total" :page-size-options="[20, 50, 100]" item-label="đánh giá" :disabled="loading" @change="onPage" />
    </div>
  </AdminPageShell>
</template>
