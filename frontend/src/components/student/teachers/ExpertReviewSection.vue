<script setup>
// Khu vực "Đánh giá và nhận xét" trong khung chi tiết giảng viên.
// Học viên đã tham gia lớp được gửi / sửa / xóa đánh giá của mình (mỗi giảng viên một đánh giá).
import { computed, ref, watch } from 'vue'
import { toast } from '../../../composable/useToast'
import { studentExpertService } from '../../../services/studentExpertService'
import StarInput from './StarInput.vue'
import StarRating from './StarRating.vue'
import { friendlyError } from './expertDirectoryFormat'

const props = defineProps({
  expertId: { type: Number, required: true },
  // Đổi khi học viên vừa tham gia lớp → tải lại để mở form đánh giá.
  enrolled: { type: Boolean, default: false },
})
const emit = defineEmits(['summary-change'])

const PAGE_SIZE = 5
const MAX_COMMENT = 1000

const view = ref(null) // { summary, can_review, my_review, items, pagination }
const loading = ref(false)
const loadingMore = ref(false)
const errorMessage = ref('')
const editing = ref(false)
const saving = ref(false)
const confirmDelete = ref(false)
const form = ref({ rating: 0, comment: '' })

const summary = computed(() => view.value?.summary || { average: null, total: 0, distribution: {} })
const myReview = computed(() => view.value?.my_review || null)
const canReview = computed(() => Boolean(view.value?.can_review))
const otherReviews = computed(() => (view.value?.items || []).filter((item) => item.id !== myReview.value?.id))
const hasMore = computed(() => Boolean(view.value?.pagination?.has_next))
const showForm = computed(() => canReview.value && (editing.value || !myReview.value))

const bars = computed(() => [5, 4, 3, 2, 1].map((star) => {
  const count = summary.value.distribution?.[String(star)] || 0
  return { star, count, percent: summary.value.total ? Math.round((count / summary.value.total) * 100) : 0 }
}))

const formatDate = (value) => (value ? new Date(value).toLocaleDateString('vi-VN') : '')

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    view.value = await studentExpertService.getReviews(props.expertId, { limit: PAGE_SIZE })
    resetForm()
  } catch (error) {
    view.value = null
    errorMessage.value = friendlyError(error, 'Chưa tải được đánh giá. Con thử lại nhé!')
  } finally {
    loading.value = false
  }
}

async function loadMore() {
  if (!view.value || loadingMore.value) return
  loadingMore.value = true
  try {
    const next = await studentExpertService.getReviews(props.expertId, { skip: view.value.items.length, limit: PAGE_SIZE })
    view.value = { ...view.value, items: [...view.value.items, ...(next?.items || [])], pagination: next?.pagination }
  } catch (error) {
    toast.error(friendlyError(error, 'Chưa tải thêm được nhận xét.'))
  } finally {
    loadingMore.value = false
  }
}

function resetForm() {
  editing.value = false
  confirmDelete.value = false
  form.value = { rating: myReview.value?.rating || 0, comment: myReview.value?.comment || '' }
}

function startEdit() {
  resetForm()
  editing.value = true
}

function applySummary(nextSummary) {
  view.value = { ...view.value, summary: nextSummary }
  emit('summary-change', nextSummary)
}

async function submit() {
  if (!form.value.rating || saving.value) return
  saving.value = true
  try {
    const result = await studentExpertService.saveMyReview(props.expertId, form.value)
    view.value = { ...view.value, my_review: result.review }
    applySummary(result.summary)
    editing.value = false
    toast.success(result.created ? 'Cảm ơn con đã đánh giá!' : 'Đã cập nhật đánh giá.')
    await refreshList()
  } catch (error) {
    toast.error(friendlyError(error, 'Chưa gửi được đánh giá. Con thử lại nhé!'))
  } finally {
    saving.value = false
  }
}

async function removeMine() {
  if (!confirmDelete.value) {
    confirmDelete.value = true
    return
  }
  saving.value = true
  try {
    const result = await studentExpertService.deleteMyReview(props.expertId)
    view.value = { ...view.value, my_review: null }
    applySummary(result.summary)
    resetForm()
    toast.success('Đã xóa đánh giá.')
    await refreshList()
  } catch (error) {
    toast.error(friendlyError(error, 'Chưa xóa được đánh giá.'))
  } finally {
    saving.value = false
    confirmDelete.value = false
  }
}

// Danh sách công khai thay đổi sau khi gửi / xóa → tải lại trang đầu (giữ đánh giá của mình).
async function refreshList() {
  try {
    const fresh = await studentExpertService.getReviews(props.expertId, { limit: PAGE_SIZE })
    view.value = { ...view.value, items: fresh?.items || [], pagination: fresh?.pagination, summary: fresh?.summary || view.value.summary }
  } catch {
    // Đánh giá đã lưu; danh sách sẽ đúng ở lần mở sau.
  }
}

watch(() => [props.expertId, props.enrolled], load, { immediate: true })
</script>

