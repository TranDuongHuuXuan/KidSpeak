import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('../api/axios', () => ({ default: { get: vi.fn() } }))
vi.mock('./studentProgressService', () => ({ getStudentProgress: () => ({ favorites: ['2'], starred: [] }) }))

const apiClient = (await import('../api/axios')).default
const { filterTopics, getStudentTopicBySlug, getStudentTopics } = await import('./studentTopicService')

const lessons = [
  { id: 1, title: 'Động vật', description: 'Con vật', level: 'BEGINNER', image: 'a.png', category_name: 'Thiên nhiên', approved_at: '2026-12-01T00:00:00' },
  { id: 2, title: 'Màu sắc', description: '', level: 'ADVANCED', image: null, category_name: null, approved_at: '2026-12-05T00:00:00' },
]

function routeApi({ paths = { experts: [] }, pathDetails = {} } = {}) {
  apiClient.get.mockImplementation(async (url) => {
    if (url === '/student/lessons') return { data: lessons, pagination: { has_next: false } }
    if (url === '/student/lessons/progress') {
      return { data: [
        { lesson_id: 1, word_count: 4, completed_words: 1, practiced_words: 2, progress: 25, avg_score: 61.5, status: 'IN_PROGRESS', attempts: 3, last_practiced_at: '2026-12-07T03:00:00', completed_at: null },
        { lesson_id: 2, word_count: 2, completed_words: 0, practiced_words: 0, progress: 0, avg_score: null, status: 'NOT_STARTED', attempts: 0, last_practiced_at: null, completed_at: null },
      ] }
    }
    if (url === '/student/learning-paths') return { data: paths }
    if (url.startsWith('/student/learning-paths/')) return { data: pathDetails[url.split('/').pop()] }
    throw new Error(`unexpected ${url}`)
  })
}

describe('studentTopicService', () => {
  beforeEach(() => vi.clearAllMocks())

  it('builds topics from real lessons and backend progress', async () => {
    routeApi({
      paths: { experts: [{ levels: [{ path_id: 9, status: 'IN_PROGRESS' }], personal_paths: [] }] },
      pathDetails: { 9: { main_topics: [{ lesson_id: 2, is_locked: false }], extra_topics: [] } },
    })
    const topics = await getStudentTopics({ sort: 'recommended' })
    expect(topics.map((t) => t.slug)).toEqual(['2', '1']) // bài trong lộ trình được gợi ý lên đầu
    const animals = topics.find((t) => t.slug === '1')
    expect(animals).toMatchObject({ title: 'Động vật', level: 'Cơ bản', wordCount: 4, isFavorite: false, isRecommended: false })
    expect(animals.progress).toMatchObject({ status: 'in-progress', completed: 1, progress: 25, averageScore: 61.5, lastStudiedAt: '2026-12-07T03:00:00Z' })
    expect(topics.find((t) => t.slug === '2')).toMatchObject({ level: 'Nâng cao', isFavorite: true, isRecommended: true })
  })

  it('filters locally by level, status and query', async () => {
    routeApi()
    const topics = await getStudentTopics()
    expect(filterTopics(topics, { level: 'Nâng cao' }).map((t) => t.slug)).toEqual(['2'])
    expect(filterTopics(topics, { status: 'in-progress' }).map((t) => t.slug)).toEqual(['1'])
    expect(filterTopics(topics, { query: 'thiên nhiên' }).map((t) => t.slug)).toEqual(['1'])
  })

  it('loads a lesson detail with words and per-word stats', async () => {
    apiClient.get.mockResolvedValue({ data: {
      ...lessons[0],
      progress: { lesson_id: 1, word_count: 2, completed_words: 1, progress: 50, status: 'IN_PROGRESS' },
      vocabularies: [
        { id: 11, word: 'con mèo', pronunciation: 'meo', image_url: 'meo.png', normal_audio_url: 'meo.mp3', attempts: 2, best_score: 90, last_score: 70, completed: true,
          syllables: [{ text: 'mèo', valid: true, initial: 'm', initial_name: 'mờ', rhyme: 'eo', rhyme_toned: 'èo', base: 'meo', tone: 'huyen', tone_name: 'huyền', spelling: ['mờ', 'eo', 'meo', 'huyền', 'mèo'] }] },
        { id: 12, word: 'con chó', pronunciation: null, image_url: null, attempts: 0, best_score: null, last_score: null, completed: false },
      ],
    } })
    const topic = await getStudentTopicBySlug('1')
    expect(apiClient.get).toHaveBeenCalledWith('/student/lessons/1')
    expect(topic.words.map((w) => [w.id, w.completed, w.lastScore])).toEqual([['11', true, 70], ['12', false, null]])
    expect(topic.words[0]).toMatchObject({ images: ['meo.png'], audioUrl: 'meo.mp3', phonetic: 'meo' })
    expect(topic.words[0].syllables[0]).toMatchObject({ initial: 'm', initialName: 'mờ', rhyme: 'eo', tone: 'huyen', toneName: 'huyền' })
    expect(topic.words[1].syllables).toEqual([])
    expect(topic.progress.completedWordIds).toEqual(['11'])
  })

  it('returns null for invalid or missing lessons', async () => {
    expect(await getStudentTopicBySlug('animal-world')).toBeNull()
    apiClient.get.mockRejectedValue(Object.assign(new Error('not found'), { status: 404 }))
    expect(await getStudentTopicBySlug('5')).toBeNull()
  })
})
