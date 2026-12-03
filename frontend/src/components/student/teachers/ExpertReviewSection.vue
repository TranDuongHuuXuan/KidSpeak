<script setup>
// Khu vực đánh giá & nhận xét — CHỈ GIAO DIỆN. Chưa có API / bảng đánh giá, nên luôn ở trạng thái trống.
// Khi có API: truyền `summary` ({ average, total }) và `reviews` ([{ id, author_name, rating, comment, created_at }]).
const props = defineProps({
  summary: { type: Object, default: null },
  reviews: { type: Array, default: () => [] },
})
const hasAverage = () => Number.isFinite(props.summary?.average)
</script>

<template>
  <section aria-labelledby="expert-reviews-heading">
    <h3 id="expert-reviews-heading" class="text-base font-extrabold text-kids-text">⭐ Đánh giá và nhận xét</h3>
    <div class="mt-3 grid gap-3 sm:grid-cols-[160px_minmax(0,1fr)]">
      <div class="flex flex-col items-center justify-center rounded-2xl border border-slate-200 bg-white p-4 text-center">
        <p class="text-3xl font-extrabold" :class="hasAverage() ? 'text-amber-500' : 'text-slate-300'">{{ hasAverage() ? summary.average.toFixed(1) : '—' }}</p>
        <p v-if="hasAverage()" class="text-amber-400" aria-hidden="true">★★★★★</p>
        <p class="mt-1 text-xs text-slate-500">Điểm trung bình</p>
        <p class="mt-2 text-xs font-bold text-slate-500">{{ summary?.total ? `${summary.total} lượt đánh giá` : 'Chưa có lượt đánh giá' }}</p>
      </div>
      <div v-if="!reviews.length" class="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 p-5 text-center">
        <p class="text-3xl" aria-hidden="true">💬</p>
        <p class="mt-1 text-sm font-bold text-slate-600">Chưa có nhận xét nào</p>
        <p class="mt-0.5 text-xs text-slate-400">Tính năng đánh giá giảng viên sẽ sớm ra mắt.</p>
      </div>
      <ul v-else class="space-y-2">
        <li v-for="review in reviews" :key="review.id" class="rounded-2xl border border-slate-200 bg-white p-3 text-sm">
          <p class="font-bold text-kids-text">{{ review.author_name }}</p>
          <p class="mt-1 text-slate-600">{{ review.comment }}</p>
        </li>
      </ul>
    </div>
  </section>
</template>
