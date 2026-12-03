<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

// Hộp chúc mừng khi học viên được mở cấp mới, kèm pháo giấy rơi (tắt khi người dùng giảm chuyển động).
const props = defineProps({
  levels: { type: Array, required: true }, // [{ expertName, level, label }]
})
const emit = defineEmits(['close'])

const closeButton = ref(null)
const pieces = Array.from({ length: 36 }, (_, index) => ({
  id: index,
  emoji: ['🎉', '⭐', '🎈', '✨', '🌟'][index % 5],
  left: `${(index * 37) % 100}%`,
  delay: `${(index % 9) * 0.18}s`,
  duration: `${2.6 + (index % 5) * 0.35}s`,
}))
const first = computed(() => props.levels[0])

function onKey(event) {
  if (event.key === 'Escape') emit('close')
}
onMounted(() => {
  closeButton.value?.focus()
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="fixed inset-0 z-[80] flex items-center justify-center overflow-hidden bg-slate-950/50 p-4" @click.self="emit('close')">
    <div class="confetti pointer-events-none absolute inset-0" aria-hidden="true">
      <span v-for="piece in pieces" :key="piece.id" class="absolute -top-10 text-2xl" :style="{ left: piece.left, animationDelay: piece.delay, animationDuration: piece.duration }">{{ piece.emoji }}</span>
    </div>
    <section role="dialog" aria-modal="true" aria-labelledby="level-up-title" class="pop relative w-full max-w-md rounded-[28px] bg-white p-7 text-center shadow-2xl">
      <p class="text-6xl" aria-hidden="true">🎉</p>
      <h2 id="level-up-title" class="mt-3 text-2xl font-extrabold text-kids-text">Giỏi quá! Con đã lên cấp mới!</h2>
      <p class="mt-2 text-sm leading-6 text-slate-600">
        Cấp <strong class="text-kids-cta">{{ first.label }}</strong>
        <template v-if="first.expertName"> (giảng viên {{ first.expertName }})</template> đã được mở.
        Cùng chinh phục những chủ đề mới nhé!
      </p>
      <ul v-if="levels.length > 1" class="mt-3 space-y-1 text-xs text-slate-500">
        <li v-for="item in levels.slice(1)" :key="`${item.expertName}-${item.level}`">Cấp {{ item.label }} · {{ item.expertName }}</li>
      </ul>
      <button ref="closeButton" type="button" class="mt-6 w-full rounded-2xl bg-kids-primary px-5 py-3 text-sm font-extrabold text-kids-text transition hover:bg-amber-400 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-amber-200" @click="emit('close')">Học tiếp thôi! 🚀</button>
    </section>
  </div>
</template>

<style scoped>
.confetti span {
  animation-name: fall;
  animation-timing-function: linear;
  animation-iteration-count: 2;
}
@keyframes fall {
  from { transform: translateY(0) rotate(0deg); opacity: 1; }
  to { transform: translateY(110vh) rotate(540deg); opacity: 0.6; }
}
.pop {
  animation: pop 0.45s cubic-bezier(0.2, 1.4, 0.5, 1);
}
@keyframes pop {
  from { transform: scale(0.7); opacity: 0; }
  to { transform: scale(1); opacity: 1; }
}
@media (prefers-reduced-motion: reduce) {
  .confetti { display: none; }
  .pop { animation: none; }
}
</style>
