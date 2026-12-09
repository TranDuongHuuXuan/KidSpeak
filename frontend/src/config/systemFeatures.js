/**
 * Danh mục chức năng có thể bật / bảo trì / tắt (Admin › Phân quyền chức năng).
 * Khóa phải trùng với FEATURES ở backend (app/service/system_settings_service.py).
 * Tổng quan, Hồ sơ cá nhân luôn bật nên không nằm trong danh mục.
 * "chat" (Tin nhắn) có role ALL: áp dụng cho cả học sinh và giáo viên.
 * "guest.learning" (Học thử) có role GUEST: áp dụng cho trang học thử, ai mở cũng như nhau.
 */
export const FEATURE_STATES = Object.freeze({
  ACTIVE: 'active',
  MAINTENANCE: 'maintenance',
  OFF: 'off',
})

export const FEATURE_STATE_OPTIONS = Object.freeze([
  { value: FEATURE_STATES.ACTIVE, label: 'Hoạt động', tone: 'emerald' },
  { value: FEATURE_STATES.MAINTENANCE, label: 'Bảo trì', tone: 'amber' },
  { value: FEATURE_STATES.OFF, label: 'Tắt', tone: 'rose' },
])

export const FEATURE_ROUTES = Object.freeze({
  chat: ['StudentMessages', 'ExpertMessages'],
  'guest.learning': ['GuestLearning', 'GuestLearningTopic', 'GuestListenChoose'],
  'student.topics': ['StudentTopics', 'StudentTopicDetail', 'StudentPathDetail'],
  'student.pronunciation': ['StudentPronunciation', 'StudentPronunciationPractice'],
  'student.teachers': ['StudentTeacherDirectory'],
  'student.results': ['StudentResults'],
  'student.achievements': ['StudentAchievements'],
  'expert.content': [
    'ExpertLessonCategories',
    'ExpertLessons',
    'ExpertLessonVocabularies',
    'ExpertTopics',
    'ExpertVocabulary',
  ],
  'expert.learning_paths': ['ExpertPaths'],
  'expert.students': ['ExpertProgress', 'ExpertStudents', 'ExpertStudentProfile'],
  'expert.resources': ['ExpertResources'],
})

const ROUTE_TO_FEATURE = Object.freeze(
  Object.fromEntries(
    Object.entries(FEATURE_ROUTES).flatMap(([key, names]) => names.map((name) => [name, key])),
  ),
)

export function featureForRoute(routeName) {
  return ROUTE_TO_FEATURE[routeName] || null
}

/** "2026-12-10T03:00:00Z" → "10:00 10/12/2026" (giờ Việt Nam). */
export function formatMaintenanceUntil(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(date)
}
