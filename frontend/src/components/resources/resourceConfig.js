// Cấu hình dùng chung cho Kho học liệu (Expert) và Duyệt học liệu (Admin).
// apiType / accept / hint khớp với kiểm tra file ở backend (app/service/learning_resource_file.py).
export const RESOURCE_TYPES = [
  { key: 'document', apiType: 'DOCUMENT', label: 'Tài liệu', tone: 'blue', needsApproval: false, accept: '.pdf,.docx,.pptx,.txt', hint: 'PDF, DOCX, PPTX, TXT · tối đa 20 MB' },
  { key: 'sheet', apiType: 'SPREADSHEET', label: 'Bảng tính', tone: 'emerald', needsApproval: false, accept: '.xlsx,.xls,.csv', hint: 'XLSX, XLS, CSV · tối đa 20 MB' },
  { key: 'image', apiType: 'IMAGE', label: 'Hình ảnh', tone: 'violet', needsApproval: true, accept: '.jpg,.jpeg,.png,.webp', hint: 'JPG, PNG, WEBP · tối đa 5 MB' },
  { key: 'video', apiType: 'VIDEO', label: 'Video', tone: 'rose', needsApproval: true, accept: '.mp4,.webm,.mov', hint: 'MP4, WEBM, MOV · tối đa 100 MB' },
  { key: 'audio', apiType: 'AUDIO', label: 'Âm thanh', tone: 'amber', needsApproval: true, accept: '.mp3,.wav,.m4a,.ogg,.webm', hint: 'MP3, WAV, M4A, OGG, WEBM · tối đa 25 MB' },
  { key: 'archive', apiType: 'ARCHIVE', label: 'Tệp nén', tone: 'slate', needsApproval: false, accept: '.zip', hint: 'ZIP · tối đa 100 MB' },
]

export const REVIEW_TYPES = RESOURCE_TYPES.filter((type) => type.needsApproval)

export function typeOf(key) {
  return RESOURCE_TYPES.find((type) => type.key === key) || RESOURCE_TYPES[0]
}

export function typeFromApi(apiType) {
  return RESOURCE_TYPES.find((type) => type.apiType === apiType)?.key || 'document'
}

// Trạng thái giao diện ← API (UNUSED | PENDING | APPROVED | REJECTED)
export const STATUS_FROM_API = { UNUSED: 'unused', PENDING: 'pending', APPROVED: 'approved', REJECTED: 'rejected' }
export const STATUS_TO_API = Object.fromEntries(Object.entries(STATUS_FROM_API).map(([api, ui]) => [ui, api]))

export const STATUS_META = {
  none: { label: 'Không cần duyệt', cls: 'bg-slate-100 text-slate-600 ring-slate-500/15' },
  unused: { label: 'Chưa sử dụng', cls: 'bg-slate-100 text-slate-600 ring-slate-500/15' },
  pending: { label: 'Chờ duyệt', cls: 'bg-amber-50 text-amber-700 ring-amber-600/20' },
  approved: { label: 'Đã duyệt', cls: 'bg-emerald-50 text-emerald-700 ring-emerald-600/15' },
  rejected: { label: 'Từ chối', cls: 'bg-rose-50 text-rose-700 ring-rose-600/15' },
}

// "Chủ đề X" | "Từ vựng Y (Bài học · Chủ đề X)" | "Bài học Z (Chủ đề X)"
export function describeTarget(usage) {
  if (!usage) return ''
  const name = usage.target_name || `#${usage.target_id}`
  if (usage.target_type === 'CATEGORY') return `Chủ đề ${name}`
  if (usage.target_type === 'LESSON') return `Bài học ${name}${usage.category_name ? ` (Chủ đề ${usage.category_name})` : ''}`
  const where = [usage.lesson_title, usage.category_name && `Chủ đề ${usage.category_name}`].filter(Boolean).join(' · ')
  return `Từ vựng ${name}${where ? ` (${where})` : ''}`
}

// Backend trả datetime UTC không kèm múi giờ → thêm 'Z' để trình duyệt đổi sang giờ địa phương
function toDate(value) {
  if (!value) return null
  const text = String(value)
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(text) ? text : `${text}Z`)
}

export function formatSize(bytes) {
  if (!bytes) return '0 KB'
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export function formatDate(value) {
  const date = toDate(value)
  return date ? date.toLocaleDateString('vi-VN') : '—'
}

export function formatDateTime(value) {
  const date = toDate(value)
  return date
    ? date.toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' })
    : '—'
}

const TONE_COLORS = {
  violet: ['#8b5cf6', '#c4b5fd'],
  rose: ['#f43f5e', '#fda4af'],
  amber: ['#f59e0b', '#fcd34d'],
  blue: ['#3b82f6', '#93c5fd'],
  emerald: ['#10b981', '#6ee7b7'],
  slate: ['#64748b', '#cbd5e1'],
}

// Ảnh SVG thay thế khi chưa có ảnh thật
export function placeholderImage(label, tone = 'violet') {
  const [a, b] = TONE_COLORS[tone] || TONE_COLORS.violet
  const safe = String(label).replace(/[<>&"]/g, '')
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs><rect width="640" height="400" fill="url(#g)"/><text x="320" y="215" font-family="sans-serif" font-size="44" font-weight="700" fill="#fff" text-anchor="middle">${safe}</text></svg>`
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`
}
