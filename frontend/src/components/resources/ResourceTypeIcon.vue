<script setup>
import { computed } from 'vue'
import documentIcon from '../../assets/logo_learning_resoure_type/file-text.svg?raw'
import sheetIcon from '../../assets/logo_learning_resoure_type/sheet.svg?raw'
import imageIcon from '../../assets/logo_learning_resoure_type/image.svg?raw'
import videoIcon from '../../assets/logo_learning_resoure_type/video.svg?raw'
import audioIcon from '../../assets/logo_learning_resoure_type/mic-audio-lines.svg?raw'
import archiveIcon from '../../assets/logo_learning_resoure_type/archive-arrow-up.svg?raw'

const props = defineProps({ type: { type: String, required: true }, size: { type: Number, default: 24 } })
const icons = { document: documentIcon, sheet: sheetIcon, image: imageIcon, video: videoIcon, audio: audioIcon, archive: archiveIcon }
// Đổi kích thước icon, giữ stroke currentColor để ăn theo màu chữ
const html = computed(() => (icons[props.type] || documentIcon).replace('width="24" height="24"', `width="${props.size}" height="${props.size}"`))
</script>

<template>
  <span class="inline-flex shrink-0" aria-hidden="true" v-html="html"></span>
</template>
