import { computed, onMounted, watch } from 'vue'
import { authStore } from '../stores/authStore'
import { useChatStore } from '../stores/chatStore'
import { chatRealtime } from '../services/chatRealtime'
import { systemStatusStore } from '../stores/systemStatusStore'
import { FEATURE_STATES } from '../config/systemFeatures'

/**
 * Gọi trong layout của Admin/Expert/Student: mở kết nối chat realtime sau khi đăng nhập.
 * Kết nối là singleton nên gọi ở nhiều nơi vẫn chỉ có một WebSocket; đăng xuất sẽ tự ngắt.
 * Tin nhắn bị Admin tắt / bảo trì (hoặc bảo trì toàn hệ thống) → không kết nối; bật lại → tự kết nối.
 */
export function useChatConnection() {
  const store = useChatStore()
  const chatAllowed = computed(() => {
    const role = authStore.role
    return systemStatusStore.featureState('chat', role) === FEATURE_STATES.ACTIVE
      && !systemStatusStore.isSystemMaintenance(role)
  })

  onMounted(async () => {
    if (!authStore.isAuthenticated()) return
    await systemStatusStore.load()
    if (chatAllowed.value) chatRealtime.start(store)
  })

  watch(chatAllowed, (allowed, wasAllowed) => {
    if (!authStore.isAuthenticated() || allowed === wasAllowed) return
    if (allowed) chatRealtime.start(store)
    else chatRealtime.stop()
  })

  return {
    status: chatRealtime.socket.status,
    unreadTotal: computed(() => store.unreadTotal),
  }
}