<template>
  <section aria-labelledby="expert-reviews-heading">
    <h3 id="expert-reviews-heading" class="text-base font-extrabold text-kids-text">⭐ Đánh giá và nhận xét</h3>

    <div v-if="loading" class="mt-3 h-28 animate-pulse rounded-2xl bg-slate-100" aria-busy="true"></div>
    <div v-else-if="errorMessage" class="mt-3 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700" role="alert">
      {{ errorMessage }} <button type="button" class="ml-1 font-bold underline" @click="load">Thử lại</button>
    </div>

    <template v-else>
      <!-- Tổng hợp -->
      <div class="mt-3 grid gap-3 sm:grid-cols-[160px_minmax(0,1fr)]">
        <div class="flex flex-col items-center justify-center rounded-2xl border border-slate-200 bg-white p-4 text-center">
          <p class="text-3xl font-extrabold" :class="summary.total ? 'text-amber-500' : 'text-slate-300'" data-test="review-average">
            {{ summary.total ? summary.average.toFixed(1) : '—' }}
          </p>
          <StarRating v-if="summary.total" :value="summary.average" class="mt-1" />
          <p class="mt-2 text-xs font-bold text-slate-500">{{ summary.total ? `${summary.total} lượt đánh giá` : 'Chưa có lượt đánh giá' }}</p>
        </div>
        <ul class="space-y-1.5 rounded-2xl border border-slate-200 bg-white p-4" aria-label="Phân bố số sao">
          <li v-for="bar in bars" :key="bar.star" class="flex items-center gap-2 text-xs">
            <span class="w-8 font-bold text-slate-600">{{ bar.star }} ★</span>
            <span class="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
              <span class="block h-full rounded-full bg-amber-400" :style="{ width: `${bar.percent}%` }"></span>
            </span>
            <span class="w-6 text-right text-slate-500">{{ bar.count }}</span>
          </li>
        </ul>
      </div>

      <!-- Đánh giá của con -->
      <div class="mt-3 rounded-2xl border border-amber-100 bg-amber-50/50 p-4">
        <template v-if="showForm">
          <p class="text-sm font-extrabold text-kids-text">{{ myReview ? 'Sửa đánh giá của con' : 'Con thấy giảng viên thế nào?' }}</p>
          <form class="mt-2 space-y-3" @submit.prevent="submit">
            <StarInput v-model="form.rating" :disabled="saving" />
            <div>
              <textarea
                v-model="form.comment"
                rows="3"
                :maxlength="MAX_COMMENT"
                class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-kids-text outline-none focus:border-amber-400"
                placeholder="Con viết vài lời nhận xét nhé (không bắt buộc)"
                aria-label="Nhận xét"
                :disabled="saving"
              ></textarea>
              <p class="text-right text-[11px] text-slate-400">{{ form.comment.length }}/{{ MAX_COMMENT }}</p>
            </div>
            <div class="flex flex-wrap gap-2">
              <button type="submit" class="rounded-xl bg-kids-cta px-4 py-2 text-sm font-extrabold text-white hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-60" :disabled="!form.rating || saving">
                {{ saving ? 'Đang gửi...' : myReview ? 'Lưu thay đổi' : 'Gửi đánh giá' }}
              </button>
              <button v-if="myReview" type="button" class="rounded-xl px-4 py-2 text-sm font-bold text-slate-600 hover:bg-white" :disabled="saving" @click="resetForm">Hủy</button>
            </div>
          </form>
        </template>

        <div v-else-if="myReview" data-test="my-review">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <p class="text-sm font-extrabold text-kids-text">Đánh giá của con</p>
            <div class="flex gap-1">
              <button type="button" class="rounded-lg px-3 py-1.5 text-xs font-bold text-sky-700 hover:bg-white" :disabled="saving" @click="startEdit">Sửa</button>
              <button type="button" class="rounded-lg px-3 py-1.5 text-xs font-bold text-rose-600 hover:bg-white" :disabled="saving" @click="removeMine">
                {{ confirmDelete ? 'Bấm lần nữa để xóa' : 'Xóa' }}
              </button>
            </div>
          </div>
          <StarRating :value="myReview.rating" class="mt-1" />
          <p v-if="myReview.comment" class="mt-1 whitespace-pre-line text-sm text-slate-700">{{ myReview.comment }}</p>
          <p v-if="myReview.is_hidden" class="mt-2 rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-600" role="status">
            Nhận xét này đang bị quản trị viên ẩn nên người khác không thấy. Con có thể sửa lại cho phù hợp.
          </p>
        </div>

        <p v-else class="text-sm text-slate-600" data-test="review-locked">
          Con hãy <b>tham gia lớp</b> của giảng viên rồi quay lại đánh giá nhé!
        </p>
      </div>

      <!-- Nhận xét của các bạn khác -->
      <ul v-if="otherReviews.length" class="mt-3 space-y-2" aria-label="Nhận xét của học viên">
        <li v-for="review in otherReviews" :key="review.id" class="rounded-2xl border border-slate-200 bg-white p-3 text-sm">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <p class="font-bold text-kids-text">{{ review.author_name }}</p>
            <span class="text-[11px] text-slate-400">{{ formatDate(review.created_at) }}</span>
          </div>
          <StarRating :value="review.rating" />
          <p v-if="review.comment" class="mt-1 whitespace-pre-line text-slate-600">{{ review.comment }}</p>
        </li>
      </ul>
      <div v-else-if="!myReview" class="mt-3 flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 p-5 text-center">
        <p class="text-3xl" aria-hidden="true">💬</p>
        <p class="mt-1 text-sm font-bold text-slate-600">Chưa có nhận xét nào</p>
      </div>
      <button v-if="hasMore" type="button" class="mt-2 w-full rounded-xl border border-slate-200 bg-white py-2 text-sm font-bold text-sky-700 hover:bg-sky-50" :disabled="loadingMore" @click="loadMore">
        {{ loadingMore ? 'Đang tải...' : 'Xem thêm nhận xét' }}
      </button>
    </template>
  </section>
</template>
