import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../../services/authService', () => ({
  authService: {
    getChangePasswordStatus: vi.fn(),
    sendChangePasswordCode: vi.fn(),
    resendChangePasswordCode: vi.fn(),
    verifyChangePasswordCode: vi.fn(),
  },
}))

const routerReplace = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ replace: routerReplace }) }))
vi.mock('../../stores/authStore', () => ({ authStore: { clear: vi.fn() } }))
vi.mock('../../composable/useToast', () => ({ toast: { success: vi.fn() } }))

const { authService } = await import('../../services/authService')
const { authStore } = await import('../../stores/authStore')
const { toast } = await import('../../composable/useToast')
const ChangePasswordPanel = (await import('./ChangePasswordPanel.vue')).default

const idle = { pending: false, code_active: false, expires_in: 0, resend_after: 0, sends_left: 5, email: 'st*****@kidspeak.test' }
const sent = { pending: true, code_active: true, expires_in: 300, resend_after: 60, sends_left: 4, email: 'st*****@kidspeak.test' }

function apiError(message, code, detail = {}) {
  return Object.assign(new Error(message), { code, data: { detail: { code, message, ...detail } } })
}

async function fillPasswords(wrapper, { current = 'matkhau123', next = 'matkhaumoi456', confirm = next } = {}) {
  const inputs = wrapper.findAll('input')
  await inputs[0].setValue(current)
  await inputs[1].setValue(next)
  await inputs[2].setValue(confirm)
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.clearAllMocks()
  authService.getChangePasswordStatus.mockResolvedValue(idle)
})

afterEach(() => {
  vi.useRealTimers()
})

describe('ChangePasswordPanel', () => {
  it('kiểm tra mật khẩu mới ngay trên giao diện', async () => {
    const wrapper = mount(ChangePasswordPanel)
    await flushPromises()
    await fillPasswords(wrapper, { next: 'chiconchu' })
    await wrapper.find('form').trigger('submit')
    expect(wrapper.text()).toContain('cả chữ và số')
    expect(authService.sendChangePasswordCode).not.toHaveBeenCalled()

    await fillPasswords(wrapper, { confirm: 'khacnhau999' })
    await wrapper.find('form').trigger('submit')
    expect(wrapper.text()).toContain('không khớp')
  })

  it('gửi mã rồi chuyển sang bước nhập OTP có đếm ngược gửi lại', async () => {
    authService.sendChangePasswordCode.mockResolvedValue(sent)
    const wrapper = mount(ChangePasswordPanel)
    await flushPromises()
    await fillPasswords(wrapper)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(authService.sendChangePasswordCode).toHaveBeenCalledWith({
      currentPassword: 'matkhau123', newPassword: 'matkhaumoi456', confirmPassword: 'matkhaumoi456',
    })
    expect(wrapper.text()).toContain('st*****@kidspeak.test')
    expect(wrapper.text()).toContain('Gửi lại mã (60s)')
    expect(wrapper.text()).toContain('5:00')

    await vi.advanceTimersByTimeAsync(10_000)
    expect(wrapper.text()).toContain('Gửi lại mã (50s)')
    expect(wrapper.text()).toContain('4:50')
  })

  it('hiển thị lỗi sai mật khẩu hiện tại từ máy chủ', async () => {
    authService.sendChangePasswordCode.mockRejectedValue(apiError('Mật khẩu hiện tại không đúng.', 'WRONG_CURRENT_PASSWORD'))
    const wrapper = mount(ChangePasswordPanel)
    await flushPromises()
    await fillPasswords(wrapper)
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toBe('Mật khẩu hiện tại không đúng.')
  })

  it('mở thẳng bước OTP khi đang có yêu cầu chờ; mã đúng → toast, đăng xuất, về trang đăng nhập', async () => {
    authService.getChangePasswordStatus.mockResolvedValue({ ...sent, resend_after: 0 })
    authService.verifyChangePasswordCode.mockResolvedValue({ access_token: 'new' })
    const wrapper = mount(ChangePasswordPanel)
    await flushPromises()

    const otp = wrapper.find('input[autocomplete="one-time-code"]')
    await otp.setValue('12a3456')
    expect(otp.element.value).toBe('123456')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(authService.verifyChangePasswordCode).toHaveBeenCalledWith('123456')
    expect(toast.success).toHaveBeenCalledWith(
      'Đã đổi mật khẩu thành công', 'Vui lòng đăng nhập lại bằng mật khẩu mới.', expect.anything(),
    )
    expect(authStore.clear).toHaveBeenCalledTimes(1)
    expect(routerReplace).toHaveBeenCalledWith({ name: 'Login' })
  })

  it('mã sai thì báo số lần còn lại; mã bị hủy thì khóa ô nhập và cho gửi lại', async () => {
    authService.getChangePasswordStatus.mockResolvedValue({ ...sent, resend_after: 0 })
    authService.verifyChangePasswordCode
      .mockRejectedValueOnce(apiError('Mã xác nhận không đúng. Bạn còn 4 lần thử.', 'CODE_INVALID', { attempts_left: 4 }))
      .mockRejectedValueOnce(apiError('Bạn đã nhập sai mã 5 lần nên mã đã bị hủy.', 'TOO_MANY_ATTEMPTS'))
    authService.resendChangePasswordCode.mockResolvedValue(sent)
    const wrapper = mount(ChangePasswordPanel)
    await flushPromises()

    const otp = () => wrapper.find('input[autocomplete="one-time-code"]')
    await otp().setValue('111111')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('còn 4 lần thử')

    await otp().setValue('222222')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(otp().attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Mã không còn hiệu lực')

    const resend = wrapper.findAll('button').find((b) => b.text() === 'Gửi lại mã')
    await resend.trigger('click')
    await flushPromises()
    expect(authService.resendChangePasswordCode).toHaveBeenCalledTimes(1)
    expect(otp().attributes('disabled')).toBeUndefined()
    expect(wrapper.text()).toContain('Gửi lại mã (60s)')
  })

  it('khóa đổi mật khẩu với tài khoản đăng nhập bằng Google (máy chủ báo locked)', async () => {
    authService.getChangePasswordStatus.mockResolvedValue({ ...idle, locked: true, locked_reason: 'GOOGLE_ACCOUNT' })
    const wrapper = mount(ChangePasswordPanel)
    await flushPromises()
    expect(wrapper.find('[data-test="password-locked"]').text()).toContain('Google')
    expect(wrapper.find('form').exists()).toBe(false)
  })

  it('tài khoản Google (auth_provider) → khóa ngay, không gọi API', async () => {
    authStore.user = { auth_provider: 'GOOGLE' }
    try {
      const wrapper = mount(ChangePasswordPanel)
      await flushPromises()
      expect(wrapper.find('[data-test="password-locked"]').exists()).toBe(true)
      expect(authService.getChangePasswordStatus).not.toHaveBeenCalled()
    } finally {
      delete authStore.user
    }
  })
})
