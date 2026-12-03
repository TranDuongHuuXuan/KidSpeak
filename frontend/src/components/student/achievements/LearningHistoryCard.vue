<script setup>
import { computed, ref } from 'vue'
import AchievementEmptyState from './AchievementEmptyState.vue'

// Lịch sử học tập dạng lưới ngày (12 tuần gần nhất), mỗi cột là một tuần (Thứ 2 → Chủ nhật).
const props = defineProps({
  days: { type: Array, default: () => [] }, // [{ date: 'YYYY-MM-DD', practice_count, lessons_completed }]
  available: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  weeks: { type: Number, default: 12 },
})

const WEEKDAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']
const selected = ref(null)

const toKey = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`

const byDate = computed(() => new Map(props.days.map((day) => [day.date, day])))
const hasActivity = computed(() => props.available && props.days.some((day) => (day.practice_count || 0) + (day.lessons_completed || 0) > 0))

/** Lưới cột tuần; ô sau hôm nay để trống. */
const grid = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const mondayOffset = (today.getDay() + 6) % 7
  const start = new Date(today)
  start.setDate(today.getDate() - mondayOffset - (props.weeks - 1) * 7)
  return Array.from({ length: props.weeks }, (_, w) => Array.from({ length: 7 }, (_, d) => {
    const date = new Date(start)
    date.setDate(start.getDate() + w * 7 + d)
    if (date > today) return null
    const key = toKey(date)
    const info = byDate.value.get(key)
    const total = (info?.practice_count || 0) + (info?.lessons_completed || 0)
    return { key, date, total, practice: info?.practice_count || 0, lessons: info?.lessons_completed || 0 }
  }))
})

function tone(total) {
  if (!total) return 'bg-slate-100'
  if (total < 3) return 'bg-emerald-200'
  if (total < 6) return 'bg-emerald-400'
  return 'bg-emerald-600'
}

const label = (cell) => `${cell.date.toLocaleDateString('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit' })}: ${cell.total ? `${cell.practice} lần luyện, ${cell.lessons} bài hoàn thành` : 'chưa học'}`
</script>

<template>
  <section class="flex h-full flex-col rounded-[24px] border border-emerald-100 bg-white p-5 shadow-sm" aria-labelledby="history-title">
    <h3 id="history-title" class="text-lg font-extrabold text-kids-text">📅 Lịch sử học tập</h3>
    <p class="mt-0.5 text-xs text-slate-500">Mỗi ô là một ngày trong {{ weeks }} tuần gần đây.</p>

    <div v-if="loading" class="mt-4 h-40 animate-pulse rounded-2xl bg-slate-100" aria-busy="true"></div>

    <template v-else-if="hasActivity">
      <div class="mt-4 flex gap-2 overflow-x-auto pb-1">
        <ol class="grid shrink-0 grid-rows-7 gap-1 text-[10px] text-slate-400" aria-hidden="true">
          <li v-for="day in WEEKDAYS" :key="day" class="flex h-4 items-center">{{ day }}</li>
        </ol>
        <div class="flex gap-1" role="grid" aria-label="Hoạt động học tập theo ngày">
          <div v-for="(week, w) in grid" :key="w" class="grid grid-rows-7 gap-1" role="row">
            <template v-for="(cell, d) in week" :key="d">
              <button
                v-if="cell"
                type="button"
                role="gridcell"
                class="h-4 w-4 rounded-[5px] transition hover:scale-125 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400"
                :class="tone(cell.total)"
                :title="label(cell)"
                :aria-label="label(cell)"
                @mouseenter="selected = cell"
                @focus="selected = cell"
              ></button>
              <span v-else class="h-4 w-4" aria-hidden="true"></span>
            </template>
          </div>
        </div>
      </div>
      <div class="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
        <p class="min-h-4 font-semibold text-kids-text" aria-live="polite">{{ selected ? label(selected) : 'Rê chuột vào một ô để xem chi tiết' }}</p>
        <span class="flex items-center gap-1">Ít <i class="h-3 w-3 rounded bg-slate-100"></i><i class="h-3 w-3 rounded bg-emerald-200"></i><i class="h-3 w-3 rounded bg-emerald-400"></i><i class="h-3 w-3 rounded bg-emerald-600"></i> Nhiều</span>
      </div>
    </template>

    <AchievementEmptyState
      v-else
      class="mt-4 flex-1"
      emoji="📅"
      title="Chưa có lịch sử học tập"
      :message="available ? 'Ngày nào con học, ô của ngày đó sẽ sáng lên màu xanh!' : 'Lịch học theo ngày sẽ hiển thị khi hệ thống ghi nhận các lần luyện tập.'"
    />
  </section>
</template>
