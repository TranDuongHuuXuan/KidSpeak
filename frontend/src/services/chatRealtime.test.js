import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('../stores/authStore', async () => {
  const { reactive } = await import('vue')
  const authStore = reactive({ user: { id: 1 }, hasSession: true, clear: vi.fn() })
  return { authStore }
})
vi.mock('./chatApiService', () => ({
  chatApiService: {
    listConversations: vi.fn(),
    getUnreadCount: vi.fn(),
    getConversation: vi.fn(),
    listMessages: vi.fn(),
    sendMessage: vi.fn(),
    markRead: vi.fn(),
  },
}))
vi.mock('./chatSocketClient', () => ({ chatSocket: null }))

const { chatApiService: api } = await import('./chatApiService')
const { authStore } = await import('../stores/authStore')
const { useChatStore } = await import('../stores/chatStore')
const { createChatRealtime } = await import('./chatRealtime')
const { ChatSocket } = await import('./chatSocket')
const { FakeWebSocket } = await import('../testing/fakeWebSocket')

const peer = { id: 2, full_name: 'Cô Lan', role: 'EXPERT', avatar: null }
const conversation = (overrides = {}) => ({
  id: 10,
  is_active: true,
  peer,
  created_at: '2026-12-01T01:00:00.000Z',
  last_message_at: '2026-12-01T01:00:00.000Z',
  last_message: { id: 100, sender_id: 2 },
  unread_count: 0,
  my_last_read_message_id: 100,
  ...overrides,
})
const message = (id, overrides = {}) => ({
  id,
  conversation_id: 10,
  sender_id: 2,
  message_type: 'text',
  content: `tin ${id}`,
  attachments: [],
  is_recalled: false,
  created_at: '2026-12-01T02:00:00.000Z',
  ...overrides,
})

function fakeWindow(pathname = '/student/dashboard') {
  const target = new EventTarget()
  target.location = { pathname }
  target.document = Object.assign(new EventTarget(), { visibilityState: 'visible' })
  return target
}

