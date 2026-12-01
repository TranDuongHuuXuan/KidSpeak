<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import { authStore } from '../../stores/authStore'
import { adminExpertMessagingService } from '../../services/adminExpertMessagingService'

const experts = ref([])
const totalExperts = ref(0)
const page = ref(1)
const pageSize = 30
const search = ref('')
const searchQuery = ref('')
const selectedExpert = ref(null)
const messages = ref([])
const draft = ref('')
const loadingExperts = ref(true)
const loadingMessages = ref(false)
const loadingOlder = ref(false)
const sending = ref(false)
const hasMoreMessages = ref(false)
const beforeId = ref(null)
const listError = ref('')
const messageError = ref('')
const messageList = ref(null)

const totalPages = computed(() => Math.ceil(totalExperts.value / pageSize))
const adminId = computed(() => authStore.user?.id)
const canSend = computed(() => Boolean(selectedExpert.value?.is_active && draft.value.trim() && !sending.value))

let searchTimer
let expertPoll
let messagePoll

watch(search, (value) => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    searchQuery.value = value.trim()
    page.value = 1
    void loadExperts()
  }, 350)
})
watch(page, () => void loadExperts())

function initials(name = '') {
  return name.trim().split(/\s+/).slice(-2).map((part) => part[0] || '').join('').toLocaleUpperCase('vi') || '?'
}

function formatTime(value, compact = false) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const now = new Date()
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
  }
  return compact
    ? date.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' })
    : date.toLocaleString('vi-VN', { dateStyle: 'medium', timeStyle: 'short' })
}

async function loadExperts() {
  loadingExperts.value = experts.value.length === 0
  listError.value = ''
  try {
    const data = await adminExpertMessagingService.listExperts({
      search: searchQuery.value || undefined,
      page: page.value,
      page_size: pageSize,
    })
    experts.value = data?.items || []
    totalExperts.value = data?.total || 0
    if (selectedExpert.value) {
      const fresh = experts.value.find((item) => item.id === selectedExpert.value.id)
      if (fresh) selectedExpert.value = fresh
    }
    if (page.value > 1 && !experts.value.length && totalExperts.value) page.value -= 1
  } catch (error) {
    listError.value = error?.message || 'Không thể tải danh sách Expert.'
  } finally {
    loadingExperts.value = false
  }
}

function mergeMessages(incoming) {
  const byId = new Map(messages.value.map((item) => [item.id, item]))
  incoming.forEach((item) => byId.set(item.id, item))
  messages.value = [...byId.values()].sort((a, b) => a.id - b.id)
}

