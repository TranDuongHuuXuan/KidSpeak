import { ref } from 'vue'

/** Mã đóng kết nối do backend định nghĩa (app/realtime/events.py). */
export const CLOSE_CODES = Object.freeze({
  UNAUTHORIZED: 4401, // token sai/hết hạn hoặc tài khoản đổi role → cần đăng nhập lại
  FORBIDDEN: 4403, // tài khoản bị khóa hoặc Origin không hợp lệ
  UNAVAILABLE: 4503, // Admin tắt / bảo trì Tin nhắn hoặc bảo trì toàn hệ thống → dừng, KHÔNG đăng xuất
  IDLE_TIMEOUT: 4408,
  RATE_LIMITED: 4429, // gửi dồn dập hoặc mở quá nhiều kết nối
})

const DEFAULTS = {
  baseDelayMs: 1000,
  maxDelayMs: 30000,
  rateLimitedDelayMs: 30000,
  requestTimeoutMs: 10000,
  heartbeatMs: 25000,
}

export class ChatSocketError extends Error {
  constructor(message, { code = null, retryAfter = null, transport = false } = {}) {
    super(message)
    this.name = 'ChatSocketError'
    this.code = code
    this.retryAfter = retryAfter
    // transport=true: lỗi kết nối (có thể gửi lại qua REST); false: server đã từ chối.
    this.transport = transport
  }
}

/**
 * Một kết nối WebSocket duy nhất cho cả ứng dụng:
 * - Xác thực bằng frame đầu tiên {event: "auth"} (token không nằm trên URL).
 * - Tự kết nối lại với exponential backoff + jitter; dừng hẳn khi phiên không còn hợp lệ.
 * - request(): gửi event kèm request_id và đợi phản hồi tương ứng (ack/lỗi) có timeout.
 */
export class ChatSocket {
  constructor({ url, getToken, WebSocketImpl = globalThis.WebSocket, options = {}, random = Math.random } = {}) {
    this.url = url
    this.getToken = getToken
    this.WebSocketImpl = WebSocketImpl
    this.options = { ...DEFAULTS, ...options }
    this.random = random
    this.status = ref('idle') // idle | connecting | open | reconnecting | closed
    this.ws = null
    this.listeners = new Map()
    this.pending = new Map()
    this.attempt = 0
    this.reconnectTimer = null
    this.heartbeatTimer = null
    this.wanted = false
    this.connectedOnce = false
    this.requestSeq = 0
  }

  // ── Sự kiện ────────────────────────────────────────────────────────────────
  on(event, handler) {
    if (!this.listeners.has(event)) this.listeners.set(event, new Set())
    this.listeners.get(event).add(handler)
    return () => this.listeners.get(event)?.delete(handler)
  }

  emit(event, payload) {
    for (const handler of this.listeners.get(event) || []) {
      try {
        handler(payload)
      } catch (error) {
        console.error(`Lỗi xử lý sự kiện chat "${event}".`, error)
      }
    }
  }

  get isOpen() {
    return this.status.value === 'open'
  }

  // ── Vòng đời ───────────────────────────────────────────────────────────────
  /** Gọi nhiều lần vẫn chỉ có MỘT kết nối. */
  connect() {
    this.wanted = true
    if (this.ws || this.reconnectTimer) return
    this.open()
  }

  disconnect() {
    this.wanted = false
    this.connectedOnce = false
    this.attempt = 0
    clearTimeout(this.reconnectTimer)
    this.reconnectTimer = null
    this.stopHeartbeat()
    this.failPending('Đã ngắt kết nối trò chuyện.')
    const socket = this.ws
    this.ws = null
    if (socket) {
      socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null
      try { socket.close(1000, 'logout') } catch { /* đã đóng */ }
    }
    this.status.value = 'idle'
  }

  /** Thử kết nối lại ngay (ví dụ khi mạng trở lại hoặc tab được mở lại). */
  reconnectNow() {
    if (!this.wanted || this.isOpen || this.ws) return
    clearTimeout(this.reconnectTimer)
    this.reconnectTimer = null
    this.open()
  }

  open() {
    this.reconnectTimer = null
    const token = this.getToken?.()
    if (!token) {
      this.wanted = false
      this.status.value = 'closed'
      this.emit('auth-failed', { code: CLOSE_CODES.UNAUTHORIZED, reason: 'missing_token' })
      return
    }
    this.status.value = this.connectedOnce ? 'reconnecting' : 'connecting'
    let socket
    try {
      socket = new this.WebSocketImpl(this.url)
    } catch {
      this.scheduleReconnect()
      return
    }
    this.ws = socket
    socket.onopen = () => {
      socket.send(JSON.stringify({ event: 'auth', data: { token } }))
    }
    socket.onmessage = (event) => this.handleFrame(event.data)
    socket.onerror = () => { /* onclose sẽ xử lý */ }
    socket.onclose = (event) => this.handleClose(socket, event)
  }

