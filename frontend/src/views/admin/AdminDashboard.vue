<script setup>
/**
 * Admin › Tổng quan — số liệu thật từ GET /admin/summary (dùng chung API với trang "Tổng hợp").
 * users: tổng tài khoản, theo vai trò, đăng ký theo tháng, yêu cầu nâng cấp giáo viên
 * stats: bài học / từ vựng theo trạng thái duyệt · activities: hoạt động nội dung gần đây
 */
import { computed, onMounted, ref } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import { fetchAdminDashboard, formatVietnamTime } from '../../services/adminSummaryService'
import { adminGuestLearningService } from '../../services/adminGuestLearningService'

const ACTIVITY_LIMIT = 6

const dashboard = ref(null)
const loading = ref(true)
const errorMessage = ref('')

async function loadDashboard() {
  loading.value = true
  errorMessage.value = ''
  try {
    dashboard.value = await fetchAdminDashboard({ attentionLimit: 1, activityLimit: ACTIVITY_LIMIT })
  } catch (error) {
    console.error('Không thể tải dữ liệu tổng quan cho Admin.', error)
    errorMessage.value = error?.message || 'Chưa tải được dữ liệu tổng quan. Vui lòng thử lại.'
  } finally {
    loading.value = false
  }
}

onMounted(loadDashboard)

// ── Học thử của khách (30 ngày) — lỗi thì ẩn thẻ, không ảnh hưởng phần còn lại ─────
const guestStats = ref(null)
onMounted(async () => {
  try {
    guestStats.value = await adminGuestLearningService.stats(30)
  } catch (error) {
    console.error('Không thể tải thống kê học thử.', error)
  }
})
const guestFigures = computed(() => [
  { label: 'Lượt chấm', value: guestStats.value?.scores ?? 0 },
  { label: 'Khách học thử', value: guestStats.value?.guests ?? 0 },
  { label: 'Khách đã đăng ký', value: guestStats.value?.converted ?? 0 },
  { label: 'Tỉ lệ chuyển đổi', value: `${guestStats.value?.conversion_rate ?? 0}%` },
])

const users = computed(() => dashboard.value?.users || null)
const contentStats = computed(() => dashboard.value?.stats || null)
const byRole = computed(() => users.value?.by_role || { STUDENT: 0, EXPERT: 0, ADMIN: 0, OTHER: 0 })
const totalUsers = computed(() => users.value?.total ?? 0)

const stats = computed(() => [
  { label: 'Tổng người dùng', value: totalUsers.value, icon: 'users', iconClass: 'bg-blue-50 text-blue-600', note: `${users.value?.active ?? 0} tài khoản đang hoạt động` },
  { label: 'Giáo viên', value: byRole.value.EXPERT, icon: 'roles', iconClass: 'bg-violet-50 text-violet-600', note: 'Đã được cấp quyền' },
  { label: 'Học viên', value: byRole.value.STUDENT, icon: 'dashboard', iconClass: 'bg-amber-50 text-amber-700', note: 'Đang tham gia học tập' },
  { label: 'Bài học', value: contentStats.value?.total_lessons ?? 0, icon: 'lessons', iconClass: 'bg-cyan-50 text-cyan-700', note: `${contentStats.value?.total_vocabularies ?? 0} từ vựng` },
  { label: 'Chờ duyệt', value: contentStats.value?.pending_lessons ?? 0, icon: 'verify', iconClass: 'bg-orange-50 text-orange-600', note: `Bài học cần kiểm duyệt · ${contentStats.value?.pending_vocabularies ?? 0} từ vựng chờ duyệt` },
  { label: 'Yêu cầu giáo viên', value: users.value?.pending_upgrade_requests ?? 0, icon: 'bell', iconClass: 'bg-rose-50 text-rose-600', note: 'Yêu cầu nâng cấp đang chờ xử lý' },
])

// ── Phân bố vai trò (biểu đồ vòng) ─────────────────────────────────────────
const roleStats = computed(() => [
  { label: 'Học viên', count: byRole.value.STUDENT, color: 'bg-blue-500', hex: '#3b82f6' },
  { label: 'Giáo viên', count: byRole.value.EXPERT, color: 'bg-amber-500', hex: '#f59e0b' },
  { label: 'Quản trị', count: byRole.value.ADMIN, color: 'bg-violet-500', hex: '#8b5cf6' },
  ...(byRole.value.OTHER ? [{ label: 'Chưa phân quyền', count: byRole.value.OTHER, color: 'bg-slate-400', hex: '#94a3b8' }] : []),
])
const roleGradient = computed(() => {
  const total = roleStats.value.reduce((sum, role) => sum + role.count, 0)
  if (!total) return '#e2e8f0'
  let start = 0
  const stops = roleStats.value.map((role) => {
    const end = start + (role.count / total) * 100
    const stop = `${role.hex} ${start}% ${end}%`
    start = end
    return stop
  })
  return `conic-gradient(${stops.join(', ')})`
})

