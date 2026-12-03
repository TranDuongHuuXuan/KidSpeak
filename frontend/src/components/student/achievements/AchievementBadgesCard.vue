<script setup>
import AchievementEmptyState from './AchievementEmptyState.vue'

// Huy hiệu của bé. Chỉ hiển thị — không có logic đổi quà / phần thưởng.
defineProps({
  badges: { type: Array, default: () => [] }, // [{ id, icon, name, description, earned, progress? }]
  available: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
})
</script>

<template>
  <section class="flex h-full flex-col rounded-[24px] border border-amber-100 bg-white p-5 shadow-sm" aria-labelledby="badges-title">
    <h3 id="badges-title" class="text-lg font-extrabold text-kids-text">🏅 Huy hiệu của bé</h3>
    <p class="mt-0.5 text-xs text-slate-500">Mỗi huy hiệu ghi lại một cố gắng của con.</p>

    <div v-if="loading" class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3" aria-busy="true">
      <div v-for="index in 6" :key="index" class="h-32 animate-pulse rounded-2xl bg-slate-100"></div>
    </div>

    <ul v-else-if="available && badges.length" class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
      <li
        v-for="badge in badges"
        :key="badge.id"
        class="flex flex-col items-center rounded-2xl border p-3 text-center transition hover:-translate-y-0.5"
        :class="badge.earned ? 'border-amber-200 bg-amber-50' : 'border-slate-100 bg-slate-50'"
      >
        <span class="text-3xl" :class="{ 'opacity-40 grayscale': !badge.earned }" aria-hidden="true">{{ badge.icon }}</span>
        <p class="mt-1 text-sm font-extrabold" :class="badge.earned ? 'text-kids-text' : 'text-slate-400'">{{ badge.name }}</p>
        <p class="mt-0.5 line-clamp-2 text-[11px] text-slate-500">{{ badge.description }}</p>
        <span v-if="badge.earned" class="mt-2 rounded-full bg-amber-200/70 px-2 py-0.5 text-[10px] font-bold text-amber-900">Đã đạt</span>
        <div v-else-if="Number.isFinite(badge.progress)" class="mt-2 w-full">
          <div class="h-1.5 overflow-hidden rounded-full bg-slate-200" role="progressbar" :aria-valuenow="Math.round(badge.progress * 100)" aria-valuemin="0" aria-valuemax="100" :aria-label="`Tiến độ huy hiệu ${badge.name}`">
            <div class="h-full rounded-full bg-amber-400" :style="{ width: `${Math.round(badge.progress * 100)}%` }"></div>
          </div>
          <p class="mt-0.5 text-[10px] text-slate-400">{{ Math.round(badge.progress * 100) }}%</p>
        </div>
        <span v-else class="mt-2 text-[10px] font-bold text-slate-400">Chưa đạt</span>
      </li>
    </ul>

    <AchievementEmptyState
      v-else
      class="mt-4 flex-1"
      emoji="🏅"
      title="Chưa có huy hiệu nào"
      :message="available ? 'Con cứ học đều đặn, huy hiệu sẽ đến thôi!' : 'Bộ sưu tập huy hiệu sẽ mở khi hệ thống huy hiệu hoạt động.'"
    />
  </section>
</template>
