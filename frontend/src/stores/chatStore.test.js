import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

// authStore thật có user reactive → mock cũng phải reactive để computed myId cập nhật.
vi.mock('./authStore', async () => {
  const { reactive } = await import('vue')
  return { authStore: reactive({ user: { id: 1 } }) }
})
vi.mock('../services/chatApiService', () => ({
  chatApiService: {
    listConversations: vi.fn(),
    getUnreadCount: vi.fn(),
    getConversation: vi.fn(),
    openConversation: vi.fn(),
    listMessages: vi.fn(),
    sendMessage: vi.fn(),
    sendAttachment: vi.fn(),
    markRead: vi.fn(),
    recallMessage: vi.fn(),
    hideMessage: vi.fn(),
    setConversationActive: vi.fn(),
    getAttachmentUrl: vi.fn(),
  },
}))

const { chatApiService: api } = await import('../services/chatApiService')
const { useChatStore } = await import('./chatStore')
const { authStore } = await import('./authStore')

const peer = { id: 2, full_name: 'Cô Lan', role: 'EXPERT', avatar: null, is_active: true }

function conversation(overrides = {}) {
  return {
    id: 10,
    conversation_type: 'EXPERT_STUDENT',
    is_active: true,
    created_at: '2026-12-01T01:00:00.000Z',
    last_message_at: '2026-12-01T01:00:00.000Z',
    last_message: { id: 100, sender_id: 2, content: 'Chào con', message_type: 'text', is_recalled: false },
    peer,
    unread_count: 1,
    my_last_read_message_id: 99,
    peer_last_read_message_id: null,
    ...overrides,
  }
}

function message(id, overrides = {}) {
  return {
    id,
    conversation_id: 10,
    sender_id: 2,
    message_type: 'text',
    content: `tin ${id}`,
    attachments: [],
    is_recalled: false,
    created_at: '2026-12-01T01:00:00.000Z',
    ...overrides,
  }
}

