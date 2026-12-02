<script setup>
import { computed } from 'vue'
import ResourceThumb from './ResourceThumb.vue'
import ResourceStatusBadge from './ResourceStatusBadge.vue'
import { describeTarget, formatDate, formatDateTime, formatSize, typeOf } from './resourceConfig'

// Thẻ học liệu thu gọn (lưới 6 cột). Mọi loại học liệu đều đính kèm được;
// hình ảnh / âm thanh / video cần Admin duyệt, các loại khác được duyệt ngay.
const props = defineProps({
  resource: { type: Object, required: true },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['view', 'attach', 'update', 'resubmit', 'remove'])
const meta = computed(() => typeOf(props.resource.type))
const needsApproval = computed(() => meta.value.needsApproval)
const status = computed(() => props.resource.status)
const latest = computed(() => props.resource.latestUsage)
const badgeLabel = computed(() => (!needsApproval.value && status.value === 'approved' ? 'Đã đính kèm' : ''))

const usageText = computed(() => {
  const usages = props.resource.usages || []
  if (!usages.length) return ''
  const first = describeTarget(usages[0])
  return usages.length > 1 ? `${first} và ${usages.length - 1} nơi khác` : first
})
</script>

<template>
  <article
    class="group flex flex-col overflow-hidden rounded-xl border bg-white shadow-sm transition hover:shadow-md"
    :class="status === 'rejected' ? 'border-rose-300 ring-2 ring-rose-100' : 'border-slate-200'"
  >
    <!-- Bấm ảnh thu nhỏ hoặc nút mắt để xem file -->
    <button type="button" class="relative block w-full text-left" :aria-label="`Xem ${resource.name}`" @click="emit('view', resource)">
      <ResourceThumb :resource="resource" />
      <span class="absolute right-1.5 top-1.5 flex h-7 w-7 items-center justify-center rounded-full bg-white/90 text-slate-600 shadow-sm transition group-hover:bg-blue-600 group-hover:text-white">
        <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" /></svg>
      </span>
    </button>

    <div class="flex flex-1 flex-col gap-2 p-2.5">
      <div>
        <h3 class="line-clamp-2 text-sm font-bold leading-snug text-slate-800" :title="resource.name">{{ resource.name }}</h3>
        <p class="mt-0.5 truncate text-[11px] text-slate-500">{{ meta.label }} · {{ formatSize(resource.size) }} · {{ formatDate(resource.createdAt) }}</p>
        <ResourceStatusBadge :status="status" :label="badgeLabel" compact class="mt-1.5" />
      </div>

      <div v-if="usageText" class="space-y-0.5 rounded-md bg-slate-50 px-2 py-1.5 text-[11px] leading-4 text-slate-500">
        <p class="line-clamp-2" :title="usageText"><b class="text-slate-700">{{ usageText }}</b></p>
        <p v-if="latest" class="truncate" :title="`Gửi ${formatDateTime(latest.submitted_at)}`">{{ formatDateTime(latest.submitted_at) }}</p>
      </div>

      <!-- Lý do từ chối: làm nổi bật để Expert thấy ngay -->
      <div v-if="status === 'rejected'" role="alert" class="rounded-md border border-rose-200 border-l-4 border-l-rose-500 bg-rose-50 px-2 py-1.5">
        <p class="text-[10px] font-bold uppercase tracking-wide text-rose-600">Bị từ chối</p>
        <p class="line-clamp-3 text-xs font-medium leading-4 text-rose-800" :title="resource.rejectReason">{{ resource.rejectReason || 'Admin không ghi lý do.' }}</p>
      </div>

      <div class="mt-auto flex flex-wrap gap-1.5 pt-0.5">
        <!-- Đã đính kèm thành công: học liệu bị khóa, chỉ còn xóa -->
        <button v-if="status === 'approved'" type="button" :disabled="busy" class="h-8 flex-1 rounded-md border border-rose-200 px-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 disabled:opacity-60" @click="emit('remove', resource)">
          {{ busy ? 'Đang xóa…' : 'Xóa' }}
        </button>
        <template v-else>
          <button v-if="status === 'unused'" type="button" class="h-8 flex-1 rounded-md bg-blue-600 px-2 text-xs font-semibold text-white hover:bg-blue-700" @click="emit('attach', resource)">Đính kèm</button>
          <button v-if="status !== 'unused'" type="button" class="h-8 flex-1 rounded-md border border-slate-200 px-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent" :disabled="status === 'pending'" :title="status === 'pending' ? 'Đang chờ duyệt, không thể cập nhật' : undefined" @click="emit('update', resource)">Cập nhật</button>
          <button v-if="status === 'rejected'" type="button" :disabled="busy" class="h-8 flex-1 rounded-md bg-blue-600 px-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-60" @click="emit('resubmit', resource)">{{ busy ? 'Đang gửi…' : 'Gửi duyệt' }}</button>
        </template>
      </div>
    </div>
  </article>
</template>
