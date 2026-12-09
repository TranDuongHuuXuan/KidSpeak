<script setup>
/**
 * Đổi mật khẩu 2 bước: nhập mật khẩu → nhập mã OTP gửi qua email.
 * Dùng chung cho mọi vai trò (chỉ cần đã đăng nhập). Máy chủ mới là nơi kiểm tra cuối cùng;
 * kiểm tra ở đây chỉ để báo lỗi sớm.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import AdminIcon from '../admin/AdminIcon.vue'
import { authService } from '../../services/authService'
import { authStore } from '../../stores/authStore'
import { toast } from '../../composable/useToast'

const router = useRouter()

const OTP_LENGTH = 6

const step = ref('password') // 'password' | 'otp'
// Tài khoản tạo bằng Google không có mật khẩu → khóa đổi / tạo mật khẩu (máy chủ cũng chặn).
const locked = ref(authStore.user?.auth_provider === 'GOOGLE')
const loadingStatus = ref(!locked.value)
const busy = ref(false)
const form = ref({ current: '', next: '', confirm: '' })
const show = ref({ current: false, next: false, confirm: false })
const code = ref('')
const maskedEmail = ref('')
const errorMessage = ref('')
const infoMessage = ref('')
const codeUsable = ref(false) // false khi mã hết hạn / bị hủy → chỉ còn cách gửi lại
const resendDeadline = ref(0)
const expiresDeadline = ref(0)
const now = ref(Date.now())
let timer = null

const resendSeconds = computed(() => Math.max(0, Math.ceil((resendDeadline.value - now.value) / 1000)))
const expiresSeconds = computed(() => Math.max(0, Math.ceil((expiresDeadline.value - now.value) / 1000)))
const expiresLabel = computed(() => {
  const total = expiresSeconds.value
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
})
const canSubmitCode = computed(() => codeUsable.value && expiresSeconds.value > 0 && code.value.length === OTP_LENGTH && !busy.value)

const passwordFields = [
  { key: 'current', label: 'Mật khẩu hiện tại', autocomplete: 'current-password' },
  { key: 'next', label: 'Mật khẩu mới', autocomplete: 'new-password', hint: 'Ít nhất 8 ký tự, có cả chữ và số' },
  { key: 'confirm', label: 'Nhập lại mật khẩu mới', autocomplete: 'new-password' },
]

function applyStatus(status) {
  if (!status) return
  maskedEmail.value = status.email || maskedEmail.value
  const base = Date.now()
  now.value = base
  resendDeadline.value = base + (status.resend_after || 0) * 1000
  expiresDeadline.value = base + (status.expires_in || 0) * 1000
  codeUsable.value = Boolean(status.code_active)
}

function localPasswordProblem() {
  const { current, next, confirm } = form.value
  if (!current) return 'Vui lòng nhập mật khẩu hiện tại.'
  if (next.length < 8) return 'Mật khẩu mới cần có ít nhất 8 ký tự.'
  if (!/\p{L}/u.test(next) || !/\d/.test(next)) return 'Mật khẩu mới cần có cả chữ và số.'
  if (next !== next.trim()) return 'Mật khẩu mới không được bắt đầu hoặc kết thúc bằng khoảng trắng.'
  if (next === current) return 'Mật khẩu mới phải khác mật khẩu hiện tại.'
  if (next !== confirm) return 'Mật khẩu nhập lại không khớp.'
  return ''
}

function retryAfterOf(error) {
  return Number(error?.data?.detail?.retry_after) || 0
}

function handleError(error, fallback) {
  errorMessage.value = error?.message || fallback
  infoMessage.value = ''
  const errorCode = error?.code
  const wait = retryAfterOf(error)
  if (wait && ['RESEND_TOO_SOON', 'SEND_LIMIT_REACHED'].includes(errorCode)) {
    now.value = Date.now()
    resendDeadline.value = now.value + wait * 1000
  }
  if (['CODE_EXPIRED', 'TOO_MANY_ATTEMPTS', 'CODE_NOT_FOUND'].includes(errorCode)) {
    codeUsable.value = false
    code.value = ''
  }
  if (errorCode === 'CODE_INVALID') code.value = ''
  if (errorCode === 'CHANGE_PASSWORD_RESTART') backToPassword()
}

async function sendCode() {
  if (busy.value) return
  errorMessage.value = ''
  infoMessage.value = ''
  const problem = localPasswordProblem()
  if (problem) {
    errorMessage.value = problem
    return
  }
  busy.value = true
  try {
    const status = await authService.sendChangePasswordCode({
      currentPassword: form.value.current,
      newPassword: form.value.next,
      confirmPassword: form.value.confirm,
    })
    applyStatus(status)
    form.value = { current: '', next: '', confirm: '' }
    code.value = ''
    step.value = 'otp'
    infoMessage.value = `Đã gửi mã xác nhận tới ${maskedEmail.value}. Kiểm tra cả thư mục Spam nếu chưa thấy.`
  } catch (error) {
    handleError(error, 'Không thể gửi mã xác nhận. Vui lòng thử lại.')
  } finally {
    busy.value = false
  }
}

async function resendCode() {
  if (busy.value || resendSeconds.value > 0) return
  errorMessage.value = ''
  infoMessage.value = ''
  busy.value = true
  try {
    applyStatus(await authService.resendChangePasswordCode())
    code.value = ''
    infoMessage.value = `Đã gửi mã mới tới ${maskedEmail.value}. Mã trước đó không còn dùng được.`
  } catch (error) {
    handleError(error, 'Không thể gửi lại mã. Vui lòng thử lại.')
  } finally {
    busy.value = false
  }
}

async function verifyCode() {
  if (!canSubmitCode.value) return
  errorMessage.value = ''
  infoMessage.value = ''
  busy.value = true
  try {
    await authService.verifyChangePasswordCode(code.value)
    code.value = ''
    // Mật khẩu đã đổi: mọi phiên (kể cả phiên này) phải đăng nhập lại bằng mật khẩu mới.
    toast.success('Đã đổi mật khẩu thành công', 'Vui lòng đăng nhập lại bằng mật khẩu mới.', { duration: 5000 })
    authStore.clear()
    await router.replace({ name: 'Login' })
  } catch (error) {
    handleError(error, 'Không thể xác nhận mã. Vui lòng thử lại.')
  } finally {
    busy.value = false
  }
}

function onCodeInput(event) {
  code.value = event.target.value.replace(/\D/g, '').slice(0, OTP_LENGTH)
  event.target.value = code.value
}

function backToPassword() {
  step.value = 'password'
  code.value = ''
  infoMessage.value = ''
}

onMounted(async () => {
  if (locked.value) return
  timer = window.setInterval(() => { now.value = Date.now() }, 1000)
  try {
    const status = await authService.getChangePasswordStatus()
    if (status?.locked) {
      locked.value = true
      return
    }
    applyStatus(status)
    // Đang có yêu cầu chờ xác nhận (ví dụ vừa tải lại trang) → mở thẳng bước nhập mã.
    if (status?.pending) step.value = 'otp'
  } catch {
    // Không lấy được trạng thái thì vẫn cho bắt đầu từ bước nhập mật khẩu.
  } finally {
    loadingStatus.value = false
  }
})

onBeforeUnmount(() => { if (timer) window.clearInterval(timer) })
</script>

<template>
  <div class="mt-4">
    <p v-if="loadingStatus" class="text-[10px] text-slate-500" role="status">Đang tải…</p>

    <div v-else-if="locked" class="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3" role="status" data-test="password-locked">
      <svg viewBox="0 0 48 48" class="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true">
        <path fill="#4285F4" d="M43.6 20.5H42V20H24v8h11.3A12 12 0 1 1 32 14.8l5.7-5.7A20 20 0 1 0 44 24c0-1.2-.1-2.4-.4-3.5Z" />
        <path fill="#34A853" d="M6.3 14.7 13 19.6A12 12 0 0 1 32 14.8l5.7-5.7A20 20 0 0 0 4.5 12.3l1.8 2.4Z" />
        <path fill="#FBBC05" d="M4.5 35.7 11 30.8A12 12 0 0 1 11 17.2l-6.5-4.9a20 20 0 0 0 0 23.4Z" />
        <path fill="#EA4335" d="M24 44c5.4 0 10-1.8 13.3-4.9l-6.5-5a12 12 0 0 1-19.8-3.3l-6.5 4.9A20 20 0 0 0 24 44Z" />
      </svg>
      <p class="text-xs leading-5 text-slate-600">
        Tài khoản của bạn đăng nhập bằng <b>Google</b> nên không dùng mật khẩu KidSpeak.
        Chức năng đổi / tạo mật khẩu không áp dụng — hãy quản lý bảo mật trong tài khoản Google của bạn.
      </p>
    </div>

    <!-- Bước 1: nhập mật khẩu -->
    <form v-else-if="step === 'password'" class="space-y-3" novalidate @submit.prevent.stop="sendCode">
      <label v-for="field in passwordFields" :key="field.key" class="block space-y-1 text-[10px] font-bold text-slate-600">
        {{ field.label }}
        <span class="relative block">
          <input
            v-model="form[field.key]"
            required
            maxlength="72"
            :type="show[field.key] ? 'text' : 'password'"
            :autocomplete="field.autocomplete"
            class="h-10 w-full rounded-xl border border-slate-200 bg-white px-3 pr-10 text-xs outline-none focus:border-violet-400"
          />
          <button
            type="button"
            class="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400"
            :aria-label="(show[field.key] ? 'Ẩn ' : 'Hiện ') + field.label.toLowerCase()"
            @click="show[field.key] = !show[field.key]"
          ><AdminIcon :name="show[field.key] ? 'eye' : 'eyeOff'" :size="15" /></button>
        </span>
        <span v-if="field.hint" class="block text-[9px] font-normal text-slate-400">{{ field.hint }}</span>
      </label>

      <p v-if="errorMessage" class="rounded-lg bg-rose-50 px-3 py-2 text-[10px] font-semibold text-rose-700" role="alert">{{ errorMessage }}</p>

      <div class="flex flex-wrap items-center gap-2">
        <button type="submit" :disabled="busy" class="min-h-9 rounded-lg bg-violet-700 px-3 text-[10px] font-bold text-white hover:bg-violet-800 disabled:cursor-not-allowed disabled:opacity-60">
          {{ busy ? 'Đang gửi mã…' : 'Gửi mã xác nhận' }}
        </button>
        <span v-if="resendSeconds > 0" class="text-[10px] text-slate-500">Có thể gửi mã sau {{ resendSeconds }} giây</span>
      </div>
    </form>

    <!-- Bước 2: nhập mã OTP -->
    <form v-else class="space-y-3" novalidate @submit.prevent.stop="verifyCode">
      <p class="text-[10px] leading-relaxed text-slate-600">
        Nhập mã {{ OTP_LENGTH }} số đã gửi tới <strong class="text-violet-900">{{ maskedEmail }}</strong>.
      </p>

      <label class="block space-y-1 text-[10px] font-bold text-slate-600">
        Mã xác nhận
        <input
          :value="code"
          inputmode="numeric"
          autocomplete="one-time-code"
          :maxlength="OTP_LENGTH"
          placeholder="••••••"
          :disabled="!codeUsable || expiresSeconds === 0"
          class="h-12 w-full rounded-xl border border-slate-200 bg-white px-3 text-center font-mono text-xl font-bold tracking-[0.5em] text-violet-950 outline-none focus:border-violet-400 disabled:bg-slate-100"
          @input="onCodeInput"
        />
      </label>

      <p v-if="codeUsable && expiresSeconds > 0" class="text-[10px] text-slate-500">
        Mã hết hạn sau <strong class="font-mono text-violet-900">{{ expiresLabel }}</strong>
      </p>
      <p v-else class="text-[10px] font-semibold text-amber-700">Mã không còn hiệu lực. Bấm "Gửi lại mã" để nhận mã mới.</p>

      <p v-if="infoMessage" class="rounded-lg bg-emerald-50 px-3 py-2 text-[10px] font-semibold text-emerald-700" role="status">{{ infoMessage }}</p>
      <p v-if="errorMessage" class="rounded-lg bg-rose-50 px-3 py-2 text-[10px] font-semibold text-rose-700" role="alert">{{ errorMessage }}</p>

      <div class="flex flex-wrap items-center gap-2">
        <button type="submit" :disabled="!canSubmitCode" class="min-h-9 rounded-lg bg-violet-700 px-3 text-[10px] font-bold text-white hover:bg-violet-800 disabled:cursor-not-allowed disabled:opacity-60">
          {{ busy ? 'Đang xử lý…' : 'Xác nhận' }}
        </button>
        <button type="button" :disabled="busy || resendSeconds > 0" class="min-h-9 rounded-lg border border-violet-200 bg-white px-3 text-[10px] font-bold text-violet-800 hover:bg-violet-100 disabled:cursor-not-allowed disabled:opacity-60" @click="resendCode">
          {{ resendSeconds > 0 ? `Gửi lại mã (${resendSeconds}s)` : 'Gửi lại mã' }}
        </button>
        <button type="button" :disabled="busy" class="min-h-9 px-2 text-[10px] font-semibold text-slate-500 underline-offset-2 hover:underline" @click="backToPassword">
          Nhập lại mật khẩu
        </button>
      </div>
    </form>
  </div>
</template>
