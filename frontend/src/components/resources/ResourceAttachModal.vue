<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AdminModal from '../admin/AdminModal.vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { describeTarget, typeOf } from './resourceConfig'
import { expertLessonService } from '../../services/expertLessonService'
import { learningResourceService } from '../../services/learningResourceService'

// Đính kèm học liệu đi theo cây nội dung: Chủ đề → Bài học → Từ vựng.
//   Bước 1 — chọn chủ đề  → "Đính kèm vào chủ đề này"  hoặc  "Chọn bài học →"
//   Bước 2 — chọn bài học → "Đính kèm vào bài học này" hoặc  "Chọn từ vựng →"
//   Bước 3 — chọn từ vựng của bài học đó → "Đính kèm vào từ vựng"
const props = defineProps({ modelValue: Boolean, resource: { type: Object, default: null } })
const emit = defineEmits(['update:modelValue', 'attached'])

const STEPS = [
  { step: 1, label: 'Chọn chủ đề' },
  { step: 2, label: 'Chọn bài học' },
  { step: 3, label: 'Chọn từ vựng' },
]

const step = ref(1)
const categories = ref([])
const categoriesLoading = ref(false)
const categoriesError = ref('')
const categorySearch = ref('')
const categoryId = ref(null)

const lessons = ref([])
const lessonsLoading = ref(false)
const lessonsError = ref('')
const lessonSearch = ref('')
const lessonId = ref(null)

const vocabularies = ref([])
const vocabLoading = ref(false)
const vocabError = ref('')
const vocabSearch = ref('')
const vocabId = ref(null)

const submitting = ref(false)
const submitError = ref('')
let vocabTimer = null
let vocabRequest = 0
let lessonRequest = 0

const normalize = (text) => String(text || '').toLocaleLowerCase('vi')
const category = computed(() => categories.value.find((item) => item.id === categoryId.value) || null)
const lesson = computed(() => lessons.value.find((item) => item.id === lessonId.value) || null)
const filteredCategories = computed(() => {
  const query = normalize(categorySearch.value.trim())
  return query ? categories.value.filter((item) => normalize(item.name).includes(query)) : categories.value
})
const filteredLessons = computed(() => {
  const query = normalize(lessonSearch.value.trim())
  return query ? lessons.value.filter((item) => normalize(item.title).includes(query)) : lessons.value
})
const existingTargets = computed(() => (props.resource?.usages || []).map(describeTarget))

// Nút gửi: đính kèm vào cấp đang chọn ở bước hiện tại.
const target = computed(() => {
  if (step.value === 1) return categoryId.value && { targetType: 'CATEGORY', targetId: categoryId.value }
  if (step.value === 2) return lessonId.value && { targetType: 'LESSON', targetId: lessonId.value }
  return vocabId.value && { targetType: 'VOCABULARY', targetId: vocabId.value }
})
const submitLabel = computed(() => ({
  1: 'Đính kèm vào chủ đề này',
  2: 'Đính kèm vào bài học này',
  3: 'Đính kèm vào từ vựng',
}[step.value]))

watch(() => props.modelValue, (open) => {
  if (!open) return
  step.value = 1
  categoryId.value = null
  categorySearch.value = ''
  lessonId.value = null
  lessonSearch.value = ''
  lessons.value = []
  vocabId.value = null
  vocabSearch.value = ''
  vocabularies.value = []
  submitError.value = ''
  loadCategories()
})

async function loadCategories() {
  if (categories.value.length) return
  categoriesLoading.value = true
  categoriesError.value = ''
  try {
    const response = await expertLessonService.listCategories({ skip: 0, limit: 100 })
    categories.value = response?.data || []
  } catch (error) {
    categoriesError.value = error?.message || 'Không thể tải danh sách chủ đề.'
  } finally {
    categoriesLoading.value = false
  }
}

