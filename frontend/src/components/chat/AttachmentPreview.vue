<script setup>
import AdminIcon from '../admin/AdminIcon.vue'
import { formatFileSize } from '../../utils/chatFormat'

defineProps({
  // [{ key, file, fileName, type, previewUrl }]
  items: { type: Array, required: true },
})
defineEmits(['remove'])
</script>

<template>
  <ul class="flex gap-2 overflow-x-auto pb-1" aria-label="File sẽ gửi">
    <li v-for="item in items" :key="item.key" class="relative shrink-0">
      <img v-if="item.type === 'image'" :src="item.previewUrl" :alt="item.fileName" class="h-20 w-20 rounded-xl border border-slate-200 object-cover" />
      <div v-else-if="item.type === 'audio'" class="w-56 rounded-xl border border-slate-200 bg-slate-50 p-2">
        <audio :src="item.previewUrl" controls preload="metadata" class="h-8 w-full"></audio>
        <p class="mt-1 truncate text-[10px] text-slate-500">{{ item.fileName }} · {{ formatFileSize(item.file.size) }}</p>
      </div>
      <div v-else class="flex h-20 w-48 items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-2">
        <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-white text-[10px] font-extrabold text-slate-600">{{ item.fileName.split('.').pop().toUpperCase() }}</span>
        <span class="min-w-0 text-[11px]">
          <span class="line-clamp-2 font-semibold text-slate-700">{{ item.fileName }}</span>
          <span class="text-slate-400">{{ formatFileSize(item.file.size) }}</span>
        </span>
      </div>
      <button
        type="button"
        class="absolute -right-1.5 -top-1.5 flex h-6 w-6 items-center justify-center rounded-full bg-slate-800 text-white shadow"
        :aria-label="`Bỏ ${item.fileName}`"
        @click="$emit('remove', item.key)"
      ><AdminIcon name="close" :size="12" /></button>
    </li>
  </ul>
</template>
