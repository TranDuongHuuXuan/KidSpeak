<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import { toast } from '../../composable/useToast'
import { FEATURE_STATES } from '../../config/systemFeatures'
import { adminSettingsService, isoToLocalInput, localInputToIso } from '../../services/adminSettingsService'
import { formatVietnamTime } from '../../services/adminSummaryService'
import SystemBanner from '../../components/common/SystemBanner.vue'

const PASSWORD_MIN = 8
const PASSWORD_MAX = 32
const BANNER_MESSAGE_MAX = 300
const BANNER_TONES = [
  { value: 'info', label: 'Thông tin', swatch: 'bg-sky-400' },
  { value: 'warning', label: 'Lưu ý', swatch: 'bg-amber-400' },
  { value: 'success', label: 'Tin vui', swatch: 'bg-emerald-400' },
]
const BANNER_AUDIENCES = [
  { value: 'ALL', label: 'Mọi người (kể cả khách)' },
  { value: 'STUDENT', label: 'Chỉ học sinh' },
  { value: 'EXPERT', label: 'Chỉ giáo viên' },
]
const SESSION_PRESETS = [
  { value: 30, label: '30 phút' },
  { value: 60, label: '1 giờ' },
  { value: 120, label: '2 giờ' },
  { value: 480, label: '8 giờ' },
  { value: 1440, label: '1 ngày' },
  { value: 10080, label: '7 ngày' },
  { value: 43200, label: '30 ngày' },
]

const loading = ref(true)
const saving = ref(false)
const loadError = ref('')
const form = reactive({
  maintenance: { enabled: false, message: '', until: '' },
  account: { allow_registration: true, allow_teacher_requests: true },
  security: { password_min_length: PASSWORD_MIN, session_minutes: 60 },
  banner: { enabled: false, message: '', tone: 'info', audience: 'ALL', starts_at: '', ends_at: '', dismissible: true },
})
const saved = ref(JSON.parse(JSON.stringify(form)))
const updatedAt = ref(null)
const updatedBy = ref(null)
const featureSummary = ref({ maintenance: 0, off: 0 })

const sessionOptions = computed(() => {
  const current = saved.value.security.session_minutes
  if (SESSION_PRESETS.some((option) => option.value === current)) return SESSION_PRESETS
  return [...SESSION_PRESETS, { value: current, label: `${current} phút (hiện tại)` }].sort((a, b) => a.value - b.value)
})

function normalized(section) {
  if (section === 'maintenance') return { ...form.maintenance, message: form.maintenance.message.trim() }
  if (section === 'banner') return { ...form.banner, message: form.banner.message.trim() }
  if (section === 'security') return { ...form.security, password_min_length: Number(form.security.password_min_length) }
  return { ...form[section] }
}

const changedSections = computed(() => ['maintenance', 'account', 'security', 'banner'].filter(
  (section) => JSON.stringify(normalized(section)) !== JSON.stringify(saved.value[section]),
))
const dirty = computed(() => changedSections.value.length > 0)

const passwordError = computed(() => {
  const value = Number(form.security.password_min_length)
  return Number.isInteger(value) && value >= PASSWORD_MIN && value <= PASSWORD_MAX
    ? ''
    : `Nhập số nguyên từ ${PASSWORD_MIN} đến ${PASSWORD_MAX}.`
})

const bannerError = computed(() => {
  const banner = form.banner
  if (banner.enabled && !banner.message.trim()) return 'Nhập nội dung banner trước khi bật.'
  if (banner.starts_at && banner.ends_at && banner.ends_at <= banner.starts_at) return 'Thời gian kết thúc phải sau thời gian bắt đầu.'
  return ''
})

const bannerPreview = computed(() => (form.banner.message.trim()
  ? { id: 'preview', message: form.banner.message.trim(), tone: form.banner.tone, dismissible: form.banner.dismissible }
  : null))

