import { createRouter, createWebHistory } from 'vue-router'
import LoginView from '../views/LoginView.vue'
import NotFoundView from '../views/NotFoundView.vue'
import RegisterView from '../views/RegisterView.vue'
import AppHeader from '../components/common/AppHeader.vue'
import AppFooter from '../components/common/Footer.vue'
import HomeView from '../views/HomeView.vue'
import AboutView from '../views/AboutView.vue'
import GuestLearningView from '../views/GuestLearningView.vue'
import AdminLayout from '../layout/AdminLayout.vue'
import AdminDashboard from '../views/admin/AdminDashboard.vue'
import AdminUsers from '../views/admin/AdminUsers.vue'
import AdminChat from '../views/admin/AdminChat.vue'
import AdminRoles from '../views/admin/AdminRoles.vue'
import AdminVerification from '../views/admin/AdminVerification.vue'
import AdminLessons from '../views/admin/AdminLessons.vue'
import AdminNotifications from '../views/admin/AdminNotifications.vue'
import AdminSettings from '../views/admin/AdminSettings.vue'
import AdminSummary from '../views/admin/AdminSummary.vue'
import ExpertLayout from '../layout/ExpertLayout.vue'
import ExpertDashboard from '../views/expert/ExpertDashboard.vue'
import ExpertWorkspace from '../views/expert/ExpertWorkspace.vue'
import StudentResults from '../views/student/StudentResults.vue'
import ExpertLessonCategories from '../views/expert/ExpertLessonCategories.vue'
import ExpertLessons from '../views/expert/ExpertLessons.vue'
import NewsPage from '../views/news/NewsPage.vue'
import NewsDetailPage from '../views/news/NewsDetailPage.vue'
import { authStore } from '../stores/authStore'
import { systemStatusStore } from '../stores/systemStatusStore'
import { guestFeatureRedirect, systemAccessRedirect } from './systemAccess'

