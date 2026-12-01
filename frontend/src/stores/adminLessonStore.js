import { reactive } from 'vue'
import { adminLessonService } from '../services/adminLessonService'

// Store dùng chung: số bài học chờ duyệt (badge sidebar Admin)
export const adminLessonStore = reactive({
  pendingCount: 0,
  async refreshPendingCount() {
    try {
      const response = await adminLessonService.pendingCount()
      this.pendingCount = response?.data?.count ?? 0
    } catch {
      // Lỗi badge không chặn UI
    }
  },
})
