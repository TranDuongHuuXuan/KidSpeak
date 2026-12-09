<script setup>
import { onMounted, ref } from 'vue'
import { isGoogleLoginConfigured, renderGoogleButton } from '../../services/googleIdentity'

/**
 * Nút đăng nhập / đăng ký bằng Google (nút chính thức của Google).
 * emit('credential', idToken) khi người dùng chọn tài khoản; emit('error', message) khi không dùng được.
 * Chưa cấu hình VITE_GOOGLE_CLIENT_ID → hiện nút thay thế, bấm vào báo chưa cấu hình.
 */
const props = defineProps({
  text: { type: String, default: 'signin_with' },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['credential', 'error'])

const container = ref(null)
const ready = ref(false)
const configured = isGoogleLoginConfigured()

const NOT_CONFIGURED = 'Đăng nhập bằng Google chưa được cấu hình (thiếu VITE_GOOGLE_CLIENT_ID).'

onMounted(async () => {
  if (!configured) return
  try {
    await renderGoogleButton(container.value, {
      text: props.text,
      width: container.value?.clientWidth,
      onCredential: (credential) => emit('credential', credential),
    })
    ready.value = true
  } catch (error) {
    emit('error', error?.message || 'Không tải được nút đăng nhập Google.')
  }
})
</script>

<template>
  <div class="relative min-h-[44px] w-full" :class="{ 'pointer-events-none opacity-60': disabled }" :aria-disabled="disabled">
    <div ref="container" class="flex w-full justify-center" data-test="google-button"></div>
    <button
      v-if="!configured || !ready"
      type="button"
      class="absolute inset-0 flex h-11 min-w-0 items-center justify-center gap-2 rounded-full border border-kids-text/15 bg-white px-3 text-sm font-semibold text-kids-text transition hover:bg-kids-secondary/10"
      :disabled="configured"
      data-test="google-fallback"
      @click="emit('error', NOT_CONFIGURED)"
    >
      <svg viewBox="0 0 48 48" class="h-5 w-5 shrink-0" aria-hidden="true">
        <path fill="#4285F4" d="M43.6 20.5H42V20H24v8h11.3A12 12 0 1 1 32 14.8l5.7-5.7A20 20 0 1 0 44 24c0-1.2-.1-2.4-.4-3.5Z" />
        <path fill="#34A853" d="M6.3 14.7 13 19.6A12 12 0 0 1 32 14.8l5.7-5.7A20 20 0 0 0 4.5 12.3l1.8 2.4Z" />
        <path fill="#FBBC05" d="M4.5 35.7 11 30.8A12 12 0 0 1 11 17.2l-6.5-4.9a20 20 0 0 0 0 23.4Z" />
        <path fill="#EA4335" d="M24 44c5.4 0 10-1.8 13.3-4.9l-6.5-5a12 12 0 0 1-19.8-3.3l-6.5 4.9A20 20 0 0 0 24 44Z" />
      </svg>
      <span class="truncate">{{ configured ? 'Đang tải Google…' : 'Google' }}</span>
    </button>
  </div>
</template>
