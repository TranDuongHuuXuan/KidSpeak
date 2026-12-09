<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminIcon from '../admin/AdminIcon.vue'
import { authStore } from '../../stores/authStore'
import { notificationService } from '../../services/notificationService'
import { useChatStore } from '../../stores/chatStore'
import { useCurrentAccount } from '../../composable/useCurrentAccount'

const { name: accountName, initials, roleLabel, avatarUrl, loadAvatar } = useCurrentAccount()
loadAvatar()

defineProps({ title: { type: String, required: true } })
const emit = defineEmits(['toggle-menu'])
const route = useRoute()
const router = useRouter()
const search = ref('')
const notificationsOpen = ref(false)
const breadcrumb = computed(() => route.meta.title || 'Tổng quan')
const chatStore = useChatStore()
const unreadMessages = computed(() => chatStore.unreadTotal)

// ── Thông báo thật: GET /notifications (duyệt bài, học liệu, audio lỗi, học viên…) ──
const NOTIFICATION_LIMIT = 5
const POLL_MS = 30000
const NOTIFICATION_STYLE = {
  lesson_review: { icon: 'lessons', class: 'bg-cyan-50 text-cyan-700' },
  resource_review: { icon: 'library', class: 'bg-violet-50 text-violet-700' },
  audio_failed: { icon: 'volume', class: 'bg-rose-50 text-rose-600' },
  student_needs_help: { icon: 'heart', class: 'bg-amber-50 text-amber-700' },
  student_enrollment: { icon: 'users', class: 'bg-emerald-50 text-emerald-700' },
  learning_path: { icon: 'route', class: 'bg-blue-50 text-blue-700' },
  announcement: { icon: 'bell', class: 'bg-blue-50 text-admin-cta' },
}
const notifications = ref([])
const notificationsLoaded = ref(false)
const unreadNotifications = computed(() => notifications.value.filter((item) => !item.is_read).length)
const visibleNotifications = computed(() => notifications.value.slice(0, NOTIFICATION_LIMIT))
let pollTimer = null

async function loadNotifications() {
  try {
    notifications.value = await notificationService.list()
  } catch (error) {
    console.error('Không tải được thông báo của giảng viên.', error)
  } finally {
    notificationsLoaded.value = true
  }
}

function styleOf(item) {
  return NOTIFICATION_STYLE[item.type] || { icon: 'bell', class: 'bg-slate-100 text-slate-500' }
}

/** Thời gian từ Backend là UTC (có thể thiếu hậu tố Z) → "5 phút trước", "Hôm qua"… */
function timeAgo(value) {
  if (!value) return ''
  const text = String(value)
  const date = new Date(/([zZ]|[+-]\d{2}:?\d{2})$/.test(text) ? text : `${text}Z`)
  const seconds = Math.max(0, (Date.now() - date.getTime()) / 1000)
  if (Number.isNaN(seconds)) return ''
  if (seconds < 60) return 'Vừa xong'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} phút trước`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} giờ trước`
  if (seconds < 172800) return 'Hôm qua'
  return date.toLocaleDateString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })
}

async function openNotification(item) {
  notificationsOpen.value = false
  if (!item.is_read) {
    item.is_read = true
    try {
      await notificationService.markRead(item.id)
    } catch (error) {
      item.is_read = false
      console.error('Không đánh dấu được thông báo đã đọc.', error)
    }
  }
  if (item.url?.startsWith('/')) router.push(item.url)
}

function toggleNotifications() {
  notificationsOpen.value = !notificationsOpen.value
  if (notificationsOpen.value) loadNotifications()
}

onMounted(() => {
  loadNotifications()
  pollTimer = window.setInterval(loadNotifications, POLL_MS)
})
onBeforeUnmount(() => window.clearInterval(pollTimer))

function submitSearch() {
  const query = search.value.trim()
  if (!query) return
  router.push({ name: 'ExpertStudents', query: { q: query } })
  search.value = ''
}

async function logout() {
  if (!await authStore.logout()) return
  router.push({ name: 'Home' })
}
</script>

