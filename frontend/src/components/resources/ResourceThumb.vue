<script setup>
import { computed, ref, watch } from 'vue'
import ResourceTypeIcon from './ResourceTypeIcon.vue'
import { typeOf, placeholderImage } from './resourceConfig'
import { TONE_CLASS } from './resourceTheme'

const props = defineProps({ resource: { type: Object, required: true } })
const meta = computed(() => typeOf(props.resource.type))
const tone = computed(() => TONE_CLASS[meta.value.tone])
const failed = ref(false)
watch(() => props.resource.url, () => { failed.value = false })

// Ảnh thật (presigned URL từ API); URL hết hạn / lỗi → ảnh thay thế
const imageSrc = computed(() => {
  if (props.resource.type !== 'image') return ''
  return props.resource.url && !failed.value ? props.resource.url : placeholderImage(props.resource.name, meta.value.tone)
})
</script>

<template>
  <div class="relative flex aspect-[16/10] items-center justify-center overflow-hidden bg-gradient-to-br" :class="tone.grad">
    <img v-if="imageSrc" :src="imageSrc" :alt="resource.name" class="h-full w-full object-cover" loading="lazy" @error="failed = true" />
    <span v-else class="flex h-14 w-14 items-center justify-center rounded-2xl bg-white/80 shadow-sm" :class="tone.text"><ResourceTypeIcon :type="resource.type" :size="28" /></span>
    <span v-if="resource.type === 'video'" class="absolute bottom-2 right-2 rounded-md bg-slate-900/70 px-1.5 py-0.5 text-[10px] font-bold uppercase text-white">Video</span>
  </div>
</template>
