// Định dạng dùng chung cho màn "Đăng ký giáo viên học tập".

const LESSON_LEVELS = { BEGINNER: 'Cơ bản', INTERMEDIATE: 'Trung bình', ADVANCED: 'Nâng cao' }

export const lessonLevelLabel = (level) => LESSON_LEVELS[level] || level || ''

// Lọc giảng viên theo điểm đánh giá trung bình (gửi lên API dưới dạng min_rating).
export const RATING_FILTERS = [
  { value: '', label: 'Tất cả đánh giá' },
  { value: '3', label: '★ Từ 3 sao' },
  { value: '4', label: '★ Từ 4 sao' },
  { value: '4.5', label: '★ Từ 4,5 sao' },
]

/** Thông điệp lỗi thân thiện cho trẻ, giữ lý do cụ thể từ backend nếu có. */
export function friendlyError(error, fallback = 'Chưa tải được dữ liệu. Con thử lại nhé!') {
  return error?.message || fallback
}
