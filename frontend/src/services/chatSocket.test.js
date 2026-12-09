import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ChatSocket } from './chatSocket'
import { FakeWebSocket } from '../testing/fakeWebSocket'
import { resolveChatSocketUrl } from '../config/apiUrl'

function createSocket(token = 'jwt-token') {
  return new ChatSocket({
    url: 'ws://api.test/api/ws/chat',
    getToken: () => token,
    WebSocketImpl: FakeWebSocket,
    random: () => 1, // jitter tối đa → độ trễ xác định
  })
}

describe('ChatSocket', () => {
  let socket

  beforeEach(() => {
    vi.useFakeTimers()
    FakeWebSocket.reset()
    socket = createSocket()
  })

  afterEach(() => {
    socket.disconnect()
    vi.useRealTimers()
  })

  it('xác thực bằng frame đầu tiên, token không nằm trên URL', () => {
    socket.connect()
    const ws = FakeWebSocket.latest()
    expect(ws.url).toBe('ws://api.test/api/ws/chat')
    expect(ws.url).not.toContain('jwt-token')
    ws.serverOpen()
    expect(ws.sent[0]).toEqual({ event: 'auth', data: { token: 'jwt-token' } })
    expect(socket.status.value).toBe('connecting')
    ws.serverSend({ event: 'connected', data: { online_user_ids: [2], heartbeat_interval: 25 } })
    expect(socket.status.value).toBe('open')
  })

  it('gọi connect nhiều lần vẫn chỉ có một kết nối', () => {
    socket.connect()
    socket.connect()
    FakeWebSocket.latest().serverConnected()
    socket.connect()
    expect(FakeWebSocket.instances).toHaveLength(1)
  })

  it('tự kết nối lại với exponential backoff, reset sau khi thành công', () => {
    const connected = vi.fn()
    socket.on('connected', connected)
    socket.connect()
    FakeWebSocket.latest().serverConnected()
    expect(connected).toHaveBeenLastCalledWith(expect.objectContaining({ reconnected: false }))

    FakeWebSocket.latest().serverClose(1006)
    expect(socket.status.value).toBe('reconnecting')
    vi.advanceTimersByTime(999)
    expect(FakeWebSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(FakeWebSocket.instances).toHaveLength(2) // sau 1s

    FakeWebSocket.latest().serverClose(1006) // thất bại tiếp → 2s
    vi.advanceTimersByTime(1999)
    expect(FakeWebSocket.instances).toHaveLength(2)
    vi.advanceTimersByTime(1)
    expect(FakeWebSocket.instances).toHaveLength(3)

    FakeWebSocket.latest().serverConnected()
    expect(connected).toHaveBeenLastCalledWith(expect.objectContaining({ reconnected: true }))
    FakeWebSocket.latest().serverClose(1006) // đã reset → lại 1s
    vi.advanceTimersByTime(1000)
    expect(FakeWebSocket.instances).toHaveLength(4)
  })

  it('độ trễ tối đa 30 giây', () => {
    socket.attempt = 20
    expect(socket.nextDelay()).toBe(30000)
  })

  it('phiên không hợp lệ (4401/4403) → KHÔNG kết nối lại, báo auth-failed', () => {
    for (const code of [4401, 4403]) {
      FakeWebSocket.reset()
      const failed = vi.fn()
      const s = createSocket()
      s.on('auth-failed', failed)
      s.connect()
      FakeWebSocket.latest().serverOpen()
      FakeWebSocket.latest().serverClose(code, 'invalid_token')
      vi.advanceTimersByTime(60000)
      expect(FakeWebSocket.instances).toHaveLength(1)
      expect(failed).toHaveBeenCalledWith({ code, reason: 'invalid_token' })
      expect(s.status.value).toBe('closed')
    }
  })

  it('Tin nhắn bị Admin tắt / bảo trì (4503) → dừng, KHÔNG đăng xuất, KHÔNG kết nối lại', () => {
    const failed = vi.fn()
    const unavailable = vi.fn()
    const s = createSocket()
    s.on('auth-failed', failed)
    s.on('unavailable', unavailable)
    s.connect()
    FakeWebSocket.latest().serverOpen()
    FakeWebSocket.latest().serverClose(4503, 'chat_unavailable')
    vi.advanceTimersByTime(60000)
    expect(FakeWebSocket.instances).toHaveLength(1)
    expect(unavailable).toHaveBeenCalledWith({ code: 4503, reason: 'chat_unavailable' })
    expect(failed).not.toHaveBeenCalled()
    expect(s.status.value).toBe('closed')
  })

  it('bị giới hạn kết nối (4429) → đợi lâu hơn mới thử lại', () => {
    socket.connect()
    FakeWebSocket.latest().serverClose(4429)
    vi.advanceTimersByTime(29999)
    expect(FakeWebSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(FakeWebSocket.instances).toHaveLength(2)
  })

  it('không có token → không mở kết nối', () => {
    const s = createSocket(null)
    const failed = vi.fn()
    s.on('auth-failed', failed)
    s.connect()
    expect(FakeWebSocket.instances).toHaveLength(0)
    expect(failed).toHaveBeenCalled()
  })

  it('đăng xuất: đóng socket, không kết nối lại, hủy yêu cầu đang chờ', async () => {
    socket.connect()
    const ws = FakeWebSocket.latest()
    ws.serverConnected()
    const waiting = socket.request('message.send', { content: 'x' })
    socket.disconnect()
    await expect(waiting).rejects.toMatchObject({ transport: true })
    expect(ws.closed).toBe(true)
    vi.advanceTimersByTime(60000)
    expect(FakeWebSocket.instances).toHaveLength(1)
    expect(socket.status.value).toBe('idle')
  })

  it('request/ack theo request_id, lỗi server không phải lỗi đường truyền', async () => {
    socket.connect()
    const ws = FakeWebSocket.latest()
    ws.serverConnected()
    const ok = socket.request('message.send', { content: 'Chào' })
    const sent = ws.lastSent()
    expect(sent).toMatchObject({ event: 'message.send', data: { content: 'Chào' } })
    ws.serverSend({ event: 'message.ack', request_id: sent.request_id, data: { message: { id: 9 } } })
    await expect(ok).resolves.toMatchObject({ data: { message: { id: 9 } } })

    const denied = socket.request('message.send', { content: 'x' })
    ws.serverSend({
      event: 'error',
      request_id: ws.lastSent().request_id,
      data: { code: 'RATE_LIMITED', message: 'Bạn thao tác quá nhanh.', retry_after: 2.5 },
    })
    await expect(denied).rejects.toMatchObject({ code: 'RATE_LIMITED', retryAfter: 2.5, transport: false })
  })

  it('request hết thời gian chờ hoặc chưa kết nối → lỗi đường truyền', async () => {
    await expect(socket.request('message.send')).rejects.toMatchObject({ transport: true })
    socket.connect()
    FakeWebSocket.latest().serverConnected()
    const slow = socket.request('message.send', {})
    vi.advanceTimersByTime(10000)
    await expect(slow).rejects.toMatchObject({ transport: true })
  })

  it('mất kết nối giữa chừng → yêu cầu đang chờ bị hủy để gửi lại qua REST', async () => {
    socket.connect()
    FakeWebSocket.latest().serverConnected()
    const waiting = socket.request('message.send', {})
    FakeWebSocket.latest().serverClose(1006)
    await expect(waiting).rejects.toMatchObject({ transport: true })
  })

  it('gửi ping định kỳ theo heartbeat_interval của server', () => {
    socket.connect()
    const ws = FakeWebSocket.latest()
    ws.serverConnected({ heartbeat_interval: 25 })
    vi.advanceTimersByTime(25000)
    expect(ws.lastSent()).toEqual({ event: 'ping' })
  })

  it('phát event cho listener và cho phép hủy đăng ký', () => {
    const handler = vi.fn()
    const off = socket.on('message.new', handler)
    socket.connect()
    const ws = FakeWebSocket.latest()
    ws.serverConnected()
    ws.serverSend({ event: 'message.new', data: { message: { id: 1 } } })
    off()
    ws.serverSend({ event: 'message.new', data: { message: { id: 2 } } })
    expect(handler).toHaveBeenCalledTimes(1)
  })
})

describe('resolveChatSocketUrl', () => {
  it('suy ra URL WebSocket từ địa chỉ API', () => {
    const location = { href: 'https://kidspeak.vn/student/messages' }
    expect(resolveChatSocketUrl('http://localhost:8000/api', location)).toBe('ws://localhost:8000/api/ws/chat')
    expect(resolveChatSocketUrl('https://api.kidspeak.vn/api/', location)).toBe('wss://api.kidspeak.vn/api/ws/chat')
    expect(resolveChatSocketUrl('/api', location)).toBe('wss://kidspeak.vn/api/ws/chat')
  })
})
