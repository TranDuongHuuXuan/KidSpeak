import axios from 'axios'
import { API_BASE_URL, API_TIMEOUT_MS } from '../config/apiUrl'
import { getAccessToken } from './authToken'
import { normalizeApiError } from './apiError'
import { authStore } from '../stores/authStore'

const SYSTEM_BLOCK_CODES = new Set(['SYSTEM_MAINTENANCE', 'FEATURE_MAINTENANCE', 'FEATURE_DISABLED'])

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: API_TIMEOUT_MS,
  headers: {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
  withCredentials: false,
})

apiClient.interceptors.request.use(
  (config) => {
    if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
      // Let the browser set multipart/form-data with its matching boundary.
      config.headers.delete('Content-Type')
    }
    if (!config.skipAuth) {
      const accessToken = getAccessToken()
      if (accessToken) {
        config.headers.set('Authorization', `Bearer ${accessToken}`)
      }
    }

    return config
  },
  (error) => Promise.reject(normalizeApiError(error)),
)

apiClient.interceptors.response.use(
  (response) => response.data,
  (error) => {
    const errorCode = error.response?.data?.code || error.response?.data?.detail?.code
    if (SYSTEM_BLOCK_CODES.has(errorCode)) {
      // Bảo trì toàn hệ thống / chức năng đang bảo trì hoặc bị tắt: router làm mới trạng thái và chuyển trang.
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('kidspeak:system-blocked', { detail: { code: errorCode } }))
      }
    } else if (error.response?.status === 403 && errorCode === 'ACCOUNT_DISABLED') {
      authStore.clear()
      if (typeof window !== 'undefined' && !window.__kidspeakAccountDisabledHandled) {
        window.__kidspeakAccountDisabledHandled = true
        window.dispatchEvent(new Event('kidspeak:auth-expired'))
        window.dispatchEvent(new CustomEvent('kidspeak:account-disabled', {
          detail: { message: error.response.data?.message || error.response.data?.detail?.message },
        }))
      }
    } else if (error.response?.status === 401 && !error.config?.skipAuth) {
      authStore.clear()
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new Event('kidspeak:auth-expired'))
      }
    } else if (error.response?.status === 403 && !error.config?.silentForbidden && typeof window !== 'undefined') {
      // silentForbidden: màn hình tự hiển thị lỗi 403 (ví dụ chủ đề / cấp độ đang khóa).
      window.dispatchEvent(new CustomEvent('kidspeak:api-forbidden', {
        detail: { message: error.response.data?.detail || 'Bạn không có quyền thực hiện thao tác này.' },
      }))
    }

    return Promise.reject(normalizeApiError(error))
  },
)

export default apiClient
