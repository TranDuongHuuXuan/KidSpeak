<script setup>
import AdminIcon from '../../admin/AdminIcon.vue'
import { lessonLevelLabel } from './expertDirectoryFormat'

// Xem trước bài học: chỉ thông tin và danh sách từ — KHÔNG tự bắt đầu luyện phát âm.
defineProps({
  lesson: { type: Object, default: null },
  loading: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
  forbidden: { type: Boolean, default: false },
  backLabel: { type: String, default: 'Danh sách bài học' },
})
const emit = defineEmits(['back', 'retry'])
</script>

<template>
  <section aria-labelledby="lesson-preview-heading">
    <button type="button" class="inline-flex items-center gap-1.5 rounded-lg px-1 py-1 text-sm font-bold text-slate-500 hover:text-kids-cta focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300" @click="emit('back')">
      <AdminIcon name="back" :size="16" />{{ backLabel }}
    </button>

    <div v-if="loading" class="mt-4 space-y-3" aria-busy="true">
      <div class="h-44 animate-pulse rounded-2xl bg-slate-100"></div>
      <div class="h-5 w-2/3 animate-pulse rounded bg-slate-100"></div>
      <div class="grid grid-cols-2 gap-2"><div v-for="index in 4" :key="index" class="h-12 animate-pulse rounded-xl bg-slate-100"></div></div>
    </div>

    <div v-else-if="forbidden" class="mt-4 rounded-2xl bg-slate-50 p-6 text-center" role="status">
      <p class="text-4xl" aria-hidden="true">🔒</p>
      <p class="mt-2 font-extrabold text-kids-text">Bài học chưa được công bố</p>
      <p class="mt-1 text-sm text-slate-500">{{ errorMessage || 'Bài học đang chờ duyệt hoặc không còn khả dụng.' }}</p>
    </div>

    <div v-else-if="errorMessage" class="mt-4 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700" role="alert">
      {{ errorMessage }} <button type="button" class="ml-1 font-bold underline" @click="emit('retry')">Thử lại</button>
    </div>

    <template v-else-if="lesson">
      <div v-if="lesson.image" class="mt-3 overflow-hidden rounded-2xl bg-slate-50">
        <img :src="lesson.image" :alt="`Ảnh minh hoạ bài học ${lesson.title}`" class="h-48 w-full object-contain" />
      </div>
      <h3 id="lesson-preview-heading" class="mt-4 text-xl font-extrabold text-kids-text">{{ lesson.title }}</h3>
      <div class="mt-1.5 flex flex-wrap gap-1.5">
        <span v-if="lesson.level" class="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-bold text-amber-800">{{ lessonLevelLabel(lesson.level) }}</span>
        <span v-if="lesson.vocabularies" class="rounded-full bg-sky-50 px-2.5 py-0.5 text-xs font-bold text-sky-800">{{ lesson.vocabularies.length }} từ vựng</span>
      </div>
      <p v-if="lesson.description" class="mt-3 text-sm leading-6 text-slate-600">{{ lesson.description }}</p>

      <h4 class="mt-5 text-sm font-extrabold text-kids-text">Từ vựng trong bài</h4>
      <p v-if="!lesson.vocabularies?.length" class="mt-2 text-sm text-slate-400">Bài học chưa có từ vựng được duyệt.</p>
      <ul v-else class="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
        <li v-for="word in lesson.vocabularies" :key="word.id" class="flex items-center gap-2 rounded-xl bg-amber-50 p-2">
          <img v-if="word.image_url" :src="word.image_url" alt="" loading="lazy" class="h-10 w-10 shrink-0 rounded-lg bg-white object-cover" />
          <span class="min-w-0">
            <span class="block truncate font-bold text-kids-text">{{ word.word }}</span>
            <span v-if="word.pronunciation" class="block truncate text-[11px] text-slate-500">{{ word.pronunciation }}</span>
          </span>
        </li>
      </ul>
      <p class="mt-4 rounded-xl bg-sky-50 p-3 text-xs leading-5 text-sky-800">👀 Đây là phần xem trước. Con tham gia lớp của giảng viên để học và luyện phát âm theo lộ trình nhé!</p>
    </template>
  </section>
</template>
