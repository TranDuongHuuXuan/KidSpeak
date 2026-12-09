<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { authStore } from '../stores/authStore'
import { systemStatusStore } from '../stores/systemStatusStore'
import { formatMaintenanceUntil } from '../config/systemFeatures'

const route = useRoute()
const router = useRouter()
const status = systemStatusStore.state
const checking = ref(false)

// Màn hình toàn trang chỉ dùng khi bảo trì TOÀN HỆ THỐNG.
// Bảo trì từng chức năng hiển thị ngay trong layout (FeatureMaintenancePanel).
const isSystem = computed(() => status.maintenance.enabled)
const title = computed(() => (isSystem.value ? 'Hệ thống đang bảo trì' : 'Hệ thống đã hoạt động trở lại'))
const message = computed(() => (isSystem.value ? status.maintenance.message : 'Bấm "Thử lại" để tiếp tục.'))
const until = computed(() => (isSystem.value ? formatMaintenanceUntil(status.maintenance.until) : ''))

function safeRedirect() {
  const target = route.query.redirect
  return typeof target === 'string' && target.startsWith('/') && !target.startsWith('//') ? target : null
}

async function retry() {
  checking.value = true
  try {
    await systemStatusStore.load({ force: true })
    if (!isSystem.value) {
      await router.replace(safeRedirect() || { name: authStore.dashboardName || 'Home' })
    }
  } finally {
    checking.value = false
  }
}

async function logout() {
  if (!await authStore.logout()) return
  router.replace({ name: 'Login' })
}
</script>

<template>
  <main class="flex min-h-screen items-center justify-center bg-kids-bg px-6 py-12 text-kids-text">
    <section class="w-full max-w-lg rounded-3xl border border-amber-100 bg-white p-8 text-center shadow-sm">
      <div class="mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-amber-100 text-4xl" aria-hidden="true">🛠</div>
      <h1 class="mt-5 text-2xl font-extrabold" data-test="maintenance-title">{{ title }}</h1>
      <p class="mt-3 whitespace-pre-line text-slate-600" data-test="maintenance-message">{{ message }}</p>
      <p v-if="until" class="mt-3 text-sm font-semibold text-amber-700" data-test="maintenance-until">
        Dự kiến hoàn tất: {{ until }}
      </p>

      <div class="mt-7 flex flex-wrap justify-center gap-3">
        <button
          type="button"
          class="rounded-xl bg-kids-cta px-5 py-3 font-semibold text-white transition hover:brightness-95 disabled:opacity-60"
          :disabled="checking"
          @click="retry"
        >
          {{ checking ? 'Đang kiểm tra…' : 'Thử lại' }}
        </button>
        <RouterLink
          v-if="!isSystem && authStore.dashboardName"
          :to="{ name: authStore.dashboardName }"
          class="rounded-xl border border-slate-200 px-5 py-3 font-semibold text-slate-700 transition hover:bg-slate-50"
        >
          Về trang tổng quan
        </RouterLink>
        <button
          v-if="isSystem"
          type="button"
          class="rounded-xl border border-slate-200 px-5 py-3 font-semibold text-slate-700 transition hover:bg-slate-50"
          @click="logout"
        >
          Đăng xuất
        </button>
      </div>
    </section>
  </main>
</template>
