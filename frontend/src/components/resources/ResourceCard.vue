<script setup>
import { computed } from 'vue'
import ResourceThumb from './ResourceThumb.vue'
import ResourceStatusBadge from './ResourceStatusBadge.vue'
import { formatDate, formatSize, typeOf } from '../../data/learningResourceMock'

const props = defineProps({ resource: { type: Object, required: true } })
const emit = defineEmits(['use', 'update', 'submit'])
const meta = computed(() => typeOf(props.resource.type))
const needsApproval = computed(() => meta.value.needsApproval)
const status = computed(() => props.resource.status)
</script>

<template>
  <article class="flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:shadow-md">
    <ResourceThumb :resource="resource" />
    <div class="flex flex-1 flex-col gap-3 p-4">
      <div>
        <div class="flex items-start justify-between gap-2">
          <h3 class="line-clamp-2 min-w-0 font-bold leading-snug text-slate-800" :title="resource.name">{{ resource.name }}</h3>
          <ResourceStatusBadge :status="status" class="shrink-0" />
        </div>
        <p class="mt-1 text-xs text-slate-500">{{ meta.label }} · {{ formatSize(resource.size) }} · {{ formatDate(resource.createdAt) }}</p>
      </div>

      <p v-if="resource.target && status !== 'unused'" class="truncate text-xs text-slate-500">
        Áp dụng cho: <b class="text-slate-700">{{ resource.target.kind === 'topic' ? 'Chủ đề' : 'Từ vựng' }} {{ resource.target.name }}</b>
      </p>
      <p v-if="status === 'rejected'" class="rounded-lg bg-rose-50 px-3 py-2 text-xs leading-5 text-rose-700">
        <b>Lý do từ chối:</b> {{ resource.rejectReason }}
      </p>

      <div class="mt-auto flex flex-wrap gap-2 pt-1">
        <template v-if="needsApproval">
          <button v-if="status === 'unused' || status === 'approved'" type="button" class="h-9 flex-1 rounded-lg bg-blue-600 px-3 text-sm font-semibold text-white hover:bg-blue-700" @click="emit('use', resource)">Sử dụng</button>
          <button v-if="status !== 'unused'" type="button" class="h-9 flex-1 rounded-lg border border-slate-200 px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent" :disabled="status === 'pending'" :title="status === 'pending' ? 'Đang chờ duyệt, không thể cập nhật' : undefined" @click="emit('update', resource)">Cập nhật</button>
          <button v-if="status === 'rejected'" type="button" class="h-9 flex-1 rounded-lg bg-blue-600 px-3 text-sm font-semibold text-white hover:bg-blue-700" @click="emit('submit', resource)">Gửi duyệt</button>
        </template>
        <button v-else type="button" class="h-9 flex-1 rounded-lg border border-slate-200 px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50" @click="emit('update', resource)">Cập nhật</button>
      </div>
    </div>
  </article>
</template>
