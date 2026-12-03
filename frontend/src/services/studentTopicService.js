import { learningTopics } from '../data/learningTopics'
import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { topicLevels } from '../data/studentTopicMockData'
import { getStudentProgress, getTopicProgress } from './studentProgressService'

const publicationDates = Object.fromEntries(learningTopics.map((topic, index) => [
  topic.slug,
  new Date(Date.UTC(2026, 9, 20 - index)).toISOString(),
]))

function normalizeTopic(topic, progressData) {
  const progress = getTopicProgress(topic.slug, topic.words.length)
  return {
    ...topic,
    id: `TOP-${String(topic.id).padStart(3, '0')}`,
    level: topicLevels[topic.slug] || 'Cơ bản',
    status: 'Published',
    publishedAt: publicationDates[topic.slug],
    isRecommended: topic.id <= 6,
    wordCount: topic.words.length,
    progress,
    isFavorite: progressData.favorites.includes(topic.slug),
    isStarred: progressData.starred.includes(topic.slug),
    words: topic.words.map((word) => ({
      ...word,
      images: word.hasSpecificImage ? [word.image] : [],
      phonetic: '',
      pronunciationGuide: {
        initial: null,
        final: null,
        tone: null,
        mouthShape: null,
        tongueAndLips: null,
        commonMistakes: [],
        practiceSteps: [],
      },
    })),
  }
}

export async function getStudentTopics(options = {}) {
  await Promise.resolve()
  const savedProgress = getStudentProgress()
  const topics = learningTopics
    .filter((topic) => topic.status === 'Published' || topic.status === 'Active' || !topic.status)
    .map((topic) => normalizeTopic(topic, savedProgress))

  const query = options.query?.trim().toLocaleLowerCase('vi') || ''
  let result = topics.filter((topic) => {
    const matchesQuery = !query || `${topic.title} ${topic.description}`.toLocaleLowerCase('vi').includes(query)
    const matchesLevel = !options.level || topic.level === options.level
    const matchesStatus = !options.status || topic.progress.status === options.status
    const matchesFavorite = !options.favoritesOnly || topic.isFavorite
    const matchesStarred = !options.starredOnly || topic.isStarred
    return matchesQuery && matchesLevel && matchesStatus && matchesFavorite && matchesStarred
  })

  if (options.sort === 'name') result = [...result].sort((a, b) => a.title.localeCompare(b.title, 'vi'))
  else if (options.sort === 'progress') result = [...result].sort((a, b) => b.progress.progress - a.progress.progress)
  else if (options.sort === 'recommended') result = [...result].sort((a, b) => Number(b.isRecommended) - Number(a.isRecommended))
  else result = [...result].sort((a, b) => b.publishedAt.localeCompare(a.publishedAt))
  return result
}

export async function getStudentTopicBySlug(slug) {
  await Promise.resolve()
  const savedProgress = getStudentProgress()
  const topic = learningTopics.find((item) => item.slug === slug)
  if (!topic || (topic.status && !['Published', 'Active'].includes(topic.status))) return null
  return normalizeTopic(topic, savedProgress)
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
