<script setup>
import { computed, onMounted, ref } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminModal from '../../components/admin/AdminModal.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import { fetchAdminDashboard, formatVietnamTime } from '../../services/adminSummaryService'

const dashboard = ref(null)
const loading = ref(true)
const errorMessage = ref('')
const selectedVocab = ref(null)
const detailOpen = ref(false)

async function loadDashboard() {
  loading.value = true
  errorMessage.value = ''
  try {
    dashboard.value = await fetchAdminDashboard()
  } catch (error) {
    console.error('Không thể tải dữ liệu tổng hợp cho Admin.', error)
    errorMessage.value = error?.response?.data?.detail || error?.response?.data?.message || 'Chưa tải được dữ liệu tổng hợp. Vui lòng thử lại.'
  } finally {
    loading.value = false
  }
}

onMounted(loadDashboard)

const stats = computed(() => {
  const s = dashboard.value?.stats
  if (!s) return []
  return [
    { label: 'Tổng bài học', value: s.total_lessons, icon: 'lessons', iconClass: 'bg-cyan-50 text-cyan-700', note: 'Tất cả bài học (chủ đề) trên hệ thống' },
    { label: 'Tổng từ vựng', value: s.total_vocabularies, icon: 'book', iconClass: 'bg-violet-50 text-violet-600', note: 'Từ vựng thuộc mọi bài học' },
    { label: 'Chờ duyệt', value: s.pending_lessons + s.pending_vocabularies, icon: 'verify', iconClass: 'bg-amber-50 text-amber-700', note: `${s.pending_lessons} bài học · ${s.pending_vocabularies} từ vựng đang chờ` },
    { label: 'Từ lỗi audio', value: s.failed_audio_vocabularies, icon: 'volume', iconClass: 'bg-rose-50 text-rose-600', note: 'Từ vựng có audio_status = failed' },
  ]
})

const approvalRows = computed(() => {
  const counts = dashboard.value?.stats?.lesson_approval || {}
  const total = (counts.pending || 0) + (counts.approved || 0) + (counts.rejected || 0) || 1
  return [
    { key: 'pending', label: 'Chờ duyệt', count: counts.pending || 0, bar: 'bg-amber-400', text: 'text-amber-700' },
    { key: 'approved', label: 'Đã duyệt', count: counts.approved || 0, bar: 'bg-emerald-500', text: 'text-emerald-700' },
    { key: 'rejected', label: 'Bị từ chối', count: counts.rejected || 0, bar: 'bg-rose-500', text: 'text-rose-700' },
  ].map((row) => ({ ...row, percent: Math.round((row.count / total) * 100) }))
})

const attentionItems = computed(() => dashboard.value?.attention?.items || [])
const attentionTotal = computed(() => dashboard.value?.attention?.total || 0)
const flaggedLessons = computed(() => dashboard.value?.moderation?.approved_with_pending_vocabularies || [])
const activities = computed(() => dashboard.value?.activities || [])

const AUDIO_STATUS = {
  ready: { label: 'Sẵn sàng', class: 'bg-emerald-50 text-emerald-700 ring-emerald-600/15' },
  generating: { label: 'Đang tạo', class: 'bg-blue-50 text-blue-700 ring-blue-600/15' },
  pending: { label: 'Chưa tạo', class: 'bg-amber-50 text-amber-700 ring-amber-600/20' },
  failed: { label: 'Lỗi', class: 'bg-rose-50 text-rose-700 ring-rose-600/15' },
}
const APPROVAL_LABEL = { pending: 'Chờ duyệt', approved: 'Đã duyệt', rejected: 'Bị từ chối' }

function audioStatus(status) {
  return AUDIO_STATUS[status] || { label: status || '—', class: 'bg-slate-100 text-slate-600 ring-slate-500/15' }
}

function attentionHint(item) {
  if ([item.spelling_audio_status, item.normal_audio_status].includes('failed')) return 'Tạo audio thất bại — cần tạo lại.'
  if (item.lesson_approval_status !== 'approved') return 'Audio sẽ được tạo khi bài học được duyệt.'
  if (item.approval_status === 'pending') return 'Audio sẽ được tạo khi từ vựng được duyệt.'
  return 'Bài đã duyệt nhưng từ chưa có audio — cần tạo lại.'
}

