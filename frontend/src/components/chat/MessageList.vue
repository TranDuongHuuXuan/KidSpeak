<script setup>
import { computed, inject, nextTick, onMounted, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import MessageBubble from './MessageBubble.vue'
import TypingDots from './TypingDots.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'
import { groupByDay } from '../../utils/chatFormat'

const props = defineProps({
  conversationId: { type: Number, required: true },
  messages: { type: Array, required: true },
  myId: { type: Number, default: null },
  peerName: { type: String, default: '' },
  loading: { type: Boolean, default: false },
  hasMore: { type: Boolean, default: false },
  loadingOlder: { type: Boolean, default: false },
  error: { type: String, default: '' },
  typingLabel: { type: String, default: '' },
  isRead: { type: Function, default: () => false },
  isDelivered: { type: Function, default: () => false },
  highlightId: { type: Number, default: null },
})
const emit = defineEmits(['load-older', 'reply', 'recall', 'hide', 'retry', 'discard', 'open-image', 'reached-bottom'])

const theme = inject(CHAT_THEME_KEY, CHAT_THEMES.admin)
const scroller = ref(null)
const showJump = ref(false)
const groups = computed(() => groupByDay(props.messages))
const NEAR_BOTTOM_PX = 120

function isNearBottom() {
  const el = scroller.value
  return !el || el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX
}

function scrollToBottom(smooth = false) {
  const el = scroller.value
  if (!el) return
  el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
  showJump.value = false
}

function onScroll() {
  const el = scroller.value
  if (!el) return
  if (el.scrollTop < 80 && props.hasMore && !props.loadingOlder) emit('load-older')
  if (isNearBottom()) {
    showJump.value = false
    emit('reached-bottom')
  }
}

/** Cuộn tới một tin (dùng cho kết quả tìm kiếm); trả false nếu tin chưa được tải. */
function scrollToMessage(id) {
  const target = scroller.value?.querySelector(`[data-message-id="${id}"]`)
  if (!target) return false
  target.scrollIntoView({ block: 'center', behavior: 'smooth' })
  return true
}
defineExpose({ scrollToMessage, scrollToBottom })

// Ghi lại vị trí TRƯỚC khi DOM cập nhật để giữ nguyên chỗ đang đọc khi chèn tin cũ lên đầu.
let snapshot = null
watch(() => props.messages, () => {
  const el = scroller.value
  snapshot = el ? { height: el.scrollHeight, top: el.scrollTop, nearBottom: isNearBottom() } : null
}, { flush: 'pre' })

watch(
  () => [props.messages[0]?.id ?? props.messages[0]?.localId, props.messages.at(-1)?.id ?? props.messages.at(-1)?.localId, props.messages.length],
  async ([firstKey, lastKey], [oldFirst, oldLast] = []) => {
    await nextTick()
    const el = scroller.value
    if (!el || !snapshot) return
    const prepended = firstKey !== oldFirst && lastKey === oldLast
    if (prepended) {
      el.scrollTop = snapshot.top + (el.scrollHeight - snapshot.height)
      return
    }
    if (lastKey !== oldLast) {
      const last = props.messages.at(-1)
      if (snapshot.nearBottom || last?.sender_id === props.myId) scrollToBottom(true)
      else showJump.value = true
    }
  },
)

watch(() => props.conversationId, async () => {
  await nextTick()
  scrollToBottom()
})
watch(() => props.loading, async (loading) => {
  if (!loading) {
    await nextTick()
    scrollToBottom()
  }
})
watch(() => props.typingLabel, async (label) => {
  if (label && isNearBottom()) {
    await nextTick()
    scrollToBottom(true)
  }
})
onMounted(scrollToBottom)
</script>

<template>
  <div class="relative min-h-0 flex-1">
    <div ref="scroller" class="h-full space-y-4 overflow-y-auto px-3 py-4 sm:px-6" :class="theme.canvas" aria-live="polite" @scroll.passive="onScroll">
      <div v-if="loading && !messages.length" class="space-y-3" role="status">
        <div v-for="item in 5" :key="item" class="flex" :class="item % 2 ? 'justify-start' : 'justify-end'">
          <div class="h-10 w-2/5 animate-pulse rounded-2xl bg-slate-200/70"></div>
        </div>
        <span class="sr-only">Đang tải tin nhắn</span>
      </div>
      <p v-else-if="error && !messages.length" class="py-10 text-center text-xs text-rose-600" role="alert">{{ error }}</p>
      <template v-else>
        <div v-if="loadingOlder" class="py-1 text-center text-[11px] text-slate-400" role="status">Đang tải tin nhắn cũ hơn…</div>
        <p v-else-if="!hasMore && messages.length" class="py-1 text-center text-[11px] text-slate-400">Bắt đầu cuộc trò chuyện</p>
        <p v-if="!messages.length" class="py-16 text-center text-sm text-slate-400">Hãy gửi lời chào đầu tiên 👋</p>

        <section v-for="group in groups" :key="group.key" class="space-y-3">
          <div class="sticky top-0 z-[1] flex justify-center">
            <span class="rounded-full bg-white/95 px-3 py-1 text-[10px] font-semibold text-slate-400 shadow-sm">{{ group.label }}</span>
          </div>
          <MessageBubble
            v-for="message in group.messages"
            :key="message.id || message.localId"
            :message="message"
            :mine="message.sender_id === myId"
            :read="message.sender_id === myId && isRead(message)"
            :delivered="message.sender_id === myId && isDelivered(message)"
            :my-id="myId"
            :peer-name="peerName"
            :highlighted="message.id === highlightId"
            @reply="emit('reply', $event)"
            @recall="emit('recall', $event)"
            @hide="emit('hide', $event)"
            @retry="emit('retry', $event)"
            @discard="emit('discard', $event)"
            @open-image="emit('open-image', $event)"
          />
        </section>
        <TypingDots v-if="typingLabel" :label="typingLabel" />
      </template>
    </div>

    <button
      v-if="showJump"
      type="button"
      class="absolute bottom-4 left-1/2 flex -translate-x-1/2 items-center gap-1 rounded-full px-4 py-2 text-xs font-bold shadow-lg"
      :class="theme.accent"
      @click="scrollToBottom(true)"
    ><AdminIcon name="chevronDown" :size="14" /> Tin nhắn mới</button>
  </div>
</template>
