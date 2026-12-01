<script setup>
import { computed, ref, watch } from 'vue'
import { initials } from '../../utils/chatFormat'

const props = defineProps({
  user: { type: Object, default: null },
  online: { type: Boolean, default: false },
  showStatus: { type: Boolean, default: false },
  size: { type: String, default: 'md' },
})

const failed = ref(false)
watch(() => props.user?.avatar, () => { failed.value = false })

const sizeClass = computed(() => ({
  sm: 'h-9 w-9 text-[11px]',
  md: 'h-11 w-11 text-xs',
  lg: 'h-12 w-12 text-sm',
}[props.size] || 'h-11 w-11 text-xs'))

const palette = ['bg-sky-100 text-sky-700', 'bg-amber-100 text-amber-700', 'bg-emerald-100 text-emerald-700', 'bg-violet-100 text-violet-700', 'bg-rose-100 text-rose-700']
const color = computed(() => palette[(props.user?.id || 0) % palette.length])
</script>

<template>
  <span class="relative inline-flex shrink-0 items-center justify-center rounded-full font-extrabold" :class="[sizeClass, color]">
    <img
      v-if="user?.avatar && !failed"
      :src="user.avatar"
      :alt="`Ảnh đại diện của ${user.full_name}`"
      class="h-full w-full rounded-full object-cover"
      @error="failed = true"
    />
    <span v-else aria-hidden="true">{{ initials(user?.full_name) }}</span>
    <template v-if="showStatus">
      <i
        class="absolute bottom-0 right-0 h-3 w-3 rounded-full border-2 border-white"
        :class="online ? 'bg-emerald-500' : 'bg-slate-300'"
        :title="online ? 'Đang hoạt động' : 'Ngoại tuyến'"
      ></i>
      <span class="sr-only">{{ online ? 'Đang hoạt động' : 'Ngoại tuyến' }}</span>
    </template>
  </span>
</template>
