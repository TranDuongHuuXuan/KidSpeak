<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import ChatAvatar from './ChatAvatar.vue'
import ImageLightbox from './ImageLightbox.vue'
import MessageComposer from './MessageComposer.vue'
import MessageList from './MessageList.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'
import { useChatStore } from '../../stores/chatStore'
import { chatApiService } from '../../services/chatApiService'
import { toast } from '../../composable/useToast'
import { formatClock, formatListTime, roleLabel } from '../../utils/chatFormat'

const props = defineProps({
  conversationId: { type: Number, required: true },
  canManage: { type: Boolean, default: false }, // Admin: đóng/mở cuộc trò chuyện
})
const emit = defineEmits(['back', 'typing'])

const theme = inject(CHAT_THEME_KEY, CHAT_THEMES.admin)
const store = useChatStore()
const list = ref(null)
const replyTo = ref(null)
const lightbox = ref(null)
const menuOpen = ref(false)
const searchOpen = ref(false)
const searchQuery = ref('')
const searchResults = ref(null)
const searching = ref(false)
const highlightId = ref(null)

const conversation = computed(() => store.conversations[props.conversationId])
const peer = computed(() => conversation.value?.peer)
const thread = computed(() => store.thread(props.conversationId))
const messages = computed(() => store.messagesOf(props.conversationId))
const online = computed(() => (peer.value ? store.isOnline(peer.value.id) : false))
const permission = computed(() => conversation.value?.permission)
const canSend = computed(() => conversation.value?.is_active !== false && permission.value?.can_send !== false)
const disabledReason = computed(() => {
  if (conversation.value?.is_active === false) return 'Cuộc trò chuyện đã được Quản trị viên đóng.'
  return permission.value?.reason || ''
})
const typingLabel = computed(() => (store.typingUsers(props.conversationId).length ? `${peer.value?.full_name} đang soạn tin…` : ''))
const replyName = computed(() => (replyTo.value?.sender_id === store.myId ? 'chính bạn' : peer.value?.full_name || ''))

// ── Đánh dấu đã đọc khi người dùng thực sự đang xem ────────────────────────
let readTimer
function scheduleMarkRead() {
  clearTimeout(readTimer)
  readTimer = setTimeout(() => {
    if (document.visibilityState === 'visible') void store.markRead(props.conversationId)
  }, 400)
}
watch(() => conversation.value?.unread_count, (count) => { if (count) scheduleMarkRead() })
function onVisibility() {
  if (document.visibilityState === 'visible' && conversation.value?.unread_count) scheduleMarkRead()
}
onMounted(() => document.addEventListener('visibilitychange', onVisibility))
onBeforeUnmount(() => {
  clearTimeout(readTimer)
  document.removeEventListener('visibilitychange', onVisibility)
})

watch(() => props.conversationId, () => {
  replyTo.value = null
  searchOpen.value = false
  searchResults.value = null
  highlightId.value = null
  menuOpen.value = false
})

// ── Gửi ─────────────────────────────────────────────────────────────────────
function sendText(text) {
  void store.sendText(props.conversationId, text, replyTo.value)
  replyTo.value = null
}

function sendFiles(files, caption) {
  files.forEach(({ file, fileName }, index) => {
    void store.sendAttachment(props.conversationId, file, {
      fileName,
      caption: index === 0 ? caption : '',
      replyTo: index === 0 ? replyTo.value : null,
    })
  })
  replyTo.value = null
}

async function recall(message) {
  const ok = await toast.confirm('Tin nhắn sẽ bị thu hồi với tất cả mọi người.', { title: 'Thu hồi tin nhắn?', confirmText: 'Thu hồi', tone: 'danger' })
  if (!ok) return
  try {
    await store.recallMessage(message.id)
  } catch (error) {
    toast.error('Không thể thu hồi', error.message)
  }
}

async function hide(message) {
  const ok = await toast.confirm('Tin nhắn chỉ bị xóa ở phía bạn, người kia vẫn xem được.', { title: 'Xóa tin nhắn?', confirmText: 'Xóa', tone: 'danger' })
  if (!ok) return
  try {
    await store.hideMessage(message.id)
  } catch (error) {
    toast.error('Không thể xóa', error.message)
  }
}

async function toggleActive() {
  menuOpen.value = false
  const closing = conversation.value.is_active
  if (closing) {
    const ok = await toast.confirm('Hai bên sẽ không thể gửi tin mới cho đến khi bạn mở lại.', { title: 'Đóng cuộc trò chuyện?', confirmText: 'Đóng', tone: 'danger' })
    if (!ok) return
  }
  try {
    await store.setConversationActive(props.conversationId, !closing)
    toast.success(closing ? 'Đã đóng cuộc trò chuyện' : 'Đã mở lại cuộc trò chuyện')
  } catch (error) {
    toast.error('Không thể cập nhật', error.message)
  }
}

// ── Tìm kiếm trong hội thoại ────────────────────────────────────────────────
async function runSearch() {
  const query = searchQuery.value.trim()
  if (query.length < 2) {
    searchResults.value = []
    return
  }
  searching.value = true
  try {
    searchResults.value = await chatApiService.searchMessages(props.conversationId, query)
  } catch (error) {
    toast.error('Không thể tìm kiếm', error.message)
  } finally {
    searching.value = false
  }
}

