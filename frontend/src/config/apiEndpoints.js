export const API_ENDPOINTS = Object.freeze({
  AUTH: Object.freeze({
    LOGIN: '/auth/login',
    REGISTER: '/auth/register',
    ME: '/auth/me',
  }),
  MEDIA: Object.freeze({
    AVATAR: '/media/avatar',
  }),
  LESSON_CATEGORIES: '/lesson-categories',
  LESSONS: '/lessons',
  ADMIN_LESSONS: '/admin/lessons',
  STUDENT_LESSONS: '/student/lessons',
  STUDENT_PRONUNCIATION: '/student/pronunciation',
  VOCABULARY: '/vocabularies',
  EXPERT_STUDENTS: '/expert/students',
  EXPERT_LEARNING_PATHS: '/expert/learning-paths',
  STUDENT_LEARNING_PATHS: '/student/learning-paths',
  STUDENT_EXPERTS: '/student/experts',
  EXPERT_LEARNING_RESOURCES: '/expert/learning-resources',
  ADMIN_RESOURCE_REQUESTS: '/admin/resource-requests',
})
