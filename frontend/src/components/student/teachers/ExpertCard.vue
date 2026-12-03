<script setup>
import { computed } from 'vue'
import AdminIcon from '../../admin/AdminIcon.vue'
import { initialsOf } from '../../../composable/useCurrentAccount'
import { ENROLLMENT } from '../../../services/studentExpertService'
import StarRating from './StarRating.vue'
import { PLACEHOLDER_RATING } from './expertDirectoryFormat'

// Thẻ một giảng viên: ảnh lớn phủ hết chiều rộng thẻ, tên, email, đánh giá, số liệu.
const props = defineProps({
  expert: { type: Object, required: true },
})
const emit = defineEmits(['open'])

const stats = computed(() => [
  { key: 'category_count', label: 'danh mục', icon: 'lessons' },
  { key: 'lesson_count', label: 'bài học', icon: 'book' },
  { key: 'student_count', label: 'học viên', icon: 'users' },
].filter((item) => Number.isFinite(props.expert[item.key])))

const enrolled = computed(() => props.expert.enrollment_status === ENROLLMENT.ENROLLED)
const inactive = computed(() => props.expert.is_active === false)
</script>

<template>
  <article
    class="group flex h-full flex-col overflow-hidden rounded-[22px] border bg-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
    :class="inactive ? 'border-slate-200 opacity-75' : 'border-amber-100'"
  >
    <!-- Ảnh phủ hết chiều rộng thẻ -->
    <div class="relative aspect-square w-full overflow-hidden bg-gradient-to-br from-amber-100 via-amber-50 to-sky-100">
      <img
        v-if="expert.avatar_url"
        :src="expert.avatar_url"
        :alt="`Ảnh đại diện ${expert.full_name}`"
        loading="lazy"
        class="h-full w-full object-cover transition duration-300 group-hover:scale-105"
      />
      <span v-else class="flex h-full w-full items-center justify-center text-5xl font-extrabold text-amber-700/70" aria-hidden="true">{{ initialsOf(expert.full_name) }}</span>
      <div class="absolute left-2 top-2 flex flex-wrap gap-1.5">
        <span v-if="enrolled" class="inline-flex items-center gap-1 rounded-full bg-emerald-500 px-2 py-0.5 text-[10px] font-bold text-white shadow-sm"><AdminIcon name="check" :size="11" />Đã tham gia</span>
        <span v-if="inactive" class="rounded-full bg-slate-700/80 px-2 py-0.5 text-[10px] font-bold text-white">Tạm ngưng</span>
      </div>
    </div>

    <div class="flex flex-1 flex-col p-4">
      <h3 class="line-clamp-2 font-extrabold leading-snug text-kids-text">{{ expert.full_name }}</h3>
      <p v-if="expert.specialty" class="mt-0.5 truncate text-xs font-bold text-kids-cta">{{ expert.specialty }}</p>
      <p v-if="expert.email" class="mt-1 flex min-w-0 items-center gap-1 text-xs text-slate-500" :title="expert.email">
        <AdminIcon name="message" :size="12" class="shrink-0" /><span class="truncate">{{ expert.email }}</span>
      </p>
      <StarRating :value="PLACEHOLDER_RATING" class="mt-1.5" />

      <p v-if="expert.bio" class="mt-2 line-clamp-2 text-xs leading-5 text-slate-600">{{ expert.bio }}</p>

      <ul v-if="stats.length" class="mt-2 flex flex-wrap gap-1.5" aria-label="Thống kê">
        <li v-for="item in stats" :key="item.key" class="inline-flex items-center gap-1 rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-bold text-sky-800">
          <AdminIcon :name="item.icon" :size="11" />{{ expert[item.key] }} {{ item.label }}
        </li>
      </ul>

      <div class="mt-auto pt-3">
        <button
          type="button"
          class="w-full rounded-xl bg-kids-primary px-3 py-2 text-sm font-extrabold text-kids-text transition hover:bg-amber-400 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-amber-200"
          :aria-label="`Xem chi tiết giảng viên ${expert.full_name}`"
          @click="emit('open', expert, $event)"
        >Xem chi tiết</button>
      </div>
    </div>
  </article>
</template>
