<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import { authStore } from '../../stores/authStore'
import { adminExpertMessagingService } from '../../services/adminExpertMessagingService'

const conversations = ref([])
const selected = ref(null)
const messages = ref([])
const draft = ref('')
const loadingList = ref(true)
const loadingThread = ref(false)
const loadingOlder = ref(false)
const sending = ref(false)
const hasMore = ref(false)
const beforeId = ref(null)
const errorMessage = ref('')
const messageList = ref(null)
const currentUserId = computed(() => authStore.user?.id)
const unreadTotal = computed(() => conversations.value.reduce((sum, item) => sum + (item.unread_count || 0), 0))
const canSend = computed(() => Boolean(selected.value?.is_active && draft.value.trim() && !sending.value))
let conversationsTimer
let messagesTimer

function initials(name = '') {
  return name.trim().split(/\s+/).slice(-2).map((word) => word[0] || '').join('').toLocaleUpperCase('vi') || 'AD'
}

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString('vi-VN', { dateStyle: 'medium', timeStyle: 'short' })
}

async function loadConversations() {
  loadingList.value = conversations.value.length === 0
  try {
    conversations.value = await adminExpertMessagingService.listExpertAdminConversations()
    if (selected.value) {
      selected.value = conversations.value.find((item) => item.admin_id === selected.value.admin_id) || null
    }
  } catch (error) {
    errorMessage.value = error?.message || 'Không thể tải hội thoại với Admin.'
  } finally {
    loadingList.value = false
  }
}

async function scrollLatest() {
  await nextTick()
  if (messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight
}

function mergeMessages(rows) {
  const existing = new Map(messages.value.map((item) => [item.id, item]))
  rows.forEach((item) => existing.set(item.id, item))
  messages.value = [...existing.values()].sort((a, b) => a.id - b.id)
}

async function refreshMessages(scroll = false) {
  const conversation = selected.value
  if (!conversation) return
  try {
    const result = await adminExpertMessagingService.getExpertMessages(conversation.admin_id, { limit: 50 })
    if (selected.value?.admin_id !== conversation.admin_id) return
    const previousCount = messages.value.length
    const hadOlderPage = Boolean(messages.value[0]?.id && result?.items?.[0]?.id && messages.value[0].id < result.items[0].id)
    mergeMessages(result?.items || [])
    if (!hadOlderPage) {
      hasMore.value = Boolean(result?.has_more)
      beforeId.value = result?.before_id || messages.value[0]?.id || null
    }
    errorMessage.value = ''
    await adminExpertMessagingService.markExpertRead(conversation.admin_id)
    if (scroll || messages.value.length > previousCount) await scrollLatest()
    void loadConversations()
  } catch (error) {
    if (selected.value?.admin_id === conversation.admin_id) errorMessage.value = error?.message || 'Không thể tải lịch sử tin nhắn.'
  }
}

async function selectConversation(conversation) {
  selected.value = conversation
  messages.value = []
  errorMessage.value = ''
  beforeId.value = null
  hasMore.value = false
  loadingThread.value = true
  try {
    await refreshMessages(true)
  } finally {
    loadingThread.value = false
    await scrollLatest()
  }
}

async function loadOlder() {
  if (!selected.value || !beforeId.value || loadingOlder.value) return
  loadingOlder.value = true
  const oldHeight = messageList.value?.scrollHeight || 0
  try {
    const result = await adminExpertMessagingService.getExpertMessages(selected.value.admin_id, { before_id: beforeId.value, limit: 50 })
    messages.value = [...(result?.items || []), ...messages.value]
    hasMore.value = Boolean(result?.has_more)
    beforeId.value = result?.before_id || messages.value[0]?.id || null
    await nextTick()
    if (messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight - oldHeight
  } catch (error) {
    errorMessage.value = error?.message || 'Không thể tải tin nhắn cũ hơn.'
  } finally {
    loadingOlder.value = false
  }
}

async function sendMessage() {
  const content = draft.value.trim()
  if (!content || !selected.value || sending.value) return
  sending.value = true
  errorMessage.value = ''
  try {
    const message = await adminExpertMessagingService.sendExpertMessage(selected.value.admin_id, content)
    mergeMessages([message])
    draft.value = ''
    await scrollLatest()
    void loadConversations()
  } catch (error) {
    errorMessage.value = error?.message || 'Không thể gửi tin nhắn. Vui lòng thử lại.'
  } finally {
    sending.value = false
  }
}

function onComposerKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void sendMessage()
  }
}