// ── Tăng trưởng người dùng (đăng ký mới theo tháng) ─────────────────────────
const CHART = { left: 40, right: 620, top: 25, bottom: 175 }
const signups = computed(() => users.value?.monthly_signups || [])
const signupMax = computed(() => Math.max(1, ...signups.value.map((item) => item.count)))
const chartPoints = computed(() => {
  const items = signups.value
  const step = items.length > 1 ? (CHART.right - CHART.left) / (items.length - 1) : 0
  return items.map((item, index) => ({
    ...item,
    x: CHART.left + step * index,
    y: CHART.bottom - (item.count / signupMax.value) * (CHART.bottom - CHART.top),
    label: `Tháng ${Number(item.month.slice(5))}`,
  }))
})
const linePath = computed(() => chartPoints.value.map((p, i) => `${i ? 'L' : 'M'}${p.x} ${p.y}`).join(' '))
const areaPath = computed(() => {
  const points = chartPoints.value
  if (!points.length) return ''
  return `${linePath.value} V190 H${points[0].x}Z`
})
const signupTotal = computed(() => signups.value.reduce((sum, item) => sum + item.count, 0))
const gridLines = computed(() => [0, 1, 2, 3].map((i) => ({
  y: CHART.top + (i * (CHART.bottom - CHART.top)) / 3,
  value: Math.round(signupMax.value * (1 - i / 3)),
})))

// ── Kiểm duyệt nội dung ────────────────────────────────────────────────────
const APPROVAL_ROWS = [
  { key: 'approved', label: 'Đã duyệt', color: 'bg-emerald-500' },
  { key: 'pending', label: 'Chờ duyệt', color: 'bg-amber-400' },
  { key: 'rejected', label: 'Từ chối', color: 'bg-rose-400' },
]
const approvalGroups = computed(() => [
  { title: 'Bài học', counts: contentStats.value?.lesson_approval || {} },
  { title: 'Từ vựng', counts: contentStats.value?.vocabulary_approval || {} },
].map((group) => {
  const total = APPROVAL_ROWS.reduce((sum, row) => sum + (group.counts[row.key] || 0), 0)
  return {
    ...group,
    total,
    rows: APPROVAL_ROWS.map((row) => ({
      ...row,
      count: group.counts[row.key] || 0,
      percent: total ? Math.round(((group.counts[row.key] || 0) / total) * 100) : 0,
    })),
  }
}))

// ── Hoạt động gần đây: nội dung + yêu cầu nâng cấp giáo viên ────────────────
const ACTIVITY_ICON = {
  lesson_created: { icon: 'plus', class: 'bg-cyan-50 text-cyan-700' },
  lesson_approved: { icon: 'circleCheck', class: 'bg-emerald-50 text-emerald-700' },
  vocabulary_created: { icon: 'edit', class: 'bg-violet-50 text-violet-700' },
  audio_generated: { icon: 'volume', class: 'bg-sky-50 text-sky-700' },
  upgrade_requested: { icon: 'education', class: 'bg-amber-50 text-amber-700' },
}
const STATUS_LABEL = {
  pending: { text: 'Chờ xử lý', class: 'bg-amber-50 text-amber-700 ring-amber-600/20' },
  approved: { text: 'Đã duyệt', class: 'bg-emerald-50 text-emerald-700 ring-emerald-600/15' },
  activated: { text: 'Đã kích hoạt', class: 'bg-blue-50 text-blue-700 ring-blue-600/15' },
  rejected: { text: 'Từ chối', class: 'bg-rose-50 text-rose-700 ring-rose-600/15' },
  ready: { text: 'Audio sẵn sàng', class: 'bg-emerald-50 text-emerald-700 ring-emerald-600/15' },
  failed: { text: 'Audio lỗi', class: 'bg-rose-50 text-rose-700 ring-rose-600/15' },
}
const activityItems = computed(() => {
  const content = (dashboard.value?.activities || []).map((item) => ({
    id: item.id, type: item.type, title: item.title, at: item.at, status: item.status || null,
  }))
  const upgrades = (users.value?.recent_upgrade_requests || []).map((request) => ({
    id: `upgrade-${request.id}`,
    type: 'upgrade_requested',
    title: `${request.full_name} gửi yêu cầu làm giáo viên`,
    at: request.submitted_at,
    status: request.status,
  }))
  return [...content, ...upgrades]
    .filter((item) => item.at)
    .sort((a, b) => new Date(b.at) - new Date(a.at))
    .slice(0, ACTIVITY_LIMIT)
})
</script>

