// Tiện ích hiển thị lộ trình học tập phía học viên.

export const LEVEL_LABELS = { BASIC: 'Cơ bản', INTERMEDIATE: 'Trung bình', ADVANCED: 'Cao cấp' }
export const levelLabel = (level) => LEVEL_LABELS[level] || level || ''

// Trạng thái một cấp trên thanh cấp độ → biểu tượng + chữ cho trẻ.
const LEVEL_STATES = {
  COMPLETED: { icon: '✅', text: 'Đã xong' },
  IN_PROGRESS: { icon: '▶️', text: 'Đang học' },
  NOT_STARTED: { icon: '▶️', text: 'Sẵn sàng' },
  LOCKED: { icon: '🔒', text: 'Chưa mở' },
  SKIPPED: { icon: '⏭️', text: 'Bỏ qua' },
}
export const levelState = (status) => LEVEL_STATES[status] || LEVEL_STATES.LOCKED

// Trạng thái một chủ đề trong lộ trình.
const TOPIC_STATES = {
  COMPLETED: { icon: '✅', text: 'Đã xong' },
  IN_PROGRESS: { icon: '▶️', text: 'Đang học' },
  NOT_STARTED: { icon: '⭐', text: 'Học ngay' },
  LOCKED: { icon: '🔒', text: 'Chưa mở' },
}
export const topicState = (status) => TOPIC_STATES[status] || TOPIC_STATES.NOT_STARTED

// ── Phát hiện cấp mới được mở (để chúc mừng 🎉) ─────────────────────────────
// Lưu lại các cấp đã thấy mở ở lần xem trước (theo từng học viên, trong trình duyệt).
// Lần đầu xem chỉ ghi nhận, không chúc mừng — tránh bắn pháo hoa cho cấp đầu vào.
const STORAGE_PREFIX = 'kidspeak:opened-levels:'

export function openedLevelKeys(overview) {
  const keys = []
  for (const expert of overview?.experts || []) {
    for (const level of expert.levels || []) {
      if (level.status !== 'LOCKED' && level.status !== 'SKIPPED') keys.push(`${expert.expert_id}:${level.level}`)
    }
  }
  return keys
}

/**
 * So sánh với lần xem trước, trả về các cấp vừa được mở: [{ expertName, level, label }].
 * storage có thể là null (chế độ riêng tư / bị chặn) → không chúc mừng, không lỗi.
 */
export function detectNewlyOpenedLevels(overview, userId, storage = safeStorage()) {
  const current = openedLevelKeys(overview)
  if (!storage || userId == null) return []
  const key = `${STORAGE_PREFIX}${userId}`
  let previous = null
  try {
    previous = JSON.parse(storage.getItem(key) || 'null')
  } catch {
    previous = null
  }
  try {
    storage.setItem(key, JSON.stringify(current))
  } catch {
    // Bỏ qua: không lưu được thì lần sau không chúc mừng, không ảnh hưởng hiển thị.
  }
  if (!Array.isArray(previous)) return []
  const seen = new Set(previous)
  const seenExperts = new Set(previous.map((item) => item.split(':')[0]))
  return current
    .filter((item) => !seen.has(item) && seenExperts.has(item.split(':')[0]))
    .map((item) => {
      const [expertId, level] = item.split(':')
      const expert = overview.experts.find((e) => String(e.expert_id) === expertId)
      return { expertName: expert?.expert_name || '', level, label: levelLabel(level) }
    })
}

function safeStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null
  } catch {
    return null
  }
}
