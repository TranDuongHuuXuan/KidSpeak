import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { getStudentProgress } from './studentProgressService'

/**
 * Chủ đề học tập của học viên = bài học (lessons) đã duyệt & đang hoạt động trong DB.
 *
 *   GET /student/lessons                 → danh sách bài (ảnh, mô tả, cấp độ, danh mục)
 *   GET /student/lessons/progress        → số từ + tiến độ của học viên trên từng bài
 *   GET /student/lessons/{id}            → chi tiết bài + từ vựng (audio) + thống kê từng từ
 *   GET /student/learning-paths (+ /id)  → bài nằm trong lộ trình của con → "Gợi ý cho con"
 *
 * `slug` của chủ đề = String(lesson.id), `word.id` = String(vocabulary.id) để khớp tham số route.
 * Yêu thích / ưu tiên học là lựa chọn cá nhân, vẫn lưu trên thiết bị (localStorage).
 */

export const LESSON_LEVEL_LABELS = Object.freeze({ BEGINNER: 'Cơ bản', INTERMEDIATE: 'Trung bình', ADVANCED: 'Nâng cao' })
export const lessonLevelLabel = (level) => LESSON_LEVEL_LABELS[level] || 'Chưa phân cấp'

const STATUS_MAP = { NOT_STARTED: 'not-started', IN_PROGRESS: 'in-progress', COMPLETED: 'completed' }

/** Backend trả giờ UTC không kèm múi giờ → thêm 'Z' để trình duyệt đổi đúng sang giờ địa phương. */
export function toUtcIso(value) {
  if (!value) return null
  return /[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`
}

function normalizeProgress(row, wordCount, completedWordIds = []) {
  const completed = row?.completed_words || 0
  const status = STATUS_MAP[row?.status] || 'not-started'
  return {
    status,
    started: status !== 'not-started',
    completed,
    practiced: row?.practiced_words || 0,
    total: wordCount,
    progress: row?.progress ?? (wordCount ? Math.round((completed / wordCount) * 100) : 0),
    averageScore: row?.avg_score ?? null,
    attempts: row?.attempts || 0,
    lastStudiedAt: toUtcIso(row?.last_practiced_at),
    completedAt: toUtcIso(row?.completed_at),
    completedWordIds,
  }
}

// Tiếng đã tách ở backend (app/utils/vietnamese_syllable.py): âm đầu + vần + thanh.
function normalizeSyllable(item) {
  return {
    text: item.text,
    valid: Boolean(item.valid),
    initial: item.initial ?? null,
    initialName: item.initial_name ?? null,
    rhyme: item.rhyme ?? null,
    rhymeToned: item.rhyme_toned ?? null,
    rhymeSpoken: item.rhyme_spoken ?? null,
    base: item.base ?? null,
    tone: item.tone ?? null,
    toneName: item.tone_name ?? null,
    spelling: item.spelling || [item.text],
    // Audio từng khối lấy từ kho âm đánh vần của server; null → dùng giọng của thiết bị.
    audio: {
      initial: item.initial_audio_url || null,
      rhyme: item.rhyme_audio_url || null,
      tone: item.tone_audio_url || null,
      syllable: item.syllable_audio_url || null,
    },
  }
}

function normalizeWord(vocab) {
  return {
    id: String(vocab.id),
    word: vocab.word,
    image: vocab.image_url || '',
    images: vocab.image_url ? [vocab.image_url] : [],
    imageAlt: `Minh họa từ ${vocab.word}`,
    phonetic: vocab.pronunciation || '',
    audioUrl: vocab.normal_audio_url || vocab.audio_url || null,
    spellingAudioUrl: vocab.spelling_audio_url || null,
    attempts: vocab.attempts || 0,
    bestScore: vocab.best_score ?? null,
    lastScore: vocab.last_score ?? null,
    lastPracticedAt: toUtcIso(vocab.last_practiced_at),
    completed: Boolean(vocab.completed),
    syllables: (vocab.syllables || []).map(normalizeSyllable),
    pronunciationGuide: {
      initial: null,
      final: null,
      tone: null,
      mouthShape: null,
      tongueAndLips: null,
      commonMistakes: [],
      practiceSteps: [],
    },
  }
}

export function normalizeTopic(lesson, { progressRow = null, flags = null, recommendedIds = new Set(), words = null } = {}) {
  const wordCount = words ? words.length : progressRow?.word_count || 0
  const completedWordIds = words ? words.filter((word) => word.completed).map((word) => word.id) : []
  const savedFlags = flags || { favorites: [], starred: [] }
  const slug = String(lesson.id)
  return {
    id: `#${lesson.id}`,
    lessonId: lesson.id,
    slug,
    title: lesson.title,
    description: lesson.description || '',
    image: lesson.image || '',
    imageAlt: `Ảnh chủ đề ${lesson.title}`,
    level: lessonLevelLabel(lesson.level),
    levelCode: lesson.level || null,
    categoryName: lesson.category_name || '',
    creatorName: lesson.creator_name || '',
    status: 'Published',
    publishedAt: lesson.approved_at || lesson.created_at || '',
    isRecommended: recommendedIds.has(lesson.id),
    wordCount,
    progress: normalizeProgress(progressRow, wordCount, completedWordIds),
    isFavorite: savedFlags.favorites.includes(slug),
    isStarred: savedFlags.starred.includes(slug),
    words: words || [],
  }
}

