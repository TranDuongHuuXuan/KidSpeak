/**
 * Google Identity Services (nút "Sign in with Google").
 * Tải script https://accounts.google.com/gsi/client một lần; nút chính thức trả về ID token
 * (credential) → gửi lên POST /auth/google để backend xác minh.
 */
const SCRIPT_SRC = 'https://accounts.google.com/gsi/client'

export const GOOGLE_CLIENT_ID = (import.meta.env.VITE_GOOGLE_CLIENT_ID || '').trim()

let scriptPromise = null

export function isGoogleLoginConfigured() {
  return Boolean(GOOGLE_CLIENT_ID)
}

export function loadGoogleIdentity(win = window) {
  if (win.google?.accounts?.id) return Promise.resolve(win.google.accounts.id)
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const script = win.document.createElement('script')
      script.src = SCRIPT_SRC
      script.async = true
      script.defer = true
      script.onload = () => (win.google?.accounts?.id
        ? resolve(win.google.accounts.id)
        : reject(new Error('Google Identity Services không khả dụng.')))
      script.onerror = () => {
        scriptPromise = null
        reject(new Error('Không tải được dịch vụ đăng nhập Google. Vui lòng kiểm tra kết nối mạng.'))
      }
      win.document.head.appendChild(script)
    })
  }
  return scriptPromise
}

/**
 * Vẽ nút Google vào element. onCredential(credential) được gọi khi người dùng chọn tài khoản.
 * text: 'signin_with' | 'signup_with' | 'continue_with'
 */
export async function renderGoogleButton(element, { text = 'signin_with', width, onCredential }) {
  const identity = await loadGoogleIdentity()
  identity.initialize({
    client_id: GOOGLE_CLIENT_ID,
    callback: (response) => {
      if (response?.credential) onCredential(response.credential)
    },
    ux_mode: 'popup',
    auto_select: false,
    cancel_on_tap_outside: true,
  })
  identity.renderButton(element, {
    type: 'standard',
    theme: 'outline',
    size: 'large',
    shape: 'pill',
    text,
    logo_alignment: 'center',
    locale: 'vi',
    ...(width ? { width: Math.max(200, Math.min(400, Math.floor(width))) } : {}),
  })
}
