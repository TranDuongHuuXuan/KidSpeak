<script setup>
import { computed } from 'vue'
import AdminIcon from '../../admin/AdminIcon.vue'

// 4 thẻ thống kê. Giá trị null = chưa có dữ liệu từ backend → hiện "—", không bịa số.
const props = defineProps({
  completedLessons: { type: Number, default: null },
  practicedWords: { type: Number, default: null },
  streakDays: { type: Number, default: null },
  badgesEarned: { type: Number, default: null },
  loading: { type: Boolean, default: false },
})

const cards = computed(() => [
  { key: 'lessons', label: 'Bài học hoàn thành', value: props.completedLessons, unit: 'bài', icon: 'book', tone: 'bg-sky-50 text-sky-700', ring: 'border-sky-100' },
  { key: 'words', label: 'Từ vựng đã luyện', value: props.practicedWords, unit: 'từ', icon: 'volume', tone: 'bg-violet-50 text-violet-700', ring: 'border-violet-100' },
  { key: 'streak', label: 'Chuỗi học tập', value: props.streakDays, unit: 'ngày', icon: 'flame', tone: 'bg-orange-50 text-orange-700', ring: 'border-orange-100' },
  { key: 'badges', label: 'Huy hiệu', value: props.badgesEarned, unit: 'huy hiệu', icon: 'trophy', tone: 'bg-amber-50 text-amber-700', ring: 'border-amber-100' },
])
</script>

<template>
  <ul class="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 xl:grid-cols-4" aria-label="Thống kê tổng quan">
    <li
      v-for="card in cards"
      :key="card.key"
      class="flex items-center gap-4 rounded-[22px] border bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md sm:p-5"
      :class="card.ring"
    >
      <span class="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl" :class="card.tone" aria-hidden="true">
        <AdminIcon :name="card.icon" :size="26" />
      </span>
      <div class="min-w-0">
        <p class="text-xs font-bold text-slate-500">{{ card.label }}</p>
        <p v-if="loading" class="mt-1 h-7 w-16 animate-pulse rounded bg-slate-100" aria-label="Đang tải"></p>
        <template v-else-if="Number.isFinite(card.value)">
          <p class="mt-0.5 text-2xl font-extrabold text-kids-text">{{ card.value }} <span class="text-sm font-bold text-slate-400">{{ card.unit }}</span></p>
        </template>
        <template v-else>
          <p class="mt-0.5 text-2xl font-extrabold text-slate-300">—</p>
          <p class="text-[11px] text-slate-400">Chưa có dữ liệu</p>
        </template>
      </div>
    </li>
  </ul>
</template>
