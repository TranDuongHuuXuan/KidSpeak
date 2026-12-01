<script setup>
import { computed } from 'vue'

// Phân trang dùng chung cho các bảng dữ liệu (Admin / Expert).
// Dữ liệu dựa trên offset: skip + limit + total từ backend.
const props = defineProps({
  skip: { type: Number, required: true },
  limit: { type: Number, required: true },
  total: { type: Number, default: 0 },
  pageSizeOptions: { type: Array, default: () => [10, 20, 50] },
  itemLabel: { type: String, default: 'mục' },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['change'])

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.limit)))
const currentPage = computed(() => Math.min(totalPages.value, Math.floor(props.skip / props.limit) + 1))
const rangeStart = computed(() => (props.total ? props.skip + 1 : 0))
const rangeEnd = computed(() => Math.min(props.skip + props.limit, props.total))

// Danh sách số trang có dấu "…" khi nhiều trang: 1 … 4 5 6 … 20
const pages = computed(() => {
  const total = totalPages.value
  const current = currentPage.value
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
  const items = [1]
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)
  if (start > 2) items.push('…')
  for (let p = start; p <= end; p += 1) items.push(p)
  if (end < total - 1) items.push('…')
  items.push(total)
  return items
})

function goTo(page) {
  if (props.disabled) return
  const target = Math.min(Math.max(1, page), totalPages.value)
  if (target === currentPage.value) return
  emit('change', { skip: (target - 1) * props.limit, limit: props.limit })
}

function changeSize(event) {
  emit('change', { skip: 0, limit: Number(event.target.value) })
}
</script>

<template>
  <footer
    v-if="total > 0"
    class="flex flex-col gap-3 border-t border-slate-100 px-5 py-3 text-sm sm:flex-row sm:items-center sm:justify-between"
  >
    <div class="flex flex-wrap items-center gap-3 text-slate-500">
      <span>
        Hiển thị <b class="text-slate-700">{{ rangeStart }}–{{ rangeEnd }}</b>
        / <b class="text-slate-700">{{ total }}</b> {{ itemLabel }}
      </span>
      <label class="flex items-center gap-1.5">
        <span>Mỗi trang</span>
        <select
          :value="limit"
          :disabled="disabled"
          class="rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm text-slate-700 outline-none focus:border-blue-400"
          @change="changeSize"
        >
          <option v-for="size in pageSizeOptions" :key="size" :value="size">{{ size }}</option>
        </select>
      </label>
    </div>

    <nav v-if="totalPages > 1" class="flex flex-wrap items-center gap-1" aria-label="Phân trang">
      <button
        type="button"
        class="rounded-lg border border-slate-200 px-2.5 py-1.5 text-slate-600 hover:bg-slate-50 disabled:opacity-40"
        :disabled="disabled || currentPage === 1"
        aria-label="Trang trước"
        @click="goTo(currentPage - 1)"
      >
        ‹
      </button>
      <template v-for="(item, index) in pages" :key="`${item}-${index}`">
        <span v-if="item === '…'" class="px-1.5 text-slate-400">…</span>
        <button
          v-else
          type="button"
          class="min-w-[34px] rounded-lg border px-2.5 py-1.5 font-semibold"
          :class="item === currentPage
            ? 'border-blue-600 bg-blue-600 text-white'
            : 'border-slate-200 text-slate-600 hover:bg-slate-50'"
          :disabled="disabled"
          :aria-current="item === currentPage ? 'page' : undefined"
          @click="goTo(item)"
        >
          {{ item }}
        </button>
      </template>
      <button
        type="button"
        class="rounded-lg border border-slate-200 px-2.5 py-1.5 text-slate-600 hover:bg-slate-50 disabled:opacity-40"
        :disabled="disabled || currentPage === totalPages"
        aria-label="Trang sau"
        @click="goTo(currentPage + 1)"
      >
        ›
      </button>
    </nav>
  </footer>
</template>
