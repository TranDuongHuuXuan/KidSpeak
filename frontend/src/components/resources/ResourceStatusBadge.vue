<script setup>
import { computed } from 'vue'
import { STATUS_META } from './resourceConfig'

const props = defineProps({
  status: { type: String, required: true },
  label: { type: String, default: '' }, // ghi đè nhãn (vd. "Đã đính kèm" cho file không cần duyệt)
  compact: { type: Boolean, default: false },
})
const meta = computed(() => STATUS_META[props.status] || STATUS_META.none)
</script>

<template>
  <span
    class="inline-flex items-center gap-1 whitespace-nowrap rounded-full font-semibold ring-1 ring-inset"
    :class="[meta.cls, compact ? 'px-1.5 py-0.5 text-[10px]' : 'gap-1.5 px-2.5 py-1 text-xs']"
  >
    <span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ label || meta.label }}
  </span>
</template>
