<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'

// Hộp xác nhận tham gia lớp của giảng viên. Không tự gọi API — phát `confirm`, view cha gọi service.
const props = defineProps({
  expertName: { type: String, required: true },
  submitting: { type: Boolean, default: false },
  reenroll: { type: Boolean, default: false },
})
const emit = defineEmits(['confirm', 'cancel'])
const cancelButton = ref(null)

function onKey(event) {
  if (event.key === 'Escape' && !props.submitting) {
    event.stopPropagation()
    emit('cancel')
  }
}
onMounted(() => {
  cancelButton.value?.focus()
  window.addEventListener('keydown', onKey, true)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey, true))
</script>

<template>
  <div class="fixed inset-0 z-[90] flex items-center justify-center bg-slate-950/50 p-4" @click.self="!submitting && emit('cancel')">
    <section role="alertdialog" aria-modal="true" aria-labelledby="enroll-title" aria-describedby="enroll-desc" class="w-full max-w-md rounded-[24px] bg-white p-6 shadow-2xl">
      <p class="text-4xl" aria-hidden="true">🤝</p>
      <h2 id="enroll-title" class="mt-2 text-xl font-extrabold text-kids-text">{{ reenroll ? 'Đăng ký lại' : 'Tham gia lớp' }} của {{ expertName }}?</h2>
      <div id="enroll-desc" class="mt-3 space-y-2 text-sm leading-6 text-slate-600">
        <p>Sau khi tham gia, con sẽ:</p>
        <ul class="list-disc space-y-1 pl-5">
          <li>Được giảng viên xếp cấp độ và nhận lộ trình học tập.</li>
          <li>Học các bài học đã được duyệt của giảng viên.</li>
          <li>Nhắn tin được với giảng viên.</li>
        </ul>
      </div>
      <div class="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
        <button ref="cancelButton" type="button" class="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-bold text-slate-600 hover:bg-slate-50 disabled:opacity-50" :disabled="submitting" @click="emit('cancel')">Hủy</button>
        <button type="button" class="inline-flex items-center justify-center gap-2 rounded-xl bg-kids-cta px-4 py-2.5 text-sm font-extrabold text-white hover:bg-orange-600 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-orange-200 disabled:opacity-60" :disabled="submitting" :aria-busy="submitting" @click="emit('confirm')">
          <span v-if="submitting" class="h-4 w-4 animate-spin rounded-full border-2 border-white/50 border-t-white" aria-hidden="true"></span>
          {{ submitting ? 'Đang đăng ký…' : 'Xác nhận tham gia' }}
        </button>
      </div>
    </section>
  </div>
</template>
