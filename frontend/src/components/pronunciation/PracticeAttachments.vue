<script setup>
/**
 * Khối «Tài liệu đính kèm»: tiêu đề + trạng thái tải / lỗi / trống + danh sách tài liệu.
 * Tài liệu hiện đúng nơi giảng viên đính: chủ đề / bài học ở trang danh sách từ, từ vựng ở thẻ từ và trang luyện.
 */
import AttachmentList from './AttachmentList.vue'

defineProps({
  items: { type: Array, default: () => [] },
  title: { type: String, default: 'Tài liệu đính kèm' },
  eyebrow: { type: String, default: 'Học thêm' },
  emptyText: { type: String, default: 'Giáo viên chưa đính kèm tài liệu nào.' },
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' },
  // Không có tài liệu thì ẩn hẳn khối (thay cho dòng «chưa có tài liệu»).
  hideWhenEmpty: { type: Boolean, default: false },
})
const emit = defineEmits(['retry'])
</script>

<template>
  <section
    v-if="loading || error || items.length || !hideWhenEmpty"
    class="rounded-3xl border border-slate-100 bg-white p-5 shadow-sm"
    aria-labelledby="practice-attachments-heading"
  >
    <div class="flex flex-wrap items-center justify-between gap-2">
      <div>
        <p class="text-xs font-extrabold uppercase tracking-wider text-sky-800">{{ eyebrow }}</p>
        <h2 id="practice-attachments-heading" class="mt-1 font-extrabold text-kids-text">{{ title }}</h2>
      </div>
      <span v-if="items.length" class="rounded-full bg-sky-50 px-3 py-1 text-[11px] font-bold text-sky-800">{{ items.length }} tài liệu</span>
    </div>

    <div v-if="loading" class="mt-4 space-y-2" aria-busy="true">
      <div v-for="n in 2" :key="n" class="h-14 animate-pulse rounded-2xl bg-slate-100"></div>
    </div>
    <p v-else-if="error" class="mt-4 flex flex-wrap items-center gap-2 rounded-xl bg-rose-50 px-4 py-3 text-xs text-rose-700" role="alert">
      {{ error }}
      <button type="button" class="font-bold underline" @click="emit('retry')">Thử lại</button>
    </p>
    <p v-else-if="!items.length" class="mt-4 rounded-2xl border border-dashed border-slate-200 px-4 py-5 text-center text-xs text-slate-500">
      {{ emptyText }}
    </p>
    <AttachmentList v-else class="mt-4" :items="items" />
  </section>
</template>
