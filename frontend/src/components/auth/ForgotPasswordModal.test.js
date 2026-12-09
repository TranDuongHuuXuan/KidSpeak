import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../../services/authService', () => ({
  authService: {
    sendForgotPasswordCode: vi.fn(),
    verifyForgotPasswordCode: vi.fn(),
    resetForgottenPassword: vi.fn(),
  },
}))
vi.mock('../../stores/systemStatusStore', () => ({
  systemStatusStore: { state: { security: { password_min_length: 8 } } },
}))

const { authService } = await import('../../services/authService')
const ForgotPasswordModal = (await import('./ForgotPasswordModal.vue')).default

const sent = { email: 'st*****@kidspeak.test', expires_in: 300, resend_after: 60 }

function apiError(message, code, data = {}) {
  return Object.assign(new Error(message), { code, data: { success: false, code, message, ...data } })
}

let wrapper

function mountModal(props = {}) {
  wrapper = mount(ForgotPasswordModal, {
    props: { modelValue: true, initialEmail: '', ...props },
    attachTo: document.body,
  })
  return wrapper
}

const dialog = () => document.body.querySelector('[role="dialog"]')
const input = (id) => document.getElementById(id)
async function setInput(id, value) {
  const el = input(id)
  el.value = value
  el.dispatchEvent(new Event('input'))
  await flushPromises()
}
async function submit() {
  dialog().querySelector('form').dispatchEvent(new Event('submit'))
  await flushPromises()
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.clearAllMocks()
  authService.sendForgotPasswordCode.mockResolvedValue(sent)
  authService.verifyForgotPasswordCode.mockResolvedValue({ reset_token: 'phieu-123', expires_in: 600 })
  authService.resetForgottenPassword.mockResolvedValue({ loggedIn: true, access_token: 't' })
})

afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

describe('ForgotPasswordModal', () => {
  it('đi hết 3 bước: email → mã OTP → mật khẩu mới rồi báo thành công', async () => {
    mountModal({ initialEmail: 'student@kidspeak.test', remember: false })
    await flushPromises()
    expect(input('forgot-email').value).toBe('student@kidspeak.test')

    await submit()
    expect(authService.sendForgotPasswordCode).toHaveBeenCalledWith('student@kidspeak.test')
    expect(dialog().textContent).toContain('Nhập mã xác nhận')
    expect(dialog().textContent).toContain('Gửi lại mã sau 60 giây')
    expect(dialog().textContent).toContain('5:00')

    await setInput('forgot-code', '12a34 56')
    expect(input('forgot-code').value).toBe('123456')
    await submit()
    expect(authService.verifyForgotPasswordCode).toHaveBeenCalledWith({ email: 'student@kidspeak.test', code: '123456' })
    expect(dialog().textContent).toContain('Đặt mật khẩu mới')

    await setInput('forgot-next', 'matkhaumoi456')
    await setInput('forgot-confirm', 'matkhaumoi456')
    await submit()
    expect(authService.resetForgottenPassword).toHaveBeenCalledWith({
      resetToken: 'phieu-123', newPassword: 'matkhaumoi456', confirmPassword: 'matkhaumoi456', remember: false,
    })
    expect(wrapper.emitted('success')[0][0]).toMatchObject({ loggedIn: true })
    expect(wrapper.emitted('update:modelValue').at(-1)).toEqual([false])
  })

  it('kiểm tra email và mật khẩu ngay trên giao diện', async () => {
    mountModal()
    await flushPromises()
    await setInput('forgot-email', 'khong-hop-le')
    await submit()
    expect(dialog().textContent).toContain('chưa đúng định dạng')
    expect(authService.sendForgotPasswordCode).not.toHaveBeenCalled()

    await setInput('forgot-email', 'student@kidspeak.test')
    await submit()
    await setInput('forgot-code', '123456')
    await submit()
    await setInput('forgot-next', 'chiconchu')
    await setInput('forgot-confirm', 'chiconchu')
    await submit()
    expect(dialog().textContent).toContain('cả chữ và số')
    await setInput('forgot-next', 'matkhau123')
    await setInput('forgot-confirm', 'matkhau999')
    await submit()
    expect(dialog().textContent).toContain('không khớp')
    expect(authService.resetForgottenPassword).not.toHaveBeenCalled()
  })

  it('email chưa đăng ký → báo lỗi và ở lại bước nhập email', async () => {
    authService.sendForgotPasswordCode.mockRejectedValueOnce(
      apiError('Email này chưa được đăng ký tài khoản KidSpeak. Vui lòng kiểm tra lại.', 'EMAIL_NOT_FOUND'),
    )
    mountModal({ initialEmail: 'khongco@kidspeak.test' })
    await flushPromises()
    await submit()
    expect(dialog().textContent).toContain('chưa được đăng ký')
    expect(input('forgot-email')).not.toBeNull()
    expect(input('forgot-code')).toBeNull()
  })

  it('mã sai hiển thị lỗi từ máy chủ và cho nhập lại', async () => {
    authService.verifyForgotPasswordCode.mockRejectedValueOnce(
      apiError('Mã xác nhận không đúng. Bạn còn 4 lần thử.', 'CODE_INVALID', { attempts_left: 4 }),
    )
    mountModal({ initialEmail: 'student@kidspeak.test' })
    await flushPromises()
    await submit()
    await setInput('forgot-code', '000000')
    await submit()
    expect(dialog().textContent).toContain('Bạn còn 4 lần thử')
    expect(input('forgot-code').value).toBe('')
  })

  it('gửi lại mã sau khi hết thời gian chờ', async () => {
    mountModal({ initialEmail: 'student@kidspeak.test' })
    await flushPromises()
    await submit()
    const resend = () => [...dialog().querySelectorAll('button')].find((b) => b.textContent.includes('Gửi lại mã'))
    expect(resend().disabled).toBe(true)
    vi.advanceTimersByTime(61_000)
    await flushPromises()
    expect(resend().disabled).toBe(false)
    resend().click()
    await flushPromises()
    expect(authService.sendForgotPasswordCode).toHaveBeenCalledTimes(2)
    expect(dialog().textContent).toContain('Đã gửi mã mới')
  })

  it('phiếu hết hạn → quay lại bước nhập email', async () => {
    authService.resetForgottenPassword.mockRejectedValueOnce(
      apiError('Phiên đặt lại mật khẩu đã hết hạn.', 'RESET_SESSION_EXPIRED'),
    )
    mountModal({ initialEmail: 'student@kidspeak.test' })
    await flushPromises()
    await submit()
    await setInput('forgot-code', '123456')
    await submit()
    await setInput('forgot-next', 'matkhaumoi456')
    await setInput('forgot-confirm', 'matkhaumoi456')
    await submit()
    expect(input('forgot-email')).not.toBeNull()
    expect(dialog().textContent).toContain('đã hết hạn')
    expect(wrapper.emitted('success')).toBeUndefined()
  })
})
