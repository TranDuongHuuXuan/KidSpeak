<script setup>
/**
 * Header Admin. Chuông = số việc đang chờ xử lý (GET /admin/summary/pending):
 * bài học / từ vựng / học liệu / yêu cầu giáo viên chờ duyệt, từ vựng lỗi audio.
 * Con số luôn đúng hiện trạng: xử lý xong thì tự giảm, không cần "đánh dấu đã đọc".
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminIcon from './AdminIcon.vue'
import { useCurrentAccount } from '../../composable/useCurrentAccount'
import { fetchAdminPendingCounts } from '../../services/adminSummaryService'
import { authStore } from '../../stores/authStore'

defineProps({ title: { type: String, required: true } })
const emit = defineEmits(['toggle-menu'])
const route = useRoute()
const router = useRouter()
const breadcrumb = computed(() => route.meta.title || 'Tổng quan')

const { name: accountName, initials, roleLabel, avatarUrl, loadAvatar } = useCurrentAccount()
loadAvatar()

const POLL_MS = 60000
const PENDING_ITEMS = [
  { key: 'pending_upgrade_requests', label: 'yêu cầu làm giáo viên chờ xét duyệt', icon: 'education', class: 'bg-amber-50 text-amber-700', to: { name: 'AdminVerification' } },
  { key: 'pending_lessons', label: 'bài học chờ duyệt', icon: 'lessons', class: 'bg-cyan-50 text-cyan-700', to: { name: 'AdminLessons' } },
  { key: 'lessons_with_pending_vocabularies', label: 'bài học đã duyệt còn từ vựng chờ duyệt', icon: 'book', class: 'bg-violet-50 text-violet-700', to: { name: 'AdminLessons' } },
  { key: 'pending_resource_requests', label: 'học liệu chờ duyệt', icon: 'library', class: 'bg-blue-50 text-blue-700', to: { name: 'AdminResourceReview' } },
  { key: 'failed_audio_vocabularies', label: 'từ vựng tạo audio lỗi', icon: 'volume', class: 'bg-rose-50 text-rose-600', to: { name: 'AdminSummary' } },
]

const counts = ref(null)
const loadError = ref(false)
const open = ref(false)
const bellArea = ref(null)
let pollTimer = null

const total = computed(() => counts.value?.total ?? 0)
const items = computed(() => PENDING_ITEMS
  .map((item) => ({ ...item, count: counts.value?.[item.key] ?? 0 }))
  .filter((item) => item.count > 0))

async function loadCounts() {
  try {
    counts.value = await fetchAdminPendingCounts()
    loadError.value = false
  } catch (error) {
    loadError.value = true
    console.error('Không tải được số việc chờ xử lý.', error)
  }
}

function toggle() {
  open.value = !open.value
  if (open.value) loadCounts()
}

function go(item) {
  open.value = false
  router.push(item.to)
}

function closeOnOutside(event) {
  if (open.value && bellArea.value && !bellArea.value.contains(event.target)) open.value = false
}

// Duyệt xong ở một trang rồi chuyển trang → số liệu cập nhật ngay.
watch(() => route.fullPath, loadCounts)

onMounted(() => {
  loadCounts()
  pollTimer = window.setInterval(loadCounts, POLL_MS)
  document.addEventListener('click', closeOnOutside)
})
onBeforeUnmount(() => {
  window.clearInterval(pollTimer)
  document.removeEventListener('click', closeOnOutside)
})

async function logout() {
  if (!await authStore.logout()) return
  open.value = false
  router.push({ name: 'Home' })
}
</script>

<template>
  <header class="sticky top-0 z-20 flex min-h-[76px] items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-7 lg:px-9">
    <div class="flex min-w-0 items-center gap-3">
      <button type="button" class="rounded-xl border border-slate-200 p-2 text-slate-600 lg:hidden" aria-label="Mở menu" @click="emit('toggle-menu')"><AdminIcon name="menu" /></button>
      <div class="min-w-0">
        <div class="hidden items-center gap-2 text-xs text-slate-400 sm:flex"><span>Quản trị</span><AdminIcon name="arrow" :size="13" /><span class="truncate text-slate-500">{{ breadcrumb }}</span></div>
        <h1 class="truncate text-lg font-bold text-slate-800 sm:mt-1 sm:text-xl">{{ title }}</h1>
      </div>
    </div>
    <div class="flex shrink-0 items-center gap-3">
      <div ref="bellArea" class="relative">
        <button type="button" class="relative rounded-xl p-2.5 text-slate-500 transition hover:bg-slate-100" :aria-label="total ? `Việc cần xử lý: ${total}` : 'Việc cần xử lý'" :aria-expanded="open" @click="toggle">
          <AdminIcon name="bell" :size="19" />
          <span v-if="total" class="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[9px] font-bold text-white ring-2 ring-white">{{ total > 99 ? '99+' : total }}</span>
        </button>
        <div v-if="open" class="absolute right-0 top-full z-30 mt-3 w-[min(88vw,360px)] rounded-2xl border border-slate-200 bg-white p-4 shadow-xl">
          <div class="flex items-center justify-between"><p class="font-bold text-slate-800">Việc cần xử lý</p><span class="text-xs text-slate-400">{{ total }} mục</span></div>
          <div class="mt-3 space-y-1">
            <button v-for="item in items" :key="item.key" type="button" class="flex w-full items-center gap-3 rounded-xl p-2 text-left transition hover:bg-slate-50" @click="go(item)">
              <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg" :class="item.class"><AdminIcon :name="item.icon" :size="16" /></span>
              <span class="min-w-0 flex-1 text-sm text-slate-600"><strong class="text-slate-800">{{ item.count }}</strong> {{ item.label }}</span>
              <AdminIcon name="arrow" :size="15" class="shrink-0 text-slate-300" />
            </button>
            <p v-if="loadError && !counts" class="py-6 text-center text-xs text-rose-600">Không tải được dữ liệu. Thử lại sau ít phút.</p>
            <div v-else-if="counts && !items.length" class="flex flex-col items-center py-6 text-center">
              <span class="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-50 text-emerald-600"><AdminIcon name="circleCheck" :size="20" /></span>
              <p class="mt-2 text-sm font-semibold text-slate-700">Không có việc nào đang chờ</p>
              <p class="mt-1 text-xs text-slate-400">Mọi yêu cầu đã được xử lý.</p>
            </div>
            <p v-else-if="!counts" class="py-6 text-center text-xs text-slate-400">Đang tải…</p>
          </div>
          <RouterLink :to="{ name: 'AdminSummary' }" class="mt-3 block border-t border-slate-100 pt-3 text-center text-xs font-semibold text-admin-cta" @click="open = false">Xem trang Tổng hợp</RouterLink>
        </div>
      </div>
      <span class="hidden max-w-[180px] text-right sm:block"><span class="block truncate text-sm font-semibold text-slate-700">{{ accountName }}</span><span class="block truncate text-xs text-slate-400">{{ roleLabel || 'Quản trị viên' }}</span></span>
      <div class="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full bg-amber-100 text-sm font-bold text-amber-800">
        <img v-if="avatarUrl" :src="avatarUrl" :alt="`Ảnh đại diện ${accountName}`" class="h-full w-full object-cover" />
        <span v-else>{{ initials }}</span>
      </div>
      <button
        type="button"
        class="flex items-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-600 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
        title="Đăng xuất"
        aria-label="Đăng xuất"
        @click="logout"
      >
        <AdminIcon name="logout" :size="17" /><span class="hidden md:inline">Đăng xuất</span>
      </button>
    </div>
  </header>
</template>
