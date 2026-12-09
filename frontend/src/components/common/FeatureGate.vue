<script setup>
import { computed } from 'vue'
import { featureMessage, featureStateOf } from '../../composable/useFeatureState'
import { FEATURE_STATES } from '../../config/systemFeatures'
import { systemStatusStore } from '../../stores/systemStatusStore'

/**
 * Bọc một khối giao diện thuộc về một chức năng (vd. khối "Huy hiệu" trên Tổng quan).
 * - Hoạt động → hiển thị nội dung bình thường.
 * - Bảo trì   → thay bằng ô "Đang bảo trì" (kèm lời nhắn của Admin nếu có).
 * - Tắt       → không hiển thị gì.
 */
const props = defineProps({
  feature: { type: String, required: true },
  title: { type: String, default: '' },
})

const state = computed(() => featureStateOf(props.feature))
const label = computed(() => props.title || systemStatusStore.feature(props.feature)?.label || 'Chức năng này')
const message = computed(() => featureMessage(props.feature))
</script>

<template>
  <slot v-if="state === FEATURE_STATES.ACTIVE" />
  <article
    v-else-if="state === FEATURE_STATES.MAINTENANCE"
    class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-amber-300 bg-amber-50/60 p-6 text-center"
    role="status"
    :data-test="`feature-maintenance-${feature}`"
  >
    <span class="text-3xl" aria-hidden="true">🛠</span>
    <p class="text-sm font-bold text-amber-800">{{ label }} đang bảo trì</p>
    <p class="max-w-sm text-xs text-amber-700/80">{{ message || 'Chức năng sẽ sớm hoạt động trở lại. Bạn quay lại sau nhé!' }}</p>
  </article>
</template>