<template>
  <header class="sticky top-0 z-20 flex min-h-[76px] items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-7 lg:px-8">
    <div class="flex min-w-0 items-center gap-3">
      <button type="button" class="rounded-xl border border-slate-200 p-2 text-slate-600 lg:hidden" aria-label="Mở menu" @click="emit('toggle-menu')"><AdminIcon name="menu" /></button>
      <div class="min-w-0">
        <div class="hidden items-center gap-2 text-xs text-slate-400 sm:flex"><span>Giảng viên</span><AdminIcon name="arrow" :size="13" /><span class="truncate text-slate-500">{{ breadcrumb }}</span></div>
        <h1 class="truncate text-lg font-bold text-slate-800 sm:mt-1 sm:text-xl">{{ title }}</h1>
      </div>
    </div>
    <form class="hidden w-full max-w-[320px] md:block" role="search" @submit.prevent="submitSearch">
      <label class="flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 text-slate-400 focus-within:border-blue-400 focus-within:bg-white">
        <AdminIcon name="search" :size="17" />
        <input v-model="search" class="min-w-0 flex-1 bg-transparent text-sm text-slate-700 outline-none placeholder:text-slate-400" placeholder="Tìm học viên..." aria-label="Tìm học viên" />
        <kbd class="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px]">↵</kbd>
      </label>
    </form>
    <div class="flex shrink-0 items-center gap-2 sm:gap-3">
      <div class="relative">
        <button type="button" class="relative rounded-xl p-2.5 text-slate-500 transition hover:bg-slate-100" :aria-label="unreadNotifications ? `Thông báo, ${unreadNotifications} chưa đọc` : 'Thông báo'" :aria-expanded="notificationsOpen" @click="toggleNotifications">
          <AdminIcon name="bell" :size="19" />
          <span v-if="unreadNotifications" class="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[9px] font-bold text-white ring-2 ring-white">{{ unreadNotifications > 9 ? '9+' : unreadNotifications }}</span>
          <span v-else-if="unreadMessages" class="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-blue-500 ring-2 ring-white"></span>
        </button>
        <div v-if="notificationsOpen" class="absolute right-0 top-full z-30 mt-3 w-[min(88vw,360px)] rounded-2xl border border-slate-200 bg-white p-4 shadow-xl">
          <div class="flex items-center justify-between"><p class="font-bold text-slate-800">Hoạt động gần đây</p><span class="text-xs text-slate-400">{{ unreadNotifications }} chưa đọc</span></div>
          <div class="mt-3 max-h-[60vh] space-y-1 overflow-y-auto">
            <button v-for="item in visibleNotifications" :key="item.id" type="button" class="flex w-full gap-3 rounded-xl border-t border-slate-100 p-2 pt-3 text-left transition first:border-t-0 hover:bg-slate-50" @click="openNotification(item)">
              <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg" :class="styleOf(item).class"><AdminIcon :name="styleOf(item).icon" :size="15" /></span>
              <span class="min-w-0 flex-1">
                <span class="flex items-start gap-2"><span class="flex-1 text-xs font-semibold" :class="item.is_read ? 'text-slate-500' : 'text-slate-800'">{{ item.title }}</span><span v-if="!item.is_read" class="mt-1 h-2 w-2 shrink-0 rounded-full bg-blue-500" aria-label="Chưa đọc"></span></span>
                <span v-if="item.message" class="mt-1 line-clamp-2 block text-[11px] leading-4 text-slate-500">{{ item.message }}</span>
                <span class="mt-1 block text-[10px] text-slate-400">{{ timeAgo(item.created_at) }}</span>
              </span>
            </button>
            <p v-if="!visibleNotifications.length" class="py-6 text-center text-xs text-slate-400">{{ notificationsLoaded ? 'Chưa có hoạt động nào.' : 'Đang tải…' }}</p>
          </div>
          <RouterLink :to="{ name: 'ExpertMessages' }" class="mt-3 flex items-center justify-center gap-1.5 border-t border-slate-100 pt-3 text-xs font-semibold text-blue-600" @click="notificationsOpen = false">
            Mở hộp thư<span v-if="unreadMessages" class="rounded-full bg-blue-50 px-1.5 py-0.5 text-[10px] text-blue-700">{{ unreadMessages }} tin nhắn mới</span>
          </RouterLink>
        </div>
      </div>
      <RouterLink :to="{ name: 'ExpertProfile' }" class="flex items-center gap-3 rounded-xl p-1 transition hover:bg-slate-50" title="Hồ sơ cá nhân">
        <div class="hidden max-w-[180px] text-right sm:block"><p class="truncate text-sm font-semibold text-slate-700">{{ accountName }}</p><p class="truncate text-xs text-slate-400">{{ roleLabel || 'Giảng viên' }}</p></div>
        <div class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full bg-blue-100 text-xs font-bold text-blue-700">
          <img v-if="avatarUrl" :src="avatarUrl" :alt="`Ảnh đại diện ${accountName}`" class="h-full w-full object-cover" />
          <span v-else>{{ initials }}</span>
        </div>
      </RouterLink>
      <button type="button" class="hidden rounded-xl p-2 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 sm:block" title="Đăng xuất" aria-label="Đăng xuất" @click="logout"><AdminIcon name="logout" :size="18" /></button>
    </div>
  </header>
</template>
