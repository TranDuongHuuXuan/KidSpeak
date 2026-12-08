<script setup>
import { computed } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'

const props = defineProps({
  result: { type: Object, required: true },
})

const TONE_NAMES = { ngang: 'ngang', huyen: 'huyền', sac: 'sắc', hoi: 'hỏi', nga: 'ngã', nang: 'nặng' }

const syllables = computed(() => (props.result.syllables || []).map((item) => ({
  ...item,
  parts: [
    item.initial_target && { key: 'initial', label: 'Âm đầu', target: item.initial_target, heard: item.initial_heard, ok: item.initial_ok },
    item.rhyme_target && { key: 'rhyme', label: 'Vần', target: item.rhyme_target, heard: item.rhyme_heard, ok: item.rhyme_ok },
    { key: 'tone', label: 'Thanh', target: TONE_NAMES[item.tone_target] || item.tone_target, heard: TONE_NAMES[item.tone_heard] || item.tone_heard, ok: item.tone_ok },
  ].filter(Boolean),
})))
const scoreTone = computed(() => {
  if (props.result.overall >= 90) return 'bg-emerald-100 text-emerald-800'
  if (props.result.overall >= 70) return 'bg-kids-primary/50 text-kids-text'
  if (props.result.overall >= 50) return 'bg-amber-100 text-amber-900'
  return 'bg-rose-100 text-rose-800'
})
</script>

<template>
  <section class="rounded-3xl border border-sky-200 bg-sky-50/80 p-5 shadow-sm sm:p-6" aria-labelledby="pronunciation-result-heading" aria-live="polite">
    <div class="flex flex-col gap-5 sm:flex-row sm:items-center">
      <div class="flex h-28 w-28 shrink-0 flex-col items-center justify-center rounded-full border-4 border-white shadow-sm" :class="scoreTone">
        <span class="text-4xl font-extrabold">{{ result.overall }}</span><span class="text-[9px] font-bold uppercase">/ 100</span>
      </div>
      <div class="flex-1">
        <span class="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-[11px] font-extrabold text-amber-900"><AdminIcon name="sparkles" :size="14" />{{ result.label }}</span>
        <h2 id="pronunciation-result-heading" class="mt-3 text-xl font-extrabold text-kids-text">{{ result.classification }}</h2>
        <p class="mt-1 text-sm text-slate-600">
          Máy nghe được:
          <b v-if="result.transcription" class="text-kids-text">“{{ result.transcription }}”</b>
          <span v-else class="italic text-slate-400">chưa nghe rõ</span>
        </p>
      </div>
    </div>

    <!-- Từng tiếng: âm đầu / vần / thanh đúng hay sai -->
    <div v-if="syllables.length" class="mt-5 flex flex-wrap gap-3">
      <article v-for="(item, index) in syllables" :key="`${item.target}-${index}`" class="min-w-[150px] flex-1 rounded-2xl bg-white p-3">
        <p class="text-center text-2xl font-extrabold" :class="item.initial_ok && item.rhyme_ok && item.tone_ok ? 'text-emerald-600' : 'text-rose-600'">{{ item.target }}</p>
        <ul class="mt-2 space-y-1">
          <li v-for="part in item.parts" :key="part.key" class="flex items-center justify-between gap-2 rounded-lg px-2 py-1 text-xs" :class="part.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-rose-50 text-rose-800'">
            <span class="font-semibold">{{ part.label }}</span>
            <span class="font-bold">
              {{ part.target }}<template v-if="!part.ok"> → {{ part.heard || '?' }}</template>
              <span aria-hidden="true">{{ part.ok ? ' ✓' : ' ✗' }}</span>
              <span class="sr-only">{{ part.ok ? 'đúng' : 'sai' }}</span>
            </span>
          </li>
        </ul>
      </article>
    </div>

    <div class="mt-5 grid gap-3 sm:grid-cols-3">
      <article v-for="part in result.components" :key="part.key" class="rounded-2xl bg-white p-4">
        <div class="flex items-center justify-between gap-2 text-xs"><h3 class="font-bold text-slate-600">{{ part.label }}</h3><span class="font-extrabold text-kids-text">{{ part.score }}/100</span></div>
        <div class="mt-3 h-3 overflow-hidden rounded-full bg-slate-100" role="progressbar" :aria-valuenow="part.score" aria-valuemin="0" aria-valuemax="100" :aria-label="`Điểm ${part.label}`"><div class="h-full rounded-full transition-all" :class="part.score >= 80 ? 'bg-emerald-400' : part.score >= 50 ? 'bg-amber-400' : 'bg-rose-400'" :style="{ width: `${part.score}%` }"></div></div>
      </article>
    </div>
  </section>
</template>
