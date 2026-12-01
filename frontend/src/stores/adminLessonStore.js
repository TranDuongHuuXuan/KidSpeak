import { reactive } from 'vue'
import { adminLessonService } from '../services/adminLessonService'

// Store dùng chung: số bài học chờ duyệt (badge sidebar Admin)
export const adminLessonStore = reactive({
  pendingCount: 0,
  pendingVocabularyLessonCount: 0,

  async refreshPendingCount() {
    try {
      const response = await adminLessonService.pendingCount()
      this.pendingCount = response?.data?.count ?? 0
      this.pendingVocabularyLessonCount =
        response?.data?.pending_vocabulary_lessons_count ?? 0
    } catch {
      // Giữ nguyên giá trị badge trước đó nếu không tải được.
    }
  },
})