onMounted(() => {
  void loadConversations()
  conversationsTimer = setInterval(() => void loadConversations(), 7000)
  messagesTimer = setInterval(() => {
    if (selected.value && !loadingThread.value) void refreshMessages()
  }, 2500)
})

onUnmounted(() => {
  clearInterval(conversationsTimer)
  clearInterval(messagesTimer)
})
</script>

<template>
  <section class="h-full min-h-0 p-3 sm:p-5 lg:p-6">
    <div class="mx-auto flex h-full min-h-[520px] max-w-[1500px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm lg:h-[calc(100dvh-150px)]">
      <header class="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-4 sm:px-5"><div><h1 class="text-lg font-extrabold text-slate-800">Tin nhắn từ Admin</h1><p class="mt-1 text-xs text-slate-500">Trao đổi trực tiếp với đội ngũ quản trị.</p></div><span v-if="unreadTotal" class="rounded-full bg-blue-50 px-3 py-1.5 text-xs font-bold text-blue-700">{{ unreadTotal }} chưa đọc</span></header>
      <p v-if="errorMessage && !selected" class="m-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-700" role="alert">{{ errorMessage }}</p>
      <div class="grid min-h-0 flex-1 lg:grid-cols-[300px_minmax(0,1fr)]">
        <aside class="flex min-h-0 flex-col border-b border-slate-200 lg:border-b-0 lg:border-r" :class="selected ? 'hidden lg:flex' : 'flex'">
          <h2 class="border-b border-slate-100 px-4 py-3 text-sm font-bold text-slate-700">Cuộc trò chuyện</h2>
          <div v-if="loadingList" class="space-y-3 p-4" role="status"><div v-for="i in 3" :key="i" class="h-14 animate-pulse rounded-xl bg-slate-100"></div></div>
          <div v-else class="min-h-0 flex-1 overflow-y-auto divide-y divide-slate-100">
            <button v-for="conversation in conversations" :key="conversation.admin_id" type="button" class="flex w-full items-center gap-3 p-4 text-left hover:bg-blue-50/60" :class="selected?.admin_id === conversation.admin_id ? 'bg-blue-50' : ''" @click="selectConversation(conversation)">
              <img v-if="conversation.avatar" :src="conversation.avatar" alt="Admin" class="h-10 w-10 rounded-full object-cover" /><span v-else class="flex h-10 w-10 items-center justify-center rounded-full bg-amber-100 text-xs font-bold text-amber-800">{{ initials(conversation.admin_name) }}</span>
              <span class="min-w-0 flex-1"><span class="flex items-center justify-between gap-2"><strong class="truncate text-sm text-slate-700">{{ conversation.admin_name }}</strong><small class="shrink-0 text-[10px] text-slate-400">{{ formatTime(conversation.last_message_at) }}</small></span><span class="mt-1 flex items-center justify-between gap-2"><span class="truncate text-xs" :class="conversation.unread_count ? 'font-bold text-slate-700' : 'text-slate-500'">{{ conversation.last_message || conversation.admin_email }}</span><span v-if="conversation.unread_count" class="rounded-full bg-blue-600 px-2 py-0.5 text-[10px] font-bold text-white">{{ conversation.unread_count }}</span></span><span class="mt-1 block text-[10px]" :class="conversation.is_active ? 'text-emerald-600' : 'text-rose-500'">{{ conversation.is_active ? (conversation.last_message ? 'Tài khoản hoạt động' : 'Có thể bắt đầu trò chuyện') : 'Admin đã bị khóa' }}</span></span>
            </button>
            <div v-if="!conversations.length" class="px-5 py-12 text-center"><AdminIcon name="message" :size="28" class="mx-auto text-slate-300" /><p class="mt-3 text-sm font-semibold text-slate-600">Chưa có tài khoản Admin</p><p class="mt-1 text-xs text-slate-400">Hiện chưa có người nhận tin nhắn.</p></div>
          </div>
        </aside>

        <section v-if="selected" class="flex min-h-0 min-w-0 flex-col" aria-label="Trao đổi với Admin">
          <header class="flex min-h-[68px] items-center gap-3 border-b border-slate-100 px-4 py-3"><button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden" aria-label="Quay lại danh sách" @click="selected = null"><AdminIcon name="arrow" class="rotate-180" :size="18" /></button><img v-if="selected.avatar" :src="selected.avatar" alt="Admin" class="h-10 w-10 rounded-full object-cover" /><span v-else class="flex h-10 w-10 items-center justify-center rounded-full bg-amber-100 text-xs font-bold text-amber-800">{{ initials(selected.admin_name) }}</span><div><h2 class="text-sm font-bold text-slate-800">{{ selected.admin_name }}</h2><p class="text-xs text-slate-500">{{ selected.admin_email }}</p></div><span class="ml-auto rounded-full px-2.5 py-1 text-[10px] font-semibold" :class="selected.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'">{{ selected.is_active ? 'Tài khoản hoạt động' : 'Admin đã bị khóa' }}</span></header>
          <div v-if="loadingThread" class="flex flex-1 items-center justify-center text-sm text-slate-500" role="status">Đang tải tin nhắn…</div>
          <div v-else ref="messageList" class="min-h-0 flex-1 overflow-y-auto bg-slate-50/70 px-3 py-4 sm:px-6"><div class="mx-auto flex max-w-3xl flex-col gap-3"><button v-if="hasMore" type="button" class="self-center rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600" :disabled="loadingOlder" @click="loadOlder">{{ loadingOlder ? 'Đang tải…' : 'Tải tin nhắn cũ hơn' }}</button><div v-if="!messages.length" class="py-16 text-center text-sm text-slate-400">Chưa có tin nhắn. Hãy gửi tin đầu tiên để bắt đầu cuộc trò chuyện.</div><article v-for="message in messages" :key="message.id" class="flex" :class="message.sender_id === currentUserId ? 'justify-end' : 'justify-start'"><div class="max-w-[88%] rounded-2xl px-4 py-2.5 sm:max-w-[75%]" :class="message.sender_id === currentUserId ? 'rounded-br-md bg-blue-600 text-white' : 'rounded-bl-md border border-slate-200 bg-white text-slate-700'"><p class="whitespace-pre-wrap break-words text-sm leading-6">{{ message.content }}</p><p class="mt-1 text-right text-[10px]" :class="message.sender_id === currentUserId ? 'text-blue-100' : 'text-slate-400'">{{ formatTime(message.sent_at) }}<span v-if="message.sender_id === currentUserId"> · {{ message.read_at ? 'Đã đọc' : 'Đã gửi' }}</span></p></div></article></div></div>
          <p v-if="errorMessage" class="mx-4 mb-2 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700" role="alert">{{ errorMessage }}</p>
          <form class="border-t border-slate-100 p-3 sm:p-4" @submit.prevent="sendMessage"><div v-if="!selected.is_active" class="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800">Admin đã bị khóa; không thể gửi tin nhắn.</div><div v-else class="mx-auto max-w-3xl"><p v-if="sending" class="mb-1 text-right text-[10px] text-slate-400" role="status">Đang gửi tin nhắn…</p><div class="flex items-end gap-2"><textarea v-model="draft" rows="2" maxlength="5000" class="max-h-36 min-h-11 min-w-0 flex-1 resize-y rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-blue-400" placeholder="Nhập tin nhắn… (Enter để gửi, Shift + Enter xuống dòng)" aria-label="Nội dung tin nhắn" @keydown="onComposerKeydown"></textarea><button type="submit" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white disabled:opacity-40" :disabled="!canSend" aria-label="Gửi tin nhắn"><AdminIcon name="send" :size="17" /></button></div></div></form>
        </section>
        <div v-else class="hidden items-center justify-center p-8 text-sm text-slate-400 lg:flex">Chọn một cuộc trò chuyện từ Admin.</div>
      </div>
    </div>
  </section>
</template>