async function scrollToLatest() {
  await nextTick()
  if (messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight
}

async function refreshMessages(scroll = false) {
  const expert = selectedExpert.value
  if (!expert) return
  try {
    const result = await adminExpertMessagingService.getAdminMessages(expert.id, { limit: 50 })
    if (selectedExpert.value?.id !== expert.id) return
    const previousLength = messages.value.length
    const hadOlderPage = Boolean(messages.value[0]?.id && result?.items?.[0]?.id && messages.value[0].id < result.items[0].id)
    mergeMessages(result?.items || [])
    if (!hadOlderPage) {
      hasMoreMessages.value = Boolean(result?.has_more)
      beforeId.value = result?.before_id || messages.value[0]?.id || null
    }
    messageError.value = ''
    await adminExpertMessagingService.markAdminRead(expert.id)
    if (scroll || messages.value.length > previousLength) await scrollToLatest()
    void loadExperts()
  } catch (error) {
    if (selectedExpert.value?.id === expert.id) messageError.value = error?.message || 'Không thể tải tin nhắn.'
  }
}

async function selectExpert(expert) {
  selectedExpert.value = expert
  messages.value = []
  draft.value = ''
  messageError.value = ''
  hasMoreMessages.value = false
  beforeId.value = null
  loadingMessages.value = true
  try {
    await refreshMessages(true)
  } finally {
    loadingMessages.value = false
    await scrollToLatest()
  }
}

async function loadOlderMessages() {
  if (!selectedExpert.value || !beforeId.value || loadingOlder.value) return
  loadingOlder.value = true
  const previousHeight = messageList.value?.scrollHeight || 0
  try {
    const result = await adminExpertMessagingService.getAdminMessages(selectedExpert.value.id, { before_id: beforeId.value, limit: 50 })
    messages.value = [...(result?.items || []), ...messages.value]
    hasMoreMessages.value = Boolean(result?.has_more)
    beforeId.value = result?.before_id || messages.value[0]?.id || null
    await nextTick()
    if (messageList.value) messageList.value.scrollTop = messageList.value.scrollHeight - previousHeight
  } catch (error) {
    messageError.value = error?.message || 'Không thể tải tin nhắn cũ hơn.'
  } finally {
    loadingOlder.value = false
  }
}

async function sendMessage() {
  const content = draft.value.trim()
  if (!content || !selectedExpert.value || !selectedExpert.value.is_active || sending.value) return
  sending.value = true
  messageError.value = ''
  try {
    const result = await adminExpertMessagingService.sendAdminMessage(selectedExpert.value.id, content)
    mergeMessages([result])
    draft.value = ''
    await scrollToLatest()
    void loadExperts()
  } catch (error) {
    messageError.value = error?.message || 'Không thể gửi tin nhắn. Vui lòng thử lại.'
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
  void loadExperts()
  expertPoll = setInterval(() => void loadExperts(), 7000)
  messagePoll = setInterval(() => {
    if (selectedExpert.value && !loadingMessages.value) void refreshMessages()
  }, 2500)
})

onUnmounted(() => {
  clearTimeout(searchTimer)
  clearInterval(expertPoll)
  clearInterval(messagePoll)
})
</script>

<template>
  <AdminPageShell title="Tin nhắn với Expert" description="Trao đổi trực tiếp với tài khoản Expert trong hệ thống.">
    <section class="grid min-h-[560px] overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm lg:h-[calc(100dvh-150px)] lg:min-h-[520px] lg:grid-cols-[320px_minmax(0,1fr)]">
      <aside class="flex min-h-0 flex-col border-b border-slate-200 lg:border-b-0 lg:border-r" :class="selectedExpert ? 'hidden lg:flex' : 'flex'">
        <header class="border-b border-slate-100 p-4">
          <div class="flex items-center justify-between"><h2 class="font-bold text-slate-800">Expert</h2><span class="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-500">{{ totalExperts }}</span></div>
          <label class="mt-3 flex h-10 items-center gap-2 rounded-xl border border-slate-200 px-3 text-slate-400 focus-within:border-blue-400"><AdminIcon name="search" :size="16" /><input v-model="search" class="min-w-0 flex-1 text-xs text-slate-700 outline-none" placeholder="Tìm theo tên hoặc email" aria-label="Tìm Expert" /></label>
        </header>
        <div v-if="loadingExperts" class="flex-1 space-y-3 p-4" role="status"><div v-for="item in 4" :key="item" class="h-16 animate-pulse rounded-xl bg-slate-100"></div><span class="sr-only">Đang tải danh sách Expert</span></div>
        <div v-else-if="listError" class="m-4 rounded-xl bg-rose-50 p-4 text-sm text-rose-700" role="alert"><p>{{ listError }}</p><button type="button" class="mt-2 font-semibold underline" @click="loadExperts">Thử lại</button></div>
        <div v-else class="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
          <button v-for="expert in experts" :key="expert.id" type="button" class="flex w-full items-center gap-3 p-3 text-left transition hover:bg-blue-50/60" :class="selectedExpert?.id === expert.id ? 'bg-blue-50' : ''" @click="selectExpert(expert)">
            <img v-if="expert.avatar" :src="expert.avatar" :alt="expert.full_name" class="h-11 w-11 shrink-0 rounded-full bg-slate-100 object-cover" />
            <span v-else class="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">{{ initials(expert.full_name) }}</span>
            <span class="min-w-0 flex-1"><span class="flex items-center justify-between gap-2"><strong class="truncate text-sm text-slate-700">{{ expert.full_name }}</strong><small class="shrink-0 text-[10px] text-slate-400">{{ formatTime(expert.last_message_at, true) }}</small></span><span class="mt-0.5 flex items-center justify-between gap-2"><span class="truncate text-xs" :class="expert.unread_count ? 'font-bold text-slate-700' : 'text-slate-500'">{{ expert.last_message || expert.email }}</span><span v-if="expert.unread_count" class="flex h-5 min-w-5 items-center justify-center rounded-full bg-blue-600 px-1 text-[10px] font-bold text-white">{{ expert.unread_count }}</span></span><span class="mt-1 block text-[10px]" :class="expert.is_active ? 'text-emerald-600' : 'text-rose-500'">{{ expert.is_active ? 'Tài khoản hoạt động' : 'Tài khoản bị khóa' }}</span></span>
          </button>
          <div v-if="!experts.length" class="px-5 py-12 text-center"><AdminIcon name="message" class="mx-auto text-slate-300" /><p class="mt-3 text-sm font-semibold text-slate-600">Không tìm thấy Expert</p><p class="mt-1 text-xs text-slate-400">Thử tên hoặc email khác.</p></div>
        </div>
        <footer v-if="totalPages > 1" class="flex items-center justify-between border-t border-slate-100 p-3 text-xs text-slate-500"><button type="button" class="rounded-lg border px-3 py-1.5 disabled:opacity-40" :disabled="page <= 1" @click="page--">Trước</button><span>{{ page }} / {{ totalPages }}</span><button type="button" class="rounded-lg border px-3 py-1.5 disabled:opacity-40" :disabled="page >= totalPages" @click="page++">Sau</button></footer>
      </aside>

      <section v-if="selectedExpert" class="flex min-h-0 min-w-0 flex-col" aria-label="Hội thoại với Expert">
        <header class="flex min-h-[72px] items-center gap-3 border-b border-slate-100 px-4 py-3 sm:px-5">
          <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden" aria-label="Quay lại danh sách Expert" @click="selectedExpert = null"><AdminIcon name="arrow" class="rotate-180" :size="18" /></button>
          <img v-if="selectedExpert.avatar" :src="selectedExpert.avatar" :alt="selectedExpert.full_name" class="h-10 w-10 rounded-full bg-slate-100 object-cover" />
          <span v-else class="flex h-10 w-10 items-center justify-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700">{{ initials(selectedExpert.full_name) }}</span>
          <div class="min-w-0"><h2 class="truncate text-sm font-bold text-slate-800">{{ selectedExpert.full_name }}</h2><p class="truncate text-xs text-slate-500">{{ selectedExpert.email }}</p></div>
          <span class="ml-auto hidden rounded-full px-3 py-1.5 text-[10px] font-semibold sm:inline-flex" :class="selectedExpert.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'">{{ selectedExpert.is_active ? 'Tài khoản hoạt động' : 'Tài khoản bị khóa' }}</span>
        </header>
        <div v-if="loadingMessages" class="flex flex-1 items-center justify-center text-sm text-slate-500" role="status">Đang tải lịch sử tin nhắn…</div>
        <div v-else ref="messageList" class="min-h-0 flex-1 overflow-y-auto bg-slate-50/70 px-3 py-4 sm:px-6">
          <div class="mx-auto flex max-w-3xl flex-col gap-3">
            <button v-if="hasMoreMessages" type="button" class="self-center rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 disabled:opacity-50" :disabled="loadingOlder" @click="loadOlderMessages">{{ loadingOlder ? 'Đang tải…' : 'Tải tin nhắn cũ hơn' }}</button>
            <div v-if="!messages.length" class="my-auto py-16 text-center"><span class="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-slate-300"><AdminIcon name="message" /></span><p class="mt-3 text-sm font-semibold text-slate-600">Chưa có tin nhắn</p><p class="mt-1 text-xs text-slate-400">Gửi tin nhắn đầu tiên để bắt đầu trao đổi.</p></div>
            <article v-for="message in messages" :key="message.id" class="flex" :class="message.sender_id === adminId ? 'justify-end' : 'justify-start'">
              <div class="max-w-[88%] rounded-2xl px-4 py-2.5 sm:max-w-[75%]" :class="message.sender_id === adminId ? 'rounded-br-md bg-blue-600 text-white' : 'rounded-bl-md border border-slate-200 bg-white text-slate-700'"><p class="whitespace-pre-wrap break-words text-sm leading-6">{{ message.content }}</p><p class="mt-1 text-right text-[10px]" :class="message.sender_id === adminId ? 'text-blue-100' : 'text-slate-400'">{{ formatTime(message.sent_at) }}<span v-if="message.sender_id === adminId"> · {{ message.read_at ? 'Đã đọc' : 'Đã gửi' }}</span></p></div>
            </article>
          </div>
        </div>
        <p v-if="messageError" class="mx-4 mb-2 rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700" role="alert">{{ messageError }}</p>
        <form class="border-t border-slate-100 p-3 sm:p-4" @submit.prevent="sendMessage">
          <div v-if="!selectedExpert.is_active" class="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800">Expert đã bị khóa; bạn có thể xem lịch sử nhưng không thể gửi tin nhắn.</div>
          <div v-else class="mx-auto max-w-3xl"><p v-if="sending" class="mb-1 text-right text-[10px] text-slate-400" role="status">Đang gửi tin nhắn…</p><div class="flex items-end gap-2"><textarea v-model="draft" rows="2" maxlength="5000" class="max-h-36 min-h-11 min-w-0 flex-1 resize-y rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-blue-400" placeholder="Nhập tin nhắn… (Enter để gửi, Shift + Enter xuống dòng)" aria-label="Nội dung tin nhắn" @keydown="onComposerKeydown"></textarea><button type="submit" class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-40" :disabled="!canSend" :aria-label="sending ? 'Đang gửi' : 'Gửi tin nhắn'"><AdminIcon name="send" :size="17" /></button></div></div>
        </form>
      </section>
      <div v-else class="hidden items-center justify-center p-8 text-center text-sm text-slate-400 lg:flex"><div><AdminIcon name="message" :size="36" class="mx-auto opacity-50" /><p class="mt-3">Chọn Expert để xem hoặc bắt đầu cuộc trò chuyện.</p></div></div>
    </section>
  </AdminPageShell>
</template>