async function jumpTo(messageId) {
  highlightId.value = messageId
  for (let page = 0; page < 20; page += 1) {
    if (list.value?.scrollToMessage(messageId)) break
    if (!thread.value.hasMore) break
    await store.loadOlder(props.conversationId)
    await new Promise((resolve) => requestAnimationFrame(resolve))
  }
  setTimeout(() => { if (highlightId.value === messageId) highlightId.value = null }, 2500)
}
</script>

<template>
  <section v-if="conversation" class="flex min-h-0 min-w-0 flex-1 flex-col bg-white" aria-label="Nội dung cuộc trò chuyện">
    <header class="flex min-h-[68px] items-center gap-3 border-b px-3 sm:px-5" :class="theme.divider">
      <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden" aria-label="Quay lại danh sách" @click="emit('back')"><AdminIcon name="back" :size="18" /></button>
      <ChatAvatar :user="peer" :online="online" show-status size="sm" />
      <div class="min-w-0 flex-1">
        <h3 class="truncate text-sm font-extrabold" :class="theme.heading">{{ peer.full_name }}</h3>
        <p class="truncate text-[11px]" :class="typingLabel ? theme.accentText : online ? 'text-emerald-600' : 'text-slate-400'">
          {{ typingLabel ? 'Đang soạn tin…' : online ? 'Đang hoạt động' : 'Ngoại tuyến' }} · {{ roleLabel(peer.role) }}
        </p>
      </div>
      <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" :class="searchOpen ? 'bg-slate-100' : ''" aria-label="Tìm trong cuộc trò chuyện" :aria-expanded="searchOpen" @click="searchOpen = !searchOpen"><AdminIcon name="search" :size="18" /></button>
      <div v-if="canManage" class="relative">
        <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100" aria-label="Tùy chọn cuộc trò chuyện" :aria-expanded="menuOpen" @click="menuOpen = !menuOpen"><AdminIcon name="settings" :size="18" /></button>
        <div v-if="menuOpen" class="absolute right-0 top-full z-20 mt-1 w-52 rounded-xl border border-slate-200 bg-white py-1 text-xs shadow-lg" role="menu">
          <button type="button" role="menuitem" class="block w-full px-3 py-2 text-left hover:bg-slate-50" :class="conversation.is_active ? 'text-rose-600' : 'text-slate-700'" @click="toggleActive">
            {{ conversation.is_active ? 'Đóng cuộc trò chuyện' : 'Mở lại cuộc trò chuyện' }}
          </button>
        </div>
      </div>
    </header>

    <div v-if="searchOpen" class="border-b px-3 py-2 sm:px-5" :class="theme.divider">
      <form class="flex gap-2" @submit.prevent="runSearch">
        <input v-model="searchQuery" type="search" minlength="2" class="h-9 min-w-0 flex-1 rounded-lg border border-slate-200 px-3 text-xs outline-none" :class="theme.focus" placeholder="Tìm nội dung tin nhắn (ít nhất 2 ký tự)" aria-label="Từ khóa tìm tin nhắn" />
        <button type="submit" class="rounded-lg px-3 text-xs font-bold" :class="theme.accentSoft" :disabled="searching">{{ searching ? 'Đang tìm…' : 'Tìm' }}</button>
      </form>
      <ul v-if="searchResults" class="mt-2 max-h-48 overflow-y-auto">
        <li v-if="!searchResults.length" class="py-2 text-center text-[11px] text-slate-400">Không có tin nhắn phù hợp.</li>
        <li v-for="result in searchResults" :key="result.id">
          <button type="button" class="flex w-full items-baseline gap-2 rounded-lg px-2 py-1.5 text-left text-xs hover:bg-slate-50" @click="jumpTo(result.id)">
            <span class="shrink-0 text-[10px] text-slate-400">{{ formatListTime(result.created_at) }} {{ formatClock(result.created_at) }}</span>
            <span class="truncate text-slate-700">{{ result.content }}</span>
          </button>
        </li>
      </ul>
    </div>

    <MessageList
      ref="list"
      :conversation-id="conversationId"
      :messages="messages"
      :my-id="store.myId"
      :peer-name="peer.full_name"
      :loading="thread.loading"
      :has-more="thread.hasMore"
      :loading-older="thread.loadingOlder"
      :error="thread.error"
      :typing-label="typingLabel"
      :is-read="store.isReadByPeer"
      :is-delivered="store.isDeliveredToPeer"
      :highlight-id="highlightId"
      @load-older="store.loadOlder(conversationId)"
      @reached-bottom="conversation.unread_count && scheduleMarkRead()"
      @reply="replyTo = $event"
      @recall="recall"
      @hide="hide"
      @retry="store.retry(conversationId, $event.localId)"
      @discard="store.discardPending(conversationId, $event.localId)"
      @open-image="lightbox = $event"
    />

    <MessageComposer
      :conversation-id="conversationId"
      :disabled="!canSend"
      :disabled-reason="disabledReason"
      :reply-to="replyTo"
      :reply-name="replyName"
      @send-text="sendText"
      @send-files="sendFiles"
      @cancel-reply="replyTo = null"
      @typing="emit('typing', { conversationId, isTyping: $event })"
    />
    <ImageLightbox :image="lightbox" @close="lightbox = null" />
  </section>
</template>
