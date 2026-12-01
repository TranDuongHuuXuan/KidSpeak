import { computed, markRaw, reactive, ref } from 'vue'
import { defineStore } from 'pinia'
import { chatApiService } from '../services/chatApiService'
import { authStore } from './authStore'
import { attachmentTypeOf, createClientMessageId } from '../utils/chatFormat'

const PAGE_SIZE = 30

function emptyThread() {
  return {
    items: [],
    hasMore: false,
    nextBeforeId: null,
    loaded: false,
    loading: false,
    loadingOlder: false,
    error: '',
  }
}

function timeOf(conversation) {
  return Date.parse(conversation.last_message_at || conversation.created_at || 0) || 0
}

/**
 * State chat dùng chung cho mọi role. Các hàm apply* nhận dữ liệu đã được server
 * xác nhận (từ REST hoặc WebSocket) nên idempotent: áp dụng hai lần không sai lệch.
 */
export const useChatStore = defineStore('chat', () => {
  const conversations = ref({})
  const listState = reactive({ loading: false, loaded: false, error: '' })
  const threads = reactive({})
  const pending = reactive({})
  const activeConversationId = ref(null)
  const unreadTotal = ref(0)
  const presence = reactive({})
  const typing = reactive({})

  const myId = computed(() => authStore.user?.id ?? null)
  const sortedConversations = computed(() =>
    Object.values(conversations.value).sort((a, b) => timeOf(b) - timeOf(a) || b.id - a.id),
  )
  const activeConversation = computed(() => conversations.value[activeConversationId.value] || null)

  function thread(conversationId) {
    if (!threads[conversationId]) threads[conversationId] = emptyThread()
    return threads[conversationId]
  }

  function pendingOf(conversationId) {
    if (!pending[conversationId]) pending[conversationId] = []
    return pending[conversationId]
  }

  function messagesOf(conversationId) {
    return [...(threads[conversationId]?.items || []), ...(pending[conversationId] || [])]
  }

  function isOnline(userId) {
    return Boolean(presence[userId])
  }

  function typingUsers(conversationId) {
    return typing[conversationId] || []
  }

  /** Tin của mình đã được người kia đọc chưa (dựa trên watermark đã đọc). */
  function isReadByPeer(message) {
    const conversation = conversations.value[message.conversation_id]
    return Boolean(conversation && message.id && (conversation.peer_last_read_message_id || 0) >= message.id)
  }

  /** Tin của mình đã tới thiết bị người kia chưa (đã đọc thì cũng là đã nhận). */
  function isDeliveredToPeer(message) {
    const conversation = conversations.value[message.conversation_id]
    if (!conversation || !message.id) return false
    const delivered = Math.max(conversation.peer_last_delivered_message_id || 0, conversation.peer_last_read_message_id || 0)
    return delivered >= message.id
  }

  // ── Conversations ──────────────────────────────────────────────────────────
  function upsertConversation(data) {
    if (!data?.id) return null
    const existing = conversations.value[data.id]
    conversations.value[data.id] = existing ? { ...existing, ...data } : data
    if (data.peer && typeof data.peer.is_online === 'boolean') presence[data.peer.id] = data.peer.is_online
    return conversations.value[data.id]
  }

  // Chủ sở hữu dữ liệu đang giữ: đổi tài khoản trên cùng tab → xóa sạch dữ liệu của người trước.
  let ownerId = null
  function ensureOwner() {
    if (ownerId !== null && ownerId !== myId.value) $reset()
    ownerId = myId.value
  }

  async function loadConversations() {
    ensureOwner()
    listState.loading = true
    listState.error = ''
    try {
      const [page, total] = await Promise.all([
        chatApiService.listConversations({ page: 1, page_size: 100 }),
        chatApiService.getUnreadCount(),
      ])
      for (const item of page?.items || []) upsertConversation(item)
      unreadTotal.value = total
      listState.loaded = true
    } catch (error) {
      listState.error = error.message || 'Không thể tải danh sách hội thoại.'
    } finally {
      listState.loading = false
    }
  }

  async function refreshConversation(conversationId) {
    const detail = await chatApiService.getConversation(conversationId)
    return upsertConversation(detail)
  }

  async function fetchUnreadTotal() {
    try {
      unreadTotal.value = await chatApiService.getUnreadCount()
    } catch {
      // Giữ giá trị cũ của badge khi mất kết nối tạm thời.
    }
  }

  /** Lấy hoặc tạo hội thoại với một người; trả về id hội thoại. */
  async function startConversation(recipientId) {
    const result = await chatApiService.openConversation(recipientId)
    upsertConversation(result.conversation)
    return result.conversation.id
  }

  async function openConversation(conversationId) {
    activeConversationId.value = conversationId
    const current = thread(conversationId)
    const tasks = [refreshConversation(conversationId)]
    if (!current.loaded) tasks.push(loadLatest(conversationId))
    await Promise.allSettled(tasks)
    await markRead(conversationId)
  }

  function closeConversation() {
    activeConversationId.value = null
  }

  async function setConversationActive(conversationId, isActive) {
    upsertConversation(await chatApiService.setConversationActive(conversationId, isActive))
  }

  // ── Messages ───────────────────────────────────────────────────────────────
  async function loadLatest(conversationId) {
    const current = thread(conversationId)
    current.loading = true
    current.error = ''
    try {
      const page = await chatApiService.listMessages(conversationId, { limit: PAGE_SIZE })
      current.items = page.items
      current.hasMore = page.has_more
      current.nextBeforeId = page.next_before_id
      current.loaded = true
    } catch (error) {
      current.error = error.message || 'Không thể tải tin nhắn.'
    } finally {
      current.loading = false
    }
  }

  async function loadOlder(conversationId) {
    const current = thread(conversationId)
    if (!current.hasMore || current.loadingOlder || !current.nextBeforeId) return
    current.loadingOlder = true
    try {
      const page = await chatApiService.listMessages(conversationId, {
        beforeId: current.nextBeforeId,
        limit: PAGE_SIZE,
      })
      const known = new Set(current.items.map((item) => item.id))
      current.items = [...page.items.filter((item) => !known.has(item.id)), ...current.items]
      current.hasMore = page.has_more
      current.nextBeforeId = page.next_before_id
    } catch (error) {
      current.error = error.message || 'Không thể tải tin nhắn cũ hơn.'
    } finally {
      current.loadingOlder = false
    }
  }

  /** Lấy các tin bị lỡ sau id lớn nhất đang có (dùng khi kết nối lại). */
  async function syncMissed(conversationId) {
    const current = threads[conversationId]
    if (!current?.loaded) return
    let afterId = current.items.at(-1)?.id || 0
    for (let guard = 0; guard < 20; guard += 1) {
      const page = await chatApiService.listMessages(conversationId, { afterId, limit: 100 })
      for (const message of page.items) receiveMessage(message)
      if (!page.has_more || !page.items.length) return
      afterId = page.items.at(-1).id
    }
  }

  /** Nhận tin đã được server lưu (từ REST hoặc event message.new). */
  function receiveMessage(message) {
    const conversationId = message.conversation_id
    const current = threads[conversationId]
    let isNew = true
    if (current?.loaded) {
      const index = current.items.findIndex((item) => item.id === message.id)
      if (index >= 0) {
        current.items[index] = message
        isNew = false
      } else {
        current.items.push(message)
        current.items.sort((a, b) => a.id - b.id)
      }
    }
    if (message.client_message_id && pending[conversationId]) {
      const queue = pending[conversationId]
      const index = queue.findIndex((item) => item.client_message_id === message.client_message_id)
      if (index >= 0) {
        releasePending(queue[index])
        queue.splice(index, 1)
      }
    }

    const conversation = conversations.value[conversationId]
    if (!conversation) {
      // Hội thoại mới (ví dụ Admin vừa nhắn lần đầu) → tải thông tin rồi hiển thị.
      void refreshConversation(conversationId).catch(() => {})
      if (message.sender_id !== myId.value) unreadTotal.value += 1
      return
    }
    const lastId = conversation.last_message?.id || 0
    if (message.id >= lastId) {
      conversation.last_message = {
        id: message.id,
        sender_id: message.sender_id,
        message_type: message.message_type,
        content: message.content ? message.content.slice(0, 120) : null,
        is_recalled: message.is_recalled,
        created_at: message.created_at,
      }
      conversation.last_message_at = message.created_at
    }
    if (message.sender_id === myId.value) {
      conversation.my_last_read_message_id = Math.max(conversation.my_last_read_message_id || 0, message.id)
    } else if (isNew && message.id > (conversation.my_last_read_message_id || 0)) {
      conversation.unread_count = (conversation.unread_count || 0) + 1
      unreadTotal.value += 1
    }
  }

  function applyRecall(message) {
    const current = threads[message.conversation_id]
    const index = current?.items.findIndex((item) => item.id === message.id) ?? -1
    if (index >= 0) current.items[index] = message
    for (const item of current?.items || []) {
      if (item.reply_to?.id === message.id) item.reply_to = { ...item.reply_to, content: null, is_recalled: true }
    }
    const conversation = conversations.value[message.conversation_id]
    if (conversation?.last_message?.id === message.id) {
      conversation.last_message = { ...conversation.last_message, content: null, is_recalled: true }
    }
  }

  function applyHidden({ conversation_id: conversationId, message_id: messageId }) {
    const current = threads[conversationId]
    if (current) current.items = current.items.filter((item) => item.id !== messageId)
  }

  /** Áp dụng xác nhận đã đọc: của chính mình (xóa badge) hoặc của người kia (✓✓). */
  function applyRead({ conversation_id: conversationId, user_id: userId, last_read_message_id: lastReadId }) {
    const conversation = conversations.value[conversationId]
    if (!conversation || !lastReadId) return
    if (userId === myId.value) {
      conversation.my_last_read_message_id = Math.max(conversation.my_last_read_message_id || 0, lastReadId)
      if (lastReadId >= (conversation.last_message?.id || 0)) {
        unreadTotal.value = Math.max(0, unreadTotal.value - (conversation.unread_count || 0))
        conversation.unread_count = 0
      }
    } else {
      conversation.peer_last_read_message_id = Math.max(conversation.peer_last_read_message_id || 0, lastReadId)
    }
  }

  /** Người kia đã nhận tin (event conversation.delivered). Watermark chỉ tăng. */
  function applyDelivered({ conversation_id: conversationId, user_id: userId, last_delivered_message_id: deliveredId }) {
    const conversation = conversations.value[conversationId]
    if (!conversation || !deliveredId || userId === myId.value) return
    conversation.peer_last_delivered_message_id = Math.max(conversation.peer_last_delivered_message_id || 0, deliveredId)
  }

  async function markRead(conversationId) {
    const conversation = conversations.value[conversationId]
    const lastId = conversation?.last_message?.id
    const alreadyRead = (conversation?.my_last_read_message_id || 0) >= lastId && !conversation?.unread_count
    if (!conversation || !lastId || alreadyRead) return
    try {
      applyRead(await chatApiService.markRead(conversationId))
    } catch {
      // Không chặn người dùng nếu chưa đánh dấu được; lần mở sau sẽ thử lại.
    }
  }

  // ── Gửi tin (optimistic) ───────────────────────────────────────────────────
  function createPending(conversationId, fields) {
    const item = reactive({
      localId: createClientMessageId(),
      client_message_id: createClientMessageId(),
      conversation_id: conversationId,
      sender_id: myId.value,
      created_at: new Date().toISOString(),
      is_recalled: false,
      attachments: [],
      reply_to: null,
      status: 'sending',
      progress: 0,
      error: '',
      pending: true,
      ...fields,
    })
    pendingOf(conversationId).push(item)
    return item
  }

  function releasePending(item) {
    for (const attachment of item.attachments || []) {
      if (attachment.localUrl) URL.revokeObjectURL(attachment.localUrl)
    }
  }

  /** Tin văn bản: ưu tiên WebSocket; lỗi đường truyền → gửi lại qua REST với CÙNG client_message_id
   *  (server chống trùng nên không bao giờ thành hai tin). Server từ chối → báo lỗi ngay. */
  async function sendTextVia(item) {
    const payload = {
      content: item.content,
      clientMessageId: item.client_message_id,
      replyToMessageId: item.reply_to?.id,
    }
    if (transport?.isOpen) {
      try {
        const ack = await transport.request('message.send', {
          conversation_id: item.conversation_id,
          content: payload.content,
          client_message_id: payload.clientMessageId,
          ...(payload.replyToMessageId ? { reply_to_message_id: payload.replyToMessageId } : {}),
        })
        return ack.data.message
      } catch (error) {
        if (!error.transport) throw error
      }
    }
    return chatApiService.sendMessage(item.conversation_id, payload)
  }

  async function deliver(item) {
    item.status = 'sending'
    item.error = ''
    item.progress = 0
    try {
      const message = item.upload
        ? await chatApiService.sendAttachment(item.conversation_id, {
          file: item.upload.file,
          fileName: item.upload.fileName,
          caption: item.content,
          clientMessageId: item.client_message_id,
          replyToMessageId: item.reply_to?.id,
          onProgress: (value) => { item.progress = value },
        })
        : await sendTextVia(item)
      receiveMessage(message)
      return message
    } catch (error) {
      item.status = 'failed'
      item.error = error.message || 'Không gửi được tin nhắn.'
      return null
    }
  }

  function sendText(conversationId, content, replyTo = null) {
    const text = content.trim()
    if (!text) return null
    const item = createPending(conversationId, { message_type: 'text', content: text, reply_to: replyTo })
    return deliver(item)
  }

  function sendAttachment(conversationId, file, { caption = '', replyTo = null, fileName } = {}) {
    const name = fileName || file.name
    const fileType = attachmentTypeOf(name)
    const localUrl = fileType === 'image' || fileType === 'audio' ? URL.createObjectURL(file) : null
    const item = createPending(conversationId, {
      message_type: fileType || 'file',
      content: caption.trim() || null,
      reply_to: replyTo,
      upload: markRaw({ file, fileName: name }),
      attachments: [{ id: null, file_name: name, file_type: fileType, mime_type: file.type, file_size: file.size, url: localUrl, localUrl }],
    })
    return deliver(item)
  }

  /** Gửi lại tin lỗi với CÙNG client_message_id → server không tạo bản sao. */
  function retry(conversationId, localId) {
    const item = pending[conversationId]?.find((entry) => entry.localId === localId)
    return item ? deliver(item) : null
  }

  function discardPending(conversationId, localId) {
    const queue = pending[conversationId]
    const index = queue?.findIndex((entry) => entry.localId === localId) ?? -1
    if (index >= 0) {
      releasePending(queue[index])
      queue.splice(index, 1)
    }
  }

  async function recallMessage(messageId) {
    applyRecall(await chatApiService.recallMessage(messageId))
  }

  async function hideMessage(messageId) {
    applyHidden(await chatApiService.hideMessage(messageId))
  }

  async function attachmentUrl(attachmentId, download = false) {
    return (await chatApiService.getAttachmentUrl(attachmentId, { download })).url
  }

  // ── Realtime ───────────────────────────────────────────────────────────────
  // Kênh WebSocket (chatSocket) do chatRealtime gắn vào; null → chỉ dùng REST.
  let transport = null
  function setTransport(socket) {
    transport = socket
  }

  function setPresence(userId, online) {
    presence[userId] = online
  }

  /** Danh sách online đầy đủ nhận khi (tái) kết nối — thay thế trạng thái cũ có thể đã lỗi thời. */
  function replacePresence(onlineUserIds) {
    for (const key of Object.keys(presence)) delete presence[key]
    for (const userId of onlineUserIds) presence[userId] = true
  }

  function setTyping(conversationId, userId, isTyping) {
    const users = new Set(typing[conversationId] || [])
    if (isTyping) users.add(userId)
    else users.delete(userId)
    typing[conversationId] = [...users]
  }

  function $reset() {
    for (const queue of Object.values(pending)) queue.forEach(releasePending)
    conversations.value = {}
    Object.assign(listState, { loading: false, loaded: false, error: '' })
    for (const key of Object.keys(threads)) delete threads[key]
    for (const key of Object.keys(pending)) delete pending[key]
    for (const key of Object.keys(presence)) delete presence[key]
    for (const key of Object.keys(typing)) delete typing[key]
    activeConversationId.value = null
    unreadTotal.value = 0
  }

  return {
    conversations,
    listState,
    threads,
    pending,
    activeConversationId,
    unreadTotal,
    presence,
    typing,
    myId,
    sortedConversations,
    activeConversation,
    thread,
    messagesOf,
    isOnline,
    typingUsers,
    isReadByPeer,
    isDeliveredToPeer,
    upsertConversation,
    loadConversations,
    refreshConversation,
    fetchUnreadTotal,
    startConversation,
    openConversation,
    closeConversation,
    setConversationActive,
    loadLatest,
    loadOlder,
    syncMissed,
    receiveMessage,
    applyRecall,
    applyHidden,
    applyRead,
    applyDelivered,
    markRead,
    sendText,
    sendAttachment,
    retry,
    discardPending,
    recallMessage,
    hideMessage,
    attachmentUrl,
    setTransport,
    replacePresence,
    setPresence,
    setTyping,
    $reset,
  }
})