<template>
  <AdminPageShell title="Tổng quan" description="Chào mừng trở lại! Đây là tình hình hoạt động của KidSpeak hôm nay.">
    <template #actions>
      <button type="button" class="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 shadow-sm transition hover:bg-slate-50 disabled:cursor-wait disabled:opacity-60" :disabled="loading" @click="loadDashboard">
        <AdminIcon name="clock" :size="16" />{{ loading ? 'Đang tải…' : 'Làm mới' }}
      </button>
    </template>

    <div v-if="errorMessage" class="rounded-2xl border border-rose-100 bg-rose-50 p-6 text-center" role="alert">
      <p class="text-sm font-semibold text-rose-700">{{ errorMessage }}</p>
      <button type="button" class="mt-4 rounded-xl bg-admin-cta px-5 py-2.5 text-sm font-bold text-white hover:bg-blue-700" @click="loadDashboard">Thử tải lại</button>
    </div>

    <template v-else>
      <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" :aria-busy="loading">
        <article v-for="stat in stats" :key="stat.label" class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div class="flex items-start justify-between gap-3">
            <div>
              <p class="text-sm font-medium text-slate-500">{{ stat.label }}</p>
              <p class="mt-3 text-3xl font-extrabold text-slate-800">
                <span v-if="loading && !dashboard" class="inline-block h-8 w-14 animate-pulse rounded-lg bg-slate-100" aria-hidden="true"></span>
                <template v-else>{{ stat.value }}</template>
              </p>
            </div>
            <span class="flex h-11 w-11 items-center justify-center rounded-xl" :class="stat.iconClass"><AdminIcon :name="stat.icon" /></span>
          </div>
          <p class="mt-3 text-xs text-slate-400">{{ stat.note }}</p>
        </article>
      </div>

      <article v-if="guestStats" class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6" data-test="guest-learning-card">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 class="font-bold text-slate-800">Học thử của khách · 30 ngày</h3>
            <p class="mt-1 text-xs text-slate-500">Khách đã đăng ký = học thử rồi lưu kết quả vào tài khoản học sinh.</p>
          </div>
          <RouterLink :to="{ name: 'AdminGuestLearning' }" class="text-sm font-semibold text-admin-cta hover:underline">Xem chi tiết</RouterLink>
        </div>
        <dl class="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div v-for="item in guestFigures" :key="item.label" class="rounded-xl bg-slate-50 p-3">
            <dt class="text-xs font-semibold text-slate-500">{{ item.label }}</dt>
            <dd class="mt-1 text-2xl font-extrabold text-slate-800">{{ item.value }}</dd>
          </div>
        </dl>
      </article>

      <div class="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(280px,0.8fr)]">
        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div><h3 class="font-bold text-slate-800">Tăng trưởng người dùng</h3><p class="mt-1 text-xs text-slate-400">Số tài khoản đăng ký mới trong 6 tháng gần đây</p></div>
            <span class="rounded-lg bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-700">{{ signupTotal }} đăng ký</span>
          </div>
          <div class="mt-6 overflow-hidden">
            <svg v-if="chartPoints.length" viewBox="0 0 640 230" role="img" :aria-label="`Đăng ký mới theo tháng: ${chartPoints.map((p) => `${p.label} ${p.count}`).join(', ')}`" class="h-56 w-full overflow-visible">
              <defs><linearGradient id="users-area" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stop-color="#fbbf24" stop-opacity=".28" /><stop offset="100%" stop-color="#fbbf24" stop-opacity="0" /></linearGradient></defs>
              <g v-for="line in gridLines" :key="line.y">
                <path :d="`M40 ${line.y}H620`" stroke="#e2e8f0" stroke-dasharray="4 5" />
                <text x="30" :y="line.y + 4" text-anchor="end" fill="#cbd5e1" font-size="10">{{ line.value }}</text>
              </g>
              <path :d="areaPath" fill="url(#users-area)" />
              <path :d="linePath" fill="none" stroke="#f59e0b" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
              <g v-for="point in chartPoints" :key="point.month">
                <circle :cx="point.x" :cy="point.y" r="4" fill="#fff" stroke="#f59e0b" stroke-width="3"><title>{{ point.label }}: {{ point.count }} đăng ký</title></circle>
                <text :x="point.x" :y="point.y - 12" text-anchor="middle" fill="#b45309" font-size="11" font-weight="700">{{ point.count }}</text>
                <text :x="point.x" y="215" text-anchor="middle" fill="#94a3b8" font-size="11">{{ point.label }}</text>
              </g>
            </svg>
            <div v-else class="flex h-56 items-center justify-center text-sm text-slate-400">{{ loading ? 'Đang tải biểu đồ…' : 'Chưa có dữ liệu đăng ký.' }}</div>
          </div>
        </article>

        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <h3 class="font-bold text-slate-800">Phân bố người dùng</h3><p class="mt-1 text-xs text-slate-400">Theo vai trò tài khoản</p>
          <div class="mt-6 flex items-center gap-6">
            <div class="relative h-36 w-36 shrink-0 rounded-full" :style="{ background: roleGradient }">
              <div class="absolute inset-5 flex flex-col items-center justify-center rounded-full bg-white"><span class="text-2xl font-extrabold text-slate-800">{{ totalUsers }}</span><span class="text-[10px] text-slate-400">tài khoản</span></div>
            </div>
            <div class="min-w-0 flex-1 space-y-3">
              <div v-for="role in roleStats" :key="role.label" class="flex items-center justify-between gap-2 text-sm"><span class="flex items-center gap-2 text-slate-500"><i class="h-2.5 w-2.5 rounded-full" :class="role.color"></i>{{ role.label }}</span><strong class="text-slate-700">{{ role.count }}</strong></div>
            </div>
          </div>
        </article>
      </div>

      <div class="grid gap-5 xl:grid-cols-2">
        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div class="flex items-center justify-between gap-3">
            <div><h3 class="font-bold text-slate-800">Kiểm duyệt nội dung</h3><p class="mt-1 text-xs text-slate-400">Bài học và từ vựng theo trạng thái duyệt</p></div>
            <RouterLink :to="{ name: 'AdminLessons' }" class="text-xs font-semibold text-admin-cta hover:underline">Duyệt bài học</RouterLink>
          </div>
          <div class="mt-6 space-y-6">
            <div v-for="group in approvalGroups" :key="group.title">
              <p class="mb-3 flex items-center justify-between text-xs font-bold text-slate-600"><span>{{ group.title }}</span><span class="font-medium text-slate-400">{{ group.total }} mục</span></p>
              <div class="space-y-2.5">
                <div v-for="row in group.rows" :key="row.key" class="grid grid-cols-[80px_1fr_auto] items-center gap-3 text-xs">
                  <span class="text-slate-500">{{ row.label }}</span>
                  <div class="h-2 overflow-hidden rounded-full bg-slate-100"><div class="h-full rounded-full transition-all" :class="row.color" :style="{ width: `${row.percent}%` }"></div></div>
                  <span class="w-16 text-right font-semibold text-slate-700">{{ row.count }} <span class="font-normal text-slate-400">({{ row.percent }}%)</span></span>
                </div>
              </div>
            </div>
          </div>
        </article>

        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div class="flex items-center justify-between">
            <div><h3 class="font-bold text-slate-800">Hoạt động gần đây</h3><p class="mt-1 text-xs text-slate-400">Nội dung và yêu cầu giáo viên mới nhất · giờ Việt Nam</p></div>
            <RouterLink :to="{ name: 'AdminSummary' }" class="text-xs font-semibold text-admin-cta hover:underline">Xem tổng hợp</RouterLink>
          </div>
          <div class="mt-5 divide-y divide-slate-100">
            <div v-for="activity in activityItems" :key="activity.id" class="flex items-center gap-3 py-3 first:pt-0 last:pb-0">
              <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl" :class="(ACTIVITY_ICON[activity.type] || {}).class || 'bg-slate-100 text-slate-500'"><AdminIcon :name="(ACTIVITY_ICON[activity.type] || {}).icon || 'clock'" :size="17" /></span>
              <div class="min-w-0 flex-1"><p class="truncate text-sm font-medium text-slate-700">{{ activity.title }}</p><p class="mt-1 text-xs text-slate-400">{{ formatVietnamTime(activity.at) }}</p></div>
              <span v-if="STATUS_LABEL[activity.status]" class="shrink-0 rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ring-inset" :class="STATUS_LABEL[activity.status].class">{{ STATUS_LABEL[activity.status].text }}</span>
            </div>
            <p v-if="!activityItems.length" class="py-8 text-center text-sm text-slate-400">{{ loading ? 'Đang tải…' : 'Chưa có hoạt động gần đây.' }}</p>
          </div>
        </article>
      </div>
    </template>
  </AdminPageShell>
</template>
