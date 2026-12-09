import { authStore } from '../stores/authStore'
import { systemStatusStore } from '../stores/systemStatusStore'
import { FEATURE_STATES } from '../config/systemFeatures'

/**
 * Trạng thái một chức năng với tài khoản đang đăng nhập (Admin luôn "active").
 * Dùng trong template/computed: phản ứng theo systemStatusStore (làm mới mỗi 60 giây).
 */
export function featureStateOf(key) {
  return systemStatusStore.featureState(key, authStore.role)
}

export function isFeatureActive(key) {
  return featureStateOf(key) === FEATURE_STATES.ACTIVE
}

export function isFeatureOff(key) {
  return featureStateOf(key) === FEATURE_STATES.OFF
}

export function isFeatureMaintenance(key) {
  return featureStateOf(key) === FEATURE_STATES.MAINTENANCE
}

export function featureMessage(key) {
  return systemStatusStore.feature(key)?.message || ''
}
