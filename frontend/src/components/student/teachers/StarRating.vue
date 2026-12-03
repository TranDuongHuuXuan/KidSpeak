<script setup>
// Hiển thị số sao (chỉ đọc).
const props = defineProps({
  value: { type: Number, required: true },
  max: { type: Number, default: 5 },
  size: { type: String, default: 'text-sm' },
})
</script>

<template>
  <span class="inline-flex items-center gap-1" :aria-label="`Đánh giá ${props.value} trên ${props.max} sao`" role="img">
    <span :class="size" class="leading-none tracking-tight" aria-hidden="true">
      <span v-for="index in max" :key="index" :class="index <= Math.round(value) ? 'text-amber-400' : 'text-slate-200'">★</span>
    </span>
    <span class="text-xs font-bold text-slate-600" aria-hidden="true">{{ value.toFixed(1) }}</span>
  </span>
</template>
