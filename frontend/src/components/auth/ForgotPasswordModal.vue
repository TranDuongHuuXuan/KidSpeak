<script setup>
/**
 * Quên mật khẩu 3 bước trong một cửa sổ: nhập email → nhập mã OTP → đặt mật khẩu mới.
 * Đặt xong máy chủ trả phiên đăng nhập; LoginView nhận sự kiện "success" và chuyển tới trang chủ theo vai trò.
 */
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { authService } from '../../services/authService'
import { systemStatusStore } from '../../stores/systemStatusStore'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  initialEmail: { type: String, default: '' },
  remember: { type: Boolean, default: true },
})
const emit = defineEmits(['update:modelValue', 'success'])

const OTP_LENGTH = 6
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

const step = ref('email') // 'email' | 'otp' | 'password'
const busy = ref(false)
const email = ref('')
const maskedEmail = ref('')
const code = ref('')
const resetToken = ref('')
const passwords = ref({ next: '', confirm: '' })
const show = ref({ next: false, confirm: false })
const errorMessage = ref('')
const infoMessage = ref('')
const resendDeadline = ref(0)
const expiresDeadline = ref(0)
const now = ref(Date.now())
let timer = null

const minLength = computed(() => Math.max(8, Number(systemStatusStore.state.security?.password_min_length) || 8))
const resendSeconds = computed(() => Math.max(0, Math.ceil((resendDeadline.value - now.value) / 1000)))
const expiresSeconds = computed(() => Math.max(0, Math.ceil((expiresDeadline.value - now.value) / 1000)))
const expiresLabel = computed(() => {
  const total = expiresSeconds.value
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
})
const titles = {
  email: 'Quên mật khẩu',
  otp: 'Nhập mã xác nhận',
  password: 'Đặt mật khẩu mới',
}
const stepIndex = computed(() => ['email', 'otp', 'password'].indexOf(step.value))

const passwordFields = computed(() => [
  { key: 'next', label: 'Mật khẩu mới', hint: `Ít nhất ${minLength.value} ký tự, có cả chữ và số` },
  { key: 'confirm', label: 'Nhập lại mật khẩu mới' },
])

function resetState() {
  step.value = 'email'
  busy.value = false
  email.value = props.initialEmail.trim()
  maskedEmail.value = ''
  code.value = ''
  resetToken.value = ''
  passwords.value = { next: '', confirm: '' }
  show.value = { next: false, confirm: false }
  errorMessage.value = ''
  infoMessage.value = ''
  resendDeadline.value = 0
  expiresDeadline.value = 0
}

const FIRST_FIELD = { email: 'forgot-email', otp: 'forgot-code', password: 'forgot-next' }

function focusFirst() {
  void nextTick(() => document.getElementById(FIRST_FIELD[step.value])?.focus())
}

watch(() => props.modelValue, (open) => {
  window.clearInterval(timer)
  timer = null
  if (!open) return
  resetState()
  now.value = Date.now()
  timer = window.setInterval(() => { now.value = Date.now() }, 1000)
  focusFirst()
}, { immediate: true })

onBeforeUnmount(() => window.clearInterval(timer))

function close() {
  if (busy.value) return
  emit('update:modelValue', false)
}

function goTo(next) {
  step.value = next
  errorMessage.value = ''
  focusFirst()
}

function retryAfterOf(error) {
  return Number(error?.data?.retry_after ?? error?.data?.detail?.retry_after) || 0
}

function startCountdowns({ resend_after: resendAfter = 0, expires_in: expiresIn = 0 } = {}) {
  const base = Date.now()
  now.value = base
  resendDeadline.value = base + resendAfter * 1000
  expiresDeadline.value = base + expiresIn * 1000
}