async function loadLessons() {
  if (!categoryId.value) return
  const current = ++lessonRequest
  lessonsLoading.value = true
  lessonsError.value = ''
  try {
    const response = await expertLessonService.listLessons({ skip: 0, limit: 100, category_id: categoryId.value })
    if (current !== lessonRequest) return
    lessons.value = response?.data || []
  } catch (error) {
    if (current !== lessonRequest) return
    lessons.value = []
    lessonsError.value = error?.message || 'Không thể tải danh sách bài học.'
  } finally {
    if (current === lessonRequest) lessonsLoading.value = false
  }
}

async function loadVocabularies() {
  if (!categoryId.value || !lessonId.value) return
  const current = ++vocabRequest
  vocabLoading.value = true
  vocabError.value = ''
  try {
    const items = await learningResourceService.vocabularyOptions(categoryId.value, vocabSearch.value.trim(), lessonId.value)
    if (current !== vocabRequest) return
    vocabularies.value = items
    if (!items.some((item) => item.id === vocabId.value)) vocabId.value = null
  } catch (error) {
    if (current !== vocabRequest) return
    vocabularies.value = []
    vocabError.value = error?.message || 'Không thể tải danh sách từ vựng.'
  } finally {
    if (current === vocabRequest) vocabLoading.value = false
  }
}

watch(vocabSearch, () => {
  if (step.value !== 3) return
  clearTimeout(vocabTimer)
  vocabTimer = setTimeout(loadVocabularies, 300)
})
onBeforeUnmount(() => clearTimeout(vocabTimer))

function selectCategory(id) {
  categoryId.value = id
  submitError.value = ''
}

function selectLesson(id) {
  lessonId.value = id
  submitError.value = ''
}

function goToLessons() {
  step.value = 2
  lessonId.value = null
  lessonSearch.value = ''
  lessons.value = []
  submitError.value = ''
  loadLessons()
}

function goToVocabulary() {
  step.value = 3
  vocabId.value = null
  vocabSearch.value = ''
  vocabularies.value = []
  submitError.value = ''
  loadVocabularies()
}

function backTo(target) {
  step.value = target
  submitError.value = ''
}

function close(value) {
  if (!submitting.value) emit('update:modelValue', value)
}

