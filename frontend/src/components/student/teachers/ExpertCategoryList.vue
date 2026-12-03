<script setup>
import AdminIcon from '../../admin/AdminIcon.vue'

// Danh mục bài học của giảng viên (trong panel chi tiết).
defineProps({
  categories: { type: Array, default: () => [] },
})
const emit = defineEmits(['select'])
</script>

<template>
  <section aria-labelledby="expert-categories-heading">
    <h3 id="expert-categories-heading" class="text-base font-extrabold text-kids-text">📚 Danh mục bài học</h3>
    <p v-if="!categories.length" class="mt-3 rounded-2xl border border-dashed border-amber-200 bg-amber-50/40 p-5 text-center text-sm text-slate-500">
      Giảng viên chưa có danh mục bài học nào được công bố.
    </p>
    <ul v-else class="mt-3 grid gap-3 sm:grid-cols-2">
      <li v-for="category in categories" :key="category.id">
        <button
          type="button"
          class="flex h-full w-full items-start gap-3 rounded-2xl border border-slate-200 bg-white p-3 text-left transition hover:border-amber-300 hover:bg-amber-50/40 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-amber-200"
          :aria-label="`Xem bài học trong danh mục ${category.name}`"
          @click="emit('select', category)"
        >
          <span class="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-slate-50 text-slate-300">
            <img v-if="category.image" :src="category.image" alt="" loading="lazy" class="h-full w-full object-cover" />
            <AdminIcon v-else name="lessons" :size="20" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block truncate font-bold text-kids-text">{{ category.name }}</span>
            <span v-if="category.description" class="mt-0.5 line-clamp-2 block text-xs text-slate-500">{{ category.description }}</span>
            <span v-if="Number.isFinite(category.lesson_count)" class="mt-1 inline-block text-[11px] font-bold text-sky-700">{{ category.lesson_count }} bài học</span>
          </span>
          <AdminIcon name="arrow" :size="16" class="mt-1 shrink-0 text-slate-400" />
        </button>
      </li>
    </ul>
  </section>
</template>
