<script setup>
import { onMounted, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import AdminIcon from './AdminIcon.vue'
import ChatUnreadBadge from '../chat/ChatUnreadBadge.vue'
import logo from '../../assets/logo_project.png'
import { useCurrentAccount } from '../../composable/useCurrentAccount'
import { authStore } from '../../stores/authStore'
import { adminLessonStore } from '../../stores/adminLessonStore'
import { adminResourceStore } from '../../stores/adminResourceStore'

defineProps({ mobileOpen: { type: Boolean, default: false } })
const emit = defineEmits(['navigate', 'close'])
const router = useRouter()
// Tài khoản đang đăng nhập (tên, email, ảnh đại diện dùng chung với header).
const { name: accountName, email: accountEmail, initials, avatarUrl, loadAvatar } = useCurrentAccount()
loadAvatar()

// Badge số mục chờ duyệt (bài học, học liệu): tải khi mở sidebar và làm mới mỗi 60s
function refreshBadges() {
  adminLessonStore.refreshPendingCount()
  adminResourceStore.refreshPendingCount()
}
let badgeTimer = null
onMounted(() => {
  refreshBadges()
  badgeTimer = setInterval(refreshBadges, 60000)
})
onUnmounted(() => clearInterval(badgeTimer))

function badgeFor(link) {
  if (link.name === 'AdminLessons') return adminLessonStore.pendingCount + adminLessonStore.pendingVocabularyLessonCount
  if (link.name === 'AdminResourceReview') return adminResourceStore.pendingCount
  return 0
}

function badgeTitle(link) {
  return link.name === 'AdminResourceReview'
    ? `${badgeFor(link)} học liệu chờ duyệt`
    : `${badgeFor(link)} bài học chờ duyệt`
}

const links = [
  { name: 'AdminDashboard', label: 'Tổng quan', icon: 'dashboard' },
  { name: 'AdminSummary', label: 'Tổng hợp', icon: 'chart' },
  { name: 'AdminUsers', label: 'Người dùng', icon: 'users' },
  { name: 'AdminMessages', label: 'Tin nhắn', icon: 'message' },
  { name: 'AdminRoles', label: 'Phân quyền chức năng', icon: 'roles' },
  { name: 'AdminVerification', label: 'Xác thực giáo viên', icon: 'verify' },
  { name: 'AdminLessons', label: 'Kiểm duyệt bài học', icon: 'lessons' },
  { name: 'AdminResourceReview', label: 'Duyệt kho học liệu', icon: 'check' },
  { name: 'AdminExpertReviews', label: 'Đánh giá giảng viên', icon: 'star' },
  { name: 'AdminNotifications', label: 'Thông báo', icon: 'bell' },
  { name: 'AdminGuestLearning', label: 'Học thử', icon: 'play' },
  { name: 'AdminSettings', label: 'Cấu hình hệ thống', icon: 'settings' },
]

async function logout() {
  if (!await authStore.logout()) return
  emit('navigate')
  router.push({ name: 'Home' })
}
</script>

<template>
  <div v-if="mobileOpen" class="fixed inset-0 z-30 bg-slate-950/40 lg:hidden" @click="emit('close')"></div>
  <aside class="fixed inset-y-0 left-0 z-40 flex w-[min(84vw,320px)] -translate-x-full flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:z-auto lg:w-full lg:translate-x-0" :class="{ '!translate-x-0': mobileOpen }">
    <div class="flex items-center gap-3 border-b border-slate-100 px-5 py-5">
      <img :src="logo" alt="KidSpeak" class="h-11 w-11 rounded-xl object-contain" />
      <div class="min-w-0">
        <p class="truncate text-base font-extrabold text-slate-800">KidSpeak Admin</p>
        <p class="text-xs text-slate-500">Không gian quản trị</p>
      </div>
      <button type="button" class="ml-auto rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden" aria-label="Đóng menu" @click="emit('close')"><AdminIcon name="close" /></button>
    </div>

    <nav class="relative flex-1 space-y-1 overflow-y-auto px-3 py-5" aria-label="Điều hướng quản trị">
      <p class="px-3 pb-2 text-[11px] font-bold uppercase tracking-wider text-slate-400">Quản trị hệ thống</p>
      <RouterLink
        v-for="link in links"
        :key="link.name"
        :to="{ name: link.name }"
        class="group flex items-center gap-3 rounded-xl px-3 py-3 text-sm font-semibold text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
        active-class="!bg-amber-50 !text-slate-900 shadow-sm"
        @click="emit('navigate')"
      >
        <span class="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 text-slate-500 transition group-hover:bg-white group-hover:text-admin-cta"><AdminIcon :name="link.icon" :size="19" /></span>
        <span class="flex-1">{{ link.label }}</span>
        <span
          v-if="badgeFor(link) > 0"
          class="min-w-[22px] rounded-full bg-rose-500 px-1.5 py-0.5 text-center text-[11px] font-bold leading-4 text-white"
          :title="badgeTitle(link)"
        >{{ badgeFor(link) > 99 ? '99+' : badgeFor(link) }}</span>
        <ChatUnreadBadge v-if="link.name === 'AdminMessages'" />
        <AdminIcon v-if="$route.name === link.name" name="arrow" :size="16" />
      </RouterLink>
    </nav>

    <div class="border-t border-slate-100 p-4">
      <div class="flex items-center gap-3 rounded-xl bg-slate-50 p-3">
        <div class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full bg-amber-100 text-sm font-bold text-amber-800">
          <img v-if="avatarUrl" :src="avatarUrl" :alt="`Ảnh đại diện ${accountName}`" class="h-full w-full object-cover" />
          <span v-else>{{ initials }}</span>
        </div>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-bold text-slate-800" :title="accountName">{{ accountName }}</p>
          <p class="truncate text-xs text-slate-500" :title="accountEmail">{{ accountEmail || 'Quản trị viên' }}</p>
        </div>
        <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-white hover:text-red-600" title="Đăng xuất" aria-label="Đăng xuất" @click="logout"><AdminIcon name="logout" :size="18" /></button>
      </div>
    </div>
  </aside>
</template>