const routes = [
  {
    path: '/',
    name: 'Home',
    component: HomeView,
    meta: { title: 'Trang chủ' },
  },
  {
    path: '/about',
    name: 'About',
    component: AboutView,
    meta: { title: 'Giới thiệu & hướng dẫn' },
  },
  {
    path: '/news',
    name: 'News',
    component: NewsPage,
    meta: { title: 'Tin tức & Cập nhật' },
  },
  {
    path: '/news/:slug',
    name: 'NewsDetail',
    component: NewsDetailPage,
    meta: { title: 'Bài viết' },
  },
  {
    path: '/guest-learning',
    name: 'GuestLearning',
    component: GuestLearningView,
    meta: { title: 'Khám phá bài học' },
  },
  {
    // Đặt trước /guest-learning/:topicSlug để không bị hiểu nhầm là mã chủ đề.
    path: '/guest-learning/nghe-va-chon',
    name: 'GuestListenChoose',
    component: () => import('../views/GuestListenChooseView.vue'),
    meta: { title: 'Nghe và chọn' },
  },
  {
    path: '/guest-learning/:topicSlug',
    name: 'GuestLearningTopic',
    component: GuestLearningView,
    meta: { title: 'Luyện phát âm' },
  },
  {
    path: '/login',
    name: 'Login',
    component: LoginView,
    meta: { title: 'Đăng nhập', guestOnly: true },
  },
  {
    path: '/register',
    name: 'Register',
    component: RegisterView,
    meta: { title: 'Đăng ký', guestOnly: true },
  },
  {
    path: '/expert',
    component: ExpertLayout,
    redirect: { name: 'ExpertDashboard' },
    meta: { requiresAuth: true, roles: ['EXPERT'] },
    children: [
      { path: 'dashboard', name: 'ExpertDashboard', component: ExpertDashboard, meta: { title: 'Tổng quan', role: 'Expert' } },
      { path: 'lesson-categories', name: 'ExpertLessonCategories', component: ExpertLessonCategories, meta: { title: 'Quản lý chủ đề', requiresAuth: true, roles: ['EXPERT', 'ADMIN'] } },
      { path: 'lessons', name: 'ExpertLessons', component: ExpertLessons, meta: { title: 'Quản lý bài học', requiresAuth: true, roles: ['EXPERT', 'ADMIN'] } },
      { path: 'lesson-categories/:categoryId/vocabularies', name: 'ExpertCategoryVocabularies', redirect: (to) => ({ name: 'ExpertVocabulary', query: { category_id: to.params.categoryId } }) },
      { path: 'lessons/:lessonId/vocabularies', name: 'ExpertLessonVocabularies', component: () => import('../views/expert/ExpertVocabularies.vue'), meta: { title: 'Quản lý từ vựng', requiresAuth: true, roles: ['EXPERT', 'ADMIN'] } },
      { path: 'topics', name: 'ExpertTopics', component: ExpertWorkspace, meta: { title: 'Quản lý chủ đề', expertSection: 'topics', role: 'Expert' } },
      { path: 'vocabulary', name: 'ExpertVocabulary', component: () => import('../views/expert/ExpertVocabularies.vue'), meta: { title: 'Quản lý từ vựng', requiresAuth: true, roles: ['EXPERT', 'ADMIN'] } },
      { path: 'learning-paths', name: 'ExpertPaths', component: () => import('../views/expert/ExpertLearningPaths.vue'), meta: { title: 'Lộ trình học tập', requiresAuth: true, roles: ['EXPERT'] } },
      { path: 'progress', name: 'ExpertProgress', component: () => import('../views/expert/ExpertStudents.vue'), meta: { title: 'Tiến độ học tập', requiresAuth: true, roles: ['EXPERT'] } },
      { path: 'students', name: 'ExpertStudents', component: () => import('../views/expert/ExpertStudents.vue'), meta: { title: 'Theo dõi học viên', requiresAuth: true, roles: ['EXPERT'] } },
      { path: 'students/:studentId(\d+)/learning-paths', name: 'ExpertStudentProfile', component: () => import('../views/expert/ExpertStudentProfile.vue'), meta: { title: 'Hồ sơ học viên', requiresAuth: true, roles: ['EXPERT'] } },
      { path: 'reviews', name: 'ExpertReviews', component: () => import('../views/expert/ExpertReviews.vue'), meta: { title: 'Đánh giá từ học viên', requiresAuth: true, roles: ['EXPERT'] } },
      { path: 'resources', name: 'ExpertResources', component: () => import('../views/expert/ExpertResources.vue'), meta: { title: 'Kho học liệu', role: 'Expert' } },
      { path: 'messages', name: 'ExpertMessages', component: () => import('../views/expert/ExpertChat.vue'), meta: { title: 'Tin nhắn', role: 'Expert' } },
      // Đường dẫn cũ: hộp thư Admin đã gộp vào trang Tin nhắn chung.
      { path: 'admin-messages', name: 'ExpertAdminMessages', redirect: { name: 'ExpertMessages' } },
      { path: 'profile', name: 'ExpertProfile', component: ExpertWorkspace, meta: { title: 'Hồ sơ cá nhân', expertSection: 'profile', role: 'Expert' } },
      { path: 'settings', name: 'ExpertSettings', component: ExpertWorkspace, meta: { title: 'Cài đặt', expertSection: 'settings', role: 'Expert' } },
    ],
  },
  {
    path: '/student',
    component: () => import('../layout/StudentLayout.vue'),
    redirect: { name: 'StudentDashboard' },
    meta: { requiresAuth: true, roles: ['STUDENT'] },
    children: [
      { path: 'dashboard', name: 'StudentDashboard', component: () => import('../views/student/StudentDashboard.vue'), meta: { title: 'Tổng quan', role: 'Student' } },
      { path: 'topics', name: 'StudentTopics', component: () => import('../views/student/StudentTopics.vue'), meta: { title: 'Chủ đề học tập', role: 'Student' } },
      { path: 'teachers', name: 'StudentTeacherDirectory', component: () => import('../views/student/StudentTeacherDirectory.vue'), meta: { title: 'Đăng ký giáo viên học tập', role: 'Student' } },
      { path: 'paths/:pathId(\d+)', name: 'StudentPathDetail', component: () => import('../views/student/StudentPathDetail.vue'), meta: { title: 'Lộ trình học tập', role: 'Student' } },
      { path: 'topics/:topicSlug', name: 'StudentTopicDetail', component: () => import('../views/student/StudentTopicDetail.vue'), meta: { title: 'Chi tiết chủ đề', role: 'Student' } },
      { path: 'topics/:topicSlug/practice/:wordId', name: 'StudentPronunciationPractice', component: () => import('../views/student/StudentPronunciation.vue'), meta: { title: 'Luyện phát âm', role: 'Student' } },
      { path: 'pronunciation', name: 'StudentPronunciation', component: () => import('../views/student/StudentTopics.vue'), meta: { title: 'Luyện phát âm', role: 'Student' } },
      { path: 'results', name: 'StudentResults', component: StudentResults, meta: { title: 'Kết quả học tập', role: 'Student' } },
      { path: 'achievements', name: 'StudentAchievements', component: () => import('../views/student/StudentAchievements.vue'), meta: { title: 'Thành tích', role: 'Student' } },
      { path: 'messages', name: 'StudentMessages', component: () => import('../views/student/StudentMessages.vue'), meta: { title: 'Tin nhắn', studentSection: 'messages', role: 'Student' } },
      { path: 'profile', name: 'StudentProfile', component: () => import('../views/student/StudentProfile.vue'), meta: { title: 'Hồ sơ cá nhân', studentSection: 'profile', role: 'Student' } },
    ],
  },
  {
    path: '/admin',
    component: AdminLayout,
    redirect: { name: 'AdminDashboard' },
    meta: { requiresAuth: true, roles: ['ADMIN'] },
    children: [
      { path: 'dashboard', name: 'AdminDashboard', component: AdminDashboard, meta: { title: 'Tổng quan' } },
      { path: 'users', name: 'AdminUsers', component: AdminUsers, meta: { title: 'Quản lý người dùng' } },
      { path: 'messages', name: 'AdminMessages', component: AdminChat, meta: { title: 'Tin nhắn' } },
      { path: 'roles', name: 'AdminRoles', component: AdminRoles, meta: { title: 'Phân quyền chức năng' } },
      { path: 'verification', name: 'AdminVerification', component: AdminVerification, meta: { title: 'Xác thực giáo viên' } },
      { path: 'lessons', name: 'AdminLessons', component: AdminLessons, meta: { title: 'Kiểm duyệt bài học' } },
      { path: 'notifications', name: 'AdminNotifications', component: AdminNotifications, meta: { title: 'Thông báo hệ thống' } },
      { path: 'settings', name: 'AdminSettings', component: AdminSettings, meta: { title: 'Cấu hình hệ thống' } },
      { path: 'guest-learning', name: 'AdminGuestLearning', component: () => import('../views/admin/AdminGuestLearning.vue'), meta: { title: 'Học thử' } },
      { path: 'expert-reviews', name: 'AdminExpertReviews', component: () => import('../views/admin/AdminExpertReviews.vue'), meta: { title: 'Đánh giá giảng viên' } },
      { path: 'resource-review', name: 'AdminResourceReview', component: () => import('../views/admin/AdminResourceReview.vue'), meta: { title: 'Duyệt kho học liệu' } },
      { path: 'summary', name: 'AdminSummary', component: AdminSummary, meta: { title: 'Tổng hợp' } },
    ],
  },
  {
    path: '/maintenance',
    name: 'Maintenance',
    component: () => import('../views/MaintenanceView.vue'),
    meta: { title: 'Đang bảo trì', requiresAuth: true },
  },
  {
    path: '/header-preview',
    name: 'HeaderPreview',
    component: AppHeader,
    meta: { title: 'Xem trước Header' },
  },
  {
    path: '/footer-preview',
    name: 'FooterPreview',
    component: AppFooter,
    meta: { title: 'Xem trước Footer' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: NotFoundView,
    meta: { title: 'Không tìm thấy trang' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(_to, _from, savedPosition) {
    return savedPosition ?? { top: 0 }
  },
})

router.beforeEach(async (to) => {
  const requiresAuth = to.matched.some((record) => record.meta.requiresAuth)
  const guestOnly = to.matched.some((record) => record.meta.guestOnly)
  let user = authStore.user
  if (requiresAuth || guestOnly || authStore.hasSession) {
    user = await authStore.restore(requiresAuth)
    if (requiresAuth && !user) {
      return { name: 'Login', query: { redirect: to.fullPath } }
    }

    if (guestOnly && user) {
      return authStore.dashboardName
        ? { name: authStore.dashboardName }
        : { name: 'Home' }
    }

    const requiredRoles = requiresAuth
      ? [...to.matched]
        .reverse()
        .find((record) => Array.isArray(record.meta.roles))
        ?.meta.roles
      : null
    if (user && requiredRoles && !authStore.hasRole(requiredRoles)) {
      return authStore.dashboardName
        ? { name: authStore.dashboardName }
        : { name: 'Home' }
    }
  }

  if (user && requiresAuth) {
    const redirect = await systemAccessRedirect(to)
    if (redirect) return redirect
  }

  const guestRedirect = await guestFeatureRedirect(to)
  if (guestRedirect) return guestRedirect

  document.title = to.meta.title
    ? `${to.meta.title} | KidSpeak`
    : 'KidSpeak'
})

async function recheckCurrentRoute() {
  const current = router.currentRoute.value
  if (!authStore.hasSession || !current.matched.some((record) => record.meta.requiresAuth)) return
  const redirect = await systemAccessRedirect(current)
  if (redirect) void router.replace(redirect)
}

if (typeof window !== 'undefined') {
  window.addEventListener('kidspeak:auth-expired', () => {
    if (router.currentRoute.value.name !== 'Login') {
      void router.replace({
        name: 'Login',
        query: { redirect: router.currentRoute.value.fullPath },
      })
    }
  })
  // Trạng thái hệ thống vừa làm mới (định kỳ 60s) → kiểm tra lại trang đang mở.
  window.addEventListener('kidspeak:system-status', () => { void recheckCurrentRoute() })
  // API trả mã bảo trì / chức năng tắt → làm mới trạng thái ngay rồi kiểm tra lại.
  window.addEventListener('kidspeak:system-blocked', () => {
    void systemStatusStore.load({ force: true }).then(recheckCurrentRoute)
  })
}

export default router
