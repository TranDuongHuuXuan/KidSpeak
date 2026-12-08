import { fetchPublishedLessons, studentAchievementService } from './studentAchievementService'
import { getStudentLearningPath, getStudentLearningPaths } from './studentTopicService'

/**
 * Bảng "Tổng quan" của học viên — chỉ dùng dữ liệu THẬT từ backend:
 *   GET /student/learning-paths        → lộ trình + thẻ "Học tiếp nào"
 *   GET /student/learning-paths/{id}   → tiến độ từng bài (từ đã học, điểm TB)
 *   GET /student/lessons               → ảnh, mô tả, cấp độ của bài
 *   GET /student/achievements/summary  → chuỗi ngày học liên tiếp
 *   GET /student/achievements/badges   → huy hiệu đã đạt
 *   GET /student/achievements/weekly-goal → mục tiêu tuần
 *   GET /student/achievements/recent   → hoạt động gần đây
 *
 * Mục nào chưa có dữ liệu (hoặc API lỗi) trả về null / [] để giao diện hiện trạng thái trống.
 */

const LESSON_LEVEL_LABELS = { BEGINNER: 'Cơ bản', INTERMEDIATE: 'Trung bình', ADVANCED: 'Nâng cao' }
const TOPIC_ICONS = ['paw', 'star', 'heart', 'book', 'route', 'sparkles']
const TOPIC_COLORS = [
  'bg-sky-50 text-sky-700',
  'bg-rose-50 text-rose-700',
  'bg-violet-50 text-violet-700',
  'bg-amber-50 text-amber-700',
  'bg-emerald-50 text-emerald-700',
  'bg-orange-50 text-orange-700',
]
const STATUS_RANK = { IN_PROGRESS: 0, NOT_STARTED: 1, COMPLETED: 2 }

const percent = (done, total) => (total > 0 ? Math.round((done / total) * 100) : 0)

/** Các lộ trình học viên đang mở được (bỏ cấp khóa / bỏ qua). */
function accessiblePathIds(overview) {
  const ids = new Set()
  for (const expert of overview?.experts || []) {
    for (const level of expert.levels || []) {
      if (level.path_id && !['LOCKED', 'SKIPPED'].includes(level.status)) ids.add(level.path_id)
    }
    for (const path of expert.personal_paths || []) ids.add(path.path_id)
  }
  return [...ids]
}

/** Gom bài theo lesson_id (một bài có thể nằm ở nhiều lộ trình) — giữ bản tiến độ tốt nhất. */
function collectLessons(details, catalog) {
  const lessons = new Map()
  for (const detail of details) {
    for (const topic of [...(detail.main_topics || []), ...(detail.extra_topics || [])]) {
      const lesson = catalog.get(topic.lesson_id)
      if (!lesson) continue // bài không còn công khai → bỏ qua
      const current = lessons.get(topic.lesson_id)
      const better = !current
        || topic.completed_words > current.completedWords
        || (current.locked && !topic.is_locked)
      if (!better) continue
      lessons.set(topic.lesson_id, {
        lessonId: topic.lesson_id,
        topicId: topic.topic_id,
        pathId: detail.path_id,
        title: topic.lesson_title || lesson.title,
        description: lesson.description || '',
        image: lesson.image || '',
        level: LESSON_LEVEL_LABELS[lesson.level] || 'Chưa phân cấp',
        status: topic.status,
        locked: topic.is_locked,
        completedWords: topic.completed_words || 0,
        totalWords: topic.total_words || 0,
        avgScore: Number.isFinite(topic.avg_score) ? topic.avg_score : null,
      })
    }
  }
  return [...lessons.values()]
}

function buildStats(lessons, summary) {
  const completedLessons = lessons.filter((lesson) => lesson.status === 'COMPLETED').length
  const learnedWords = lessons.reduce((sum, lesson) => sum + lesson.completedWords, 0)
  const scores = lessons.map((lesson) => lesson.avgScore).filter((score) => score !== null)
  const avgScore = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : null

  return [
    {
      label: 'Bài học hoàn thành',
      value: lessons.length ? String(completedLessons) : null,
      suffix: lessons.length ? `/${lessons.length}` : '',
      note: completedLessons ? 'Bài học thật tuyệt!' : 'Chưa hoàn thành bài nào',
      icon: 'circleCheck',
      iconClass: 'bg-emerald-50 text-emerald-600',
    },
    {
      label: 'Từ vựng đã học',
      value: lessons.length ? String(learnedWords) : null,
      note: learnedWords ? 'Con biết thêm nhiều từ' : 'Chưa học từ nào',
      icon: 'book',
      iconClass: 'bg-sky-50 text-sky-600',
    },
    {
      label: 'Điểm phát âm',
      value: avgScore === null ? null : String(avgScore),
      suffix: avgScore === null ? '' : '/100',
      note: avgScore === null ? 'Chưa có điểm luyện tập' : 'Điểm trung bình các bài',
      icon: 'microphone',
      iconClass: 'bg-orange-50 text-orange-600',
    },
    {
      label: 'Ngày học liên tiếp',
      value: summary ? String(summary.streak_days ?? 0) : null,
      note: streakNote(summary),
      icon: 'flame',
      iconClass: 'bg-rose-50 text-rose-600',
    },
  ]
}

