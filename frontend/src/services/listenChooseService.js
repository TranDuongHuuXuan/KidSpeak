import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

/**
 * Trò «Nghe và chọn» (học thử): nghe một từ rồi chọn hình đúng giữa 2 từ dễ nhầm (n/l, s/x, tr/ch, hỏi/ngã).
 *
 *   GET /guest/listen-choose                   → { groups: [{ key, title, hint }], pairs: [{ group, words: [w, w] }] }
 *   GET /guest/listen-choose/audio/{wordKey}   → { url }  (audio đọc mẫu, URL có hạn dùng)
 *
 * Luật chơi, chấm đúng/sai và điểm chạy hoàn toàn trên trình duyệt (không gọi AI, không lưu gì lên máy chủ).
 */

export const ROUNDS_PER_GAME = 8
const BEST_SCORE_KEY = 'kidspeak:listen-choose:best'
// URL audio do MinIO ký có hạn dùng → chỉ nhớ trong một khoảng ngắn.
const AUDIO_URL_TTL_MS = 10 * 60 * 1000
const audioUrlCache = new Map()

export async function fetchListenChooseGame() {
  const response = await apiClient.get(API_ENDPOINTS.GUEST_LISTEN_CHOOSE, { skipAuth: true, silentForbidden: true })
  const data = response?.data || {}
  return {
    groups: (data.groups || []).map((group) => ({ key: group.key, title: group.title, hint: group.hint || '' })),
    pairs: (data.pairs || [])
      .filter((pair) => Array.isArray(pair.words) && pair.words.length === 2)
      .map((pair) => ({ group: pair.group, words: pair.words.map((word) => ({ ...word })) })),
  }
}

export async function fetchWordAudioUrl(wordKey, now = Date.now()) {
  const cached = audioUrlCache.get(wordKey)
  if (cached && now - cached.at < AUDIO_URL_TTL_MS) return cached.url
  const response = await apiClient.get(
    `${API_ENDPOINTS.GUEST_LISTEN_CHOOSE}/audio/${encodeURIComponent(wordKey)}`,
    { skipAuth: true, silentForbidden: true },
  )
  const url = response?.data?.url
  if (!url) throw new Error('Không có audio.')
  audioUrlCache.set(wordKey, { url, at: now })
  return url
}

export function clearAudioUrlCache() {
  audioUrlCache.clear()
}

function shuffle(items, random) {
  const list = [...items]
  for (let i = list.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1))
    ;[list[i], list[j]] = [list[j], list[i]]
  }
  return list
}

/**
 * Tạo các câu hỏi cho một lượt chơi từ những nhóm bé chọn.
 * Mỗi câu: một cặp từ, từ được đọc (answer) và 2 lựa chọn đã xáo thứ tự.
 * Cặp từ không lặp lại cho tới khi đã dùng hết các cặp.
 */
export function buildRounds(pairs, groupKeys, count = ROUNDS_PER_GAME, random = Math.random) {
  const pool = pairs.filter((pair) => !groupKeys?.length || groupKeys.includes(pair.group))
  if (!pool.length) return []
  const rounds = []
  let deck = []
  while (rounds.length < count) {
    if (!deck.length) deck = shuffle(pool, random)
    const pair = deck.pop()
    const answer = pair.words[Math.floor(random() * 2)]
    rounds.push({ group: pair.group, answer, options: shuffle(pair.words, random) })
  }
  return rounds
}

export function starsFor(correct, total) {
  if (!total) return 0
  const ratio = correct / total
  if (ratio >= 0.9) return 3
  if (ratio >= 0.6) return 2
  return 1
}

export function getBestScore() {
  try {
    const value = Number(localStorage.getItem(BEST_SCORE_KEY))
    return Number.isFinite(value) && value > 0 ? value : 0
  } catch {
    return 0
  }
}

/** Lưu điểm cao nhất trên máy; trả về true nếu đây là kỷ lục mới. */
export function saveBestScore(score) {
  const best = getBestScore()
  if (score <= best) return false
  try {
    localStorage.setItem(BEST_SCORE_KEY, String(score))
  } catch {
    // Trình duyệt chặn lưu trữ → bỏ qua, trò chơi vẫn chạy bình thường.
  }
  return true
}