const ACTIVITY_STYLE = {
  lesson_created: { icon: 'plus', class: 'bg-cyan-50 text-cyan-700', label: 'Tạo bài học' },
  lesson_approved: { icon: 'circleCheck', class: 'bg-emerald-50 text-emerald-700', label: 'Duyệt bài học' },
  vocabulary_created: { icon: 'edit', class: 'bg-violet-50 text-violet-700', label: 'Tạo từ vựng' },
  audio_generated: { icon: 'volume', class: 'bg-sky-50 text-sky-700', label: 'Tạo audio' },
}

function activityStyle(type) {
  return ACTIVITY_STYLE[type] || { icon: 'clock', class: 'bg-slate-100 text-slate-600', label: 'Hoạt động' }
}

function openDetail(item) {
  selectedVocab.value = item
  detailOpen.value = true
}
</script>

<template>
  <AdminPageShell title="Tổng hợp" description="Theo dõi nội dung, kiểm duyệt và tình trạng audio từ vựng của KidSpeak tại một nơi.">
    <template #actions>
      <button type="button" class="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 shadow-sm transition hover:bg-slate-50 disabled:cursor-wait disabled:opacity-60" :disabled="loading" aria-label="Làm mới dữ liệu tổng hợp" @click="loadDashboard">
        <AdminIcon name="clock" :size="16" /> Làm mới
      </button>
    </template>

    <div v-if="loading" class="space-y-5" role="status" aria-live="polite">
      <span class="sr-only">Đang tải dữ liệu tổng hợp...</span>
      <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div v-for="item in 4" :key="item" class="h-32 animate-pulse rounded-2xl bg-white shadow-sm"></div>
      </div>
      <div class="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,0.7fr)]">
        <div class="h-80 animate-pulse rounded-2xl bg-white shadow-sm"></div>
        <div class="h-80 animate-pulse rounded-2xl bg-white shadow-sm"></div>
      </div>
      <div class="h-64 animate-pulse rounded-2xl bg-white shadow-sm"></div>
    </div>

    <div v-else-if="errorMessage" class="rounded-3xl border border-rose-100 bg-white p-8 text-center shadow-sm" role="alert">
      <span class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-rose-50 text-rose-600"><AdminIcon name="close" :size="25" /></span>
      <h3 class="mt-4 text-xl font-extrabold text-slate-800">Không tải được dữ liệu tổng hợp</h3>
      <p class="mt-2 text-sm text-slate-500">{{ errorMessage }}</p>
      <button type="button" class="mt-5 rounded-xl bg-admin-cta px-5 py-2.5 text-sm font-bold text-white transition hover:bg-blue-700" @click="loadDashboard">Thử tải lại</button>
    </div>

    <template v-else-if="dashboard">
      <section class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Thống kê nội dung">
        <article v-for="stat in stats" :key="stat.label" class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition duration-200 hover:-translate-y-1 hover:shadow-md">
          <div class="flex items-start justify-between gap-3">
            <div><p class="text-sm font-medium text-slate-500">{{ stat.label }}</p><p class="mt-3 text-3xl font-extrabold tracking-tight text-slate-800">{{ stat.value }}</p></div>
            <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl" :class="stat.iconClass" aria-hidden="true"><AdminIcon :name="stat.icon" :size="21" /></span>
          </div>
          <p class="mt-3 text-xs text-slate-400">{{ stat.note }}</p>
        </article>
      </section>

      <section class="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,0.7fr)]">
        <article class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm" aria-labelledby="summary-attention-title">
          <div class="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
            <div>
              <p class="text-xs font-bold uppercase tracking-wider text-rose-600">Cần xử lý</p>
              <h3 id="summary-attention-title" class="mt-1 font-bold text-slate-800">Từ vựng chưa đủ audio</h3>
              <p class="mt-1 text-xs text-slate-400">Audio đánh vần hoặc đọc thường đang lỗi / chưa tạo</p>
            </div>
            <span class="rounded-full bg-rose-50 px-3 py-1.5 text-xs font-bold text-rose-700">{{ attentionItems.length }}/{{ attentionTotal }} từ</span>
          </div>
          <ul v-if="attentionItems.length" class="divide-y divide-slate-100" aria-label="Danh sách từ vựng cần xử lý audio">
            <li v-for="item in attentionItems" :key="item.id" class="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6">
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <p class="font-bold text-slate-800">{{ item.word }}</p>
                  <span class="text-xs text-slate-400">·</span>
                  <p class="truncate text-xs text-slate-500">{{ item.lesson_title }}</p>
                </div>
                <div class="mt-2 flex flex-wrap gap-1.5 text-[11px] font-semibold">
                  <span class="rounded-full px-2 py-0.5 ring-1 ring-inset" :class="audioStatus(item.spelling_audio_status).class">Đánh vần: {{ audioStatus(item.spelling_audio_status).label }}</span>
                  <span class="rounded-full px-2 py-0.5 ring-1 ring-inset" :class="audioStatus(item.normal_audio_status).class">Đọc thường: {{ audioStatus(item.normal_audio_status).label }}</span>
                </div>
                <p class="mt-2 line-clamp-2 text-xs" :class="item.audio_error ? 'text-rose-600' : 'text-slate-400'">{{ item.audio_error || attentionHint(item) }}</p>
              </div>
              <button type="button" class="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700" :aria-label="`Xem chi tiết từ ${item.word}`" @click="openDetail(item)">
                <AdminIcon name="eye" :size="15" /> Xem chi tiết
              </button>
            </li>
          </ul>
          <div v-else class="p-8 text-center text-sm text-slate-500">Tất cả từ vựng đã có đủ audio. Không có gì cần xử lý.</div>
        </article>

        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6" aria-labelledby="summary-moderation-title">
          <div class="flex items-start justify-between gap-3">
            <div><p class="text-xs font-bold uppercase tracking-wider text-admin-cta">Kiểm duyệt</p><h3 id="summary-moderation-title" class="mt-1 font-bold text-slate-800">Trạng thái bài học</h3></div>
            <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-600" aria-hidden="true"><AdminIcon name="verify" :size="20" /></span>
          </div>
          <div class="mt-5 space-y-4">
            <div v-for="row in approvalRows" :key="row.key">
              <div class="flex items-center justify-between text-sm"><span class="font-medium text-slate-600">{{ row.label }}</span><span class="font-bold" :class="row.text">{{ row.count }}</span></div>
              <div class="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-100" role="progressbar" :aria-valuenow="row.percent" aria-valuemin="0" aria-valuemax="100" :aria-label="`Tỷ lệ bài học ${row.label.toLowerCase()}`">
                <div class="h-full rounded-full transition-all" :class="row.bar" :style="{ width: `${row.percent}%` }"></div>
              </div>
            </div>
          </div>

          <div class="mt-6 border-t border-slate-100 pt-5">
            <h4 class="text-sm font-bold text-slate-700">Bài đã duyệt còn từ chờ duyệt</h4>
            <ul v-if="flaggedLessons.length" class="mt-3 space-y-2" aria-label="Bài học cần duyệt từ vựng">
              <li v-for="lesson in flaggedLessons" :key="lesson.lesson_id" class="flex items-center justify-between gap-3 rounded-xl bg-admin-bg px-3 py-2.5">
                <p class="min-w-0 truncate text-sm font-semibold text-slate-700">{{ lesson.title }}</p>
                <span class="shrink-0 rounded-full bg-amber-50 px-2.5 py-1 text-[11px] font-bold text-amber-700 ring-1 ring-inset ring-amber-600/20">Cần duyệt từ vựng · {{ lesson.pending_vocabulary_count }}</span>
              </li>
            </ul>
            <p v-else class="mt-3 rounded-xl bg-admin-bg p-4 text-center text-sm text-slate-500">Không có bài đã duyệt nào còn từ chờ duyệt.</p>
          </div>

          <RouterLink :to="{ name: 'AdminLessons' }" class="mt-5 block text-center text-sm font-bold text-blue-700 hover:text-blue-900" aria-label="Đi tới trang kiểm duyệt bài học">Mở trang kiểm duyệt <span aria-hidden="true">→</span></RouterLink>
        </article>
      </section>

      <article class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm" aria-labelledby="summary-activity-title">
        <div class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 sm:px-6">
          <div><h3 id="summary-activity-title" class="font-bold text-slate-800">Hoạt động gần đây</h3><p class="mt-1 text-xs text-slate-400">Tạo bài học, tạo từ vựng, duyệt và tạo audio · giờ Việt Nam (UTC+7)</p></div>
          <RouterLink :to="{ name: 'AdminLessons' }" class="text-xs font-bold text-blue-700 hover:text-blue-900">Quản lý bài học</RouterLink>
        </div>
        <ol v-if="activities.length" class="divide-y divide-slate-100" aria-label="Danh sách hoạt động gần đây">
          <li v-for="activity in activities" :key="activity.id" class="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6">
            <div class="flex min-w-0 items-center gap-3">
              <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl" :class="activityStyle(activity.type).class" aria-hidden="true"><AdminIcon :name="activityStyle(activity.type).icon" :size="18" /></span>
              <div class="min-w-0">
                <p class="font-semibold text-slate-800">{{ activity.title }}</p>
                <p class="mt-1 truncate text-xs text-slate-400">{{ activityStyle(activity.type).label }}<template v-if="activity.type !== 'lesson_created' && activity.type !== 'lesson_approved'"> · {{ activity.lesson_title }}</template></p>
              </div>
            </div>
            <div class="flex items-center gap-2">
              <span v-if="activity.status" class="rounded-full px-2.5 py-1 text-[10px] font-bold ring-1 ring-inset" :class="audioStatus(activity.status).class">{{ audioStatus(activity.status).label }}</span>
              <time class="text-xs font-medium text-slate-500" :datetime="activity.at">{{ formatVietnamTime(activity.at) }}</time>
            </div>
          </li>
        </ol>
        <div v-else class="p-8 text-center text-sm text-slate-500">Chưa có hoạt động nào.</div>
      </article>

      <p class="pb-2 text-center text-[11px] text-slate-400">Cập nhật lúc {{ formatVietnamTime(dashboard.generated_at) }}</p>
    </template>

    <AdminModal v-model="detailOpen" :title="selectedVocab ? `Từ vựng “${selectedVocab.word}”` : 'Chi tiết từ vựng'">
      <dl v-if="selectedVocab" class="grid gap-4 text-sm sm:grid-cols-2">
        <div><dt class="text-xs font-semibold text-slate-400">Bài học</dt><dd class="mt-1 font-semibold text-slate-800">{{ selectedVocab.lesson_title }}</dd></div>
        <div><dt class="text-xs font-semibold text-slate-400">Trạng thái bài học</dt><dd class="mt-1 text-slate-700">{{ APPROVAL_LABEL[selectedVocab.lesson_approval_status] || selectedVocab.lesson_approval_status }}</dd></div>
        <div><dt class="text-xs font-semibold text-slate-400">Duyệt từ vựng</dt><dd class="mt-1 text-slate-700">{{ APPROVAL_LABEL[selectedVocab.approval_status] || selectedVocab.approval_status }}</dd></div>
        <div><dt class="text-xs font-semibold text-slate-400">Ngày tạo</dt><dd class="mt-1 text-slate-700">{{ formatVietnamTime(selectedVocab.created_at) || '—' }}</dd></div>
        <div><dt class="text-xs font-semibold text-slate-400">Audio đánh vần</dt><dd class="mt-1"><span class="rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset" :class="audioStatus(selectedVocab.spelling_audio_status).class">{{ audioStatus(selectedVocab.spelling_audio_status).label }}</span></dd></div>
        <div><dt class="text-xs font-semibold text-slate-400">Audio đọc thường</dt><dd class="mt-1"><span class="rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset" :class="audioStatus(selectedVocab.normal_audio_status).class">{{ audioStatus(selectedVocab.normal_audio_status).label }}</span></dd></div>
        <div class="sm:col-span-2"><dt class="text-xs font-semibold text-slate-400">Lỗi audio</dt><dd class="mt-1 whitespace-pre-wrap break-words rounded-xl bg-admin-bg p-3 text-xs" :class="selectedVocab.audio_error ? 'text-rose-600' : 'text-slate-500'">{{ selectedVocab.audio_error || attentionHint(selectedVocab) }}</dd></div>
      </dl>
      <template #actions>
        <RouterLink :to="{ name: 'AdminLessons' }" class="rounded-xl bg-admin-cta px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700" @click="detailOpen = false">Mở trang kiểm duyệt</RouterLink>
      </template>
    </AdminModal>
  </AdminPageShell>
</template>
