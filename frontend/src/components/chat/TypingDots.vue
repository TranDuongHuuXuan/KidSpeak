<script setup>
defineProps({ label: { type: String, default: '' } })
</script>

<template>
  <div class="flex items-center gap-2 px-1 text-[11px] text-slate-500" role="status" aria-live="polite">
    <span class="flex items-center gap-1 rounded-full bg-white px-3 py-2 shadow-sm" aria-hidden="true">
      <i v-for="dot in 3" :key="dot" class="typing-dot h-1.5 w-1.5 rounded-full bg-slate-400" :style="{ animationDelay: `${(dot - 1) * 0.15}s` }"></i>
    </span>
    <span>{{ label }}</span>
  </div>
</template>

<style scoped>
.typing-dot {
  animation: typing-bounce 1s infinite ease-in-out;
}

@keyframes typing-bounce {
  0%, 80%, 100% { transform: translateY(0); opacity: 0.5; }
  40% { transform: translateY(-3px); opacity: 1; }
}

@media (prefers-reduced-motion: reduce) {
  .typing-dot { animation: none; }
}
</style>
