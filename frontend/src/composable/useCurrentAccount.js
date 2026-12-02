import { computed, ref } from 'vue'
import { authStore } from '../stores/authStore'
import { mediaStorageService } from '../services/mediaStorageService'

const ROLE_LABELS = { EXPERT: 'Giảng viên', ADMIN: 'Quản trị viên', STUDENT: 'Học sinh' }

// Ảnh đại diện dùng chung giữa header, sidebar và trang hồ sơ (tải 1 lần mỗi phiên).
const avatarUrl = ref('')
let avatarOwnerId = null
let avatarPromise = null

if (typeof window !== 'undefined') {
  window.addEventListener('kidspeak:auth-cleared', () => {
    avatarUrl.value = ''
    avatarOwnerId = null
    avatarPromise = null
  })
}

export function initialsOf(name) {
  const parts = String(name || '').trim().split(/\s+/).filter(Boolean)
  if (!parts.length) return ''
  const letters = parts.length > 1 ? parts[0][0] + parts.at(-1)[0] : parts[0].slice(0, 2)
  return letters.toLocaleUpperCase('vi')
}

export function roleLabelOf(role) {
  const key = String(role || '').trim().toUpperCase()
  return ROLE_LABELS[key] || role || ''
}

async function loadAvatar(force = false) {
  const userId = authStore.user?.id
  if (!userId) return ''
  if (!force && avatarOwnerId === userId) return avatarPromise || avatarUrl.value
  avatarOwnerId = userId
  avatarPromise = mediaStorageService.getAvatar()
    .then((avatar) => {
      avatarUrl.value = avatar?.url || ''
      return avatarUrl.value
    })
    .catch(() => '') // Ảnh lỗi không được làm hỏng phần hiển thị tên
    .finally(() => { avatarPromise = null })
  return avatarPromise
}

export function useCurrentAccount() {
  const user = computed(() => authStore.user)
  const name = computed(() => user.value?.full_name?.trim() || 'Tài khoản')
  const initials = computed(() => initialsOf(user.value?.full_name) || 'KS')
  const roleLabel = computed(() => roleLabelOf(user.value?.role_name))
  const email = computed(() => user.value?.email || '')

  return {
    user,
    name,
    initials,
    roleLabel,
    email,
    avatarUrl,
    loadAvatar,
    setAvatar(url) {
      avatarUrl.value = url || ''
      avatarOwnerId = authStore.user?.id ?? null
    },
  }
}
