import { authStore } from '../stores/authStore'
import { systemStatusStore } from '../stores/systemStatusStore'
import { FEATURE_STATES, featureForRoute } from '../config/systemFeatures'
import { toast } from '../composable/useToast'

function dashboardRoute() {
  return { name: authStore.dashboardName || 'Home' }
}

/**
 * Bảo trì toàn hệ thống / chức năng bị tắt (Admin luôn được bỏ qua).
 * Trả về route cần chuyển hướng, hoặc null nếu được vào.
 *
 * Chức năng đang BẢO TRÌ không chuyển hướng: vẫn vào đúng đường dẫn, layout giữ sidebar + header
 * và thay nội dung trang bằng khối thông báo bảo trì (xem FeatureMaintenancePanel).
 */
/**
 * Trang công khai thuộc chức năng của khách (Học thử): Admin tắt → về trang chủ kèm thông báo.
 * Bảo trì thì vẫn vào trang, trang tự hiển thị khối bảo trì.
 */
export async function guestFeatureRedirect(to) {
  const featureKey = featureForRoute(to.name)
  if (!featureKey || authStore.role === 'ADMIN') return null
  await systemStatusStore.load()
  const feature = systemStatusStore.feature(featureKey)
  if (feature?.role !== 'GUEST' || systemStatusStore.featureState(featureKey, 'GUEST') !== FEATURE_STATES.OFF) return null
  toast.info('Chức năng hiện không khả dụng', feature.message || `«${feature.label}» đang tạm tắt.`)
  return authStore.dashboardName ? { name: authStore.dashboardName } : { name: 'Home' }
}

export async function systemAccessRedirect(to) {
  const role = authStore.role
  if (role === 'ADMIN') return to.name === 'Maintenance' ? dashboardRoute() : null

  await systemStatusStore.load()
  systemStatusStore.startPolling()

  if (systemStatusStore.isSystemMaintenance(role)) {
    if (to.name === 'Maintenance') return null
    return { name: 'Maintenance', query: { redirect: to.fullPath } }
  }

  if (to.name === 'Maintenance') {
    // Màn hình bảo trì toàn trang chỉ dành cho bảo trì toàn hệ thống.
    const target = to.query?.redirect
    return typeof target === 'string' && target.startsWith('/') && !target.startsWith('//') && !target.startsWith('/maintenance')
      ? target
      : dashboardRoute()
  }

  const featureKey = featureForRoute(to.name)
  if (!featureKey) return null
  const featureState = systemStatusStore.featureState(featureKey, role)
  if (featureState === FEATURE_STATES.OFF) {
    const feature = systemStatusStore.feature(featureKey)
    toast.info('Chức năng hiện không khả dụng', feature?.message || `«${feature?.label || 'Chức năng này'}» đang tạm tắt.`)
    return dashboardRoute()
  }
  return null
}
