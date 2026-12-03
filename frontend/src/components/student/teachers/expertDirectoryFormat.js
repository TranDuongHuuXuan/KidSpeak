// Định dạng dùng chung cho màn "Đăng ký giáo viên học tập".

const LESSON_LEVELS = { BEGINNER: 'Cơ bản', INTERMEDIATE: 'Trung bình', ADVANCED: 'Nâng cao' }

export const lessonLevelLabel = (level) => LESSON_LEVELS[level] || level || ''

// ⚠️ ĐÁNH GIÁ TẠM THỜI — cố định 5 sao theo yêu cầu giao diện, CHƯA có API / bảng đánh giá.
// Khi có backend: thay bằng expert.rating_average và bỏ hằng số này.
export const PLACEHOLDER_RATING = 5

// Bộ lọc đánh giá — hiện chỉ có giao diện, chưa gửi lên API.
export const RATING_FILTERS = [
  { value: '', label: 'Tất cả đánh giá' },
  { value: '5', label: '★★★★★ 5 sao' },
]

/** Thông điệp lỗi thân thiện cho trẻ, giữ lý do cụ thể từ backend nếu có. */
export function friendlyError(error, fallback = 'Chưa tải được dữ liệu. Con thử lại nhé!') {
  return error?.message || fallback
}
