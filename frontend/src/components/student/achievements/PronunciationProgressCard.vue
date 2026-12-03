<script setup>
import { computed } from 'vue'
import StudentResultChart from '../StudentResultChart.vue'
import AchievementEmptyState from './AchievementEmptyState.vue'

// Tiến bộ phát âm theo thời gian. `progress` = null khi backend chưa có dữ liệu.
// Điểm do AI chấm chỉ để tham khảo — không phải kết luận về khả năng của trẻ.
const props = defineProps({
  progress: { type: Object, default: null }, // { average_score, good_words, needs_practice_words, points: [{date, average_score}] }
  available: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  range: { type: Number, default: 7 },
})
const emit = defineEmits(['update:range'])
const RANGES = [7, 30, 90]

const points = computed(() => props.progress?.points || [])
const hasData = computed(() => props.available && points.value.length > 0)

const chartOption = computed(() => ({
  aria: { enabled: true },
  grid: { left: 36, right: 12, top: 16, bottom: 28 },
  tooltip: { trigger: 'axis', valueFormatter: (value) => `${value} điểm` },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: points.value.map((p) => new Date(p.date).toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' })),
    axisLine: { lineStyle: { color: '#e2e8f0' } },
    axisLabel: { color: '#94a3b8' },
  },
  yAxis: { type: 'value', min: 0, max: 100, splitLine: { lineStyle: { color: '#f1f5f9' } }, axisLabel: { color: '#94a3b8' } },
  series: [{
    name: 'Điểm AI trung bình',
    type: 'line',
    smooth: true,
    symbolSize: 7,
    data: points.value.map((p) => p.average_score),
    lineStyle: { width: 3, color: '#4fc3f7' },
    itemStyle: { color: '#4fc3f7' },
    areaStyle: { color: 'rgba(79,195,247,0.15)' },
  }],
}))
</script>

<template>
  <section class="flex h-full flex-col rounded-[24px] border border-sky-100 bg-white p-5 shadow-sm" aria-labelledby="pronunciation-progress-title">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 id="pronunciation-progress-title" class="text-lg font-extrabold text-kids-text">🎤 Tiến bộ phát âm</h3>
        <p class="mt-0.5 text-xs text-slate-500">Điểm do AI chấm sau mỗi lần luyện — chỉ để tham khảo.</p>
      </div>
      <div class="flex rounded-xl bg-slate-100 p-1" role="group" aria-label="Khoảng thời gian">
        <button
          v-for="days in RANGES"
          :key="days"
          type="button"
          class="rounded-lg px-3 py-1 text-xs font-bold transition"
          :class="range === days ? 'bg-white text-kids-text shadow-sm' : 'text-slate-500 hover:text-kids-text'"
          :aria-pressed="range === days"
          @click="emit('update:range', days)"
        >{{ days }} ngày</button>
      </div>
    </div>

    <div v-if="loading" class="mt-4 h-56 animate-pulse rounded-2xl bg-slate-100" aria-busy="true"></div>

    <template v-else-if="hasData">
      <dl class="mt-4 grid grid-cols-3 gap-2">
        <div class="rounded-2xl bg-sky-50 p-3">
          <dt class="text-[11px] font-bold text-sky-800">Điểm AI trung bình</dt>
          <dd class="mt-0.5 text-xl font-extrabold text-kids-text">{{ Math.round(progress.average_score) }}</dd>
        </div>
        <div class="rounded-2xl bg-emerald-50 p-3">
          <dt class="text-[11px] font-bold text-emerald-800">Từ phát âm tốt</dt>
          <dd class="mt-0.5 text-xl font-extrabold text-kids-text">{{ progress.good_words }}</dd>
        </div>
        <div class="rounded-2xl bg-amber-50 p-3">
          <dt class="text-[11px] font-bold text-amber-800">Từ cần luyện thêm</dt>
          <dd class="mt-0.5 text-xl font-extrabold text-kids-text">{{ progress.needs_practice_words }}</dd>
        </div>
      </dl>
      <div class="mt-4 min-w-0">
        <StudentResultChart :option="chartOption" :height="220" :label="`Điểm phát âm trung bình ${range} ngày gần đây`" />
      </div>
    </template>

    <AchievementEmptyState
      v-else
      class="mt-4 flex-1"
      emoji="🎙️"
      title="Chưa có lịch sử luyện phát âm"
      :message="available ? `Con chưa luyện phát âm trong ${range} ngày qua. Cùng luyện một từ nhé!` : 'Biểu đồ tiến bộ sẽ xuất hiện khi con bắt đầu luyện phát âm và được chấm điểm.'"
    >
      <RouterLink :to="{ name: 'StudentTopics' }" class="mt-3 rounded-xl bg-kids-primary px-4 py-2 text-xs font-extrabold text-kids-text hover:bg-amber-400">Đi luyện phát âm</RouterLink>
    </AchievementEmptyState>
  </section>
</template>
