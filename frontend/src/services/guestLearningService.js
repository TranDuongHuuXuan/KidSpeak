import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { getGuestId } from './guestProgress'

/**
 * Học thử cho khách (không cần đăng nhập) — chủ đề = bài học đã duyệt trong hệ thống.
 *
 *   GET  /guest/topics                         → { topics: [{ id, title, image, free, word_count, free_word_count }], quota }
 *   GET  /guest/topics/{id}                    → { title, words: [...5 từ], locked_word_count, quota }
 *   POST /guest/pronunciation/{vocabId}/score  → kết quả AI (không lưu) + receipt + quota
 *
 * `word` được chuẩn hóa giống màn hình học sinh để dùng lại các component trong components/pronunciation.
 */

// Chấm bằng wav2vec2 trên CPU: lượt đầu sau khi bật AI service có thể mất vài chục giây.
const SCORING_TIMEOUT_MS = 120000

function normalizeSyllable(item) {
  return {
    text: item.text,
    valid: Boolean(item.valid),
    initial: item.initial ?? null,
    initialName: item.initial_name ?? null,
    rhyme: item.rhyme ?? null,
    rhymeToned: item.rhyme_toned ?? null,
    tone: item.tone ?? null,
    toneName: item.tone_name ?? null,
    spelling: item.spelling || [item.text],
  }
}

export function normalizeGuestWord(vocab) {
  return {
    id: String(vocab.id),
    vocabularyId: vocab.id,
    word: vocab.word,
    images: vocab.image_url ? [vocab.image_url] : [],
    phonetic: vocab.pronunciation || '',
    audioUrl: vocab.normal_audio_url || null,
    spellingAudioUrl: vocab.spelling_audio_url || null,
    syllables: (vocab.syllables || []).map(normalizeSyllable),
  }
}

function normalizeQuota(quota) {
  return { limit: quota?.limit ?? 0, remaining: quota?.remaining ?? 0 }
}

export async function fetchGuestTopics() {
  const response = await apiClient.get(API_ENDPOINTS.GUEST_TOPICS, { skipAuth: true })
  const data = response?.data || {}
  return {
    topics: (data.topics || []).map((topic) => ({
      id: topic.id,
      slug: String(topic.id),
      title: topic.title,
      description: topic.description || '',
      categoryName: topic.category_name || '',
      image: topic.image || '',
      wordCount: topic.word_count || 0,
      free: Boolean(topic.free),
      freeWordCount: topic.free_word_count || 0,
    })),
    quota: normalizeQuota(data.quota),
  }
}

/** Lỗi TOPIC_LOCKED / TOPIC_NOT_FOUND được ném ra để màn hình hiển thị phù hợp. */
export async function fetchGuestTopic(topicId) {
  const response = await apiClient.get(`${API_ENDPOINTS.GUEST_TOPICS}/${encodeURIComponent(topicId)}`, {
    skipAuth: true,
    silentForbidden: true,
  })
  const data = response?.data || {}
  return {
    id: data.id,
    slug: String(data.id),
    title: data.title,
    description: data.description || '',
    words: (data.words || []).map(normalizeGuestWord),
    lockedWordCount: data.locked_word_count || 0,
    quota: normalizeQuota(data.quota),
  }
}

function recordingFileName(blob) {
  const type = blob?.type || ''
  if (type.includes('ogg')) return 'recording.ogg'
  if (type.includes('mp4') || type.includes('m4a') || type.includes('aac')) return 'recording.m4a'
  if (type.includes('wav')) return 'recording.wav'
  return 'recording.webm'
}

export async function scoreGuestWord(vocabularyId, blob) {
  if (!blob?.size) throw new Error('Bé hãy ghi âm trước khi chấm điểm nhé.')
  const form = new FormData()
  form.append('file', blob, recordingFileName(blob))
  const guestId = getGuestId()
  const response = await apiClient.post(`${API_ENDPOINTS.GUEST_PRONUNCIATION}/${vocabularyId}/score`, form, {
    skipAuth: true,
    headers: guestId ? { 'X-Guest-Id': guestId } : undefined,
    timeout: SCORING_TIMEOUT_MS,
  })
  const data = response.data
  return { ...data, retryGuide: data.retry_guide, quota: normalizeQuota(data.quota) }
}
