<script setup>
import { RouterLink } from 'vue-router'

defineProps({
  topic: { type: Object, required: true },
  index: { type: Number, required: true },
  progress: { type: Object, default: () => ({ practiced: 0, average: null }) },
})

const COLORS = ['bg-amber-100', 'bg-sky-100', 'bg-emerald-100', 'bg-rose-100', 'bg-violet-100', 'bg-lime-100']
</script>

<template>
  <RouterLink
    :to="topic.free ? { name: 'GuestLearningTopic', params: { topicSlug: topic.slug } } : { name: 'Register' }"
    class="group relative flex h-full flex-col overflow-hidden rounded-3xl border border-kids-text/10 bg-white p-3 shadow-sm transition duration-200 hover:-translate-y-1 hover:shadow-lg focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-kids-secondary/40"
    :class="topic.free ? 'hover:border-kids-secondary/60' : 'hover:border-kids-cta/50'"
    :aria-label="topic.free ? `Học thử chủ đề ${topic.title}` : `${topic.title} — đăng ký để mở khóa`"
  >
    <div class="relative flex h-44 items-center justify-center overflow-hidden rounded-2xl" :class="COLORS[index % COLORS.length]">
      <img v-if="topic.image" :src="topic.image" :alt="`Minh họa chủ đề ${topic.title}`" class="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105" :class="{ 'opacity-50 grayscale': !topic.free }" loading="lazy" />
      <span v-else class="text-6xl" :class="{ 'opacity-50 grayscale': !topic.free }" aria-hidden="true">📚</span>
      <span class="absolute left-3 top-3 rounded-full bg-white/90 px-3 py-1 text-xs font-extrabold text-kids-text">
        {{ String(index + 1).padStart(2, '0') }}
      </span>
      <span v-if="topic.free" class="absolute right-3 top-3 rounded-full bg-feedback-success px-3 py-1 text-xs font-extrabold text-white">Học thử</span>
      <span v-else class="absolute inset-0 flex flex-col items-center justify-center gap-1 bg-kids-text/30 text-white">
        <span class="text-4xl" aria-hidden="true">🔒</span>
        <span class="rounded-full bg-kids-text/70 px-3 py-1 text-xs font-bold">Dành cho học sinh</span>
      </span>
    </div>

    <div class="flex flex-1 flex-col p-3 sm:p-4">
      <p v-if="topic.categoryName" class="text-[11px] font-bold uppercase tracking-wide text-kids-text/50">{{ topic.categoryName }}</p>
      <h2 class="mt-1 text-lg font-extrabold text-kids-text">{{ topic.title }}</h2>
      <p class="mt-2 line-clamp-2 flex-1 text-sm leading-6 text-kids-text/70">{{ topic.description || 'Luyện phát âm các từ quen thuộc cùng KidSpeak.' }}</p>

      <div v-if="topic.free && progress.practiced" class="mt-3">
        <div class="flex justify-between text-xs font-semibold text-kids-text/65">
          <span>Đã luyện {{ progress.practiced }}/{{ topic.freeWordCount }} từ</span>
          <span v-if="progress.average !== null">TB {{ progress.average }} điểm</span>
        </div>
        <div class="mt-1 h-2 overflow-hidden rounded-full bg-kids-text/10">
          <div class="h-full rounded-full bg-kids-secondary" :style="{ width: `${Math.min(100, (progress.practiced / Math.max(1, topic.freeWordCount)) * 100)}%` }"></div>
        </div>
      </div>

      <div class="mt-4 flex items-center justify-between gap-3">
        <span class="text-xs font-semibold text-kids-text/60">
          <template v-if="topic.free">{{ topic.freeWordCount }}/{{ topic.wordCount }} từ học thử</template>
          <template v-else>{{ topic.wordCount }} từ vựng</template>
        </span>
        <span class="inline-flex items-center gap-1 text-sm font-bold text-kids-text transition-colors" :class="topic.free ? 'group-hover:text-kids-secondary' : 'group-hover:text-kids-cta'">
          {{ topic.free ? (progress.practiced ? 'Luyện tiếp' : 'Học thử ngay') : 'Đăng ký để mở' }}
          <svg viewBox="0 0 20 20" class="h-4 w-4 fill-none stroke-current" stroke-width="1.8" aria-hidden="true">
            <path d="M4 10h12m-5-5 5 5-5 5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </span>
      </div>
    </div>
  </RouterLink>
</template>
