<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import { toast } from '../../composable/useToast'
import { FEATURE_STATES, FEATURE_STATE_OPTIONS } from '../../config/systemFeatures'
import { adminSettingsService } from '../../services/adminSettingsService'
import { formatVietnamTime } from '../../services/adminSummaryService'

/**
 * Phân quyền chức năng: mỗi chức năng của học sinh / giáo viên có 3 trạng thái
 * Hoạt động / Bảo trì / Tắt. Admin luôn dùng được mọi chức năng.
 */
const ROLE_GROUPS = [
  { role: 'ALL', title: 'Dùng chung (học sinh & giáo viên)', icon: 'message', note: 'Admin vẫn xem được hộp thư; học sinh và giáo viên không nhắn được khi chức năng bị tắt hoặc bảo trì.' },
  { role: 'GUEST', title: 'Khách (chưa đăng nhập)', icon: 'play', note: 'Trang học thử công khai. Cấu hình chủ đề, số từ và lượt chấm ở mục Admin › Học thử.' },
  { role: 'STUDENT', title: 'Học sinh', icon: 'education', note: 'Luôn bật: Tổng quan, Hồ sơ cá nhân' },
  { role: 'EXPERT', title: 'Giáo viên', icon: 'users', note: 'Luôn bật: Tổng quan, Hồ sơ cá nhân' },
]

const STATE_STYLE = {
  active: 'peer-checked:border-emerald-500 peer-checked:bg-emerald-500 peer-checked:text-white',
  maintenance: 'peer-checked:border-amber-500 peer-checked:bg-amber-500 peer-checked:text-white',
  off: 'peer-checked:border-rose-500 peer-checked:bg-rose-500 peer-checked:text-white',
}

const loading = ref(true)
const saving = ref(false)
const loadError = ref('')
const catalog = ref([])
const form = reactive({})
const saved = ref({})
const updatedAt = ref(null)
const updatedBy = ref(null)

const groups = computed(() => ROLE_GROUPS.map((group) => ({
  ...group,
  features: catalog.value.filter((feature) => feature.role === group.role),
})).filter((group) => group.features.length))

const changedKeys = computed(() => Object.keys(form).filter((key) => (
  form[key].state !== saved.value[key]?.state || form[key].message.trim() !== (saved.value[key]?.message || '')
)))

const counts = computed(() => {
  const values = Object.values(form)
  return {
    maintenance: values.filter((item) => item.state === FEATURE_STATES.MAINTENANCE).length,
    off: values.filter((item) => item.state === FEATURE_STATES.OFF).length,
  }
})

function applyData(data) {
  catalog.value = data?.catalog || []
  const features = data?.features || {}
  saved.value = JSON.parse(JSON.stringify(features))
  for (const key of Object.keys(form)) delete form[key]
  for (const feature of catalog.value) {
    form[feature.key] = {
      state: features[feature.key]?.state || FEATURE_STATES.ACTIVE,
      message: features[feature.key]?.message || '',
    }
  }
  updatedAt.value = data?.updated_at || null
  updatedBy.value = data?.updated_by || null
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    applyData(await adminSettingsService.get())
  } catch (error) {
    loadError.value = error?.message || 'Không tải được cấu hình chức năng.'
  } finally {
    loading.value = false
  }
}

function reset() {
  for (const key of changedKeys.value) {
    form[key] = { state: saved.value[key]?.state || FEATURE_STATES.ACTIVE, message: saved.value[key]?.message || '' }
  }
}

function featureLabel(key) {
  return catalog.value.find((feature) => feature.key === key)?.label || key
}

