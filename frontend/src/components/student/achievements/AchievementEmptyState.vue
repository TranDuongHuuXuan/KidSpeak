<script setup>
// Trạng thái trống dùng chung cho các khối của trang Thành tích.
defineProps({
  emoji: { type: String, default: '🌱' },
  title: { type: String, required: true },
  message: { type: String, default: '' },
})
</script>

<template>
  <div class="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 px-5 py-8 text-center" role="status">
    <p class="text-4xl" aria-hidden="true">{{ emoji }}</p>
    <p class="mt-2 text-sm font-extrabold text-kids-text">{{ title }}</p>
    <p v-if="message" class="mt-1 max-w-sm text-xs leading-5 text-slate-500">{{ message }}</p>
    <slot />
  </div>
</template>
