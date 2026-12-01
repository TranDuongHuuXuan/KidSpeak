const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim()

export const API_BASE_URL = (
  configuredApiBaseUrl || 'http://localhost:8000/api'
).replace(/\/+$/, '')

const configuredTimeout = Number(import.meta.env.VITE_API_TIMEOUT_MS || 15000)

if (!Number.isFinite(configuredTimeout) || configuredTimeout <= 0) {
  throw new Error('VITE_API_TIMEOUT_MS phải là số dương.')
}

export const API_TIMEOUT_MS = configuredTimeout

/**
 * URL WebSocket chat: ưu tiên VITE_WS_URL; nếu không có thì suy ra từ API_BASE_URL
 * (http→ws, https→wss; đường dẫn tương đối như "/api" dùng host hiện tại).
 */
export function resolveChatSocketUrl(apiBaseUrl = API_BASE_URL, location = globalThis.location) {
  const configured = import.meta.env.VITE_WS_URL?.trim()
  if (configured) return configured
  const base = new URL(apiBaseUrl, location?.href || 'http://localhost/')
  base.protocol = base.protocol === 'https:' ? 'wss:' : 'ws:'
  base.pathname = `${base.pathname.replace(/\/+$/, '')}/ws/chat`
  base.search = ''
  base.hash = ''
  return base.toString()
}
