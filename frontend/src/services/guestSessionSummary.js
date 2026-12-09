/**
 * Phiếu tổng kết cuối buổi học thử: tính trên trình duyệt từ điểm cao nhất của mỗi từ đã luyện.
 *
 *   average        điểm trung bình (làm tròn)
 *   good           từ đọc tốt (≥ GOOD_SCORE), điểm cao trước
 *   needsPractice  từ cần luyện thêm, điểm thấp trước
 *   weakPart       phần còn yếu nhất (âm đầu / vần / thanh) nếu điểm trung bình phần đó < GOOD_SCORE
 *   badge          huy hiệu theo điểm trung bình
 */
export const GOOD_SCORE = 70

const PARTS = {
  initial: { label: 'Âm đầu', tip: 'Bé nghe kỹ âm đầu trong giọng đọc mẫu, đặt môi lưỡi đúng chỗ rồi mới đọc cả tiếng nhé.' },
  final: { label: 'Phần vần', tip: 'Bé bấm «Nghe đánh vần» để nghe rõ phần vần, rồi đọc chậm, mở miệng đúng khẩu hình.' },
  tone: { label: 'Thanh điệu', tip: 'Bé chú ý dấu thanh: giọng lên, xuống hay ngắt quãng — đọc theo mẫu thật chậm rồi nhanh dần.' },
}

export const BADGES = [
  { min: 90, icon: '🏆', title: 'Siêu sao phát âm', message: 'Bé đọc chuẩn gần như tuyệt đối!' },
  { min: 70, icon: '🥇', title: 'Bé nói giỏi', message: 'Bé đọc rất tốt, chỉ cần luyện thêm chút xíu nữa thôi.' },
  { min: 50, icon: '🥈', title: 'Bé chăm chỉ', message: 'Bé đã tiến bộ, luyện lại vài từ là giỏi ngay!' },
  { min: 0, icon: '🌱', title: 'Mầm non dũng cảm', message: 'Bé đã mạnh dạn thử hết các từ — luyện thêm mỗi ngày nhé!' },
]

export function badgeFor(average) {
  return BADGES.find((badge) => average >= badge.min) || BADGES[BADGES.length - 1]
}

/**
 * @param words     từ của chủ đề (có id, word, vocabularyId)
 * @param progressOf hàm (word) → { best, attempts, parts } | null
 */
export function buildSessionSummary(words, progressOf) {
  const items = words
    .map((word, index) => {
      const progress = progressOf(word)
      if (!progress) return null
      return { index, id: word.id, word: word.word, best: progress.best ?? 0, attempts: progress.attempts || 1, parts: progress.parts || null }
    })
    .filter(Boolean)
  if (!items.length) return null

  const average = Math.round(items.reduce((sum, item) => sum + item.best, 0) / items.length)
  const attempts = items.reduce((sum, item) => sum + item.attempts, 0)

  let weakPart = null
  for (const [key, info] of Object.entries(PARTS)) {
    const scores = items.map((item) => item.parts?.[key]).filter(Number.isFinite)
    if (!scores.length) continue
    const score = Math.round(scores.reduce((sum, value) => sum + value, 0) / scores.length)
    if (score < GOOD_SCORE && (!weakPart || score < weakPart.score)) weakPart = { key, label: info.label, tip: info.tip, score }
  }

  return {
    count: items.length,
    attempts,
    average,
    badge: badgeFor(average),
    good: items.filter((item) => item.best >= GOOD_SCORE).sort((a, b) => b.best - a.best),
    needsPractice: items.filter((item) => item.best < GOOD_SCORE).sort((a, b) => a.best - b.best),
    weakPart,
  }
}
