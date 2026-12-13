<script setup>
// Chọn số sao (1–5) để đánh giá. Nhóm radio → dùng được bằng bàn phím và trình đọc màn hình.
import { ref } from 'vue'

const model = defineModel({ type: Number, default: 0 })
defineProps({ disabled: { type: Boolean, default: false } })

const LABELS = ['', 'Chưa hài lòng', 'Tạm được', 'Khá tốt', 'Rất tốt', 'Tuyệt vời']
const hover = ref(0)
</script>

<template>
  <div class="flex flex-wrap items-center gap-2">
    <div class="flex" role="radiogroup" aria-label="Chọn số sao" @mouseleave="hover = 0">
      <label
        v-for="star in 5"
        :key="star"
        class="cursor-pointer px-0.5 text-3xl leading-none transition hover:scale-110"
        :class="[(hover || model) >= star ? 'text-amber-400' : 'text-slate-200', { 'pointer-events-none opacity-60': disabled }]"
        @mouseenter="hover = star"
      >
        <input v-model="model" type="radio" name="star-rating" class="sr-only" :value="star" :disabled="disabled" :aria-label="`${star} sao – ${LABELS[star]}`" />
        <span aria-hidden="true">★</span>
      </label>
    </div>
    <span class="text-sm font-bold text-amber-700" aria-live="polite">{{ LABELS[hover || model] || 'Chọn số sao' }}</span>
  </div>
</template>
