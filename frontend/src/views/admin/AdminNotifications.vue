<script setup>
/**
 * Admin › Thông báo: soạn bản nháp → gửi tới học viên / giáo viên (hiện ở chuông của họ) → thu hồi nếu cần.
 * Bản tin đã gửi không sửa / xóa được: phải thu hồi trước.
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminModal from '../../components/admin/AdminModal.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import AppPagination from '../../components/common/AppPagination.vue'
import { toast } from '../../composable/useToast'
import { adminAnnouncementService, AUDIENCE_OPTIONS, TYPE_OPTIONS } from '../../services/adminAnnouncementService'
import { formatVietnamTime } from '../../services/adminSummaryService'

const TITLE_MAX = 150
const CONTENT_MAX = 2000

const items = ref([])
const pagination = reactive({ skip: 0, limit: 10, total: 0 })
const filters = reactive({ q: '', status: '', audience: '' })
const loading = ref(true)
const errorMessage = ref('')
const busyId = ref(null)

const modalOpen = ref(false)
const editing = ref(null)
const saving = ref(false)
const formError = ref('')
const form = reactive({ title: '', content: '', audience: 'ALL', type: 'system' })

const audienceOf = (value) => AUDIENCE_OPTIONS.find((option) => option.value === value) || AUDIENCE_OPTIONS[0]
const typeLabel = (value) => TYPE_OPTIONS.find((option) => option.value === value)?.label || value
const readPercent = (item) => (item.recipient_count ? Math.round((item.read_count / item.recipient_count) * 100) : 0)
const hasFilters = computed(() => Boolean(filters.q.trim() || filters.status || filters.audience))

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const result = await adminAnnouncementService.list({ ...filters, skip: pagination.skip, limit: pagination.limit })
    items.value = result.items
    pagination.total = result.pagination.total ?? 0
    // Xóa phần tử cuối của trang cuối → lùi về trang trước.
    if (!items.value.length && pagination.skip > 0) {
      pagination.skip = Math.max(0, pagination.skip - pagination.limit)
      return load()
    }
  } catch (error) {
    console.error('Không tải được danh sách thông báo.', error)
    errorMessage.value = error?.message || 'Không tải được danh sách thông báo.'
  } finally {
    loading.value = false
  }
}

let searchTimer = null
watch(() => filters.q, () => {
  window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => { pagination.skip = 0; load() }, 300)
})
watch(() => [filters.status, filters.audience], () => { pagination.skip = 0; load() })
onMounted(load)
onBeforeUnmount(() => window.clearTimeout(searchTimer))

function changePage({ skip, limit }) {
  pagination.skip = skip
  pagination.limit = limit
  load()
}

// ── Soạn / sửa bản nháp ──────────────────────────────────────────────────
function openCreate() {
  editing.value = null
  Object.assign(form, { title: '', content: '', audience: 'ALL', type: 'system' })
  formError.value = ''
  modalOpen.value = true
}

function openEdit(item) {
  editing.value = item
  Object.assign(form, { title: item.title, content: item.content, audience: item.audience, type: item.type })
  formError.value = ''
  modalOpen.value = true
}

async function saveDraft() {
  if (saving.value) return
  formError.value = ''
  if (!form.title.trim() || !form.content.trim()) {
    formError.value = 'Vui lòng nhập đầy đủ tiêu đề và nội dung.'
    return
  }
  saving.value = true
  try {
    const payload = { title: form.title.trim(), content: form.content.trim(), audience: form.audience, type: form.type }
    if (editing.value) {
      await adminAnnouncementService.update(editing.value.id, payload)
      toast.success('Đã cập nhật bản nháp')
    } else {
      await adminAnnouncementService.create(payload)
      pagination.skip = 0
      toast.success('Đã lưu bản nháp', 'Bấm "Gửi ngay" khi bạn sẵn sàng gửi.')
    }
    modalOpen.value = false
    await load()
  } catch (error) {
    formError.value = error?.message || 'Không lưu được thông báo.'
  } finally {
    saving.value = false
  }
}

// ── Gửi / thu hồi / xóa ──────────────────────────────────────────────────
async function runAction(item, action, successTitle, successMessage) {
  busyId.value = item.id
  try {
    const result = await action()
    toast.success(successTitle, typeof successMessage === 'function' ? successMessage(result) : successMessage)
    await load()
  } catch (error) {
    toast.error('Không thực hiện được', error?.message || 'Vui lòng thử lại.')
    await load()
  } finally {
    busyId.value = null
  }
}

async function sendNow(item) {
  const audience = audienceOf(item.audience)
  let count
  try {
    count = await adminAnnouncementService.audienceCount(item.audience)
  } catch (error) {
    toast.error('Không thực hiện được', error?.message || 'Không đếm được số người nhận.')
    return
  }
  if (!count) {
    toast.error('Chưa có người nhận', `Hiện chưa có ${audience.unit} nào đang hoạt động.`)
    return
  }
  const confirmed = await toast.confirm(`Gửi “${item.title}” tới ${count} ${audience.unit}? Thông báo sẽ hiện ngay ở chuông của họ.`, {
    title: 'Gửi thông báo', confirmText: 'Gửi ngay',
  })
  if (!confirmed) return
  await runAction(item, () => adminAnnouncementService.send(item.id), 'Đã gửi thông báo', (sent) => `Đã gửi tới ${sent.recipient_count} người.`)
}

async function recall(item) {
  const confirmed = await toast.confirm(`Thông báo “${item.title}” sẽ biến mất khỏi chuông của ${item.recipient_count} người (kể cả người đã đọc) và trở về bản nháp.`, {
    title: 'Thu hồi thông báo', confirmText: 'Thu hồi', tone: 'danger',
  })
  if (!confirmed) return
  await runAction(item, () => adminAnnouncementService.recall(item.id), 'Đã thu hồi thông báo', 'Bạn có thể sửa rồi gửi lại.')
}

async function remove(item) {
  const confirmed = await toast.confirm(`Xóa bản nháp “${item.title}”? Thao tác này không hoàn tác được.`, {
    title: 'Xóa thông báo', confirmText: 'Xóa', tone: 'danger',
  })
  if (!confirmed) return
  await runAction(item, () => adminAnnouncementService.remove(item.id), 'Đã xóa thông báo', '')
}
</script>

<template>
  <AdminPageShell title="Thông báo hệ thống" description="Soạn bản nháp, gửi tới học viên hoặc giáo viên — thông báo hiện ngay ở chuông của họ.">
    <template #actions>
      <button type="button" class="inline-flex items-center gap-2 rounded-xl bg-admin-cta px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700" @click="openCreate"><AdminIcon name="plus" :size="18" />Tạo thông báo</button>
    </template>

    <div class="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm lg:flex-row">
      <label class="relative min-w-0 flex-1">
        <AdminIcon name="search" :size="18" class="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
        <input v-model="filters.q" type="search" placeholder="Tìm tiêu đề, nội dung..." aria-label="Tìm thông báo" class="h-11 w-full rounded-xl border border-slate-200 pl-10 pr-3 text-sm outline-none focus:border-admin-cta" />
      </label>
      <select v-model="filters.audience" aria-label="Lọc theo đối tượng" class="h-11 rounded-xl border border-slate-200 bg-white px-3 text-sm">
        <option value="">Tất cả đối tượng</option>
        <option v-for="option in AUDIENCE_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
      </select>
      <select v-model="filters.status" aria-label="Lọc theo trạng thái" class="h-11 rounded-xl border border-slate-200 bg-white px-3 text-sm">
        <option value="">Tất cả trạng thái</option>
        <option value="draft">Bản nháp</option>
        <option value="sent">Đã gửi</option>
      </select>
    </div>

    <div v-if="errorMessage" class="rounded-2xl border border-rose-100 bg-rose-50 p-6 text-center" role="alert">
      <p class="text-sm font-semibold text-rose-700">{{ errorMessage }}</p>
      <button type="button" class="mt-4 rounded-xl bg-admin-cta px-5 py-2.5 text-sm font-bold text-white hover:bg-blue-700" @click="load">Thử lại</button>
    </div>

    <div v-else class="space-y-3" :aria-busy="loading">
      <article v-for="item in items" :key="item.id" class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm" :class="busyId === item.id && 'opacity-60'">
        <div class="flex flex-col gap-4 sm:flex-row sm:items-start">
          <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl" :class="item.status === 'sent' ? 'bg-emerald-50 text-emerald-600' : 'bg-slate-100 text-slate-500'"><AdminIcon name="bell" /></span>
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2">
              <h3 class="font-bold text-slate-800">{{ item.title }}</h3>
              <span class="rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset" :class="item.status === 'sent' ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/15' : 'bg-slate-100 text-slate-600 ring-slate-500/15'">{{ item.status === 'sent' ? 'Đã gửi' : 'Bản nháp' }}</span>
            </div>
            <p class="mt-2 whitespace-pre-line text-sm leading-6 text-slate-500">{{ item.content }}</p>
            <div class="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-400">
              <span>Gửi cho: {{ audienceOf(item.audience).label }}</span>
              <span>Loại: {{ typeLabel(item.type) }}</span>
              <span v-if="item.status === 'sent'">Gửi lúc {{ formatVietnamTime(item.sent_at) }}</span>
              <span v-else>Tạo lúc {{ formatVietnamTime(item.created_at) }}</span>
              <span v-if="item.created_by_name">Người tạo: {{ item.created_by_name }}</span>
            </div>
            <div v-if="item.status === 'sent'" class="mt-3 flex max-w-md items-center gap-3">
              <div class="h-2 flex-1 overflow-hidden rounded-full bg-slate-100"><div class="h-full rounded-full bg-emerald-500 transition-all" :style="{ width: `${readPercent(item)}%` }"></div></div>
              <span class="shrink-0 text-xs font-semibold text-slate-600">{{ item.read_count }}/{{ item.recipient_count }} người đã đọc ({{ readPercent(item) }}%)</span>
            </div>
          </div>
          <div class="flex shrink-0 items-center gap-1">
            <template v-if="item.status === 'draft'">
              <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-slate-100 disabled:opacity-50" title="Chỉnh sửa" aria-label="Chỉnh sửa" :disabled="busyId !== null" @click="openEdit(item)"><AdminIcon name="edit" :size="17" /></button>
              <button type="button" class="rounded-lg p-2 text-slate-500 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50" title="Xóa" aria-label="Xóa" :disabled="busyId !== null" @click="remove(item)"><AdminIcon name="delete" :size="17" /></button>
              <button type="button" class="ml-1 inline-flex items-center gap-1.5 rounded-lg bg-admin-cta px-3 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50" :disabled="busyId !== null" @click="sendNow(item)"><AdminIcon name="send" :size="14" />{{ busyId === item.id ? 'Đang gửi…' : 'Gửi ngay' }}</button>
            </template>
            <button v-else type="button" class="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50" :disabled="busyId !== null" @click="recall(item)">{{ busyId === item.id ? 'Đang thu hồi…' : 'Thu hồi' }}</button>
          </div>
        </div>
      </article>

      <div v-if="loading && !items.length" class="rounded-2xl border border-slate-200 bg-white px-6 py-14 text-center text-sm text-slate-400">Đang tải thông báo…</div>
      <div v-else-if="!items.length" class="rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-14 text-center">
        <p class="font-semibold text-slate-700">{{ hasFilters ? 'Không có thông báo phù hợp' : 'Chưa có thông báo nào' }}</p>
        <p class="mt-1 text-sm text-slate-400">{{ hasFilters ? 'Điều chỉnh bộ lọc để xem thêm.' : 'Bấm "Tạo thông báo" để soạn bản tin đầu tiên.' }}</p>
      </div>

      <AppPagination v-if="pagination.total > pagination.limit" :skip="pagination.skip" :limit="pagination.limit" :total="pagination.total" item-label="thông báo" :disabled="loading" @change="changePage" />
    </div>

    <AdminModal v-model="modalOpen" :title="editing ? 'Chỉnh sửa bản nháp' : 'Tạo thông báo mới'" @submit="saveDraft">
      <div class="space-y-4">
        <label class="block text-sm font-semibold">
          <span class="flex justify-between">Tiêu đề<span class="font-normal text-slate-400">{{ form.title.length }}/{{ TITLE_MAX }}</span></span>
          <input v-model="form.title" required :maxlength="TITLE_MAX" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 px-3 font-normal outline-none focus:border-admin-cta" placeholder="Ví dụ: Bảo trì hệ thống tối thứ Bảy" />
        </label>
        <label class="block text-sm font-semibold">
          <span class="flex justify-between">Nội dung<span class="font-normal text-slate-400">{{ form.content.length }}/{{ CONTENT_MAX }}</span></span>
          <textarea v-model="form.content" required :maxlength="CONTENT_MAX" rows="5" class="mt-1.5 w-full rounded-xl border border-slate-200 p-3 font-normal outline-none focus:border-admin-cta" placeholder="Nội dung gửi đến người dùng..." />
        </label>
        <div class="grid gap-4 sm:grid-cols-2">
          <label class="block text-sm font-semibold">Gửi cho
            <select v-model="form.audience" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 font-normal">
              <option v-for="option in AUDIENCE_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
            </select>
          </label>
          <label class="block text-sm font-semibold">Loại thông báo
            <select v-model="form.type" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 font-normal">
              <option v-for="option in TYPE_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
            </select>
          </label>
        </div>
        <p class="rounded-xl bg-blue-50 p-3 text-xs leading-5 text-blue-700">Thông báo được lưu thành <strong>bản nháp</strong>, chưa ai nhìn thấy. "Tất cả người dùng" gồm học viên và giáo viên đang hoạt động.</p>
        <p v-if="formError" class="rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700" role="alert">{{ formError }}</p>
      </div>
      <template #actions>
        <button type="submit" :disabled="saving" class="rounded-xl bg-admin-cta px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">{{ saving ? 'Đang lưu…' : 'Lưu bản nháp' }}</button>
      </template>
    </AdminModal>
  </AdminPageShell>
</template>
