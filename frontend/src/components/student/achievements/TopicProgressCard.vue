<script setup>
import AdminIcon from '../../admin/AdminIcon.vue'
import AchievementEmptyState from './AchievementEmptyState.vue'

// Tiến độ theo chủ đề (danh mục bài học) — dữ liệu thật từ lộ trình của học viên.
defineProps({
  categories: { type: Array, default: () => [] }, // [{ key, name, completed, total, pathId }]
  loading: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
})
const emit = defineEmits(['retry'])

const TONES = ['bg-sky-50 text-sky-700', 'bg-violet-50 text-violet-700', 'bg-emerald-50 text-emerald-700', 'bg-orange-50 text-orange-700', 'bg-rose-50 text-rose-700']
const percent = (row) => (row.total ? Math.round((row.completed / row.total) * 100) : 0)
</script>

<template>
  <section class="flex h-full flex-col rounded-[24px] border border-violet-100 bg-white p-5 shadow-sm" aria-labelledby="topic-progress-title">
    <h3 id="topic-progress-title" class="text-lg font-extrabold text-kids-text">🗂️ Tiến độ theo chủ đề</h3>
    <p class="mt-0.5 text-xs text-slate-500">Bài học trong lộ trình của con, gom theo chủ đề.</p>

    <div v-if="loading" class="mt-4 space-y-3" aria-busy="true">
      <div v-for="index in 4" :key="index" class="h-14 animate-pulse rounded-2xl bg-slate-100"></div>
    </div>

    <div v-else-if="errorMessage" class="mt-4 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700" role="alert">
      {{ errorMessage }} <button type="button" class="ml-1 font-bold underline" @click="emit('retry')">Thử lại</button>
    </div>

    <ul v-else-if="categories.length" class="mt-4 space-y-2">
      <li v-for="(row, index) in categories" :key="row.key">
        <RouterLink
          :to="{ name: 'StudentPathDetail', params: { pathId: row.pathId } }"
          class="flex items-center gap-3 rounded-2xl p-2.5 transition hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-violet-100"
          :aria-label="`${row.name}: ${row.completed} trên ${row.total} bài hoàn thành`"
        >
          <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl" :class="TONES[index % TONES.length]" aria-hidden="true">
            <AdminIcon name="lessons" :size="20" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="flex items-center justify-between gap-2">
              <span class="truncate text-sm font-bold text-kids-text">{{ row.name }}</span>
              <span class="shrink-0 text-xs font-bold text-slate-500">{{ row.completed }}/{{ row.total }} bài</span>
            </span>
            <span class="mt-1.5 block h-2 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
              <span class="block h-full rounded-full bg-violet-400 transition-all" :style="{ width: `${percent(row)}%` }"></span>
            </span>
          </span>
        </RouterLink>
      </li>
    </ul>

    <AchievementEmptyState
      v-else
      class="mt-4 flex-1"
      emoji="🗂️"
      title="Chưa có chủ đề trong lộ trình"
      message="Khi giảng viên xếp lộ trình cho con, tiến độ từng chủ đề sẽ hiện ở đây."
    >
      <RouterLink :to="{ name: 'StudentTeacherDirectory' }" class="mt-3 rounded-xl bg-kids-primary px-4 py-2 text-xs font-extrabold text-kids-text hover:bg-amber-400">Chọn giảng viên</RouterLink>
    </AchievementEmptyState>
  </section>
</template>
