import { reactive } from 'vue'
import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { FEATURE_STATES, featureForRoute } from '../config/systemFeatures'

/**
 * Trạng thái hệ thống (bảo trì toàn hệ thống + trạng thái từng chức năng).
 * Đọc từ GET /system/status khi vào trang cần đăng nhập và làm mới mỗi 60 giây.
 * Admin luôn được bỏ qua — các hàm kiểm tra nhận role để quyết định.
 */
const POLL_MS = 60_000
const STALE_MS = 30_000

const state = reactive({
  loaded: false,
  maintenance: { enabled: false, message: '', until: null },
  account: { allow_registration: true, allow_teacher_requests: true },
  security: { password_min_length: 8 },
  banner: null,
  features: {},
  loadedAt: 0,
})

let inflight = null
let pollTimer = null

function apply(data) {
  state.maintenance = {
    enabled: Boolean(data?.maintenance?.enabled),
    message: data?.maintenance?.message || '',
    until: data?.maintenance?.until || null,
  }
  state.account = {
    allow_registration: data?.account?.allow_registration !== false,
    allow_teacher_requests: data?.account?.allow_teacher_requests !== false,
  }
  state.security = {
    password_min_length: Math.max(8, Number(data?.security?.password_min_length) || 8),
  }
  state.banner = data?.banner && typeof data.banner === 'object' && data.banner.message ? data.banner : null
  state.features = data?.features && typeof data.features === 'object' ? data.features : {}
  state.loaded = true
  state.loadedAt = Date.now()
}

export const systemStatusStore = {
  state,

  /** Tải trạng thái; force=false thì dùng lại dữ liệu còn mới. Lỗi mạng → giữ dữ liệu cũ (mặc định: mọi thứ hoạt động). */
  async load({ force = false } = {}) {
    if (!force && state.loaded && Date.now() - state.loadedAt < STALE_MS) return state
    if (!inflight) {
      inflight = apiClient
        .get(API_ENDPOINTS.SYSTEM_STATUS, { skipAuth: true })
        .then((response) => apply(response?.data))
        .catch(() => {})
        .finally(() => { inflight = null })
    }
    await inflight
    return state
  },

  startPolling() {
    if (pollTimer || typeof window === 'undefined') return
    pollTimer = window.setInterval(() => {
      void this.load({ force: true }).then(() => {
        window.dispatchEvent(new Event('kidspeak:system-status'))
      })
    }, POLL_MS)
  },

  stopPolling() {
    if (pollTimer) window.clearInterval(pollTimer)
    pollTimer = null
  },

  isSystemMaintenance(role) {
    return role !== 'ADMIN' && state.maintenance.enabled
  },

  feature(key) {
    return state.features[key] || null
  },

  featureState(key, role) {
    if (role === 'ADMIN') return FEATURE_STATES.ACTIVE
    const feature = state.features[key]
    // GUEST (Học thử): trang công khai, áp dụng cho mọi người kể cả học sinh đã đăng nhập.
    if (!feature || (role && feature.role && !['ALL', 'GUEST'].includes(feature.role) && feature.role !== role)) return FEATURE_STATES.ACTIVE
    return feature.state || FEATURE_STATES.ACTIVE
  },

  routeState(routeName, role) {
    const key = featureForRoute(routeName)
    return key ? this.featureState(key, role) : FEATURE_STATES.ACTIVE
  },

  /** Dùng trong test. */
  reset() {
    this.stopPolling()
    inflight = null
    apply({})
    state.loaded = false
    state.loadedAt = 0
  },
}
