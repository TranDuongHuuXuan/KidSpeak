<script setup>
import { computed, onBeforeUnmount, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import ResourceStatusBadge from './ResourceStatusBadge.vue'
import ResourceTypeIcon from './ResourceTypeIcon.vue'
import { STATUS_FROM_API, describeTarget, formatDate, formatDateTime, formatSize, typeOf } from './resourceConfig'
import { TONE_CLASS } from './resourceTheme'

// Expert xem file học liệu của mình (mọi loại) và tất cả nơi đã đính kèm
const props = defineProps({ modelValue: Boolean, resource: { type: Object, default: null } })
const emit = defineEmits(['update:modelValue'])

const meta = computed(() => (props.resource ? typeOf(props.resource.type) : null))
const tone = computed(() => (meta.value ? TONE_CLASS[meta.value.tone] : TONE_CLASS.slate))
// Trình duyệt hiển thị trực tiếp được PDF và văn bản thuần; các file khác mở / tải xuống
const inlineDocument = computed(() => ['application/pdf', 'text/plain'].includes(props.resource?.mimeType))
const usages = computed(() => props.resource?.usages || [])

function close() {
  emit('update:modelValue', false)
}

function usageStatus(usage) {
  return STATUS_FROM_API[usage.status] || 'pending'
}

function usageLabel(usage) {
  return !meta.value?.needsApproval && usage.status === 'APPROVED' ? 'Đã đính kèm' : ''
}

function onKeydown(event) {
  if (event.key === 'Escape') close()
}
watch(() => props.modelValue, (open) => {
  if (open) window.addEventListener('keydown', onKeydown)
  else window.removeEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <div v-if="modelValue && resource" class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-3 sm:p-6" @click.self="close">
      <section role="dialog" aria-modal="true" :aria-label="`Xem ${resource.name}`" class="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <header class="flex items-start gap-3 border-b border-slate-100 px-5 py-4">
          <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl" :class="[tone.bg, tone.text]"><ResourceTypeIcon :type="resource.type" :size="20" /></span>
          <div class="min-w-0 flex-1">
            <h2 class="break-words text-lg font-bold leading-snug text-slate-800">{{ resource.name }}</h2>
            <p class="mt-0.5 text-xs text-slate-500">{{ meta.label }} · {{ formatSize(resource.size) }} · {{ resource.mimeType }} · Tạo {{ formatDate(resource.createdAt) }}</p>
          </div>
          <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label="Đóng (Esc)" @click="close"><AdminIcon name="close" :size="20" /></button>
        </header>

        <div class="min-h-0 flex-1 overflow-y-auto">
          <div class="grid gap-5 p-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
            <!-- Xem trước -->
            <div class="overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
              <template v-if="resource.url">
                <img v-if="resource.type === 'image'" :src="resource.url" :alt="resource.name" class="max-h-[60vh] w-full object-contain" />
                <video v-else-if="resource.type === 'video'" :src="resource.url" controls preload="metadata" class="max-h-[60vh] w-full bg-black"></video>
                <div v-else-if="resource.type === 'audio'" class="flex flex-col items-center gap-4 bg-gradient-to-br from-amber-100 to-amber-50 p-8">
                  <span class="flex h-16 w-16 items-center justify-center rounded-2xl bg-white/80 text-amber-600"><ResourceTypeIcon type="audio" :size="32" /></span>
                  <audio :src="resource.url" controls preload="metadata" class="w-full"></audio>
                </div>
                <iframe v-else-if="inlineDocument" :src="resource.url" :title="resource.name" class="h-[60vh] w-full bg-white"></iframe>
                <div v-else class="flex flex-col items-center gap-3 px-6 py-12 text-center">
                  <span class="flex h-16 w-16 items-center justify-center rounded-2xl" :class="[tone.bg, tone.text]"><ResourceTypeIcon :type="resource.type" :size="32" /></span>
                  <p class="text-sm text-slate-600">Trình duyệt không xem trực tiếp được loại file này.</p>
                  <a :href="resource.url" target="_blank" rel="noopener" class="inline-flex h-10 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"><AdminIcon name="upload" :size="16" class="rotate-180" /> Tải xuống</a>
                </div>
              </template>
              <p v-else class="px-6 py-12 text-center text-sm text-slate-500">Không tải được file. Kiểm tra kết nối MinIO rồi tải lại trang.</p>
            </div>

            <!-- Tất cả nơi đã đính kèm -->
            <div class="space-y-3">
              <div class="flex items-center justify-between gap-2">
                <h3 class="text-sm font-bold text-slate-800">Nơi đính kèm</h3>
                <span class="text-xs text-slate-400">{{ usages.length }}</span>
              </div>
              <p v-if="!usages.length" class="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">Chưa đính kèm vào chủ đề hoặc từ vựng nào.</p>
              <ul v-else class="space-y-2">
                <li v-for="usage in usages" :key="usage.id" class="rounded-xl border px-3 py-2.5" :class="usage.status === 'REJECTED' ? 'border-rose-200 bg-rose-50/60' : 'border-slate-200'">
                  <div class="flex items-start justify-between gap-2">
                    <p class="min-w-0 text-sm font-semibold text-slate-800">{{ describeTarget(usage) }}</p>
                    <ResourceStatusBadge :status="usageStatus(usage)" :label="usageLabel(usage)" compact class="shrink-0" />
                  </div>
                  <p class="mt-1 text-xs text-slate-500">
                    Gửi {{ formatDateTime(usage.submitted_at) }}<template v-if="usage.reviewed_at"> · Xử lý {{ formatDateTime(usage.reviewed_at) }}</template>
                  </p>
                  <p v-if="usage.status === 'REJECTED'" class="mt-1.5 border-l-4 border-rose-500 pl-2 text-xs font-medium text-rose-800">{{ usage.reject_reason || 'Admin không ghi lý do.' }}</p>
                </li>
              </ul>
            </div>
          </div>
        </div>

        <footer class="flex flex-wrap justify-end gap-2 border-t border-slate-100 px-5 py-3">
          <a v-if="resource.url" :href="resource.url" target="_blank" rel="noopener" class="inline-flex h-10 items-center rounded-xl border border-slate-200 px-4 text-sm font-semibold text-slate-600 hover:bg-slate-50">Mở trong tab mới</a>
          <button type="button" class="h-10 rounded-xl bg-slate-800 px-4 text-sm font-semibold text-white hover:bg-slate-700" @click="close">Đóng</button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>