/** Mọi bài đã duyệt & đang hoạt động (GET /student/lessons, tối đa 100 / trang). */
export async function fetchPublishedLessons() {
  const lessons = new Map()
  let skip = 0
  for (let page = 0; page < 20; page += 1) {
    const response = await apiClient.get(API_ENDPOINTS.STUDENT_LESSONS, { params: { skip, limit: 100 } })
    for (const lesson of response?.data || []) lessons.set(lesson.id, lesson)
    if (!response?.pagination?.has_next) break
    skip += 100
  }
  return lessons
}

export async function getStudentLessonsProgress() {
  return (await apiClient.get(`${API_ENDPOINTS.STUDENT_LESSONS}/progress`))?.data || []
}

export async function getStudentPracticeHistory(limit = 500) {
  return (await apiClient.get(`${API_ENDPOINTS.STUDENT_LESSONS}/practice-history`, { params: { limit } }))?.data || []
}

/** Các lộ trình học viên đang mở được (bỏ cấp khóa / bỏ qua). */
export function accessiblePathIds(overview) {
  const ids = new Set()
  for (const expert of overview?.experts || []) {
    for (const level of expert.levels || []) {
      if (level.path_id && !['LOCKED', 'SKIPPED'].includes(level.status)) ids.add(level.path_id)
    }
    for (const path of expert.personal_paths || []) ids.add(path.path_id)
  }
  return [...ids]
}

/** id các bài nằm trong lộ trình đang mở của học viên — dùng cho nhãn "Gợi ý cho con". Lỗi → rỗng. */
async function getRecommendedLessonIds() {
  try {
    const overview = await getStudentLearningPaths()
    const details = await Promise.all(accessiblePathIds(overview).map((id) => getStudentLearningPath(id).catch(() => null)))
    return new Set(details.filter(Boolean).flatMap((detail) => [
      ...(detail.main_topics || []).filter((topic) => !topic.is_locked),
      ...(detail.extra_topics || []),
    ].map((topic) => topic.lesson_id)))
  } catch {
    return new Set()
  }
}

function readFlags() {
  try {
    return getStudentProgress()
  } catch {
    return { favorites: [], starred: [] }
  }
}

/** Đọc lại cờ Yêu thích / Ưu tiên (localStorage) cho danh sách đã tải — không gọi mạng. */
export function refreshTopicFlags(topics) {
  const flags = readFlags()
  return topics.map((topic) => ({
    ...topic,
    isFavorite: flags.favorites.includes(topic.slug),
    isStarred: flags.starred.includes(topic.slug),
  }))
}

