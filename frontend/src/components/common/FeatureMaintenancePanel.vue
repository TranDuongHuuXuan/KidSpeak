<script setup>
import { computed, ref } from 'vue'
import { authStore } from '../../stores/authStore'
import { systemStatusStore } from '../../stores/systemStatusStore'

/**
 * Nội dung thay thế cho một trang có chức năng đang bảo trì.
 * Layout vẫn giữ sidebar + header; khối này chiếm vùng nội dung bên phải.
 * Khi Admin bật lại chức năng, layout tự hiển thị trang thật (trạng thái làm mới mỗi 60 giây
 * hoặc ngay khi bấm "Kiểm tra lại").
 */
const props = defineProps({
  feature: { type: String, required: true },
  theme: { type: String, default: 'student' }, // student | expert
})

const checking = ref(false)
const info = computed(() => systemStatusStore.feature(props.feature))
const label = computed(() => info.value?.label || 'Chức năng này')
const message = computed(() => info.value?.message || 'Chúng mình đang nâng cấp chức năng này để dùng tốt hơn. Bạn quay lại sau một chút nhé!')

const styles = computed(() => (props.theme === 'expert'
  ? { card: 'border-slate-200', icon: 'bg-blue-50', title: 'text-slate-800', primary: 'bg-blue-600 hover:bg-blue-700 text-white' }
  : { card: 'border-amber-100', icon: 'bg-amber-100', title: 'text-kids-text', primary: 'bg-kids-cta hover:bg-orange-600 text-white' }))

async function recheck() {
  checking.value = true
  try {
    await systemStatusStore.load({ force: true })
  } finally {
    checking.value = false
  }
}
</script>

<template>
  <section class="flex min-h-full items-center justify-center p-4 sm:p-8" :data-test="`feature-maintenance-page-${feature}`">
    <div class="w-full max-w-xl rounded-3xl border bg-white p-8 text-center shadow-sm sm:p-10" :class="styles.card" role="status" aria-live="polite">
      <div class="mx-auto flex h-20 w-20 items-center justify-center rounded-full text-4xl" :class="styles.icon" aria-hidden="true">🛠</div>
      <p class="mt-5 text-xs font-bold uppercase tracking-wider text-amber-600">Đang bảo trì</p>
      <h2 class="mt-2 text-2xl font-extrabold" :class="styles.title">{{ label }} đang được bảo trì</h2>
      <p class="mt-3 whitespace-pre-line text-sm leading-6 text-slate-500" data-test="feature-maintenance-message">{{ message }}</p>
      <div class="mt-7 flex flex-wrap justify-center gap-3">
        <button
          type="button"
          class="rounded-xl px-5 py-2.5 text-sm font-bold transition disabled:opacity-60"
          :class="styles.primary"
          :disabled="checking"
          @click="recheck"
        >
          {{ checking ? 'Đang kiểm tra…' : 'Kiểm tra lại' }}
        </button>
        <RouterLink
          v-if="authStore.dashboardName"
          :to="{ name: authStore.dashboardName }"
          class="rounded-xl border border-slate-200 px-5 py-2.5 text-sm font-bold text-slate-600 transition hover:bg-slate-50"
        >
          Về trang tổng quan
        </RouterLink>
      </div>
    </div>
  </section>
</template>
