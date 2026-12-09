<script setup>
import { computed, onMounted, ref } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { authStore } from '../../stores/authStore'
import { systemStatusStore } from '../../stores/systemStatusStore'

/**
 * Banner thông báo hệ thống do Admin cấu hình (Admin › Cấu hình hệ thống › Banner).
 * - Lọc theo đối tượng: ALL (mọi người, kể cả khách), STUDENT, EXPERT. Admin không thấy (trừ bản xem trước).
 * - Bấm "Ẩn" → nhớ id (revision) trong localStorage; Admin sửa banner → id mới → hiện lại.
 * - preview: hiển thị đúng banner truyền vào (dùng ở trang Admin), bỏ qua lọc và nút ẩn.
 */
const props = defineProps({
  preview: { type: Object, default: null },
})

const DISMISS_KEY = 'kidspeak:dismissed-banner'

const TONES = {
  info: { box: 'border-sky-200 bg-sky-50 text-sky-900', icon: 'bell', iconColor: 'text-sky-600' },
  warning: { box: 'border-amber-200 bg-amber-50 text-amber-900', icon: 'clock', iconColor: 'text-amber-600' },
  success: { box: 'border-emerald-200 bg-emerald-50 text-emerald-900', icon: 'sparkles', iconColor: 'text-emerald-600' },
}

function readDismissed() {
  try {
    return window.localStorage.getItem(DISMISS_KEY)
  } catch {
    return null
  }
}

const dismissedId = ref(typeof window === 'undefined' ? null : readDismissed())

const banner = computed(() => {
  if (props.preview) return props.preview
  const current = systemStatusStore.state.banner
  if (!current?.message) return null
  const role = authStore.role
  if (role === 'ADMIN') return null
  if (current.audience && current.audience !== 'ALL' && current.audience !== role) return null
  if (current.ends_at && new Date(current.ends_at).getTime() <= Date.now()) return null
  if (current.dismissible !== false && dismissedId.value === String(current.id)) return null
  return current
})

const tone = computed(() => TONES[banner.value?.tone] || TONES.info)
const canDismiss = computed(() => !props.preview && banner.value?.dismissible !== false)

function dismiss() {
  if (!banner.value) return
  dismissedId.value = String(banner.value.id)
  try {
    window.localStorage.setItem(DISMISS_KEY, dismissedId.value)
  } catch {
    // Trình duyệt chặn localStorage: chỉ ẩn trong lần xem này.
  }
}

onMounted(() => {
  if (props.preview) return
  void systemStatusStore.load()
  systemStatusStore.startPolling()
})
</script>

<template>
  <div
    v-if="banner"
    class="flex items-start gap-3 border-b px-4 py-2.5 text-sm sm:px-6"
    :class="tone.box"
    role="status"
    aria-live="polite"
    data-test="system-banner"
  >
    <AdminIcon :name="tone.icon" :size="18" class="mt-0.5 shrink-0" :class="tone.iconColor" />
    <p class="min-w-0 flex-1 whitespace-pre-line font-medium" data-test="system-banner-message">{{ banner.message }}</p>
    <button
      v-if="canDismiss"
      type="button"
      class="shrink-0 rounded-lg p-1 opacity-70 transition hover:bg-white/60 hover:opacity-100"
      aria-label="Ẩn thông báo"
      title="Ẩn thông báo"
      data-test="system-banner-dismiss"
      @click="dismiss"
    >
      <AdminIcon name="close" :size="16" />
    </button>
  </div>
</template>
