<script setup>
/** Phiếu tổng kết cuối buổi học thử: điểm trung bình, huy hiệu, từ đọc tốt / cần luyện, phần còn yếu. */
import GuestSignupCta from './GuestSignupCta.vue'

defineProps({
  summary: { type: Object, required: true },
  topicTitle: { type: String, default: '' },
  lockedWordCount: { type: Number, default: 0 },
})

const emit = defineEmits(['practice'])

function practice(index) {
  emit('practice', index)
  globalThis.scrollTo?.({ top: 0, behavior: 'smooth' })
}
</script>

<template>
  <section class="rounded-3xl border-2 border-kids-primary/50 bg-white p-5 shadow-sm sm:p-7" aria-labelledby="guest-summary-title">
    <p class="text-xs font-extrabold tracking-[0.12em] text-kids-text/60">PHIẾU TỔNG KẾT{{ topicTitle ? ` · ${topicTitle.toUpperCase()}` : '' }}</p>

    <div class="mt-4 flex flex-col items-center gap-5 text-center sm:flex-row sm:text-left">
      <div class="flex h-28 w-28 shrink-0 flex-col items-center justify-center rounded-full bg-kids-primary/20">
        <span class="text-4xl font-extrabold text-kids-text">{{ summary.average }}</span>
        <span class="text-xs font-bold text-kids-text/60">điểm trung bình</span>
      </div>
      <div>
        <h2 id="guest-summary-title" class="text-2xl font-extrabold text-kids-text">
          <span aria-hidden="true">{{ summary.badge.icon }}</span> Huy hiệu «{{ summary.badge.title }}»
        </h2>
        <p class="mt-1 text-sm leading-6 text-kids-text/75">{{ summary.badge.message }}</p>
        <p class="mt-1 text-sm text-kids-text/60">Bé đã luyện {{ summary.count }} từ với {{ summary.attempts }} lượt đọc.</p>
      </div>
    </div>

    <div class="mt-6 grid gap-4 sm:grid-cols-2">
      <div class="rounded-2xl bg-feedback-success/10 p-4">
        <h3 class="font-extrabold text-kids-text">⭐ Từ bé đọc tốt</h3>
        <ul v-if="summary.good.length" class="mt-2 space-y-1.5">
          <li v-for="item in summary.good" :key="item.id" class="flex items-center justify-between gap-2 text-sm text-kids-text">
            <span class="font-bold">{{ item.word }}</span><span class="font-semibold">{{ item.best }} điểm</span>
          </li>
        </ul>
        <p v-else class="mt-2 text-sm text-kids-text/70">Chưa có từ nào đạt từ 70 điểm — luyện lại là có ngay!</p>
      </div>
      <div class="rounded-2xl bg-feedback-warning/15 p-4">
        <h3 class="font-extrabold text-kids-text">💪 Từ cần luyện thêm</h3>
        <ul v-if="summary.needsPractice.length" class="mt-2 space-y-1.5">
          <li v-for="item in summary.needsPractice" :key="item.id" class="flex items-center justify-between gap-2 text-sm text-kids-text">
            <span><span class="font-bold">{{ item.word }}</span> · {{ item.best }} điểm</span>
            <button
              type="button"
              class="rounded-lg border border-kids-text/15 bg-white px-3 py-1 text-xs font-bold text-kids-text hover:bg-kids-bg"
              :aria-label="`Luyện lại từ ${item.word}`"
              @click="practice(item.index)"
            >
              Luyện lại
            </button>
          </li>
        </ul>
        <p v-else class="mt-2 text-sm text-kids-text/70">Tuyệt vời, từ nào bé cũng đọc tốt rồi!</p>
      </div>
    </div>

    <p v-if="summary.weakPart" class="mt-4 rounded-2xl bg-kids-secondary/10 p-4 text-sm leading-6 text-kids-text">
      💡 <b>{{ summary.weakPart.label }}</b> là phần bé cần chú ý nhất ({{ summary.weakPart.score }} điểm). {{ summary.weakPart.tip }}
    </p>

    <GuestSignupCta
      class="mt-5"
      compact
      title="Lưu phiếu tổng kết này vào tài khoản"
      :message="lockedWordCount
        ? `Đăng ký miễn phí để lưu kết quả và luyện thêm ${lockedWordCount} từ còn lại cùng các chủ đề khác.`
        : 'Đăng ký miễn phí để lưu kết quả và mở khóa các chủ đề khác.'"
    />
  </section>
</template>
