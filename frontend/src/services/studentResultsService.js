import { studentAchievementService } from './studentAchievementService'
import { getStudentPracticeHistory, getStudentTopics, lessonLevelLabel, toUtcIso } from './studentTopicService'

/**
 * Báo cáo "Kết quả học tập" — toàn bộ từ backend:
 *   - Chủ đề + tiến độ: getStudentTopics()  (GET /student/lessons + /student/lessons/progress)
 *   - Lượt luyện + điểm thành phần: GET /student/lessons/practice-history
 *   - Chuỗi ngày học + huy hiệu: GET /student/achievements/summary, /badges
 *
 * Dạng dữ liệu trả về giữ nguyên như bản cũ (dùng bởi StudentResults.vue và studentResultsChartService).
 */

const pronunciationParts = [
  { key: 'initial', label: 'Âm đầu', field: 'initial_score' },
  { key: 'final', label: 'Phần vần', field: 'final_score' },
  { key: 'tone', label: 'Thanh điệu', field: 'tone_score' },
]
const GOOD_SCORE = 80
const WEAK_PART_SCORE = 75

function localDateKey(value) {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

function average(values) {
  return values.length ? Math.round(values.reduce((sum, value) => sum + value, 0) / values.length) : null
}

const statusLabel = (status) => (status === 'completed' ? 'Hoàn thành' : status === 'in-progress' ? 'Đang học' : 'Chưa bắt đầu')

function toAttempt(item) {
  return {
    id: String(item.id),
    topicSlug: String(item.lesson_id),
    topicTitle: item.lesson_title,
    topicLevel: lessonLevelLabel(item.lesson_level),
    wordId: String(item.vocabulary_id),
    word: item.word,
    image: item.image_url || '',
    imageAlt: `Minh họa từ ${item.word}`,
    phonetic: item.pronunciation || '',
    score: item.score,
    label: 'Điểm AI',
    practicedAt: toUtcIso(item.practiced_at),
    components: pronunciationParts
      .filter((part) => Number.isFinite(item[part.field]))
      .map((part) => ({ key: part.key, label: part.label, score: Math.round(item[part.field]) })),
  }
}

/**
 * Tiến độ hoàn thành chủ đề theo ngày, dựng lại từ lịch sử luyện:
 * cuối mỗi ngày, mỗi chủ đề được luyện trong ngày có % = từ đạt ngưỡng (điểm cao nhất tính đến ngày đó) / tổng từ.
 */
function buildLearningProgressHistory(attempts, topicBySlug, minScore) {
  const bestByWord = new Map()
  const history = []
  const ascending = [...attempts].sort((a, b) => new Date(a.practicedAt) - new Date(b.practicedAt))
  let index = 0
  while (index < ascending.length) {
    const date = localDateKey(ascending[index].practicedAt)
    const touched = new Set()
    for (; index < ascending.length && localDateKey(ascending[index].practicedAt) === date; index += 1) {
      const attempt = ascending[index]
      const key = `${attempt.topicSlug}:${attempt.wordId}`
      bestByWord.set(key, Math.max(bestByWord.get(key) ?? 0, attempt.score))
      touched.add(attempt.topicSlug)
    }
    for (const slug of touched) {
      const topic = topicBySlug.get(slug)
      if (!topic?.wordCount) continue
      const done = [...bestByWord].filter(([key, score]) => key.startsWith(`${slug}:`) && score >= minScore).length
      history.push({
        topicSlug: slug,
        topicTitle: topic.title,
        date,
        score: Math.round((Math.min(done, topic.wordCount) / topic.wordCount) * 100),
        label: 'Tiến độ hoàn thành chủ đề',
      })
    }
  }
  return history
}

const optional = (promise) => promise.then((result) => (result?.available ? result.data : null)).catch(() => null)

export async function getStudentResults({ minCompletedScore = 50 } = {}) {
  const [topics, rawHistory, summary, badges] = await Promise.all([
    getStudentTopics({ sort: 'name' }),
    getStudentPracticeHistory(1000),
    optional(studentAchievementService.getSummary()),
    optional(studentAchievementService.getBadges()),
  ])
  const topicBySlug = new Map(topics.map((topic) => [topic.slug, topic]))
  const attempts = rawHistory.map(toAttempt) // mới nhất trước
  const learningProgressHistory = buildLearningProgressHistory(attempts, topicBySlug, minCompletedScore)

  const topicProgress = topics.map((topic) => ({
    ...topic,
    studiedWords: topic.progress.completed,
    statusLabel: statusLabel(topic.progress.status),
  }))
  const participatedTopics = topicProgress.filter((topic) => topic.progress.status !== 'not-started')
  const learnedWords = topics.reduce((sum, topic) => sum + topic.progress.completed, 0)
  const practicedWordKeys = new Set(attempts.map((attempt) => `${attempt.topicSlug}:${attempt.wordId}`))

  // Buổi học = (ngày, chủ đề)
  const byDayTopic = new Map()
  for (const attempt of attempts) {
    const date = localDateKey(attempt.practicedAt)
    const sessionKey = `${date}:${attempt.topicSlug}`
    const session = byDayTopic.get(sessionKey) || {
      id: sessionKey,
      date,
      topicSlug: attempt.topicSlug,
      topicTitle: attempt.topicTitle,
      topicLevel: attempt.topicLevel,
      wordIds: new Set(),
      scores: [],
      attempts: 0,
    }
    session.wordIds.add(attempt.wordId)
    session.scores.push(attempt.score)
    session.attempts += 1
    byDayTopic.set(sessionKey, session)
  }
  const history = [...byDayTopic.values()]
    .map((session) => {
      const status = topicBySlug.get(session.topicSlug)?.progress.status || 'not-started'
      return {
        ...session,
        learnedWords: session.wordIds.size,
        practicedWords: session.wordIds.size,
        averageScore: average(session.scores),
        status,
        statusLabel: statusLabel(status),
        wordIds: [...session.wordIds],
      }
    })
    .sort((a, b) => b.date.localeCompare(a.date))

  // Lượt mới nhất của từng từ → từ cần luyện thêm
  const latestByWord = new Map()
  const attemptsByWord = new Map()
  for (const attempt of attempts) {
    const key = `${attempt.topicSlug}:${attempt.wordId}`
    if (!latestByWord.has(key)) latestByWord.set(key, attempt)
    attemptsByWord.set(key, (attemptsByWord.get(key) || 0) + 1)
  }
  const needsPractice = [...latestByWord.entries()]
    .filter(([, attempt]) => attempt.score < GOOD_SCORE || attempt.components.some((part) => part.score < WEAK_PART_SCORE))
    .map(([key, attempt]) => {
      const weakestParts = attempt.components
        .filter((part) => part.score < WEAK_PART_SCORE)
        .sort((a, b) => a.score - b.score)
      return {
        ...attempt,
        attempts: attemptsByWord.get(key),
        improvementParts: weakestParts,
        improvementLabel: weakestParts.length
          ? weakestParts.map((part) => part.label).join(', ')
          : 'Chưa có điểm thành phần cần cải thiện',
      }
    })
    .sort((a, b) => a.score - b.score)

  const componentScores = pronunciationParts.map(({ key, label }) => {
    const scores = attempts.flatMap((attempt) => attempt.components.filter((item) => item.key === key).map((item) => item.score))
    return { key, label, score: average(scores), samples: scores.length }
  })
  const scoredParts = componentScores.filter((part) => part.score !== null)
  const bestPart = scoredParts.length ? [...scoredParts].sort((a, b) => b.score - a.score)[0] : null
  const improvePart = scoredParts.length ? [...scoredParts].sort((a, b) => a.score - b.score)[0] : null
  const completedTopics = topicProgress.filter((topic) => topic.progress.status === 'completed').length
  const inProgressTopics = topicProgress.filter((topic) => topic.progress.status === 'in-progress').length

  return {
    topics: topicProgress,
    attempts,
    learningProgressHistory,
    history,
    needsPractice,
    componentScores,
    bestPart,
    improvePart,
    badges: badges || [],
    badgesAvailable: Boolean(badges),
    stats: {
      totalTopics: topics.length,
      participatedTopics: participatedTopics.length,
      completedTopics,
      inProgressTopics,
      notStartedTopics: topics.length - participatedTopics.length,
      learnedWords,
      practicedWords: practicedWordKeys.size,
      practiceAttempts: attempts.length,
      averageLearning: average(participatedTopics.map((topic) => topic.progress.progress)),
      averagePronunciation: average(attempts.map((attempt) => attempt.score)),
      highestScore: attempts.length ? Math.round(Math.max(...attempts.map((attempt) => attempt.score))) : null,
      goalWords: [...latestByWord.values()].filter((attempt) => attempt.score >= GOOD_SCORE).length,
      wordsToImprove: needsPractice.length,
      studyStreak: summary?.streak_days ?? 0,
      studySessions: byDayTopic.size,
    },
  }
}
