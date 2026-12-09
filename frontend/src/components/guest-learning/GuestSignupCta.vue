<script setup>
import { RouterLink } from 'vue-router'

defineProps({
  title: { type: String, required: true },
  message: { type: String, required: true },
  compact: { type: Boolean, default: false },
})
</script>

<template>
  <section
    class="flex flex-col gap-4 rounded-3xl border-2 border-dashed border-kids-cta/50 bg-kids-cta/10 sm:flex-row sm:items-center sm:justify-between"
    :class="compact ? 'p-4' : 'p-6'"
  >
    <div class="flex items-start gap-3">
      <span class="text-3xl" aria-hidden="true">🎁</span>
      <div>
        <h2 class="font-extrabold text-kids-text" :class="compact ? 'text-base' : 'text-lg'">{{ title }}</h2>
        <p class="mt-1 text-sm leading-6 text-kids-text/75">{{ message }}</p>
      </div>
    </div>
    <div class="flex shrink-0 flex-wrap gap-2">
      <RouterLink
        :to="{ name: 'Register' }"
        class="inline-flex min-h-11 items-center justify-center rounded-xl bg-kids-cta px-5 text-sm font-extrabold text-kids-text shadow-sm transition hover:brightness-95"
      >
        Đăng ký miễn phí
      </RouterLink>
      <RouterLink
        :to="{ name: 'Login' }"
        class="inline-flex min-h-11 items-center justify-center rounded-xl border border-kids-text/15 bg-white px-4 text-sm font-bold text-kids-text transition hover:bg-kids-bg"
      >
        Đăng nhập
      </RouterLink>
    </div>
  </section>
</template>