describe('chatStore', () => {
  let store

  beforeEach(() => {
    vi.clearAllMocks()
    authStore.user = { id: 1 }
    setActivePinia(createPinia())
    store = useChatStore()
    globalThis.URL.createObjectURL = vi.fn(() => 'blob:preview')
    globalThis.URL.revokeObjectURL = vi.fn()
  })

  it('tải danh sách hội thoại và tổng số tin chưa đọc', async () => {
    api.listConversations.mockResolvedValue({ items: [conversation(), conversation({ id: 11, last_message_at: '2026-12-01T05:00:00.000Z' })] })
    api.getUnreadCount.mockResolvedValue(3)
    await store.loadConversations()
    expect(store.sortedConversations.map((item) => item.id)).toEqual([11, 10])
    expect(store.unreadTotal).toBe(3)
  })

  it('đổi tài khoản trên cùng tab → không giữ dữ liệu của người trước', async () => {
    api.listConversations.mockResolvedValue({ items: [conversation()] })
    api.getUnreadCount.mockResolvedValue(1)
    await store.loadConversations()
    Object.assign(store.thread(10), { loaded: true, items: [message(100)] })

    authStore.user = { id: 5 }
    api.listConversations.mockResolvedValue({ items: [] })
    api.getUnreadCount.mockResolvedValue(0)
    await store.loadConversations()
    expect(store.sortedConversations).toEqual([])
    expect(store.messagesOf(10)).toEqual([])
  })

  it('mở hội thoại: tải tin, quyền gửi và đánh dấu đã đọc', async () => {
    store.upsertConversation(conversation())
    store.unreadTotal = 1
    api.getConversation.mockResolvedValue(conversation({ permission: { can_send: true } }))
    api.listMessages.mockResolvedValue({ items: [message(99), message(100)], has_more: true, next_before_id: 99 })
    api.markRead.mockResolvedValue({ conversation_id: 10, user_id: 1, last_read_message_id: 100 })
    await store.openConversation(10)
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([99, 100])
    expect(store.conversations[10].permission.can_send).toBe(true)
    expect(api.markRead).toHaveBeenCalledWith(10)
    expect(store.conversations[10].unread_count).toBe(0)
    expect(store.unreadTotal).toBe(0)
  })

  it('tải tin cũ hơn và không nhân đôi tin', async () => {
    store.thread(10).items = [message(99), message(100)]
    Object.assign(store.thread(10), { loaded: true, hasMore: true, nextBeforeId: 99 })
    api.listMessages.mockResolvedValue({ items: [message(97), message(98), message(99)], has_more: false, next_before_id: null })
    await store.loadOlder(10)
    expect(api.listMessages).toHaveBeenCalledWith(10, { beforeId: 99, limit: 30 })
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([97, 98, 99, 100])
    expect(store.thread(10).hasMore).toBe(false)
  })

  it('gửi tin optimistic → thay bằng tin của server', async () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true })
    let resolveSend
    api.sendMessage.mockReturnValue(new Promise((resolve) => { resolveSend = resolve }))
    const sending = store.sendText(10, '  Dạ con chào cô  ')
    const pendingItem = store.messagesOf(10)[0]
    expect(pendingItem).toMatchObject({ pending: true, status: 'sending', content: 'Dạ con chào cô', sender_id: 1 })
    const sent = api.sendMessage.mock.calls[0][1]
    expect(sent.clientMessageId).toBe(pendingItem.client_message_id)
    resolveSend(message(101, { sender_id: 1, content: 'Dạ con chào cô', client_message_id: sent.clientMessageId }))
    await sending
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([101])
    expect(store.conversations[10].last_message.id).toBe(101)
    expect(store.unreadTotal).toBe(0) // tin của mình không tính chưa đọc
  })

  it('gửi lỗi → giữ tin, gửi lại dùng CÙNG client_message_id', async () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true })
    api.sendMessage.mockRejectedValueOnce(new Error('Mất kết nối'))
    await store.sendText(10, 'Thử lại nhé')
    const failed = store.messagesOf(10)[0]
    expect(failed).toMatchObject({ status: 'failed', error: 'Mất kết nối' })
    api.sendMessage.mockResolvedValueOnce(message(102, { sender_id: 1, client_message_id: failed.client_message_id }))
    await store.retry(10, failed.localId)
    expect(api.sendMessage.mock.calls[1][1].clientMessageId).toBe(api.sendMessage.mock.calls[0][1].clientMessageId)
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([102])
  })

  it('gửi file: hiển thị xem trước + tiến trình tải lên', async () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true })
    api.sendAttachment.mockImplementation(async (_id, options) => {
      options.onProgress(40)
      expect(store.messagesOf(10)[0].progress).toBe(40)
      return message(103, { sender_id: 1, message_type: 'image', client_message_id: options.clientMessageId })
    })
    const file = new File(['x'], 'anh.png', { type: 'image/png' })
    const sending = store.sendAttachment(10, file, { caption: 'Bài tập' })
    expect(store.messagesOf(10)[0]).toMatchObject({ message_type: 'image', content: 'Bài tập' })
    expect(store.messagesOf(10)[0].attachments[0].url).toBe('blob:preview')
    await sending
    expect(api.sendAttachment.mock.calls[0][1]).toMatchObject({ file, fileName: 'anh.png', caption: 'Bài tập' })
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:preview')
  })

  it('nhận tin mới: tăng chưa đọc, không nhân đôi khi nhận lại', () => {
    store.upsertConversation(conversation({ unread_count: 0, my_last_read_message_id: 100 }))
    Object.assign(store.thread(10), { loaded: true, items: [message(100)] })
    store.receiveMessage(message(104))
    store.receiveMessage(message(104))
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([100, 104])
    expect(store.conversations[10].unread_count).toBe(1)
    expect(store.unreadTotal).toBe(1)
  })

  it('tin cho hội thoại chưa biết → tải thông tin hội thoại', () => {
    api.getConversation.mockResolvedValue(conversation({ id: 12 }))
    store.receiveMessage(message(105, { conversation_id: 12 }))
    expect(api.getConversation).toHaveBeenCalledWith(12)
  })

  it('đã xem: dựa trên watermark của người kia', () => {
    store.upsertConversation(conversation())
    const mine = message(100, { sender_id: 1 })
    expect(store.isReadByPeer(mine)).toBe(false)
    store.applyRead({ conversation_id: 10, user_id: 2, last_read_message_id: 100 })
    expect(store.isReadByPeer(mine)).toBe(true)
  })

  it('đã nhận: watermark chỉ tăng, đã đọc thì cũng là đã nhận', () => {
    store.upsertConversation(conversation())
    const mine = message(100, { sender_id: 1 })
    expect(store.isDeliveredToPeer(mine)).toBe(false)
    store.applyDelivered({ conversation_id: 10, user_id: 2, last_delivered_message_id: 100 })
    expect(store.isDeliveredToPeer(mine)).toBe(true)
    store.applyDelivered({ conversation_id: 10, user_id: 2, last_delivered_message_id: 50 })
    expect(store.conversations[10].peer_last_delivered_message_id).toBe(100)
    store.applyDelivered({ conversation_id: 10, user_id: 1, last_delivered_message_id: 999 }) // của chính mình → bỏ qua
    expect(store.conversations[10].peer_last_delivered_message_id).toBe(100)

    store.upsertConversation(conversation({ id: 11, peer_last_read_message_id: 120 }))
    expect(store.isDeliveredToPeer(message(120, { conversation_id: 11, sender_id: 1 }))).toBe(true)
  })

  it('thu hồi và xóa ở phía tôi', async () => {
    store.upsertConversation(conversation())
    Object.assign(store.thread(10), { loaded: true, items: [message(99), message(100, { sender_id: 1 })] })
    api.recallMessage.mockResolvedValue(message(100, { sender_id: 1, is_recalled: true, content: null }))
    await store.recallMessage(100)
    expect(store.messagesOf(10)[1].is_recalled).toBe(true)
    expect(store.conversations[10].last_message.is_recalled).toBe(true)
    api.hideMessage.mockResolvedValue({ conversation_id: 10, message_id: 99 })
    await store.hideMessage(99)
    expect(store.messagesOf(10).map((item) => item.id)).toEqual([100])
  })
})
