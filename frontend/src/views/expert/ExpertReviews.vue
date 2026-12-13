<script setup>
// Giảng viên xem điểm và nhận xét của học viên về mình (chỉ đọc; nhận xét admin đã ẩn không hiện).
import { computed, onMounted, ref } from 'vue'
import AppPagination from '../../components/common/AppPagination.vue'
import StarRating from '../../components/student/teachers/StarRating.vue'
import { expertReviewService } from '../../services/expertReviewService'

const view = ref(null)
const skip = ref(0)
const limit = ref(10)
const loading = ref(false)
const errorMessage = ref('')

const summary = computed(() => view.value?.summary || { average: null, total: 0, distribution: {} })
const items = computed(() => view.value?.items || [])
const total = computed(() => view.value?.pagination?.total ?? 0)
const bars = computed(() => [5, 4, 3, 2, 1].map((star) => {
  const count = summary.value.distribution?.[String(star)] || 0
  return { star, count, percent: summary.value.total ? Math.round((count / summary.value.total) * 100) : 0 }
}))

const formatDate = (value) => (value ? new Date(value).toLocaleDateString('vi-VN') : '')

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    view.value = await expertReviewService.list({ skip: skip.value, limit: limit.value })
  } catch (error) {
    errorMessage.value = error?.message || 'Chưa tải được đánh giá.'
  } finally {
    loading.value = false
  }
}

function onPage({ skip: nextSkip, limit: nextLimit }) {
  skip.value = nextLimit !== limit.value ? 0 : nextSkip
  limit.value = nextLimit
  load()
}

onMounted(load)
</script>

<template>
  <section class="space-y-6 p-4 sm:p-7 lg:p-8">
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p class="text-sm font-semibold text-blue-600">KidSpeak · Giảng viên</p>
        <h2 class="mt-1 text-2xl font-extrabold tracking-tight text-slate-800 sm:text-3xl">Đánh giá từ học viên</h2>
        <p class="mt-2 max-w-3xl text-sm leading-6 text-slate-500">Điểm và nhận xét học viên trong lớp gửi cho bạn. Nhận xét không phù hợp có thể bị quản trị viên ẩn.</p>
      </div>
      <button type="button" class="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50" :disabled="loading" @click="load">Làm mới</button>
    </div>

    <p v-if="errorMessage" class="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700" role="alert">
      {{ errorMessage }} <button type="button" class="ml-2 font-bold underline" @click="load">Thử lại</button>
    </p>

    <div class="grid gap-4 md:grid-cols-[220px_minmax(0,1fr)]" :aria-busy="loading">
      <article class="flex flex-col items-center justify-center rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
        <p class="text-sm font-semibold text-slate-500">Điểm trung bình</p>
        <p class="mt-2 text-4xl font-extrabold" :class="summary.total ? 'text-amber-500' : 'text-slate-300'" data-test="expert-average">
          {{ summary.total ? summary.average.toFixed(1) : '—' }}
        </p>
        <StarRating v-if="summary.total" :value="summary.average" size="text-lg" class="mt-1" />
        <p class="mt-2 text-xs font-bold text-slate-500">{{ summary.total ? `${summary.total} lượt đánh giá` : 'Chưa có lượt đánh giá' }}</p>
      </article>
      <ul class="space-y-2 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm" aria-label="Phân bố số sao">
        <li v-for="bar in bars" :key="bar.star" class="flex items-center gap-3 text-sm">
          <span class="w-10 font-bold text-slate-600">{{ bar.star }} ★</span>
          <span class="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100"><span class="block h-full rounded-full bg-amber-400" :style="{ width: `${bar.percent}%` }"></span></span>
          <span class="w-14 text-right text-slate-500">{{ bar.count }} ({{ bar.percent }}%)</span>
        </li>
      </ul>
    </div>

    <div class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div v-if="loading && !items.length" class="space-y-3 p-5"><div v-for="index in 3" :key="index" class="h-16 animate-pulse rounded-xl bg-slate-100"></div></div>
      <p v-else-if="!items.length" class="p-8 text-center text-sm text-slate-500" data-test="expert-reviews-empty">Chưa có nhận xét nào. Khi học viên trong lớp đánh giá, nhận xét sẽ hiện ở đây.</p>
      <ul v-else class="divide-y divide-slate-100">
        <li v-for="review in items" :key="review.id" class="flex gap-3 p-5" data-test="expert-review-item">
          <span class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full bg-sky-100 text-sm font-bold text-sky-700">
            <img v-if="review.author_avatar_url" :src="review.author_avatar_url" :alt="review.author_name" class="h-full w-full object-cover" />
            <span v-else aria-hidden="true">{{ review.author_name.slice(0, 1) }}</span>
          </span>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <p class="font-bold text-slate-800">{{ review.author_name }}</p>
              <span class="text-xs text-slate-400">{{ formatDate(review.created_at) }}<template v-if="review.updated_at"> · đã sửa</template></span>
            </div>
            <StarRating :value="review.rating" />
            <p v-if="review.comment" class="mt-1 whitespace-pre-line text-sm text-slate-600">{{ review.comment }}</p>
          </div>
        </li>
      </ul>
      <AppPagination v-if="total > limit" :skip="skip" :limit="limit" :total="total" :page-size-options="[10, 20, 50]" item-label="đánh giá" :disabled="loading" @change="onPage" />
    </div>
  </section>
</template>