async function save() {
  if (!changedKeys.value.length || saving.value) return
  const blocking = changedKeys.value.filter((key) => form[key].state !== FEATURE_STATES.ACTIVE)
  if (blocking.length) {
    const names = blocking.map((key) => `«${featureLabel(key)}»`).join(', ')
    const confirmed = await toast.confirm(
      `${names} sẽ bị chặn ngay với người dùng đang online (menu và API). Tiếp tục lưu?`,
      { title: 'Xác nhận thay đổi chức năng', confirmText: 'Lưu thay đổi', tone: 'danger' },
    )
    if (!confirmed) return
  }

  saving.value = true
  try {
    const features = Object.fromEntries(changedKeys.value.map((key) => [key, { state: form[key].state, message: form[key].message.trim() }]))
    applyData(await adminSettingsService.update({ features }))
    toast.success('Đã lưu phân quyền chức năng', 'Người dùng sẽ thấy thay đổi trong vòng 1 phút.')
  } catch (error) {
    toast.error('Không lưu được', error?.message || 'Vui lòng thử lại.')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <AdminPageShell title="Phân quyền chức năng" description="Bật, tạm bảo trì hoặc tắt từng chức năng của học sinh và giáo viên. Admin luôn dùng được mọi chức năng.">
    <template #actions>
      <button
        type="button"
        class="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
        :disabled="!changedKeys.length || saving"
        @click="reset"
      >
        Hoàn tác
      </button>
      <button
        type="button"
        class="inline-flex items-center gap-2 rounded-xl bg-admin-cta px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
        :disabled="!changedKeys.length || saving"
        data-test="save-features"
        @click="save"
      >
        <AdminIcon name="check" :size="18" />{{ saving ? 'Đang lưu…' : `Lưu thay đổi${changedKeys.length ? ` (${changedKeys.length})` : ''}` }}
      </button>
    </template>

    <div v-if="loading" class="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">Đang tải cấu hình…</div>
    <div v-else-if="loadError" class="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
      {{ loadError }}
      <button type="button" class="ml-2 font-semibold underline" @click="load">Thử lại</button>
    </div>

    <template v-else>
      <div class="grid gap-4 sm:grid-cols-3">
        <article class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <p class="text-xs font-semibold text-slate-500">Đang bảo trì</p>
          <p class="mt-1 text-2xl font-extrabold text-amber-600" data-test="count-maintenance">{{ counts.maintenance }}</p>
        </article>
        <article class="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <p class="text-xs font-semibold text-slate-500">Đang tắt</p>
          <p class="mt-1 text-2xl font-extrabold text-rose-600" data-test="count-off">{{ counts.off }}</p>
        </article>
        <article class="rounded-2xl border border-slate-200 bg-white p-4 text-xs text-slate-500 shadow-sm">
          <p class="font-semibold">Cập nhật lần cuối</p>
          <p v-if="updatedAt" class="mt-1 text-sm text-slate-700" data-test="updated-info">
            {{ formatVietnamTime(updatedAt) }}<span v-if="updatedBy"> · {{ updatedBy.full_name }}</span>
          </p>
          <p v-else class="mt-1 text-sm text-slate-400">Chưa thay đổi lần nào</p>
        </article>
      </div>

      <article v-for="group in groups" :key="group.role" class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm" :data-test="`group-${group.role}`">
        <div class="flex flex-wrap items-center gap-3 border-b border-slate-100 p-5">
          <span class="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-admin-cta"><AdminIcon :name="group.icon" /></span>
          <div class="min-w-0 flex-1">
            <h3 class="font-bold text-slate-800">{{ group.title }}</h3>
            <p class="mt-0.5 text-xs text-slate-500">{{ group.note }}</p>
          </div>
        </div>

        <div class="divide-y divide-slate-100">
          <div v-for="feature in group.features" :key="feature.key" class="grid gap-3 p-5 lg:grid-cols-[minmax(0,1fr)_auto]" :data-test="`feature-${feature.key}`">
            <div class="min-w-0">
              <p class="font-semibold text-slate-700">
                {{ feature.label }}
                <span v-if="changedKeys.includes(feature.key)" class="ml-1 rounded-full bg-blue-50 px-2 py-0.5 text-[10px] font-bold text-blue-700">Chưa lưu</span>
              </p>
              <p class="mt-0.5 text-xs text-slate-400">{{ feature.description }}</p>
              <p v-if="!feature.backend_enforced" class="mt-0.5 text-[11px] text-slate-400">Chặn trên giao diện (dữ liệu dùng chung với trang Tổng quan).</p>
            </div>

            <div class="flex flex-wrap gap-1.5" role="radiogroup" :aria-label="`Trạng thái ${feature.label}`">
              <label v-for="option in FEATURE_STATE_OPTIONS" :key="option.value" class="cursor-pointer">
                <input v-model="form[feature.key].state" type="radio" class="peer sr-only" :name="feature.key" :value="option.value" :data-test="`state-${feature.key}-${option.value}`" />
                <span
                  class="inline-flex rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-600 transition peer-focus-visible:ring-2 peer-focus-visible:ring-blue-300"
                  :class="STATE_STYLE[option.value]"
                >{{ option.label }}</span>
              </label>
            </div>

            <label v-if="form[feature.key].state !== 'active'" class="block text-xs font-semibold text-slate-600 lg:col-span-2">
              Lời nhắn cho người dùng (không bắt buộc)
              <input
                v-model="form[feature.key].message"
                maxlength="300"
                class="mt-1 h-10 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal outline-none focus:border-admin-cta"
                :placeholder="form[feature.key].state === 'maintenance' ? 'VD: Đang nâng cấp bộ chấm điểm, dự kiến xong lúc 22h.' : 'VD: Chức năng tạm dừng đến hết tháng.'"
                :data-test="`message-${feature.key}`"
              />
            </label>
          </div>
        </div>
      </article>

      <p class="text-xs text-slate-500">
        <b>Bảo trì</b>: menu vẫn hiện kèm nhãn “Bảo trì”, khi mở sẽ thấy màn hình bảo trì.
        <b>Tắt</b>: ẩn khỏi menu và chặn truy cập. Bảo trì toàn hệ thống nằm ở trang <RouterLink :to="{ name: 'AdminSettings' }" class="font-semibold text-admin-cta underline">Cấu hình hệ thống</RouterLink>.
      </p>
    </template>
  </AdminPageShell>
</template>
