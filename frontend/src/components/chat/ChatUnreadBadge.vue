<script setup>
import { computed } from 'vue'
import { useChatStore } from '../../stores/chatStore'

const props = defineProps({
  // dot: hiển thị chấm đè lên icon khi sidebar thu gọn.
  dot: { type: Boolean, default: false },
})

const store = useChatStore()
const count = computed(() => store.unreadTotal)
const label = computed(() => `${count.value} tin nhắn chưa đọc`)
</script>

<template>
  <span
    v-if="count > 0 && props.dot"
    class="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-rose-500"
    :title="label"
  ><span class="sr-only">{{ label }}</span></span>
  <span
    v-else-if="count > 0"
    class="min-w-[22px] rounded-full bg-rose-500 px-1.5 py-0.5 text-center text-[11px] font-bold leading-4 text-white"
    :title="label"
    :aria-label="label"
  >{{ count > 99 ? '99+' : count }}</span>
</template>