// ── Bước 1 & gửi lại mã ────────────────────────────────────────────────────
async function sendCode({ resend = false } = {}) {
  if (busy.value || (resend && resendSeconds.value > 0)) return
  errorMessage.value = ''
  infoMessage.value = ''
  const value = email.value.trim()
  if (!value) {
    errorMessage.value = 'Bạn chưa nhập địa chỉ email.'
    return
  }
  if (!EMAIL_RE.test(value)) {
    errorMessage.value = 'Địa chỉ email chưa đúng định dạng.'
    return
  }
  busy.value = true
  try {
    const result = await authService.sendForgotPasswordCode(value)
    maskedEmail.value = result?.email || value
    startCountdowns(result)
    code.value = ''
    infoMessage.value = resend
      ? `Đã gửi mã mới tới ${maskedEmail.value}. Mã trước đó không còn dùng được.`
      : `Đã gửi mã gồm ${OTP_LENGTH} chữ số tới ${maskedEmail.value}. Kiểm tra cả thư mục Spam nếu chưa thấy.`
    if (step.value !== 'otp') goTo('otp')
  } catch (error) {
    const wait = retryAfterOf(error)
    if (error?.code === 'RESEND_TOO_SOON' || error?.code === 'SEND_LIMIT_REACHED') {
      now.value = Date.now()
      resendDeadline.value = now.value + wait * 1000
      // Vừa yêu cầu mã cho email này (vd. mở lại cửa sổ) → cho nhập mã đã nhận.
      if (step.value === 'email' && error.code === 'RESEND_TOO_SOON') {
        maskedEmail.value = value
        expiresDeadline.value = now.value + 5 * 60 * 1000
        goTo('otp')
      }
    }
    errorMessage.value = error?.message || 'Không thể gửi mã xác nhận. Vui lòng thử lại.'
  } finally {
    busy.value = false
  }
}

// ── Bước 2: xác nhận mã ────────────────────────────────────────────────────
function onCodeInput(event) {
  code.value = String(event.target.value || '').replace(/\D/g, '').slice(0, OTP_LENGTH)
  event.target.value = code.value
}

async function verifyCode() {
  if (busy.value) return
  errorMessage.value = ''
  if (code.value.length !== OTP_LENGTH) {
    errorMessage.value = `Mã xác nhận gồm ${OTP_LENGTH} chữ số.`
    return
  }
  busy.value = true
  try {
    const result = await authService.verifyForgotPasswordCode({ email: email.value.trim(), code: code.value })
    resetToken.value = result?.reset_token || ''
    infoMessage.value = 'Mã xác nhận chính xác. Hãy đặt mật khẩu mới cho tài khoản.'
    goTo('password')
  } catch (error) {
    code.value = ''
    errorMessage.value = error?.message || 'Không thể xác nhận mã. Vui lòng thử lại.'
    infoMessage.value = ''
  } finally {
    busy.value = false
  }
}

// ── Bước 3: mật khẩu mới ───────────────────────────────────────────────────
function localPasswordProblem() {
  const { next, confirm } = passwords.value
  if (next.length < minLength.value) return `Mật khẩu mới cần có ít nhất ${minLength.value} ký tự.`
  if (!/\p{L}/u.test(next) || !/\d/.test(next)) return 'Mật khẩu mới cần có cả chữ và số.'
  if (next !== next.trim()) return 'Mật khẩu mới không được bắt đầu hoặc kết thúc bằng khoảng trắng.'
  if (next !== confirm) return 'Mật khẩu nhập lại không khớp.'
  return ''
}

async function resetPassword() {
  if (busy.value) return
  errorMessage.value = ''
  const problem = localPasswordProblem()
  if (problem) {
    errorMessage.value = problem
    return
  }
  busy.value = true
  try {
    const result = await authService.resetForgottenPassword({
      resetToken: resetToken.value,
      newPassword: passwords.value.next,
      confirmPassword: passwords.value.confirm,
      remember: props.remember,
    })
    busy.value = false
    emit('success', result)
    emit('update:modelValue', false)
  } catch (error) {
    busy.value = false
    if (error?.code === 'RESET_SESSION_EXPIRED') {
      resetToken.value = ''
      passwords.value = { next: '', confirm: '' }
      goTo('email')
    }
    infoMessage.value = ''
    errorMessage.value = error?.message || 'Không thể đặt lại mật khẩu. Vui lòng thử lại.'
  }
}

function submit() {
  if (step.value === 'email') return sendCode()
  if (step.value === 'otp') return verifyCode()
  return resetPassword()
}

