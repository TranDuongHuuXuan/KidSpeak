import { reactive } from 'vue'
import { adminResourceReviewService } from '../services/adminResourceReviewService'

// Store dùng chung: số yêu cầu đính kèm học liệu chờ duyệt (badge sidebar Admin)
export const adminResourceStore = reactive({
  pendingCount: 0,

  async refreshPendingCount() {
    try {
      this.pendingCount = await adminResourceReviewService.pendingCount()
    } catch {
      // Giữ nguyên giá trị badge trước đó nếu không tải được.
    }
  },
})
