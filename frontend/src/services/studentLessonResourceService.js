import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

/**
 * Tài liệu đính kèm của bài trong trang luyện tập (giảng viên đính, Admin đã duyệt).
 *
 *   GET /student/lessons/{id}/resources → [{ id, name, resource_type, mime_type, file_size,
 *                                            scope: CATEGORY|LESSON|VOCABULARY, vocabulary_ids, url, download_url }]
 *
 * url / download_url là link ký có hạn dùng của kho media.
 */

// Định dạng trình duyệt xem trực tiếp được; còn lại (docx, pptx, xlsx, zip...) chỉ tải về.
const VIEWABLE_MIME = ['application/pdf', 'text/plain']

export function resourceKind(item) {
  const type = String(item.resourceType || '').toUpperCase()
  if (type === 'AUDIO' || type === 'VIDEO' || type === 'IMAGE') return type.toLowerCase()
  return VIEWABLE_MIME.includes(item.mimeType) ? 'viewable' : 'download'
}

export function fileExtension(item) {
  const match = /\.([a-z0-9]{1,5})(?:$|\?)/i.exec(new URL(item.url, 'https://x').pathname)
  return match ? match[1].toUpperCase() : ''
}

export function formatFileSize(bytes) {
  const size = Number(bytes) || 0
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`
  return `${(size / (1024 * 1024)).toFixed(1).replace('.0', '')} MB`
}

function normalize(item) {
  return {
    id: item.id,
    name: item.name,
    resourceType: item.resource_type,
    mimeType: item.mime_type || '',
    fileSize: item.file_size || 0,
    scope: item.scope,
    vocabularyIds: (item.vocabulary_ids || []).map(String),
    url: item.url,
    downloadUrl: item.download_url || item.url,
  }
}

export async function fetchLessonResources(lessonId) {
  const response = await apiClient.get(`${API_ENDPOINTS.STUDENT_LESSONS}/${encodeURIComponent(lessonId)}/resources`)
  return (response?.data || []).map(normalize)
}

/** Tài liệu đính ở chủ đề / bài học — hiện ở trang danh sách từ vựng của chủ đề. */
export function topicResources(resources) {
  return resources.filter((item) => item.scope !== 'VOCABULARY')
}

/** Tài liệu đính vào một từ vựng — hiện ở thẻ từ đó và trang luyện từ đó. */
export function wordResources(resources, wordId) {
  const id = String(wordId)
  return resources.filter((item) => item.scope === 'VOCABULARY' && item.vocabularyIds.includes(id))
}
