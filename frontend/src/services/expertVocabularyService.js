import apiClient from '../api/axios'

function multipart(payload) {
  const fd = new FormData()
  for (const [key, value] of Object.entries(payload)) {
    if (value !== undefined && value !== null) fd.append(key, value)
  }
  return fd
}

export const expertVocabularyService = {
  list(lessonId, params = {}) {
    return apiClient.get(`/lessons/${lessonId}/vocabularies`, { params })
  },
  get(lessonId, vocabId) {
    return apiClient.get(`/lessons/${lessonId}/vocabularies/${vocabId}`)
  },
  create(lessonId, payload) {
    return apiClient.post(`/lessons/${lessonId}/vocabularies`, multipart(payload), {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  update(lessonId, vocabId, payload) {
    return apiClient.put(`/lessons/${lessonId}/vocabularies/${vocabId}`, multipart(payload), {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  remove(lessonId, vocabId) {
    return apiClient.delete(`/lessons/${lessonId}/vocabularies/${vocabId}`)
  },
  // Xem trước cách tách tiếng: { word, syllables[], warnings[] }
  analyzeSyllables(word) {
    return apiClient.get('/vocabularies/syllables', { params: { word } })
  },
  // audioType: 'spelling' | 'normal' | undefined (mọi audio chưa sẵn sàng)
  retryAudio(lessonId, vocabId, audioType) {
    const params = audioType ? { audio_type: audioType } : undefined
    return apiClient.post(`/lessons/${lessonId}/vocabularies/${vocabId}/retry-audio`, null, { params })
  },
}