function streakNote(summary) {
  if (!summary) return 'Chưa có dữ liệu'
  if (!summary.streak_days) return 'Luyện một từ để bắt đầu chuỗi nhé!'
  if (!summary.studied_today) return 'Học hôm nay để giữ chuỗi nhé!'
  return 'Giữ vững chuỗi học nhé!'
}

/** Huy hiệu đã đạt, mới nhất trước (tối đa 4 cho bảng tổng quan). */
function buildAchievements(badges) {
  return (badges || [])
    .filter((badge) => badge.earned)
    .sort((a, b) => String(b.earned_at || '').localeCompare(String(a.earned_at || '')))
    .slice(0, 4)
    .map((badge) => ({ id: badge.id, title: badge.name, detail: badge.description, icon: badge.icon }))
}

function relativeTime(iso, now = new Date()) {
  // Backend trả giờ UTC không kèm múi giờ → thêm 'Z' để trình duyệt hiểu đúng.
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
  if (Number.isNaN(date.getTime())) return ''
  const minutes = Math.floor((now - date) / 60000)
  if (minutes < 1) return 'Vừa xong'
  if (minutes < 60) return `${minutes} phút trước`
  const clock = date.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
  const startOfToday = new Date(now)
  startOfToday.setHours(0, 0, 0, 0)
  if (date >= startOfToday) return `Hôm nay, ${clock}`
  const startOfYesterday = new Date(startOfToday)
  startOfYesterday.setDate(startOfYesterday.getDate() - 1)
  if (date >= startOfYesterday) return `Hôm qua, ${clock}`
  return date.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' })
}

function buildActivities(recent) {
  return (recent || []).map((item) => ({
    id: item.id,
    title: item.word,
    topic: item.lesson_title,
    time: relativeTime(item.practiced_at),
    score: item.score === null || item.score === undefined ? '—' : Math.round(item.score),
    passed: item.passed,
    status: item.passed ? 'Hoàn thành' : 'Cần luyện thêm',
  }))
}

function buildWeeklyGoal(goal) {
  if (!goal) return null
  return {
    completed: goal.completed,
    target: goal.target,
    remaining: goal.remaining,
    achieved: goal.achieved,
    percent: Math.round((goal.progress || 0) * 100),
    days: goal.days || [],
  }
}

function buildContinueLearning(card, lessons) {
  if (!card) return null
  const lesson = lessons.find((item) => item.lessonId === card.lesson_id)
  return {
    title: card.lesson_title,
    description: lesson?.description || card.path_title || '',
    image: lesson?.image || '',
    completed: card.completed_words || 0,
    total: card.total_words || 0,
    progress: percent(card.completed_words || 0, card.total_words || 0),
    pathId: card.path_id,
    topicId: card.topic_id,
  }
}

function buildFeaturedTopics(lessons) {
  return lessons
    .filter((lesson) => !lesson.locked)
    .sort((a, b) => (STATUS_RANK[a.status] ?? 3) - (STATUS_RANK[b.status] ?? 3))
    .slice(0, 6)
    .map((lesson, index) => ({
      id: `${lesson.pathId}-${lesson.topicId}`,
      pathId: lesson.pathId,
      topicId: lesson.topicId,
      title: lesson.title,
      words: lesson.totalWords,
      level: lesson.level,
      progress: percent(lesson.completedWords, lesson.totalWords),
      image: lesson.image,
      icon: TOPIC_ICONS[index % TOPIC_ICONS.length],
      color: TOPIC_COLORS[index % TOPIC_COLORS.length],
    }))
}

// Thành tích lỗi thì vẫn hiện phần còn lại của bảng (mục đó về trạng thái trống).
const optional = (promise) => promise.then((result) => (result?.available ? result.data : null)).catch(() => null)

export async function fetchStudentDashboard() {
  const [overview, catalog, summary, badges, weeklyGoal, recent] = await Promise.all([
    getStudentLearningPaths(),
    fetchPublishedLessons(),
    optional(studentAchievementService.getSummary()),
    optional(studentAchievementService.getBadges()),
    optional(studentAchievementService.getWeeklyGoal()),
    optional(studentAchievementService.getRecentPractices(5)),
  ])
  const details = (
    await Promise.all(accessiblePathIds(overview).map((id) => getStudentLearningPath(id).catch(() => null)))
  ).filter(Boolean)
  const lessons = collectLessons(details, catalog)

  return {
    stats: buildStats(lessons, summary),
    continueLearning: buildContinueLearning(overview?.continue_learning, lessons),
    weeklyGoal: buildWeeklyGoal(weeklyGoal),
    topics: buildFeaturedTopics(lessons),
    activities: buildActivities(recent),
    achievements: buildAchievements(badges),
  }
}
