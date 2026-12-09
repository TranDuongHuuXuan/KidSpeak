import { authStore } from '../stores/authStore'
import { toast } from '../composable/useToast'
import { chatSocket as defaultSocket } from './chatSocketClient'
import { previewText } from '../utils/chatFormat'

const TYPING_EXPIRE_MS = 8000

/**
 * Nối WebSocket với chat store: mỗi event server → một thao tác apply* idempotent của store.
 * Chỉ gắn listener MỘT lần; connect()/disconnect() được gọi theo vòng đời đăng nhập.
 */
export function createChatRealtime({ socket = defaultSocket, notify = toast, win = globalThis.window } = {}) {
  let store = null
  let bound = false
  const typingTimers = new Map()

  function clearTypingTimer(key) {
    clearTimeout(typingTimers.get(key))
    typingTimers.delete(key)
  }

  function setTyping(conversationId, userId, isTyping) {
    const key = `${conversationId}:${userId}`
    clearTypingTimer(key)
    store.setTyping(conversationId, userId, isTyping)
    // Phòng khi mất event typing.stop: tự tắt sau một khoảng.
    if (isTyping) typingTimers.set(key, setTimeout(() => store.setTyping(conversationId, userId, false), TYPING_EXPIRE_MS))
  }

  function onChatPage() {
    return /\/messages\/?$/.test(win?.location?.pathname || '')
  }

  function notifyIncoming(message) {
    if (message.sender_id === store.myId || onChatPage() || win?.document?.visibilityState !== 'visible') return
    const name = store.conversations[message.conversation_id]?.peer?.full_name
    notify.info(name ? `Tin nhắn mới từ ${name}` : 'Bạn có tin nhắn mới', previewText(message, store.myId))
  }

  /** Đồng bộ sau khi kết nối lại. Thứ tự quan trọng: tải bù tin TRƯỚC, rồi lấy số chưa đọc
   *  chuẩn từ server SAU để ghi đè (tránh cộng dồn hai lần các tin vừa tải bù). */
  async function resync() {
    const activeId = store.activeConversationId
    for (const [conversationId, thread] of Object.entries(store.threads)) {
      if (!thread.loaded) continue
      if (Number(conversationId) === activeId) {
        await store.syncMissed(activeId).catch(() => {})
      } else {
        thread.loaded = false // tải lại khi người dùng mở hội thoại
      }
    }
    if (store.listState.loaded) await store.loadConversations()
    else if (activeId) await store.refreshConversation(activeId).catch(() => {})
    await store.fetchUnreadTotal()
  }

  function handleAuthFailed({ code }) {
    stop()
    if (code === 4403) {
      // Giống luồng ACCOUNT_DISABLED của axios: đăng xuất và báo cho người dùng.
      authStore.clear()
      win?.dispatchEvent(new Event('kidspeak:auth-expired'))
      win?.dispatchEvent(new CustomEvent('kidspeak:account-disabled', {
        detail: { message: 'Tài khoản của quý khách đã bị khóa. Vui lòng liên hệ bộ phận hỗ trợ để được giải quyết.' },
      }))
    } else if (authStore.hasSession) {
      authStore.clear()
      win?.dispatchEvent(new Event('kidspeak:auth-expired'))
    }
  }

  function bind() {
    if (bound) return
    bound = true
    socket.on('connected', (data) => {
      store.replacePresence(data.online_user_ids || [])
      if (data.reconnected) void resync()
    })
    socket.on('message.new', ({ data }) => {
      const message = data.message
      setTyping(message.conversation_id, message.sender_id, false)
      store.receiveMessage(message)
      notifyIncoming(message)
    })
    socket.on('message.recalled', ({ data }) => store.applyRecall(data.message))
    socket.on('message.deleted', ({ data }) => store.applyHidden(data))
    socket.on('conversation.read', ({ data }) => store.applyRead(data))
    socket.on('conversation.delivered', ({ data }) => store.applyDelivered(data))
    socket.on('conversation.created', ({ data }) => store.upsertConversation(data.conversation))
    socket.on('conversation.updated', ({ data }) => store.upsertConversation(data.conversation))
    socket.on('typing.start', ({ conversation_id: conversationId, data }) => setTyping(conversationId, data.user_id, true))
    socket.on('typing.stop', ({ conversation_id: conversationId, data }) => setTyping(conversationId, data.user_id, false))
    socket.on('user.online', ({ data }) => store.setPresence(data.user_id, true))
    socket.on('user.offline', ({ data }) => store.setPresence(data.user_id, false))
    socket.on('auth-failed', handleAuthFailed)
    // Tin nhắn bị tắt / bảo trì: dừng kết nối; router tự làm mới trạng thái hệ thống.
    socket.on('unavailable', () => {
      stop()
      win?.dispatchEvent(new CustomEvent('kidspeak:system-blocked', { detail: { code: 'CHAT_UNAVAILABLE' } }))
    })

    win?.addEventListener('online', () => socket.reconnectNow())
    win?.document?.addEventListener('visibilitychange', () => {
      if (win.document.visibilityState === 'visible') socket.reconnectNow()
    })
    win?.addEventListener('kidspeak:auth-cleared', () => stop())
  }

  function start(chatStore) {
    store = chatStore
    bind()
    store.setTransport(socket)
    socket.connect()
    void store.fetchUnreadTotal()
  }

  function stop() {
    socket.disconnect()
    for (const key of typingTimers.keys()) clearTypingTimer(key)
    store?.$reset()
  }

  function sendTyping(conversationId, isTyping) {
    socket.send(isTyping ? 'typing.start' : 'typing.stop', { conversation_id: conversationId })
  }

  return { start, stop, sendTyping, resync, socket }
}

export const chatRealtime = createChatRealtime()
