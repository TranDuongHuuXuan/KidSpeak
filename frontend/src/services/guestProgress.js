import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

/**
 * Tiến độ học thử của khách, lưu trên trình duyệt (localStorage) để tải lại trang không mất.
 * Mỗi từ giữ điểm cao nhất kèm "biên nhận" đã ký từ máy chủ; khi khách đăng ký / đăng nhập
 * học sinh, các biên nhận được gửi lên để lưu vào tài khoản (máy chủ kiểm tra chữ ký).
 */
const STORAGE_KEY = 'kidspeak:guest-progress:v1'
const GUEST_ID_KEY = 'kidspeak:guest-id'

/** Mã khách ngẫu nhiên của trình duyệt — chỉ để Admin đếm số khách học thử và tỉ lệ đăng ký. */
export function getGuestId() {
  try {
    let id = localStorage.getItem(GUEST_ID_KEY)
    if (!id || !/^[A-Za-z0-9-]{8,64}$/.test(id)) {
      id = globalThis.crypto?.randomUUID?.() || `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`
      localStorage.setItem(GUEST_ID_KEY, id)
    }
    return id
  } catch {
    return null
  }
}

function read() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}')
    return parsed && typeof parsed.words === 'object' && parsed.words ? parsed : { words: {} }
  } catch {
    return { words: {} }
  }
}

function write(data) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data))
  } catch {
    // Trình duyệt chặn lưu trữ: vẫn học được, chỉ không giữ tiến độ.
  }
}

/** Điểm âm đầu / vần / thanh của lượt chấm: [{ key, score }] → { initial, final, tone }. */
function partsFrom(components) {
  const parts = {}
  for (const item of components || []) {
    if (['initial', 'final', 'tone'].includes(item?.key) && Number.isFinite(item.score)) parts[item.key] = item.score
  }
  return Object.keys(parts).length ? parts : null
}

export function recordGuestResult({ lessonId, vocabularyId, word, overall, receipt, components }) {
  const data = read()
  const key = String(vocabularyId)
  const current = data.words[key]
  const better = !current || overall >= (current.best ?? -1)
  data.words[key] = {
    lessonId: String(lessonId),
    word,
    attempts: (current?.attempts || 0) + 1,
    best: better ? overall : current.best,
    receipt: better ? receipt : current.receipt,
    parts: better ? partsFrom(components) : (current.parts || null),
    at: Date.now(),
  }
  write(data)
  return data.words[key]
}

export function getGuestWordProgress(vocabularyId) {
  return read().words[String(vocabularyId)] || null
}

/** { practiced, average } của một chủ đề học thử. */
export function getGuestLessonProgress(lessonId) {
  const items = Object.values(read().words).filter((item) => item.lessonId === String(lessonId))
  const average = items.length ? Math.round(items.reduce((sum, item) => sum + (item.best || 0), 0) / items.length) : null
  return { practiced: items.length, average }
}

export function getGuestPracticedCount() {
  return Object.keys(read().words).length
}

export function clearGuestProgress() {
  try {
    localStorage.removeItem(STORAGE_KEY)
  } catch {
    // bỏ qua
  }
}

let importing = null

/**
 * Có kết quả học thử → gửi lên tài khoản học sinh đang đăng nhập rồi xóa khỏi trình duyệt.
 * Trả { imported, words } hoặc null khi không có gì để lưu. Lỗi mạng → giữ lại để lần sau thử tiếp.
 */
export function importGuestProgressIfAny() {
  if (importing) return importing
  const receipts = Object.values(read().words).map((item) => item.receipt).filter(Boolean)
  if (!receipts.length) return Promise.resolve(null)
  importing = apiClient
    .post(API_ENDPOINTS.GUEST_PROGRESS_IMPORT, { receipts, guest_id: getGuestId() })
    .then((response) => {
      clearGuestProgress()
      return response?.data || { imported: 0, words: [] }
    })
    .catch((error) => {
      // Biên nhận bị từ chối hết (400/422) thì bỏ đi; lỗi khác giữ lại.
      if (error?.status === 400 || error?.status === 422) clearGuestProgress()
      return null
    })
    .finally(() => {
      importing = null
    })
  return importing
}
