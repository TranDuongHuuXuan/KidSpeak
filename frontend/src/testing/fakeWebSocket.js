/** WebSocket giả dùng cho test: ghi lại frame đã gửi và cho phép mô phỏng server. */
export class FakeWebSocket {
  static instances = []

  constructor(url) {
    this.url = url
    this.sent = []
    this.closed = false
    FakeWebSocket.instances.push(this)
  }

  static reset() {
    FakeWebSocket.instances = []
  }

  static latest() {
    return FakeWebSocket.instances.at(-1)
  }

  send(raw) {
    this.sent.push(JSON.parse(raw))
  }

  close(code = 1000, reason = '') {
    this.closed = true
    this.closeArgs = { code, reason }
  }

  // ── Mô phỏng phía server ────────────────────────────────────────────────
  serverOpen() {
    this.onopen?.()
  }

  serverSend(payload) {
    this.onmessage?.({ data: JSON.stringify(payload) })
  }

  serverConnected(data = {}) {
    this.serverOpen()
    this.serverSend({ event: 'connected', data: { online_user_ids: [], heartbeat_interval: 25, ...data } })
  }

  serverClose(code = 1006, reason = '') {
    this.closed = true
    this.onclose?.({ code, reason })
  }

  lastSent() {
    return this.sent.at(-1)
  }
}
