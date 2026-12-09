<script setup>
/** Tách từng tiếng thành âm đầu | vần | thanh (theo cách đánh vần sách Tiếng Việt 1). */
defineProps({
  syllables: { type: Array, default: () => [] },
})

const TONE_HINTS = {
  ngang: 'giữ giọng đều',
  huyen: 'hạ giọng xuống nhẹ',
  sac: 'đưa giọng lên cao',
  hoi: 'hạ xuống rồi kéo lên',
  nga: 'lên, ngắt nhẹ rồi lên cao',
  nang: 'hạ thấp và dừng gọn',
}
</script>

<template>
  <section class="rounded-3xl border border-kids-text/10 bg-white p-5 shadow-sm sm:p-6" aria-labelledby="syllable-blocks-heading">
    <p class="text-xs font-extrabold uppercase tracking-wider text-kids-secondary">Ghép tiếng</p>
    <h2 id="syllable-blocks-heading" class="mt-1 text-lg font-extrabold text-kids-text">Bé đánh vần từng tiếng</h2>
    <p class="mt-1 text-xs text-kids-text/60">Mỗi tiếng gồm <b>âm đầu</b> + <b>vần</b> + <b>thanh</b>. Bấm "Đọc đánh vần" để nghe mẫu.</p>

    <div class="mt-4 flex flex-wrap gap-4">
      <article v-for="(syllable, index) in syllables" :key="`${syllable.text}-${index}`" class="min-w-[180px] flex-1 rounded-2xl bg-kids-bg/70 p-4">
        <p class="text-center text-3xl font-extrabold text-kids-text">{{ syllable.text }}</p>
        <div v-if="syllable.valid" class="mt-3 grid grid-cols-3 gap-2 text-center">
          <div class="rounded-xl bg-sky-100 px-2 py-2 text-sky-900">
            <p class="text-[10px] font-bold uppercase">Âm đầu</p>
            <p class="mt-1 text-lg font-extrabold">{{ syllable.initial || '–' }}</p>
            <p class="text-[11px]">{{ syllable.initialName || 'không có' }}</p>
          </div>
          <div class="rounded-xl bg-amber-100 px-2 py-2 text-amber-900">
            <p class="text-[10px] font-bold uppercase">Vần</p>
            <p class="mt-1 text-lg font-extrabold">{{ syllable.rhyme }}</p>
            <p class="text-[11px]">&nbsp;</p>
          </div>
          <div class="rounded-xl bg-violet-100 px-2 py-2 text-violet-900">
            <p class="text-[10px] font-bold uppercase">Thanh</p>
            <p class="mt-1 text-lg font-extrabold">{{ syllable.toneName }}</p>
            <p class="text-[11px]">{{ TONE_HINTS[syllable.tone] || '' }}</p>
          </div>
        </div>
        <p v-if="syllable.valid" class="mt-3 text-center text-sm font-semibold text-kids-text/80">
          {{ syllable.spelling.join(' – ') }}
        </p>
        <p v-else class="mt-3 text-center text-xs text-kids-text/60">Tiếng này bé nghe đọc cả tiếng nhé.</p>
      </article>
    </div>
  </section>
</template>
