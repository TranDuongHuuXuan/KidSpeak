<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

// Hỏi khi học viên bấm vào giảng viên đã tham gia: vào học ngay hay xem chi tiết lớp.
defineProps({
  expertName: { type: String, required: true },
})
const emit = defineEmits(['learn', 'detail', 'cancel'])
const learnButton = ref(null)

function onKey(event) {
  if (event.key === 'Escape') {
    event.stopPropagation()
    emit('cancel')
  }
}
onMounted(() => {
  learnButton.value?.focus()
  window.addEventListener('keydown', onKey, true)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))
</script>

<template>
  <Teleport to="body">
    <div class="fixed inset-0 z-[90] flex items-center justify-center bg-slate-950/50 p-4" @click.self="emit('cancel')">
      <section role="dialog" aria-modal="true" aria-labelledby="enrolled-title" aria-describedby="enrolled-desc" class="w-full max-w-md rounded-[24px] bg-white p-6 text-center shadow-2xl">
        <p class="text-5xl" aria-hidden="true">🎒</p>
        <h2 id="enrolled-title" class="mt-2 text-xl font-extrabold text-kids-text">Con đã vào lớp rồi!</h2>
        <p id="enrolled-desc" class="mt-2 text-sm leading-6 text-slate-600">
          Con đang học lớp của <strong class="text-kids-cta">{{ expertName }}</strong>.
          Con có muốn vào học ngay luôn không?
        </p>
        <div class="mt-6 flex flex-col gap-2">
          <button ref="learnButton" type="button" class="rounded-2xl bg-kids-cta px-5 py-3 text-sm font-extrabold text-white transition hover:bg-orange-600 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-orange-200" @click="emit('learn')">
            Vào học ngay 🚀
          </button>
          <button type="button" class="rounded-2xl border border-slate-200 px-5 py-3 text-sm font-bold text-slate-600 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-slate-200" @click="emit('detail')">
            Xem chi tiết lớp
          </button>
          <button type="button" class="px-5 py-2 text-xs font-bold text-slate-400 hover:text-slate-600" @click="emit('cancel')">Để sau</button>
        </div>
      </section>
    </div>
  </Teleport>
</template>
