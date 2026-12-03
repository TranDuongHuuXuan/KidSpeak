<script setup>
import AdminIcon from '../../admin/AdminIcon.vue'
import { lessonLevelLabel } from './expertDirectoryFormat'

// Bài học trong một danh mục (backend chỉ trả bài đã duyệt & đang hoạt động).
defineProps({
  category: { type: Object, required: true },
  lessons: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
})
const emit = defineEmits(['back', 'select', 'retry'])
</script>

<template>
  <section aria-labelledby="category-lessons-heading">
    <button type="button" class="inline-flex items-center gap-1.5 rounded-lg px-1 py-1 text-sm font-bold text-slate-500 hover:text-kids-cta focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300" @click="emit('back')">
      <AdminIcon name="back" :size="16" />Danh mục bài học
    </button>
    <h3 id="category-lessons-heading" class="mt-2 text-lg font-extrabold text-kids-text">{{ category.name }}</h3>
    <p v-if="category.description" class="mt-1 text-sm text-slate-500">{{ category.description }}</p>

    <div v-if="loading" class="mt-4 space-y-3" aria-busy="true">
      <div v-for="index in 3" :key="index" class="h-24 animate-pulse rounded-2xl bg-slate-100"></div>
    </div>
    <div v-else-if="errorMessage" class="mt-4 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700" role="alert">
      {{ errorMessage }} <button type="button" class="ml-1 font-bold underline" @click="emit('retry')">Thử lại</button>
    </div>
    <p v-else-if="!lessons.length" class="mt-4 rounded-2xl border border-dashed border-amber-200 bg-amber-50/40 p-5 text-center text-sm text-slate-500">
      Danh mục này chưa có bài học nào được duyệt.
    </p>
    <ul v-else class="mt-4 space-y-3">
      <li v-for="lesson in lessons" :key="lesson.id">
        <button
          type="button"
          class="flex w-full items-start gap-3 rounded-2xl border border-slate-200 bg-white p-3 text-left transition hover:border-sky-300 hover:bg-sky-50/40 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-sky-200"
          :aria-label="`Xem trước bài học ${lesson.title}`"
          @click="emit('select', lesson)"
        >
          <span class="flex h-20 w-24 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-slate-50 text-slate-300">
            <img v-if="lesson.image" :src="lesson.image" alt="" loading="lazy" class="h-full w-full object-cover" />
            <AdminIcon v-else name="image" :size="22" />
          </span>
          <span class="min-w-0 flex-1">
            <span class="block font-bold text-kids-text">{{ lesson.title }}</span>
            <span v-if="lesson.description" class="mt-0.5 line-clamp-2 block text-xs text-slate-500">{{ lesson.description }}</span>
            <span class="mt-1.5 flex flex-wrap gap-1.5">
              <span v-if="lesson.level" class="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-bold text-amber-800">{{ lessonLevelLabel(lesson.level) }}</span>
              <span v-if="Number.isFinite(lesson.vocabulary_count)" class="rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-bold text-sky-800">{{ lesson.vocabulary_count }} từ vựng</span>
            </span>
          </span>
        </button>
      </li>
    </ul>
  </section>
</template>