async function submit() {
  if (submitting.value || !props.resource || !target.value) return
  submitting.value = true
  submitError.value = ''
  try {
    const updated = await learningResourceService.attach(props.resource.id, target.value)
    emit('attached', updated)
    emit('update:modelValue', false)
  } catch (error) {
    submitError.value = error?.message || 'Không thể đính kèm học liệu.'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <AdminModal :model-value="modelValue" title="Đính kèm học liệu" size="max-w-2xl" @update:model-value="close" @submit="submit">
    <div v-if="resource" class="space-y-4">
      <div class="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600">
        Học liệu: <b class="text-slate-800">{{ resource.name }}</b>
        <p v-if="existingTargets.length" class="mt-1 text-xs text-slate-500">Đã đính kèm: {{ existingTargets.join('; ') }}</p>
      </div>

      <ol class="flex flex-wrap items-center gap-2 text-xs font-semibold" aria-label="Các bước">
        <template v-for="(item, index) in STEPS" :key="item.step">
          <li v-if="index" class="h-px w-5 bg-slate-200" aria-hidden="true"></li>
          <li class="flex items-center gap-1.5" :class="step === item.step ? 'text-blue-700' : 'text-slate-400'" :aria-current="step === item.step ? 'step' : undefined">
            <span
              class="flex h-5 w-5 items-center justify-center rounded-full"
              :class="step === item.step ? 'bg-blue-600 text-white' : step > item.step ? 'bg-emerald-500 text-white' : 'bg-slate-200'"
            >{{ step > item.step ? '✓' : item.step }}</span>
            {{ item.label }}
            <span v-if="item.step > 1" class="font-normal">(không bắt buộc)</span>
          </li>
        </template>
      </ol>

      <!-- Đường dẫn đã chọn: bấm để quay lại cấp trên -->
      <nav v-if="step > 1" class="flex flex-wrap items-center gap-1.5 text-sm text-slate-600" aria-label="Đã chọn">
        <button type="button" class="font-semibold text-blue-600 hover:underline" @click="backTo(1)">Chủ đề “{{ category?.name }}”</button>
        <template v-if="step > 2">
          <AdminIcon name="arrow" :size="13" class="text-slate-400" />
          <button type="button" class="font-semibold text-blue-600 hover:underline" @click="backTo(2)">Bài học “{{ lesson?.title }}”</button>
        </template>
      </nav>

      <!-- Bước 1: chủ đề -->
      <template v-if="step === 1">
        <label class="relative block">
          <AdminIcon name="search" :size="16" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input v-model="categorySearch" type="search" placeholder="Tìm chủ đề…" class="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
        </label>
        <div v-if="categoriesLoading" class="grid gap-2 sm:grid-cols-2"><div v-for="i in 4" :key="i" class="h-12 animate-pulse rounded-xl bg-slate-100"></div></div>
        <p v-else-if="categoriesError" class="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{{ categoriesError }} <button type="button" class="font-semibold underline" @click="loadCategories">Thử lại</button></p>
        <p v-else-if="!filteredCategories.length" class="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">{{ categories.length ? 'Không có chủ đề phù hợp.' : 'Chưa có chủ đề nào.' }}</p>
        <ul v-else class="grid max-h-64 gap-2 overflow-y-auto pr-1 sm:grid-cols-2" role="radiogroup" aria-label="Danh sách chủ đề">
          <li v-for="item in filteredCategories" :key="item.id">
            <button
              type="button"
              role="radio"
              :aria-checked="categoryId === item.id"
              class="flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 text-left text-sm transition"
              :class="categoryId === item.id ? 'border-blue-500 bg-blue-50 font-semibold text-blue-800 ring-2 ring-blue-500/20' : 'border-slate-200 text-slate-700 hover:bg-slate-50'"
              @click="selectCategory(item.id)"
            >
              <img v-if="item.image" :src="item.image" alt="" class="h-8 w-8 shrink-0 rounded-lg bg-slate-100 object-cover" />
              <span v-else class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-400"><AdminIcon name="lessons" :size="16" /></span>
              <span class="min-w-0 flex-1 truncate">{{ item.name }}</span>
            </button>
          </li>
        </ul>
        <div v-if="category" class="flex flex-col gap-2 rounded-xl border border-blue-100 bg-blue-50/60 p-3 sm:flex-row sm:items-center">
          <p class="min-w-0 flex-1 text-sm text-slate-600">Đã chọn: <b class="text-slate-800">{{ category.name }}</b></p>
          <button type="button" class="h-9 rounded-lg border border-blue-200 bg-white px-3 text-sm font-semibold text-blue-700 hover:bg-blue-50" @click="goToLessons">Chọn bài học →</button>
        </div>
      </template>

      <!-- Bước 2: bài học trong chủ đề -->
      <template v-else-if="step === 2">
        <label class="relative block">
          <AdminIcon name="search" :size="16" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input v-model="lessonSearch" type="search" placeholder="Tìm bài học…" class="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
        </label>
        <div v-if="lessonsLoading" class="grid gap-2 sm:grid-cols-2"><div v-for="i in 4" :key="i" class="h-12 animate-pulse rounded-xl bg-slate-100"></div></div>
        <p v-else-if="lessonsError" class="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{{ lessonsError }} <button type="button" class="font-semibold underline" @click="loadLessons">Thử lại</button></p>
        <p v-else-if="!filteredLessons.length" class="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">{{ lessons.length ? 'Không có bài học phù hợp.' : 'Chủ đề này chưa có bài học.' }}</p>
        <ul v-else class="grid max-h-64 gap-2 overflow-y-auto pr-1 sm:grid-cols-2" role="radiogroup" aria-label="Danh sách bài học">
          <li v-for="item in filteredLessons" :key="item.id">
            <button
              type="button"
              role="radio"
              :aria-checked="lessonId === item.id"
              class="flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 text-left text-sm transition"
              :class="lessonId === item.id ? 'border-blue-500 bg-blue-50 font-semibold text-blue-800 ring-2 ring-blue-500/20' : 'border-slate-200 text-slate-700 hover:bg-slate-50'"
              @click="selectLesson(item.id)"
            >
              <img v-if="item.image" :src="item.image" alt="" class="h-8 w-8 shrink-0 rounded-lg bg-slate-100 object-cover" />
              <span v-else class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-400"><AdminIcon name="book" :size="16" /></span>
              <span class="min-w-0 flex-1 truncate">{{ item.title }}</span>
            </button>
          </li>
        </ul>
        <div v-if="lesson" class="flex flex-col gap-2 rounded-xl border border-blue-100 bg-blue-50/60 p-3 sm:flex-row sm:items-center">
          <p class="min-w-0 flex-1 text-sm text-slate-600">Đã chọn: <b class="text-slate-800">{{ lesson.title }}</b></p>
          <button type="button" class="h-9 rounded-lg border border-blue-200 bg-white px-3 text-sm font-semibold text-blue-700 hover:bg-blue-50" @click="goToVocabulary">Chọn từ vựng →</button>
        </div>
      </template>

      <!-- Bước 3: từ vựng trong bài học -->
      <template v-else>
        <label class="relative block">
          <AdminIcon name="search" :size="16" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input v-model="vocabSearch" type="search" placeholder="Tìm từ vựng…" class="h-10 w-full rounded-xl border border-slate-200 pl-9 pr-3 text-sm outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100" />
        </label>
        <div v-if="vocabLoading && !vocabularies.length" class="space-y-2"><div v-for="i in 4" :key="i" class="h-11 animate-pulse rounded-xl bg-slate-100"></div></div>
        <p v-else-if="vocabError" class="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{{ vocabError }} <button type="button" class="font-semibold underline" @click="loadVocabularies">Thử lại</button></p>
        <p v-else-if="!vocabularies.length" class="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">{{ vocabSearch ? 'Không tìm thấy từ vựng phù hợp.' : 'Bài học này chưa có từ vựng.' }}</p>
        <div v-else class="grid max-h-72 gap-2 overflow-y-auto pr-1 sm:grid-cols-2" role="radiogroup" aria-label="Danh sách từ vựng">
          <label v-for="item in vocabularies" :key="item.id" class="flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-2.5 transition" :class="vocabId === item.id ? 'border-blue-500 bg-blue-50 ring-2 ring-blue-500/20' : 'border-slate-200 hover:bg-slate-50'">
            <input v-model="vocabId" type="radio" name="attach-vocab" :value="item.id" class="h-4 w-4 accent-blue-600" />
            <span class="font-semibold text-slate-800">{{ item.word }}</span>
            <span v-if="item.pronunciation" class="truncate text-xs text-slate-500">{{ item.pronunciation }}</span>
          </label>
        </div>
      </template>

      <p class="text-xs text-slate-400">
        {{ typeOf(resource.type).needsApproval
          ? 'Sau khi đính kèm, học liệu sẽ chờ Admin duyệt trước khi hiển thị cho học viên.'
          : 'Tài liệu, bảng tính, tệp nén được đính kèm ngay, không cần Admin duyệt.' }}
        Đã đính kèm thành công thì học liệu chỉ còn thao tác xóa.
      </p>
      <p v-if="submitError" role="alert" class="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-600">{{ submitError }}</p>
    </div>
    <template #actions>
      <button
        type="submit"
        :disabled="submitting || !target"
        class="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-40"
      >
        <span v-if="submitting" class="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white"></span>
        {{ submitting ? 'Đang gửi…' : submitLabel }}
      </button>
    </template>
  </AdminModal>
</template>
