<script setup>
/**
 * Cột theo ngày: số lượt chấm của khách (một dãy số liệu → một màu, không cần chú thích).
 * Di chuột / focus vào cột để xem chi tiết; bảng ẩn cho trình đọc màn hình.
 */
import { computed, ref } from 'vue'

const props = defineProps({
  days: { type: Array, required: true }, // [{ date: 'YYYY-MM-DD', scores, guests, signups }]
})

const hovered = ref(null)
const max = computed(() => Math.max(1, ...props.days.map((day) => day.scores)))
const ticks = computed(() => {
  const top = max.value
  return [top, Math.round(top / 2), 0].filter((value, index, list) => list.indexOf(value) === index)
})
const labelEvery = computed(() => (props.days.length > 31 ? 14 : props.days.length > 14 ? 5 : 1))

function shortDate(value) {
  const [, month, day] = value.split('-')
  return `${Number(day)}/${Number(month)}`
}

function describe(day) {
  return `${shortDate(day.date)}: ${day.scores} lượt chấm, ${day.guests} khách, ${day.signups} lượt lưu vào tài khoản`
}
</script>

<template>
  <div class="relative">
    <div class="flex h-48 gap-2">
      <!-- Trục giá trị (mờ) -->
      <div class="flex w-8 shrink-0 flex-col justify-between pb-6 text-right text-[11px] text-slate-400" aria-hidden="true">
        <span v-for="tick in ticks" :key="tick">{{ tick }}</span>
      </div>
      <div class="relative flex min-w-0 flex-1 flex-col">
        <div class="relative flex flex-1 items-end gap-[2px] border-b border-slate-200" role="img" :aria-label="`Lượt chấm của khách theo ngày, cao nhất ${max} lượt`">
          <div class="pointer-events-none absolute inset-x-0 top-0 border-t border-dashed border-slate-100" aria-hidden="true"></div>
          <div class="pointer-events-none absolute inset-x-0 top-1/2 border-t border-dashed border-slate-100" aria-hidden="true"></div>
          <button
            v-for="(day, index) in days"
            :key="day.date"
            type="button"
            class="group relative flex h-full min-w-0 flex-1 items-end justify-center outline-none"
            :aria-label="describe(day)"
            @mouseenter="hovered = index"
            @mouseleave="hovered = null"
            @focus="hovered = index"
            @blur="hovered = null"
          >
            <span
              class="block w-full max-w-[24px] rounded-t bg-admin-cta transition-opacity group-focus-visible:ring-2 group-focus-visible:ring-blue-300"
              :class="hovered !== null && hovered !== index ? 'opacity-40' : ''"
              :style="{ height: day.scores ? `${Math.max(2, (day.scores / max) * 100)}%` : '0' }"
            ></span>
          </button>
        </div>
        <div class="flex h-6 gap-[2px] pt-1 text-[10px] text-slate-400" aria-hidden="true">
          <span v-for="(day, index) in days" :key="day.date" class="min-w-0 flex-1 truncate text-center">
            {{ index % labelEvery === 0 || index === days.length - 1 ? shortDate(day.date) : '' }}
          </span>
        </div>
        <div
          v-if="hovered !== null && days[hovered]"
          class="pointer-events-none absolute -top-2 z-10 w-44 -translate-x-1/2 -translate-y-full rounded-xl bg-slate-800 px-3 py-2 text-xs text-white shadow-lg"
          :style="{ left: `${((hovered + 0.5) / days.length) * 100}%` }"
          role="tooltip"
        >
          <p class="font-bold">{{ shortDate(days[hovered].date) }}</p>
          <p>{{ days[hovered].scores }} lượt chấm</p>
          <p>{{ days[hovered].guests }} khách</p>
          <p>{{ days[hovered].signups }} lượt lưu vào tài khoản</p>
        </div>
      </div>
    </div>
    <table class="sr-only">
      <caption>Số liệu học thử theo ngày</caption>
      <thead><tr><th>Ngày</th><th>Lượt chấm</th><th>Khách</th><th>Lưu vào tài khoản</th></tr></thead>
      <tbody>
        <tr v-for="day in days" :key="day.date"><td>{{ day.date }}</td><td>{{ day.scores }}</td><td>{{ day.guests }}</td><td>{{ day.signups }}</td></tr>
      </tbody>
    </table>
  </div>
</template>