  handleFrame(raw) {
    let payload
    try {
      payload = JSON.parse(raw)
    } catch {
      return
    }
    if (!payload || typeof payload.event !== 'string') return

    if (payload.event === 'connected') {
      const reconnected = this.connectedOnce
      this.connectedOnce = true
      this.attempt = 0
      this.status.value = 'open'
      this.startHeartbeat((payload.data?.heartbeat_interval || 0) * 1000 || this.options.heartbeatMs)
      this.emit('connected', { ...payload.data, reconnected })
      return
    }

    const waiter = payload.request_id ? this.pending.get(payload.request_id) : null
    if (waiter) {
      this.pending.delete(payload.request_id)
      clearTimeout(waiter.timer)
      if (payload.event === 'error') {
        waiter.reject(new ChatSocketError(payload.data?.message || 'Yêu cầu bị từ chối.', {
          code: payload.data?.code,
          retryAfter: payload.data?.retry_after ?? null,
        }))
      } else {
        waiter.resolve(payload)
      }
    }
    this.emit(payload.event, payload)
  }

  handleClose(socket, event) {
    if (socket !== this.ws) return
    this.ws = null
    this.stopHeartbeat()
    this.failPending('Mất kết nối trò chuyện.')
    if (!this.wanted) {
      this.status.value = 'idle'
      return
    }
    if (event.code === CLOSE_CODES.UNAVAILABLE) {
      this.wanted = false
      this.status.value = 'closed'
      this.emit('unavailable', { code: event.code, reason: event.reason })
      return
    }
    if (event.code === CLOSE_CODES.UNAUTHORIZED || event.code === CLOSE_CODES.FORBIDDEN) {
      // Phiên không còn hợp lệ → KHÔNG kết nối lại (tránh vòng lặp vô hạn).
      this.wanted = false
      this.status.value = 'closed'
      this.emit('auth-failed', { code: event.code, reason: event.reason })
      return
    }
    this.emit('disconnected', { code: event.code, reason: event.reason })
    this.scheduleReconnect(event.code === CLOSE_CODES.RATE_LIMITED ? this.options.rateLimitedDelayMs : null)
  }

  /** Exponential backoff có jitter: 1s, 2s, 4s… tối đa 30s. */
  nextDelay() {
    const exponential = Math.min(this.options.maxDelayMs, this.options.baseDelayMs * 2 ** this.attempt)
    this.attempt += 1
    return Math.round(exponential / 2 + this.random() * (exponential / 2))
  }

  scheduleReconnect(minimumDelay = null) {
    if (!this.wanted || this.reconnectTimer) return
    this.status.value = 'reconnecting'
    const delay = Math.max(minimumDelay || 0, this.nextDelay())
    this.reconnectTimer = setTimeout(() => this.open(), delay)
  }

  startHeartbeat(interval) {
    this.stopHeartbeat()
    this.heartbeatTimer = setInterval(() => this.sendRaw({ event: 'ping' }), interval)
  }

  stopHeartbeat() {
    clearInterval(this.heartbeatTimer)
    this.heartbeatTimer = null
  }

  failPending(message) {
    for (const [id, waiter] of this.pending) {
      clearTimeout(waiter.timer)
      waiter.reject(new ChatSocketError(message, { transport: true }))
      this.pending.delete(id)
    }
  }

  // ── Gửi ────────────────────────────────────────────────────────────────────
  sendRaw(payload) {
    if (!this.isOpen || !this.ws) return false
    try {
      this.ws.send(JSON.stringify(payload))
      return true
    } catch {
      return false
    }
  }

  /** Gửi không cần phản hồi (typing, …). Bỏ qua khi chưa kết nối. */
  send(event, data = {}) {
    return this.sendRaw({ event, data })
  }

  /** Gửi và đợi phản hồi cùng request_id. Lỗi kết nối → ChatSocketError(transport=true). */
  request(event, data = {}, timeoutMs = this.options.requestTimeoutMs) {
    if (!this.isOpen) {
      return Promise.reject(new ChatSocketError('Chưa kết nối trò chuyện.', { transport: true }))
    }
    this.requestSeq += 1
    const requestId = `r${Date.now().toString(36)}${this.requestSeq}`
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(requestId)
        reject(new ChatSocketError('Máy chủ phản hồi quá chậm.', { transport: true }))
      }, timeoutMs)
      this.pending.set(requestId, { resolve, reject, timer })
      if (!this.sendRaw({ event, data, request_id: requestId })) {
        clearTimeout(timer)
        this.pending.delete(requestId)
        reject(new ChatSocketError('Không gửi được qua kết nối trò chuyện.', { transport: true }))
      }
    })
  }
}
