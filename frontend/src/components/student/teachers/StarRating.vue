<script setup>
// Hiển thị số sao (chỉ đọc). value = null → giảng viên chưa có đánh giá.
const props = defineProps({
  value: { type: Number, default: null },
  count: { type: Number, default: null },
  max: { type: Number, default: 5 },
  size: { type: String, default: 'text-sm' },
})
const hasValue = () => Number.isFinite(props.value)
</script>

<template>
  <span
    v-if="hasValue()"
    class="inline-flex items-center gap-1"
    :aria-label="`Đánh giá ${props.value.toFixed(1)} trên ${props.max} sao${count ? `, ${count} lượt` : ''}`"
    role="img"
  >
    <span :class="size" class="leading-none tracking-tight" aria-hidden="true">
      <span v-for="index in max" :key="index" :class="index <= Math.round(value) ? 'text-amber-400' : 'text-slate-200'">★</span>
    </span>
    <span class="text-xs font-bold text-slate-600" aria-hidden="true">{{ value.toFixed(1) }}<template v-if="count"> ({{ count }})</template></span>
  </span>
  <span v-else class="inline-flex items-center gap-1 text-xs font-semibold text-slate-400">
    <span :class="size" class="leading-none text-slate-200" aria-hidden="true">★</span>Chưa có đánh giá
  </span>
</template>
