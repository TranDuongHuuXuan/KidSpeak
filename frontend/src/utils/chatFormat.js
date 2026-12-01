export const ROLE_LABELS = Object.freeze({
  ADMIN: 'Quản trị viên',
  EXPERT: 'Chuyên gia',
  STUDENT: 'Học sinh',
})

export const RECALL_WINDOW_MS = 60 * 60 * 1000

export const ACCEPTED_ATTACHMENTS = Object.freeze({
  image: { accept: '.jpg,.jpeg,.png,.webp', maxBytes: 5 * 1024 * 1024 },
  audio: { accept: '.mp3,.wav,.m4a,.ogg,.webm', maxBytes: 25 * 1024 * 1024 },
  file: { accept: '.pdf,.docx', maxBytes: 10 * 1024 * 1024 },
})

const EXTENSION_TYPES = {
  jpg: 'image', jpeg: 'image', png: 'image', webp: 'image',
  mp3: 'audio', wav: 'audio', m4a: 'audio', ogg: 'audio', webm: 'audio',
  pdf: 'file', docx: 'file',
}

export function roleLabel(role) {
  return ROLE_LABELS[role] || 'Người dùng'
}

export function initials(name = '') {
  return name.trim().split(/\s+/).slice(-2).map((part) => part[0] || '').join('').toLocaleUpperCase('vi') || '?'
}

export function attachmentTypeOf(fileName = '') {
  const extension = fileName.split('.').pop()?.toLowerCase() || ''
  return EXTENSION_TYPES[extension] || null
}

/** Kiểm tra sơ bộ phía client (server vẫn kiểm tra lại toàn bộ). Trả chuỗi lỗi hoặc ''. */
export function validateAttachmentFile(file) {
  const type = attachmentTypeOf(file?.name)
  if (!type) return 'Chỉ gửi được ảnh (JPG, PNG, WEBP), âm thanh (MP3, WAV, M4A, OGG, WEBM) hoặc tài liệu (PDF, DOCX).'
  if (!file.size) return 'File không được để trống.'
  const { maxBytes } = ACCEPTED_ATTACHMENTS[type]
  if (file.size > maxBytes) return `File vượt quá ${Math.round(maxBytes / 1024 / 1024)} MB.`
  return ''
}

export function formatFileSize(bytes = 0) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function toDate(value) {
  const date = value instanceof Date ? value : new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatClock(value) {
  const date = toDate(value)
  return date ? date.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }) : ''
}

/** Thời gian rút gọn cho danh sách hội thoại. */
export function formatListTime(value, now = new Date()) {
  const date = toDate(value)
  if (!date) return ''
  if (date.toDateString() === now.toDateString()) return formatClock(date)
  const yesterday = new Date(now)
  yesterday.setDate(now.getDate() - 1)
  if (date.toDateString() === yesterday.toDateString()) return 'Hôm qua'
  return date.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' })
}

export function dayLabel(value, now = new Date()) {
  const date = toDate(value)
  if (!date) return ''
  if (date.toDateString() === now.toDateString()) return 'Hôm nay'
  const yesterday = new Date(now)
  yesterday.setDate(now.getDate() - 1)
  if (date.toDateString() === yesterday.toDateString()) return 'Hôm qua'
  return date.toLocaleDateString('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' })
}

/** Nhóm tin theo ngày (giờ địa phương) để hiển thị vạch ngày. */
export function groupByDay(messages) {
  const groups = []
  for (const message of messages) {
    const date = toDate(message.created_at)
    const key = date ? date.toDateString() : 'unknown'
    let group = groups.at(-1)
    if (!group || group.key !== key) {
      group = { key, label: dayLabel(date), messages: [] }
      groups.push(group)
    }
    group.messages.push(message)
  }
  return groups
}

export function previewText(message, myId) {
  if (!message) return 'Chưa có tin nhắn'
  const prefix = message.sender_id === myId ? 'Bạn: ' : ''
  if (message.is_recalled) return `${prefix}Tin nhắn đã được thu hồi`
  if (message.content) return `${prefix}${message.content}`
  const labels = { image: '[Hình ảnh]', audio: '[Tin nhắn thoại]', file: '[Tài liệu]' }
  return `${prefix}${labels[message.message_type] || 'Tin nhắn'}`
}

export function canRecall(message, myId, now = Date.now()) {
  if (!message || message.sender_id !== myId || message.is_recalled || !message.id) return false
  const created = toDate(message.created_at)
  return Boolean(created) && now - created.getTime() < RECALL_WINDOW_MS
}

export function createClientMessageId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  return `c-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
}