const bannerStatus = computed(() => {
  const banner = saved.value.banner
  if (!banner.enabled) return { label: 'Đang tắt', css: 'bg-slate-100 text-slate-600' }
  const now = Date.now()
  const start = banner.starts_at ? new Date(banner.starts_at).getTime() : null
  const end = banner.ends_at ? new Date(banner.ends_at).getTime() : null
  if (end && end <= now) return { label: 'Đã hết hạn', css: 'bg-slate-100 text-slate-600' }
  if (start && start > now) return { label: 'Đã lên lịch', css: 'bg-blue-50 text-blue-700' }
  return { label: 'Đang hiển thị', css: 'bg-emerald-50 text-emerald-700' }
})

function applyData(data) {
  const maintenance = data?.maintenance || {}
  saved.value = {
    maintenance: {
      enabled: Boolean(maintenance.enabled),
      message: maintenance.message || '',
      until: isoToLocalInput(maintenance.until),
    },
    account: {
      allow_registration: data?.account?.allow_registration !== false,
      allow_teacher_requests: data?.account?.allow_teacher_requests !== false,
    },
    security: {
      password_min_length: Number(data?.security?.password_min_length) || PASSWORD_MIN,
      session_minutes: Number(data?.security?.session_minutes) || 60,
    },
    banner: {
      enabled: Boolean(data?.banner?.enabled),
      message: data?.banner?.message || '',
      tone: data?.banner?.tone || 'info',
      audience: data?.banner?.audience || 'ALL',
      starts_at: isoToLocalInput(data?.banner?.starts_at),
      ends_at: isoToLocalInput(data?.banner?.ends_at),
      dismissible: data?.banner?.dismissible !== false,
    },
  }
  reset()
  const states = Object.values(data?.features || {}).map((item) => item.state)
  featureSummary.value = {
    maintenance: states.filter((state) => state === FEATURE_STATES.MAINTENANCE).length,
    off: states.filter((state) => state === FEATURE_STATES.OFF).length,
  }
  updatedAt.value = data?.updated_at || null
  updatedBy.value = data?.updated_by || null
}