const inputClass =
  'h-12 w-full rounded-2xl border-2 border-kids-text/20 bg-kids-surface px-4 text-base text-kids-text ' +
  'placeholder:text-kids-text/50 outline-none transition-colors focus:border-kids-secondary ' +
  'focus:ring-4 focus:ring-kids-secondary/30 disabled:opacity-60'
</script>

<template>
  <Teleport to="body">
    <div
      v-if="modelValue"
      class="fixed inset-0 z-50 flex items-center justify-center bg-kids-text/40 p-4"
      @click.self="close"
      @keydown.esc="close"
    >
      <section
        role="dialog"
        aria-modal="true"
        :aria-label="titles[step]"
        class="flex max-h-[90dvh] w-full max-w-md flex-col overflow-hidden rounded-3xl bg-kids-surface text-kids-text shadow-2xl"
      >
        <header class="flex shrink-0 items-start justify-between gap-3 px-6 pb-2 pt-6">
          <div class="flex flex-col gap-2">
            <ol class="flex items-center gap-1.5" aria-label="Các bước">
              <li
                v-for="(name, index) in ['Email', 'Mã OTP', 'Mật khẩu mới']"
                :key="name"
                class="h-1.5 w-10 rounded-full"
                :class="index <= stepIndex ? 'bg-kids-cta' : 'bg-kids-text/15'"
                :aria-current="index === stepIndex ? 'step' : undefined"
              ><span class="sr-only">{{ name }}</span></li>
            </ol>
            <h2 class="text-2xl font-extrabold">{{ titles[step] }}</h2>
          </div>
          <button
            type="button"
            class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl outline-none transition-colors hover:bg-kids-secondary/20 focus-visible:ring-4 focus-visible:ring-kids-secondary/40 disabled:opacity-50"
            aria-label="Đóng"
            :disabled="busy"
            @click="close"
          >
            <svg viewBox="0 0 24 24" class="h-5 w-5 fill-none stroke-kids-text" stroke-width="2.5"
              stroke-linecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6 6 18" />
            </svg>
          </button>
        </header>

        <form class="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-6 pb-6 pt-2" novalidate @submit.prevent="submit">
          <p v-if="step === 'email'" class="text-sm text-kids-text/80">
            Nhập email bạn dùng để đăng nhập KidSpeak, chúng mình sẽ gửi mã xác nhận để đặt lại mật khẩu.
          </p>

          <p v-if="infoMessage" class="rounded-2xl bg-kids-secondary/15 p-3 text-sm font-medium" role="status">
            {{ infoMessage }}
          </p>
          <p
            v-if="errorMessage"
            class="flex items-start gap-2 rounded-2xl border-2 border-kids-cta bg-kids-cta/10 p-3 text-sm font-medium"
            role="alert"
          >
            <span class="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-kids-cta text-xs font-bold" aria-hidden="true">!</span>
            {{ errorMessage }}
          </p>

          <!-- Bước 1: email -->
          <div v-if="step === 'email'" class="flex flex-col gap-2">
            <label for="forgot-email" class="text-sm font-bold">Email</label>
            <input
              id="forgot-email"
              v-model="email"
              type="email"
              inputmode="email"
              autocomplete="email"
              placeholder="ban@example.com"
              maxlength="255"
              :class="inputClass"
              :disabled="busy"
            />
          </div>

          <!-- Bước 2: mã OTP -->
          <template v-else-if="step === 'otp'">
            <div class="flex flex-col gap-2">
              <label for="forgot-code" class="text-sm font-bold">Mã xác nhận ({{ OTP_LENGTH }} chữ số)</label>
              <input
                id="forgot-code"
                :value="code"
                type="text"
                inputmode="numeric"
                autocomplete="one-time-code"
                placeholder="••••••"
                :maxlength="OTP_LENGTH"
                :class="[inputClass, 'text-center font-mono text-2xl tracking-[0.5em]']"
                :disabled="busy"
                @input="onCodeInput"
              />
              <p class="text-sm text-kids-text/70">
                <template v-if="expiresSeconds > 0">Mã hết hạn sau <strong>{{ expiresLabel }}</strong>.</template>
                <template v-else>Mã đã hết hạn, vui lòng gửi lại mã.</template>
              </p>
            </div>
            <div class="flex flex-wrap items-center justify-between gap-2 text-sm">
              <button
                type="button"
                class="rounded font-bold underline decoration-kids-cta decoration-2 underline-offset-4 outline-none focus-visible:ring-4 focus-visible:ring-kids-secondary/40 disabled:cursor-not-allowed disabled:no-underline disabled:opacity-60"
                :disabled="busy || resendSeconds > 0"
                @click="sendCode({ resend: true })"
              >
                {{ resendSeconds > 0 ? `Gửi lại mã sau ${resendSeconds} giây` : 'Gửi lại mã' }}
              </button>
              <button
                type="button"
                class="rounded font-semibold text-kids-text/70 underline-offset-4 outline-none hover:underline focus-visible:ring-4 focus-visible:ring-kids-secondary/40"
                :disabled="busy"
                @click="goTo('email'); infoMessage = ''"
              >
                Đổi email
              </button>
            </div>
          </template>

          <!-- Bước 3: mật khẩu mới -->
          <template v-else>
            <div v-for="field in passwordFields" :key="field.key" class="flex flex-col gap-2">
              <label :for="`forgot-${field.key}`" class="text-sm font-bold">{{ field.label }}</label>
              <div class="relative">
                <input
                  :id="`forgot-${field.key}`"
                  v-model="passwords[field.key]"
                  :type="show[field.key] ? 'text' : 'password'"
                  autocomplete="new-password"
                  maxlength="72"
                  :class="[inputClass, 'pr-14']"
                  :disabled="busy"
                />
                <button
                  type="button"
                  class="absolute inset-y-0 right-2 my-auto flex h-9 w-9 items-center justify-center rounded-xl outline-none transition-colors hover:bg-kids-secondary/20 focus-visible:ring-4 focus-visible:ring-kids-secondary/40"
                  :aria-label="show[field.key] ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'"
                  :aria-pressed="show[field.key]"
                  @click="show[field.key] = !show[field.key]"
                >
                  <svg viewBox="0 0 24 24" class="h-5 w-5 fill-none stroke-kids-text" stroke-width="2"
                    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <template v-if="!show[field.key]">
                      <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" />
                      <circle cx="12" cy="12" r="3" />
                    </template>
                    <path v-else d="M9.9 5.2A10 10 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6C3.7 8.4 2 12 2 12s3.6 7 10 7a9.7 9.7 0 0 0 4.4-1M3 3l18 18M9.9 9.9a3 3 0 0 0 4.2 4.2" />
                  </svg>
                </button>
              </div>
              <p v-if="field.hint" class="text-xs text-kids-text/60">{{ field.hint }}</p>
            </div>
          </template>

          <button
            type="submit"
            class="mt-2 flex h-12 w-full items-center justify-center gap-2 rounded-2xl bg-kids-cta px-6 text-base font-semibold text-kids-text shadow-md outline-none transition hover:brightness-95 focus-visible:ring-4 focus-visible:ring-kids-secondary/50 active:translate-y-px disabled:cursor-not-allowed disabled:opacity-70"
            :disabled="busy || (step === 'otp' && code.length !== OTP_LENGTH)"
            :aria-busy="busy"
          >
            <svg v-if="busy" viewBox="0 0 24 24" class="h-5 w-5 animate-spin fill-none stroke-kids-text motion-reduce:animate-none"
              stroke-width="3" stroke-linecap="round" aria-hidden="true">
              <path d="M12 3a9 9 0 1 0 9 9" />
            </svg>
            <template v-if="step === 'email'">{{ busy ? 'Đang gửi mã...' : 'Gửi mã xác nhận' }}</template>
            <template v-else-if="step === 'otp'">{{ busy ? 'Đang kiểm tra...' : 'Xác nhận mã' }}</template>
            <template v-else>{{ busy ? 'Đang lưu...' : 'Đặt mật khẩu & đăng nhập' }}</template>
          </button>
        </form>
      </section>
    </div>
  </Teleport>
</template>
