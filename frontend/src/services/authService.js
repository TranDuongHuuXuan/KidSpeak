import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'
import { authStore } from '../stores/authStore'

export const authService = {
  async login({ email, password, remember = true }) {
    const response = await apiClient.post(
      API_ENDPOINTS.AUTH.LOGIN,
      { email, password },
      { skipAuth: true },
    )
    const loginData = response?.data

    if (!loginData?.access_token || !loginData?.user_principal) {
      throw new Error('Phản hồi đăng nhập không có thông tin phiên hợp lệ.')
    }

    authStore.setSession(loginData.access_token, loginData.user_principal, remember)
    return loginData
  },

  /** Đăng nhập / đăng ký bằng Google: credential = ID token từ nút "Sign in with Google". */
  async loginWithGoogle({ credential, remember = true }) {
    const response = await apiClient.post(API_ENDPOINTS.AUTH.GOOGLE, { credential }, { skipAuth: true })
    const loginData = response?.data
    if (!loginData?.access_token || !loginData?.user_principal) {
      throw new Error('Phản hồi đăng nhập không có thông tin phiên hợp lệ.')
    }
    authStore.setSession(loginData.access_token, loginData.user_principal, remember)
    return { ...loginData, created: response?.code === '201' }
  },

  async getCurrentUser() {
    const response = await apiClient.get(API_ENDPOINTS.AUTH.ME)
    if (!response?.data?.id || !response.data.role_name) {
      throw new Error('Phản hồi tài khoản hiện tại không hợp lệ.')
    }
    return response.data
  },

  async updateCurrentUser(profile) {
    const response = await apiClient.patch(API_ENDPOINTS.AUTH.ME, profile)
    if (!response?.data?.id) {
      throw new Error('Không thể cập nhật hồ sơ tài khoản.')
    }
    authStore.updateUser(response.data)
    return response.data
  },

  // ── Đổi mật khẩu có xác nhận OTP qua email ──────────────────────────────
  // Trạng thái: { pending, code_active, expires_in, resend_after, sends_left, email } — không bao giờ chứa mã.
  async getChangePasswordStatus() {
    const response = await apiClient.get(API_ENDPOINTS.AUTH.CHANGE_PASSWORD)
    return response.data
  },

  async sendChangePasswordCode({ currentPassword, newPassword, confirmPassword }) {
    const response = await apiClient.post(API_ENDPOINTS.AUTH.CHANGE_PASSWORD_SEND_CODE, {
      current_password: currentPassword,
      new_password: newPassword,
      confirm_password: confirmPassword,
    })
    return response.data
  },

  async resendChangePasswordCode() {
    const response = await apiClient.post(API_ENDPOINTS.AUTH.CHANGE_PASSWORD_RESEND)
    return response.data
  },

  /** Mã đúng → mật khẩu đã đổi, mọi token cũ hết hiệu lực; giao diện đưa người dùng về trang đăng nhập. */
  async verifyChangePasswordCode(code) {
    const response = await apiClient.post(API_ENDPOINTS.AUTH.CHANGE_PASSWORD_VERIFY, { code })
    return response.data
  },

  async register(payload) {
    return apiClient.post(
      API_ENDPOINTS.AUTH.REGISTER,
      payload,
      { skipAuth: true },
    )
  },
}
