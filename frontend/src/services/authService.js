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

  // ── Quên mật khẩu (không cần đăng nhập) ────────────────────────────────
  // Phản hồi như nhau dù email có tài khoản hay không: { email (đã che), expires_in, resend_after }.
  async sendForgotPasswordCode(email) {
    const response = await apiClient.post(API_ENDPOINTS.AUTH.FORGOT_PASSWORD_SEND_CODE, { email }, { skipAuth: true })
    return response.data
  },

  /** Mã đúng → { reset_token, expires_in }: phiếu dùng một lần để đặt mật khẩu mới. */
  async verifyForgotPasswordCode({ email, code }) {
    const response = await apiClient.post(API_ENDPOINTS.AUTH.FORGOT_PASSWORD_VERIFY, { email, code }, { skipAuth: true })
    return response.data
  },

  /**
   * Đặt mật khẩu mới. Có access_token → lưu phiên (đăng nhập luôn), loggedIn = true;
   * không có (vd. hệ thống đang bảo trì) → loggedIn = false kèm notice.
   */
  async resetForgottenPassword({ resetToken, newPassword, confirmPassword, remember = true }) {
    const response = await apiClient.post(API_ENDPOINTS.AUTH.FORGOT_PASSWORD_RESET, {
      reset_token: resetToken,
      new_password: newPassword,
      confirm_password: confirmPassword,
    }, { skipAuth: true })
    const result = response?.data || {}
    if (result.access_token && result.user_principal) {
      authStore.setSession(result.access_token, result.user_principal, remember)
      return { ...result, loggedIn: true }
    }
    return { ...result, loggedIn: false }
  },

  async register(payload) {
    return apiClient.post(
      API_ENDPOINTS.AUTH.REGISTER,
      payload,
      { skipAuth: true },
    )
  },
}
