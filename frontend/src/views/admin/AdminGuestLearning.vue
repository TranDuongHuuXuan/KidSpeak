<script setup>
/**
 * Admin › Học thử: thống kê học thử của khách + cấu hình nội dung học thử.
 *   - Thống kê: lượt chấm, số khách, số khách học thử rồi lưu kết quả vào tài khoản (đăng ký), tỉ lệ chuyển đổi.
 *   - Cấu hình (lưu trong Cấu hình hệ thống › guest_learning): chủ đề mở cho khách (theo thứ tự),
 *     số từ mỗi chủ đề, số lượt chấm mỗi ngày cho một IP.
 *   - Bật / bảo trì / tắt chức năng nằm ở Phân quyền chức năng (nhóm Khách).
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import AdminPageShell from '../../components/admin/AdminPageShell.vue'
import GuestDailyChart from '../../components/admin/GuestDailyChart.vue'
import { toast } from '../../composable/useToast'
import { adminGuestLearningService, GUEST_STATS_PERIODS } from '../../services/adminGuestLearningService'
import { adminSettingsService } from '../../services/adminSettingsService'

const WORDS_RANGE = [1, 20]
const DAILY_RANGE = [1, 200]
const MAX_TOPICS = 12
const DEFAULT_TOPICS = 3
const STATE_LABELS = {
  active: { text: 'Đang hoạt động', class: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' },
  maintenance: { text: 'Đang bảo trì', class: 'bg-amber-50 text-amber-700 ring-amber-600/20' },
  off: { text: 'Đang tắt', class: 'bg-rose-50 text-rose-700 ring-rose-600/20' },
}

const days = ref(30)
const stats = ref(null)
const statsLoading = ref(true)
const statsError = ref('')

const lessons = ref([])
const featureState = ref('active')
const configLoading = ref(true)
const configError = ref('')
const saving = ref(false)
const form = reactive({ lesson_ids: [], words_per_topic: 5, daily_scores: 15 })
const saved = ref({ lesson_ids: [], words_per_topic: 5, daily_scores: 15 })

const lessonById = computed(() => new Map(lessons.value.map((lesson) => [lesson.id, lesson])))
const selectedLessons = computed(() => form.lesson_ids.map((id) => lessonById.value.get(id)).filter(Boolean))
const availableLessons = computed(() => lessons.value.filter((lesson) => !form.lesson_ids.includes(lesson.id)))
const defaultLessons = computed(() => lessons.value.slice(0, DEFAULT_TOPICS))
const dirty = computed(() => JSON.stringify({ ...form, lesson_ids: [...form.lesson_ids] }) !== JSON.stringify(saved.value))

const numberError = computed(() => {
  const words = Number(form.words_per_topic)
  const daily = Number(form.daily_scores)
  if (!Number.isInteger(words) || words < WORDS_RANGE[0] || words > WORDS_RANGE[1]) return `Số từ mỗi chủ đề phải từ ${WORDS_RANGE[0]} đến ${WORDS_RANGE[1]}.`
  if (!Number.isInteger(daily) || daily < DAILY_RANGE[0] || daily > DAILY_RANGE[1]) return `Số lượt chấm mỗi ngày phải từ ${DAILY_RANGE[0]} đến ${DAILY_RANGE[1]}.`
  return ''
})

const kpis = computed(() => {
  const data = stats.value
  return [
    { label: 'Lượt chấm của khách', value: data?.scores ?? 0, icon: 'microphone', iconClass: 'bg-blue-50 text-blue-600', note: 'AI chấm phát âm' },
    { label: 'Khách học thử', value: data?.guests ?? 0, icon: 'users', iconClass: 'bg-violet-50 text-violet-600', note: 'Theo trình duyệt' },
    { label: 'Khách đã đăng ký', value: data?.converted ?? 0, icon: 'education', iconClass: 'bg-emerald-50 text-emerald-700', note: 'Lưu kết quả học thử vào tài khoản' },
    { label: 'Tỉ lệ chuyển đổi', value: `${data?.conversion_rate ?? 0}%`, icon: 'target', iconClass: 'bg-amber-50 text-amber-700', note: 'Khách đã đăng ký / khách học thử' },
    { label: 'Điểm trung bình', value: data?.average_score ?? '–', icon: 'star', iconClass: 'bg-cyan-50 text-cyan-700', note: 'Điểm AI chấm cho khách' },
  ]
})

async function loadStats() {
  statsLoading.value = true
  statsError.value = ''
  try {
    stats.value = await adminGuestLearningService.stats(days.value)
  } catch (error) {
    statsError.value = error?.message || 'Chưa tải được thống kê học thử.'
  } finally {
    statsLoading.value = false
  }
}

function applySettings(data) {
  const guest = data?.guest_learning || {}
  saved.value = {
    lesson_ids: [...(guest.lesson_ids || [])],
    words_per_topic: guest.words_per_topic ?? 5,
    daily_scores: guest.daily_scores ?? 15,
  }
  Object.assign(form, { ...saved.value, lesson_ids: [...saved.value.lesson_ids] })
  featureState.value = data?.features?.['guest.learning']?.state || 'active'
}

async function loadConfig() {
  configLoading.value = true
  configError.value = ''
  try {
    const [settings, lessonList] = await Promise.all([adminSettingsService.get(), adminGuestLearningService.lessons()])
    lessons.value = lessonList
    applySettings(settings)
  } catch (error) {
    configError.value = error?.message || 'Chưa tải được cấu hình học thử.'
  } finally {
    configLoading.value = false
  }
}

function selectPeriod(value) {
  if (days.value === value) return
  days.value = value
  void loadStats()
}

function addLesson(id) {
  if (form.lesson_ids.length >= MAX_TOPICS || form.lesson_ids.includes(id)) return
  form.lesson_ids.push(id)
}

function removeLesson(id) {
  form.lesson_ids = form.lesson_ids.filter((item) => item !== id)
}

function moveLesson(index, step) {
  const target = index + step
  if (target < 0 || target >= form.lesson_ids.length) return
  const ids = [...form.lesson_ids]
  ;[ids[index], ids[target]] = [ids[target], ids[index]]
  form.lesson_ids = ids
}

function reset() {
  Object.assign(form, { ...saved.value, lesson_ids: [...saved.value.lesson_ids] })
}

async function save() {
  if (saving.value || !dirty.value || numberError.value) return
  saving.value = true
  try {
    const data = await adminSettingsService.update({
      guest_learning: {
        lesson_ids: [...form.lesson_ids],
        words_per_topic: Number(form.words_per_topic),
        daily_scores: Number(form.daily_scores),
      },
    })
    applySettings(data)
    toast.success('Đã lưu cấu hình học thử', 'Trang học thử của khách đã được cập nhật.')
  } catch (error) {
    toast.error('Không lưu được cấu hình', error?.message || 'Vui lòng thử lại.')
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  void loadStats()
  void loadConfig()
})
</script>

<template>
  <AdminPageShell
    title="Học thử"
    description="Theo dõi khách học thử, tỉ lệ khách đăng ký sau khi học thử, và chọn nội dung mở cho khách."
  >
    <template #actions>
      <div class="flex rounded-xl border border-slate-200 bg-white p-1" role="group" aria-label="Khoảng thời gian">
        <button
          v-for="period in GUEST_STATS_PERIODS"
          :key="period.days"
          type="button"
          class="rounded-lg px-3 py-1.5 text-sm font-semibold transition"
          :class="days === period.days ? 'bg-admin-cta text-white' : 'text-slate-600 hover:bg-slate-50'"
          :aria-pressed="days === period.days"
          @click="selectPeriod(period.days)"
        >
          {{ period.label }}
        </button>
      </div>
    </template>

    <!-- ── Thống kê ───────────────────────────────────────────────────── -->
    <p v-if="statsError" class="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700" role="alert">
      {{ statsError }}
      <button type="button" class="ml-2 font-bold underline" @click="loadStats">Thử lại</button>
    </p>
    <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-5" :aria-busy="statsLoading">
      <article v-for="kpi in kpis" :key="kpi.label" class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm" :data-test="`kpi-${kpi.label}`">
        <div class="flex items-start justify-between gap-3">
          <p class="text-sm font-semibold text-slate-500">{{ kpi.label }}</p>
          <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl" :class="kpi.iconClass"><AdminIcon :name="kpi.icon" :size="18" /></span>
        </div>
        <p class="mt-2 text-3xl font-extrabold text-slate-800">
          <span v-if="statsLoading" class="inline-block h-8 w-16 animate-pulse rounded bg-slate-100"></span>
          <template v-else>{{ kpi.value }}</template>
        </p>
        <p class="mt-1 text-xs text-slate-400">{{ kpi.note }}</p>
      </article>
    </div>

    <div class="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(300px,1fr)]">
      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h3 class="font-bold text-slate-800">Lượt chấm của khách theo ngày</h3>
        <p class="mt-1 text-xs text-slate-500">Di chuột vào từng cột để xem số khách và số lượt lưu vào tài khoản.</p>
        <div class="mt-5">
          <div v-if="statsLoading" class="h-48 animate-pulse rounded-xl bg-slate-50"></div>
          <GuestDailyChart v-else-if="stats?.daily?.length" :days="stats.daily" />
        </div>
      </article>

      <article class="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <h3 class="font-bold text-slate-800">Chủ đề được học thử nhiều nhất</h3>
        <table v-if="stats?.top_topics?.length" class="mt-4 w-full text-left text-sm">
          <thead class="text-xs text-slate-400">
            <tr><th class="pb-2 font-semibold">Chủ đề</th><th class="pb-2 text-right font-semibold">Lượt chấm</th><th class="pb-2 text-right font-semibold">Khách</th><th class="pb-2 text-right font-semibold">Điểm TB</th></tr>
          </thead>
          <tbody class="divide-y divide-slate-100">
            <tr v-for="topic in stats.top_topics" :key="topic.lesson_id">
              <td class="py-2 pr-2 font-semibold text-slate-700">{{ topic.title }}</td>
              <td class="py-2 text-right tabular-nums text-slate-600">{{ topic.scores }}</td>
              <td class="py-2 text-right tabular-nums text-slate-600">{{ topic.guests }}</td>
              <td class="py-2 text-right tabular-nums text-slate-600">{{ topic.average_score }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else-if="!statsLoading" class="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">Chưa có khách học thử trong khoảng thời gian này.</p>
      </article>
    </div>

    <!-- ── Cấu hình ──────────────────────────────────────────────────── -->
    <article class="rounded-2xl border border-slate-200 bg-white shadow-sm">
      <header class="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 p-5 sm:p-6">
        <div>
          <h3 class="font-bold text-slate-800">Nội dung học thử</h3>
          <p class="mt-1 text-sm text-slate-500">Khách chỉ luyện được các chủ đề và số từ đầu tiên bạn chọn ở đây; phần còn lại hiện khóa, mời đăng ký.</p>
        </div>
        <div class="flex items-center gap-2 text-sm">
          <span class="rounded-full px-3 py-1 text-xs font-bold ring-1" :class="STATE_LABELS[featureState]?.class">{{ STATE_LABELS[featureState]?.text }}</span>
          <RouterLink :to="{ name: 'AdminRoles' }" class="font-semibold text-admin-cta hover:underline">Bật / bảo trì / tắt</RouterLink>
        </div>
      </header>

      <div v-if="configLoading" class="h-48 animate-pulse bg-slate-50/60"></div>
      <p v-else-if="configError" class="m-5 rounded-xl bg-rose-50 p-4 text-sm text-rose-700" role="alert">
        {{ configError }} <button type="button" class="ml-2 font-bold underline" @click="loadConfig">Thử lại</button>
      </p>
      <form v-else class="space-y-6 p-5 sm:p-6" @submit.prevent="save">
        <div class="grid gap-4 sm:grid-cols-2">
          <label class="block">
            <span class="text-sm font-semibold text-slate-700">Số từ học thử mỗi chủ đề</span>
            <input v-model.number="form.words_per_topic" type="number" :min="WORDS_RANGE[0]" :max="WORDS_RANGE[1]" class="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm focus:border-admin-cta focus:outline-none focus:ring-2 focus:ring-blue-100" />
            <span class="mt-1 block text-xs text-slate-400">Từ {{ WORDS_RANGE[0] }} đến {{ WORDS_RANGE[1] }} từ đầu tiên của mỗi chủ đề.</span>
          </label>
          <label class="block">
            <span class="text-sm font-semibold text-slate-700">Lượt chấm thử mỗi ngày (mỗi IP)</span>
            <input v-model.number="form.daily_scores" type="number" :min="DAILY_RANGE[0]" :max="DAILY_RANGE[1]" class="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm focus:border-admin-cta focus:outline-none focus:ring-2 focus:ring-blue-100" />
            <span class="mt-1 block text-xs text-slate-400">Giới hạn để máy chấm AI không quá tải ({{ DAILY_RANGE[0] }}–{{ DAILY_RANGE[1] }}).</span>
          </label>
        </div>
        <p v-if="numberError" class="text-sm font-medium text-rose-600" role="alert">{{ numberError }}</p>

        <div class="grid gap-5 lg:grid-cols-2">
          <section aria-labelledby="selected-topics-heading">
            <h4 id="selected-topics-heading" class="text-sm font-bold text-slate-700">Chủ đề mở cho khách ({{ form.lesson_ids.length }}/{{ MAX_TOPICS }})</h4>
            <p class="mt-1 text-xs text-slate-400">Hiển thị cho khách theo đúng thứ tự này.</p>
            <ol v-if="selectedLessons.length" class="mt-3 space-y-2" data-test="selected-topics">
              <li v-for="(lesson, index) in selectedLessons" :key="lesson.id" class="flex items-center gap-2 rounded-xl border border-blue-100 bg-blue-50/50 px-3 py-2">
                <span class="w-6 text-center text-xs font-bold text-blue-700">{{ index + 1 }}</span>
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-sm font-semibold text-slate-700">{{ lesson.title }}</span>
                  <span class="block truncate text-xs text-slate-400">{{ lesson.category_name || 'Chưa có danh mục' }} · {{ lesson.word_count }} từ</span>
                </span>
                <button type="button" class="rounded-lg p-1.5 text-slate-500 hover:bg-white disabled:opacity-30" :disabled="index === 0" :aria-label="`Đưa ${lesson.title} lên`" @click="moveLesson(index, -1)"><AdminIcon name="arrow" :size="14" class="-rotate-90" /></button>
                <button type="button" class="rounded-lg p-1.5 text-slate-500 hover:bg-white disabled:opacity-30" :disabled="index === selectedLessons.length - 1" :aria-label="`Đưa ${lesson.title} xuống`" @click="moveLesson(index, 1)"><AdminIcon name="arrow" :size="14" class="rotate-90" /></button>
                <button type="button" class="rounded-lg p-1.5 text-rose-500 hover:bg-white" :aria-label="`Bỏ ${lesson.title}`" @click="removeLesson(lesson.id)"><AdminIcon name="close" :size="14" /></button>
              </li>
            </ol>
            <p v-else class="mt-3 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
              Chưa chọn chủ đề nào — khách sẽ được học thử {{ DEFAULT_TOPICS }} chủ đề đầu tiên:
              <b class="text-slate-700">{{ defaultLessons.map((lesson) => lesson.title).join(', ') || 'chưa có bài học đã duyệt' }}</b>.
            </p>
          </section>

          <section aria-labelledby="available-topics-heading">
            <h4 id="available-topics-heading" class="text-sm font-bold text-slate-700">Bài học đã duyệt</h4>
            <p class="mt-1 text-xs text-slate-400">Chỉ bài học đã duyệt, đang mở và có từ vựng.</p>
            <ul class="mt-3 max-h-80 space-y-2 overflow-y-auto pr-1" data-test="available-topics">
              <li v-for="lesson in availableLessons" :key="lesson.id" class="flex items-center gap-2 rounded-xl border border-slate-100 px-3 py-2">
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-sm font-semibold text-slate-700">{{ lesson.title }}</span>
                  <span class="block truncate text-xs text-slate-400">{{ lesson.category_name || 'Chưa có danh mục' }} · {{ lesson.word_count }} từ</span>
                </span>
                <button
                  type="button"
                  class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-bold text-slate-600 hover:bg-slate-50 disabled:opacity-40"
                  :disabled="form.lesson_ids.length >= MAX_TOPICS"
                  :aria-label="`Thêm ${lesson.title} vào học thử`"
                  @click="addLesson(lesson.id)"
                ><AdminIcon name="plus" :size="13" />Thêm</button>
              </li>
              <li v-if="!availableLessons.length" class="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">Không còn bài học nào để thêm.</li>
            </ul>
          </section>
        </div>

        <div class="flex flex-wrap justify-end gap-3 border-t border-slate-100 pt-5">
          <button type="button" class="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50" :disabled="!dirty || saving" @click="reset">Hoàn tác</button>
          <button type="submit" class="rounded-xl bg-admin-cta px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50" :disabled="!dirty || saving || Boolean(numberError)">
            {{ saving ? 'Đang lưu…' : 'Lưu cấu hình học thử' }}
          </button>
        </div>
      </form>
    </article>
  </AdminPageShell>
</template>