describe('chatRealtime', () => {
  let store
  let socket
  let realtime
  let win
  let notify

  beforeEach(() => {
    vi.useFakeTimers()
    vi.clearAllMocks()
    FakeWebSocket.reset()
    setActivePinia(createPinia())
    store = useChatStore()
    api.getUnreadCount.mockResolvedValue(0)
    socket = new ChatSocket({ url: 'ws://test/ws', getToken: () => 'jwt', WebSocketImpl: FakeWebSocket, random: () => 1 })
    win = fakeWindow()
    notify = { info: vi.fn() }
    realtime = createChatRealtime({ socket, notify, win })
    realtime.start(store)
  })

  afterEach(() => {
    socket.disconnect()
    vi.useRealTimers()
  })

  function server() {
    return FakeWebSocket.latest()
  }

  it('áp dụng các event realtime vào store', () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true, items: [message(100)] })
    server().serverConnected({ online_user_ids: [2] })
    expect(store.isOnline(2)).toBe(true)

    server().serverSend({ event: 'typing.start', conversation_id: 10, data: { user_id: 2 } })
    expect(store.typingUsers(10)).toEqual([2])
    server().serverSend({ event: 'message.new', conversation_id: 10, data: { message: message(101) } })
    expect(store.typingUsers(10)).toEqual([]) // có tin mới → hết "đang soạn"
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([100, 101])
    expect(store.conversations[10].unread_count).toBe(1)

    server().serverSend({ event: 'conversation.delivered', conversation_id: 10, data: { conversation_id: 10, user_id: 2, last_delivered_message_id: 101 } })
    expect(store.conversations[10].peer_last_delivered_message_id).toBe(101)
    server().serverSend({ event: 'conversation.read', conversation_id: 10, data: { conversation_id: 10, user_id: 2, last_read_message_id: 101 } })
    expect(store.conversations[10].peer_last_read_message_id).toBe(101)
    server().serverSend({ event: 'message.recalled', data: { message: message(101, { is_recalled: true, content: null }) } })
    expect(store.messagesOf(10)[1].is_recalled).toBe(true)
    server().serverSend({ event: 'message.deleted', data: { conversation_id: 10, message_id: 100 } })
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([101])
    server().serverSend({ event: 'user.offline', data: { user_id: 2 } })
    expect(store.isOnline(2)).toBe(false)
    server().serverSend({ event: 'conversation.updated', data: { conversation: conversation({ is_active: false }) } })
    expect(store.conversations[10].is_active).toBe(false)
  })

  it('typing tự tắt nếu mất event typing.stop', () => {
    server().serverConnected()
    server().serverSend({ event: 'typing.start', conversation_id: 10, data: { user_id: 2 } })
    vi.advanceTimersByTime(8000)
    expect(store.typingUsers(10)).toEqual([])
  })

  it('thông báo tin mới khi không ở trang tin nhắn', () => {
    store.upsertConversation(conversation())
    server().serverConnected()
    server().serverSend({ event: 'message.new', data: { message: message(102, { content: 'Con nhớ luyện bài nhé' }) } })
    expect(notify.info).toHaveBeenCalledWith('Tin nhắn mới từ Cô Lan', 'Con nhớ luyện bài nhé')
    win.location.pathname = '/student/messages'
    server().serverSend({ event: 'message.new', data: { message: message(103) } })
    expect(notify.info).toHaveBeenCalledTimes(1)
  })

  it('gửi tin qua WebSocket khi đang kết nối (không gọi REST)', async () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true })
    server().serverConnected()
    const sending = store.sendText(10, 'Chào cô')
    const frame = server().lastSent()
    expect(frame).toMatchObject({ event: 'message.send', data: { conversation_id: 10, content: 'Chào cô' } })
    server().serverSend({
      event: 'message.ack',
      request_id: frame.request_id,
      data: { message: message(104, { sender_id: 1, client_message_id: frame.data.client_message_id }) },
    })
    await sending
    expect(api.sendMessage).not.toHaveBeenCalled()
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([104])
  })

  it('mất kết nối khi đang gửi → gửi lại qua REST với cùng client_message_id', async () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true })
    server().serverConnected()
    const sending = store.sendText(10, 'Không mất tin')
    const clientId = server().lastSent().data.client_message_id
    api.sendMessage.mockResolvedValue(message(105, { sender_id: 1, client_message_id: clientId }))
    server().serverClose(1006)
    await sending
    expect(api.sendMessage).toHaveBeenCalledWith(10, expect.objectContaining({ clientMessageId: clientId }))
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([105])
  })

  it('server từ chối qua WebSocket → báo lỗi, không gửi lại qua REST', async () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true })
    server().serverConnected()
    const sending = store.sendText(10, 'Spam')
    server().serverSend({
      event: 'error',
      request_id: server().lastSent().request_id,
      data: { code: 'RATE_LIMITED', message: 'Bạn thao tác quá nhanh.' },
    })
    await sending
    expect(api.sendMessage).not.toHaveBeenCalled()
    expect(store.messagesOf(10)[0]).toMatchObject({ status: 'failed', error: 'Bạn thao tác quá nhanh.' })
  })

  it('kết nối lại → tải bù tin bị lỡ của hội thoại đang mở', async () => {
    store.upsertConversation(conversation())
    store.activeConversationId = 10
    Object.assign(store.thread(10), { loaded: true, items: [message(100)] })
    Object.assign(store.thread(11), { loaded: true, items: [] })
    server().serverConnected()
    server().serverClose(1006)
    vi.advanceTimersByTime(1000)
    api.listMessages.mockResolvedValue({ items: [message(106), message(107)], has_more: false })
    api.getUnreadCount.mockResolvedValue(2)
    server().serverConnected()
    await vi.runOnlyPendingTimersAsync()
    expect(api.listMessages).toHaveBeenCalledWith(10, { afterId: 100, limit: 100 })
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([100, 106, 107])
    expect(store.thread(11).loaded).toBe(false) // hội thoại khác tải lại khi mở
    expect(store.unreadTotal).toBe(2)
  })

  it('đăng xuất → ngắt kết nối và xóa dữ liệu chat', () => {
    store.upsertConversation(conversation())
    server().serverConnected()
    win.dispatchEvent(new Event('kidspeak:auth-cleared'))
    expect(server().closed).toBe(true)
    expect(socket.status.value).toBe('idle')
    expect(store.sortedConversations).toEqual([])
  })

  it('tài khoản bị khóa (4403) → đăng xuất và báo cho người dùng', () => {
    const disabled = vi.fn()
    win.addEventListener('kidspeak:account-disabled', disabled)
    server().serverConnected()
    server().serverClose(4403, 'account_disabled')
    expect(authStore.clear).toHaveBeenCalled()
    expect(disabled).toHaveBeenCalled()
  })

  it('mạng trở lại → thử kết nối ngay, không đợi hết backoff', () => {
    server().serverConnected()
    server().serverClose(1006)
    expect(FakeWebSocket.instances).toHaveLength(1)
    win.dispatchEvent(new Event('online'))
    expect(FakeWebSocket.instances).toHaveLength(2)
  })
})
