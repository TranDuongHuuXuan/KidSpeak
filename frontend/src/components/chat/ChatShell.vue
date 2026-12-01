<script setup>
import { computed, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminIcon from '../admin/AdminIcon.vue'
import ChatWindow from './ChatWindow.vue'
import ConversationList from './ConversationList.vue'
import NewConversationModal from './NewConversationModal.vue'
import { CHAT_THEMES, CHAT_THEME_KEY } from './chatTheme'
import { useChatStore } from '../../stores/chatStore'
import { chatRealtime } from '../../services/chatRealtime'
import { toast } from '../../composable/useToast'

const props = defineProps({
  variant: { type: String, default: 'admin' },
  title: { type: String, default: 'Tin nhắn' },
  subtitle: { type: String, default: '' },
  // Nhóm người dùng role hiện tại được CHỦ ĐỘNG nhắn (chỉ để hiển thị; Backend kiểm tra quyền).
  contactRoles: { type: Array, required: true },
  studentsRestricted: { type: Boolean, default: false },
  canManage: { type: Boolean, default: false },
})
const theme = CHAT_THEMES[props.variant] || CHAT_THEMES.admin
provide(CHAT_THEME_KEY, theme)

const store = useChatStore()
const route = useRoute()
const router = useRouter()
const showNew = ref(false)
const openingUserId = ref(null)

const activeId = computed(() => store.activeConversationId)
const connection = chatRealtime.socket.status
const connectionNotice = computed(() => ({
  connecting: 'Đang kết nối…',
  reconnecting: 'Mất kết nối — đang thử kết nối lại. Tin nhắn vẫn được gửi qua máy chủ.',
  closed: 'Không thể kết nối trò chuyện thời gian thực.',
}[connection.value] || ''))

function queryId(value) {
  const id = Number(value)
  return Number.isInteger(id) && id > 0 ? id : null
}

/** URL là nguồn sự thật: đổi query → watcher gọi applyRoute() để mở hội thoại (chỉ một lần). */
async function selectConversation(id) {
  if (route.query.conversation === String(id) && !route.query.to) {
    if (store.activeConversationId !== id) await store.openConversation(id)
    return
  }
  await router.replace({ query: { ...route.query, conversation: String(id), to: undefined } })
}

function back() {
  store.closeConversation()
  void router.replace({ query: { ...route.query, conversation: undefined } })
}

async function startWith(user) {
  openingUserId.value = user.id
  try {
    const id = user.conversation_id || await store.startConversation(user.id)
    showNew.value = false
    await selectConversation(id)
  } catch (error) {
    toast.error('Không thể mở cuộc trò chuyện', error.message)
  } finally {
    openingUserId.value = null
  }
}

/** Hỗ trợ liên kết sâu: ?conversation=<id> hoặc ?to=<userId> (ví dụ nút "Nhắn tin" ở trang khác). */
async function applyRoute() {
  const recipient = queryId(route.query.to)
  if (recipient) {
    await startWith({ id: recipient })
    return
  }
  const id = queryId(route.query.conversation)
  if (id && id !== store.activeConversationId) await store.openConversation(id)
  if (!id && store.activeConversationId) store.closeConversation()
}

onMounted(async () => {
  await store.loadConversations()
  await applyRoute()
})
watch(() => [route.query.conversation, route.query.to], () => void applyRoute())
onBeforeUnmount(() => store.closeConversation())
</script>

<template>
  <section class="h-full min-h-0 p-3 sm:p-5 lg:p-6">
    <div class="mx-auto flex h-full min-h-[460px] max-w-[1500px] flex-col overflow-hidden rounded-3xl border bg-white shadow-sm" :class="theme.frame">
      <header class="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 sm:px-5" :class="theme.divider">
        <div>
          <h2 class="text-lg font-extrabold" :class="theme.heading">{{ title }}</h2>
          <p class="mt-0.5 text-[11px] text-slate-500">
            {{ subtitle }}<template v-if="store.unreadTotal"> · {{ store.unreadTotal }} tin chưa đọc</template>
          </p>
        </div>
        <span
          v-if="connectionNotice"
          class="flex items-center gap-1.5 rounded-full bg-amber-50 px-3 py-1.5 text-[11px] font-semibold text-amber-800"
          role="status"
        ><span class="h-2 w-2 animate-pulse rounded-full bg-amber-500"></span>{{ connectionNotice }}</span>
      </header>

      <div class="grid min-h-0 flex-1 grid-rows-[minmax(0,1fr)] lg:grid-cols-[340px_minmax(0,1fr)]">
        <aside class="min-h-0 flex-col border-r" :class="[theme.divider, activeId ? 'hidden lg:flex' : 'flex']" aria-label="Danh sách cuộc trò chuyện">
          <ConversationList
            :conversations="store.sortedConversations"
            :active-id="activeId"
            :my-id="store.myId"
            :loading="store.listState.loading"
            :error="store.listState.error"
            :can-create="contactRoles.length > 0"
            :is-online="store.isOnline"
            :typing-in="(id) => store.typingUsers(id).length > 0"
            @select="selectConversation"
            @create="showNew = true"
            @retry="store.loadConversations()"
          />
        </aside>

        <ChatWindow
          v-if="activeId && store.conversations[activeId]"
          :key="activeId"
          :conversation-id="activeId"
          :can-manage="canManage"
          @back="back"
          @typing="chatRealtime.sendTyping($event.conversationId, $event.isTyping)"
        />
        <div v-else class="hidden min-h-0 items-center justify-center lg:flex" :class="theme.canvas">
          <div class="text-center">
            <span class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-white text-slate-300 shadow-sm"><AdminIcon name="message" :size="28" /></span>
            <p class="mt-3 text-sm font-semibold text-slate-600">Chọn một cuộc trò chuyện</p>
            <p v-if="contactRoles.length" class="mt-1 text-xs text-slate-400">hoặc nhấn + để bắt đầu trò chuyện mới.</p>
          </div>
        </div>
      </div>
    </div>

    <NewConversationModal
      :open="showNew"
      :roles="contactRoles"
      :busy-user-id="openingUserId"
      :students-restricted="studentsRestricted"
      @close="showNew = false"
      @select="startWith"
    />
  </section>
</template>