/** Lọc + sắp xếp phía client (dùng lại cho danh sách đã tải, không gọi mạng). */
export function filterTopics(topics, options = {}) {
  const query = options.query?.trim().toLocaleLowerCase('vi') || ''
  let result = topics.filter((topic) => {
    const matchesQuery = !query || `${topic.title} ${topic.description} ${topic.categoryName}`.toLocaleLowerCase('vi').includes(query)
    const matchesLevel = !options.level || topic.level === options.level
    const matchesStatus = !options.status || topic.progress.status === options.status
    const matchesFavorite = !options.favoritesOnly || topic.isFavorite
    const matchesStarred = !options.starredOnly || topic.isStarred
    return matchesQuery && matchesLevel && matchesStatus && matchesFavorite && matchesStarred
  })

  if (options.sort === 'name') result = [...result].sort((a, b) => a.title.localeCompare(b.title, 'vi'))
  else if (options.sort === 'progress') result = [...result].sort((a, b) => b.progress.progress - a.progress.progress)
  else if (options.sort === 'recommended') {
    result = [...result].sort((a, b) => Number(b.isRecommended) - Number(a.isRecommended)
      || String(b.progress.lastStudiedAt || '').localeCompare(String(a.progress.lastStudiedAt || '')))
  } else result = [...result].sort((a, b) => String(b.publishedAt).localeCompare(String(a.publishedAt)))
  return result
}

/** Mọi chủ đề (bài đang mở) kèm tiến độ thật của học viên. `options` → filterTopics. */
export async function getStudentTopics(options = {}) {
  const [catalog, progressRows, recommendedIds] = await Promise.all([
    fetchPublishedLessons(),
    getStudentLessonsProgress(),
    getRecommendedLessonIds(),
  ])
  const progressById = new Map(progressRows.map((row) => [row.lesson_id, row]))
  const flags = readFlags()
  const topics = [...catalog.values()].map((lesson) => normalizeTopic(lesson, {
    progressRow: progressById.get(lesson.id),
    flags,
    recommendedIds,
  }))
  return filterTopics(topics, options)
}

/** Chi tiết một chủ đề (slug = id bài). Bài không tồn tại / chưa mở → null. */
export async function getStudentTopicBySlug(slug) {
  const lessonId = Number(slug)
  if (!Number.isInteger(lessonId) || lessonId <= 0) return null
  let lesson
  try {
    lesson = (await apiClient.get(`${API_ENDPOINTS.STUDENT_LESSONS}/${lessonId}`))?.data
  } catch (error) {
    if (error?.response?.status === 404 || error?.status === 404) return null
    throw error
  }
  if (!lesson) return null
  return normalizeTopic(lesson, {
    progressRow: lesson.progress,
    flags: readFlags(),
    words: (lesson.vocabularies || []).map(normalizeWord),
  })
}

// ── Lộ trình học tập (API thật) ─────────────────────────────────────────────
// { experts: [{ expert_id, expert_name, level_assigned, current_level, levels[], current_path, personal_paths[] }],
//   continue_learning: { path_id, topic_id, lesson_title, ... } | null }
export async function getStudentLearningPaths() {
  return (await apiClient.get(API_ENDPOINTS.STUDENT_LEARNING_PATHS))?.data
}

// Chi tiết lộ trình: main_topics (COMPLETED / IN_PROGRESS / NOT_STARTED / LOCKED) + extra_topics.
export async function getStudentLearningPath(pathId) {
  return (await apiClient.get(`${API_ENDPOINTS.STUDENT_LEARNING_PATHS}/${pathId}`, { silentForbidden: true }))?.data
}

// Vào một chủ đề trong lộ trình. Backend trả 403 nếu chủ đề / cấp độ đang khóa.
export async function getStudentPathTopic(pathId, topicId) {
  return (await apiClient.get(`${API_ENDPOINTS.STUDENT_LEARNING_PATHS}/${pathId}/topics/${topicId}`, { silentForbidden: true }))?.data
}
