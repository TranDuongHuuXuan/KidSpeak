import { computed, onMounted } from 'vue'
import { authStore } from '../stores/authStore'
import { useChatStore } from '../stores/chatStore'
import { chatRealtime } from '../services/chatRealtime'

/**
 * Gọi trong layout của Admin/Expert/Student: mở kết nối chat realtime sau khi đăng nhập.
 * Kết nối là singleton nên gọi ở nhiều nơi vẫn chỉ có một WebSocket; đăng xuất sẽ tự ngắt.
 */
export function useChatConnection() {
  const store = useChatStore()
  onMounted(() => {
    if (authStore.isAuthenticated()) chatRealtime.start(store)
  })
  return {
    status: chatRealtime.socket.status,
    unreadTotal: computed(() => store.unreadTotal),
  }
}