function reset() {
  for (const section of Object.keys(saved.value)) Object.assign(form[section], saved.value[section])
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    applyData(await adminSettingsService.get())
  } catch (error) {
    loadError.value = error?.message || 'Không tải được cấu hình hệ thống.'
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!dirty.value || saving.value) return
  if (passwordError.value) {
    toast.error('Chưa lưu được', `Độ dài mật khẩu tối thiểu: ${passwordError.value}`)
    return
  }
  if (changedSections.value.includes('banner') && bannerError.value) {
    toast.error('Chưa lưu được', `Banner: ${bannerError.value}`)
    return
  }
  if (form.maintenance.enabled && !saved.value.maintenance.enabled) {
    const confirmed = await toast.confirm(
      'Toàn bộ học sinh và giáo viên sẽ không dùng được hệ thống (kể cả người đang online) cho tới khi bạn tắt bảo trì. Admin vẫn đăng nhập bình thường.',
      { title: 'Bật bảo trì toàn hệ thống?', confirmText: 'Bật bảo trì', tone: 'danger' },
    )
    if (!confirmed) return
  }

  const payload = {}
  for (const section of changedSections.value) {
    if (section === 'maintenance') {
      payload.maintenance = { ...normalized('maintenance'), until: localInputToIso(form.maintenance.until) }
    } else if (section === 'banner') {
      payload.banner = {
        ...normalized('banner'),
        starts_at: localInputToIso(form.banner.starts_at),
        ends_at: localInputToIso(form.banner.ends_at),
      }
    } else {
      payload[section] = normalized(section)
    }
  }

  saving.value = true
  try {
    applyData(await adminSettingsService.update(payload))
    toast.success(
      payload.maintenance?.enabled && !payload.account && !payload.security ? 'Đã bật bảo trì toàn hệ thống' : 'Đã lưu cấu hình hệ thống',
      payload.security?.session_minutes ? 'Thời lượng phiên mới áp dụng từ lần đăng nhập tiếp theo.' : '',
    )
  } catch (error) {
    toast.error('Không lưu được', error?.message || 'Vui lòng thử lại.')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <AdminPageShell title="Cấu hình hệ thống" description="Bảo trì toàn hệ thống, tài khoản, bảo mật và banner thông báo của KidSpeak.">
    <template #actions>
      <button
        type="button"
        class="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
        :disabled="!dirty || saving"
        @click="reset"
      >
        Hoàn tác
      </button>
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-xl bg-admin-cta px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
        :disabled="!dirty || saving"
        data-test="save-settings"
        @click="save"
      >
        <AdminIcon name="check" :size="18" />{{ saving ? 'Đang lưu…' : 'Lưu thay đổi' }}
      </button>
    </template>

    <div v-if="loading" class="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">Đang tải cấu hình…</div>
    <div v-else-if="loadError" class="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
      {{ loadError }}
      <button type="button" class="ml-2 font-semibold underline" @click="load">Thử lại</button>
    </div>

    <template v-else>
      <div class="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <!-- Bảo trì toàn hệ thống -->
        <article class="rounded-2xl border bg-white p-5 shadow-sm sm:p-6" :class="saved.maintenance.enabled ? 'border-amber-300' : 'border-slate-200'">
          <div class="mb-5 flex items-center gap-3">
            <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-50 text-amber-700"><AdminIcon name="settings" /></span>
            <div class="min-w-0 flex-1">
              <h3 class="font-bold text-slate-800">Bảo trì toàn hệ thống</h3>
              <p class="text-xs text-slate-400">Học sinh và giáo viên không đăng nhập / sử dụng được; Admin vẫn làm việc bình thường.</p>
            </div>
            <span
              class="rounded-full px-3 py-1 text-xs font-bold"
              :class="saved.maintenance.enabled ? 'bg-amber-100 text-amber-700' : 'bg-emerald-50 text-emerald-700'"
              data-test="maintenance-status"
            >{{ saved.maintenance.enabled ? 'Đang bảo trì' : 'Đang hoạt động' }}</span>
          </div>

          <div class="space-y-4">
            <label class="flex items-center justify-between gap-4 rounded-xl bg-slate-50 p-4">
              <span>
                <span class="block text-sm font-semibold text-slate-700">Bật chế độ bảo trì</span>
                <span class="mt-1 block text-xs text-slate-400">Người đang online sẽ được chuyển sang màn hình bảo trì trong vòng 1 phút.</span>
              </span>
              <input v-model="form.maintenance.enabled" type="checkbox" class="h-5 w-5 accent-amber-600" data-test="maintenance-toggle" />
            </label>

            <label class="block text-sm font-semibold text-slate-700">
              Lời nhắn hiển thị
              <textarea
                v-model="form.maintenance.message"
                rows="3"
                maxlength="500"
                class="mt-1.5 w-full rounded-xl border border-slate-200 p-3 font-normal outline-none focus:border-admin-cta"
                placeholder="Hệ thống đang bảo trì để nâng cấp. Vui lòng quay lại sau."
                data-test="maintenance-message"
              />
            </label>

            <label class="block text-sm font-semibold text-slate-700">
              Dự kiến hoàn tất (không bắt buộc)
              <input
                v-model="form.maintenance.until"
                type="datetime-local"
                class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 font-normal outline-none focus:border-admin-cta sm:w-72"
                data-test="maintenance-until"
              />
            </label>
          </div>
        </article>

        <!-- Phân quyền chức năng (tóm tắt) -->
        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div class="mb-4 flex items-center gap-3">
            <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-admin-cta"><AdminIcon name="roles" /></span>
            <div>
              <h3 class="font-bold text-slate-800">Phân quyền chức năng</h3>
              <p class="text-xs text-slate-400">Bảo trì / tắt từng chức năng riêng lẻ (kể cả Tin nhắn)</p>
            </div>
          </div>
          <p class="text-sm text-slate-600">
            <b class="text-amber-600">{{ featureSummary.maintenance }}</b> chức năng đang bảo trì,
            <b class="text-rose-600">{{ featureSummary.off }}</b> chức năng đang tắt.
          </p>
          <RouterLink
            :to="{ name: 'AdminRoles' }"
            class="mt-4 inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Mở trang phân quyền <AdminIcon name="arrow" :size="15" />
          </RouterLink>
        </article>
      </div>

      <div class="grid gap-5 xl:grid-cols-2">
        <!-- Cấu hình tài khoản -->
        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div class="mb-3 flex items-center gap-3">
            <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-700"><AdminIcon name="users" /></span>
            <div>
              <h3 class="font-bold text-slate-800">Cấu hình tài khoản</h3>
              <p class="text-xs text-slate-400">Đăng ký mới và yêu cầu làm giáo viên</p>
            </div>
          </div>
          <div class="divide-y divide-slate-100">
            <label class="flex items-center justify-between gap-4 py-4">
              <span>
                <span class="block text-sm font-semibold text-slate-700">Cho phép đăng ký tài khoản mới</span>
                <span class="mt-1 block text-xs text-slate-400">Tắt: trang Đăng ký hiện thông báo tạm dừng, API đăng ký từ chối. Tài khoản cũ vẫn đăng nhập bình thường.</span>
              </span>
              <input v-model="form.account.allow_registration" type="checkbox" class="h-5 w-5 accent-blue-600" data-test="allow-registration" />
            </label>
            <label class="flex items-center justify-between gap-4 py-4">
              <span>
                <span class="block text-sm font-semibold text-slate-700">Nhận yêu cầu đăng ký làm giáo viên</span>
                <span class="mt-1 block text-xs text-slate-400">Tắt: học sinh không gửi được hồ sơ mới. Hồ sơ đã gửi vẫn được duyệt bình thường.</span>
              </span>
              <input v-model="form.account.allow_teacher_requests" type="checkbox" class="h-5 w-5 accent-blue-600" data-test="allow-teacher-requests" />
            </label>
          </div>
        </article>

        <!-- Cấu hình bảo mật -->
        <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div class="mb-3 flex items-center gap-3">
            <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-50 text-violet-700"><AdminIcon name="lock" /></span>
            <div>
              <h3 class="font-bold text-slate-800">Cấu hình bảo mật</h3>
              <p class="text-xs text-slate-400">Mật khẩu và phiên đăng nhập</p>
            </div>
          </div>
          <div class="space-y-4 py-2">
            <label class="block text-sm font-semibold text-slate-700">
              Độ dài mật khẩu tối thiểu
              <span class="mt-1.5 flex items-center gap-2">
                <input
                  v-model.number="form.security.password_min_length"
                  type="number"
                  :min="PASSWORD_MIN"
                  :max="PASSWORD_MAX"
                  class="h-11 w-28 rounded-xl border px-3 font-normal outline-none focus:border-admin-cta"
                  :class="passwordError ? 'border-rose-300' : 'border-slate-200'"
                  data-test="password-min-length"
                />
                <span class="text-xs font-normal text-slate-400">ký tự ({{ PASSWORD_MIN }}–{{ PASSWORD_MAX }})</span>
              </span>
              <span v-if="passwordError" class="mt-1 block text-xs font-normal text-rose-600">{{ passwordError }}</span>
              <span v-else class="mt-1 block text-xs font-normal text-slate-400">Áp dụng khi đăng ký và đổi mật khẩu; mật khẩu hiện có không bị ảnh hưởng.</span>
            </label>
            <label class="block text-sm font-semibold text-slate-700">
              Thời lượng phiên đăng nhập
              <select
                v-model.number="form.security.session_minutes"
                class="mt-1.5 block h-11 w-48 rounded-xl border border-slate-200 bg-white px-3 font-normal outline-none focus:border-admin-cta"
                data-test="session-minutes"
              >
                <option v-for="option in sessionOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
              </select>
              <span class="mt-1 block text-xs font-normal text-slate-400">Hết thời lượng này người dùng phải đăng nhập lại. Áp dụng cho lần đăng nhập tiếp theo.</span>
            </label>
          </div>
        </article>
      </div>

      <!-- Banner thông báo hệ thống -->
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6" data-test="banner-card">
        <div class="mb-5 flex items-center gap-3">
          <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-sky-50 text-sky-700"><AdminIcon name="bell" /></span>
          <div class="min-w-0 flex-1">
            <h3 class="font-bold text-slate-800">Banner thông báo</h3>
            <p class="text-xs text-slate-400">Dải thông báo ngắn ở đầu trang (trang công khai và khu vực học sinh / giáo viên).</p>
          </div>
          <span class="rounded-full px-3 py-1 text-xs font-bold" :class="bannerStatus.css" data-test="banner-status">{{ bannerStatus.label }}</span>
        </div>

        <div class="grid gap-5 lg:grid-cols-2">
          <div class="space-y-4">
            <label class="flex items-center justify-between gap-4 rounded-xl bg-slate-50 p-4">
              <span class="text-sm font-semibold text-slate-700">Hiển thị banner</span>
              <input v-model="form.banner.enabled" type="checkbox" class="h-5 w-5 accent-blue-600" data-test="banner-enabled" />
            </label>
            <label class="block text-sm font-semibold text-slate-700">
              Nội dung
              <textarea
                v-model="form.banner.message"
                rows="3"
                :maxlength="BANNER_MESSAGE_MAX"
                class="mt-1.5 w-full rounded-xl border border-slate-200 p-3 font-normal outline-none focus:border-admin-cta"
                placeholder="VD: Tối thứ Bảy 22h–23h hệ thống bảo trì định kỳ."
                data-test="banner-message"
              />
              <span class="mt-1 block text-right text-xs font-normal text-slate-400">{{ form.banner.message.length }}/{{ BANNER_MESSAGE_MAX }}</span>
            </label>
            <div class="grid gap-4 sm:grid-cols-2">
              <label class="block text-sm font-semibold text-slate-700">
                Bắt đầu (không bắt buộc)
                <input v-model="form.banner.starts_at" type="datetime-local" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 font-normal outline-none focus:border-admin-cta" data-test="banner-starts" />
              </label>
              <label class="block text-sm font-semibold text-slate-700">
                Kết thúc (không bắt buộc)
                <input v-model="form.banner.ends_at" type="datetime-local" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 font-normal outline-none focus:border-admin-cta" data-test="banner-ends" />
              </label>
            </div>
            <p v-if="bannerError" class="text-xs text-rose-600" data-test="banner-error">{{ bannerError }}</p>
          </div>

          <div class="space-y-4">
            <fieldset>
              <legend class="text-sm font-semibold text-slate-700">Màu sắc</legend>
              <div class="mt-1.5 flex flex-wrap gap-2">
                <label v-for="option in BANNER_TONES" :key="option.value" class="cursor-pointer">
                  <input v-model="form.banner.tone" type="radio" name="banner-tone" :value="option.value" class="peer sr-only" :data-test="`banner-tone-${option.value}`" />
                  <span class="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 peer-checked:border-admin-cta peer-checked:bg-blue-50 peer-checked:text-blue-700">
                    <span class="h-3 w-3 rounded-full" :class="option.swatch"></span>{{ option.label }}
                  </span>
                </label>
              </div>
            </fieldset>
            <label class="block text-sm font-semibold text-slate-700">
              Ai sẽ thấy
              <select v-model="form.banner.audience" class="mt-1.5 block h-11 w-full rounded-xl border border-slate-200 bg-white px-3 font-normal outline-none focus:border-admin-cta sm:w-64" data-test="banner-audience">
                <option v-for="option in BANNER_AUDIENCES" :key="option.value" :value="option.value">{{ option.label }}</option>
              </select>
            </label>
            <label class="flex items-center gap-3 text-sm font-semibold text-slate-700">
              <input v-model="form.banner.dismissible" type="checkbox" class="h-4 w-4 accent-blue-600" data-test="banner-dismissible" />
              Cho phép người dùng bấm ẩn
            </label>
            <div>
              <p class="text-sm font-semibold text-slate-700">Xem trước</p>
              <div class="mt-1.5 overflow-hidden rounded-xl border border-slate-200">
                <SystemBanner v-if="bannerPreview" :preview="bannerPreview" />
                <p v-else class="p-3 text-xs text-slate-400">Nhập nội dung để xem trước.</p>
              </div>
              <p class="mt-1 text-xs text-slate-400">Sửa banner rồi lưu → banner hiện lại cả với người đã bấm ẩn trước đó.</p>
            </div>
          </div>
        </div>
      </article>

      <p class="text-xs text-slate-400" data-test="updated-info">
        <template v-if="updatedAt">Cập nhật lần cuối: {{ formatVietnamTime(updatedAt) }}<span v-if="updatedBy"> bởi {{ updatedBy.full_name }}</span></template>
        <template v-else>Chưa thay đổi lần nào.</template>
      </p>
    </template>
  </AdminPageShell>
</template>
