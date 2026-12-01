<script setup>
import { onBeforeUnmount, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'

const props = defineProps({
  image: { type: Object, default: null }, // { url, name }
})
const emit = defineEmits(['close'])

function onKeydown(event) {
  if (event.key === 'Escape') emit('close')
}
watch(() => props.image, (image) => {
  if (image) document.addEventListener('keydown', onKeydown)
  else document.removeEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Teleport to="body">
    <div v-if="image" class="fixed inset-0 z-50 flex flex-col bg-slate-950/90" role="dialog" aria-modal="true" :aria-label="`Xem ảnh ${image.name}`" @click.self="emit('close')">
      <div class="flex items-center justify-between gap-3 px-4 py-3 text-white">
        <p class="min-w-0 truncate text-sm">{{ image.name }}</p>
        <button type="button" class="rounded-lg p-2 hover:bg-white/10" aria-label="Đóng" @click="emit('close')"><AdminIcon name="close" :size="20" /></button>
      </div>
      <div class="flex min-h-0 flex-1 items-center justify-center p-4" @click.self="emit('close')">
        <img :src="image.url" :alt="image.name" class="max-h-full max-w-full rounded-lg object-contain" />
      </div>
    </div>
  </Teleport>
</template>
