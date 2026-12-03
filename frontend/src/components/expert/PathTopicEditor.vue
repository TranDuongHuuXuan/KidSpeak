<script setup>
import { computed, ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { expertLearningPathService } from '../../services/expertLearningPathService'
import { notifyExpert } from '../../services/expertService'

// Soạn danh sách chủ đề (bài học) của một lộ trình: kéo thả để sắp xếp, bật/tắt "chủ đề thêm",
// thêm/xóa bài. Lưu một lần bằng PUT /expert/learning-paths/{id}/topics.
const props = defineProps({
  path: { type: Object, required: true },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['saved'])

const items = ref([])
const saving = ref(false)
const dragIndex = ref(null)
const overIndex = ref(null)
const pickerOpen = ref(false)
const lessons = ref([])
const lessonsLoading = ref(false)
const lessonSearch = ref('')

function snapshot(topics) {
  return (topics || []).map((topic) => ({
    lesson_id: topic.lesson_id,
    lesson_title: topic.lesson_title,
    is_optional: topic.is_optional,
  }))
}

const original = ref('')
watch(() => props.path, (path) => {
  items.value = snapshot(path?.topics)
  original.value = JSON.stringify(items.value.map(({ lesson_id, is_optional }) => [lesson_id, is_optional]))
}, { immediate: true })

const dirty = computed(() => JSON.stringify(items.value.map(({ lesson_id, is_optional }) => [lesson_id, is_optional])) !== original.value)
const mainCount = computed(() => items.value.filter((item) => !item.is_optional).length)
const addedIds = computed(() => new Set(items.value.map((item) => item.lesson_id)))
const availableLessons = computed(() => {
  const query = lessonSearch.value.trim().toLocaleLowerCase('vi')
  return lessons.value.filter((lesson) => !addedIds.value.has(lesson.id)
    && (!query || lesson.title.toLocaleLowerCase('vi').includes(query) || (lesson.category_name || '').toLocaleLowerCase('vi').includes(query)))
})

// Số thứ tự chỉ đánh cho chủ đề chính (chủ đề thêm không theo thứ tự mở khóa).
function mainNumber(index) {
  return items.value.slice(0, index + 1).filter((item) => !item.is_optional).length
}

function move(from, to) {
  if (to < 0 || to >= items.value.length || from === to) return
  const list = [...items.value]
  const [moved] = list.splice(from, 1)
  list.splice(to, 0, moved)
  items.value = list
}

function onDragStart(index, event) {
  dragIndex.value = index
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', String(index))
}
function onDragOver(index) {
  if (dragIndex.value !== null) overIndex.value = index
}
function onDrop(index) {
  if (dragIndex.value !== null) move(dragIndex.value, index)
  dragIndex.value = null
  overIndex.value = null
}
function onDragEnd() {
  dragIndex.value = null
  overIndex.value = null
}

function remove(index) {
  items.value = items.value.filter((_, i) => i !== index)
}

async function openPicker() {
  pickerOpen.value = true
  // Tải lại mỗi lần mở: giảng viên có thể vừa sửa bài (duyệt xong, tạo lại âm thanh...).
  lessonsLoading.value = true
  try {
    lessons.value = await expertLearningPathService.selectableLessons() || []
  } catch (error) {
    notifyExpert(error.message || 'Không thể tải danh sách bài học.', 'error')
  } finally {
    lessonsLoading.value = false
  }
}

function addLesson(lesson) {
  if (lesson.selectable === false) return
  items.value = [...items.value, { lesson_id: lesson.id, lesson_title: lesson.title, is_optional: false }]
}

function reset() {
  items.value = snapshot(props.path?.topics)
}

async function save() {
  if (saving.value || !dirty.value) return
  saving.value = true
  try {
    const updated = await expertLearningPathService.replaceTopics(
      props.path.id,
      items.value.map(({ lesson_id, is_optional }) => ({ lesson_id, is_optional })),
    )
    const count = updated?.recalculated_students || 0
    notifyExpert(count ? `Đã lưu chủ đề và cập nhật tiến độ cho ${count} học viên.` : 'Đã lưu danh sách chủ đề.')
    emit('saved', updated)
  } catch (error) {
    notifyExpert(error.message || 'Không thể lưu danh sách chủ đề.', 'error')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="rounded-2xl border border-slate-200 bg-white shadow-sm">
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
      <div>
        <h3 class="font-bold text-slate-800">Chủ đề trong lộ trình</h3>
        <p class="mt-1 text-xs text-slate-500">{{ mainCount }} chủ đề chính · {{ items.length - mainCount }} chủ đề thêm. Kéo thả để sắp xếp thứ tự học.</p>
      </div>
      <div v-if="!readonly" class="flex flex-wrap gap-2">
        <button type="button" class="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50" @click="openPicker"><AdminIcon name="plus" :size="15" />Thêm chủ đề</button>
        <button v-if="dirty" type="button" class="rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50" :disabled="saving" @click="reset">Hoàn tác</button>
        <button type="button" class="rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50" :disabled="!dirty || saving" @click="save">{{ saving ? 'Đang lưu…' : 'Lưu thay đổi' }}</button>
      </div>
    </header>

    <p v-if="dirty && !readonly" class="border-b border-amber-100 bg-amber-50 px-5 py-2 text-xs text-amber-800">Có thay đổi chưa lưu. Khi lưu, tiến độ của mọi học viên đang học lộ trình này sẽ được tính lại.</p>

    <ol v-if="items.length" class="divide-y divide-slate-100">
      <li
        v-for="(item, index) in items"
        :key="item.lesson_id"
        class="flex items-center gap-3 px-4 py-3 transition sm:px-5"
        :class="[overIndex === index && dragIndex !== index ? 'bg-blue-50' : '', dragIndex === index ? 'opacity-50' : '']"
        :draggable="!readonly"
        @dragstart="onDragStart(index, $event)"
        @dragover.prevent="onDragOver(index)"
        @drop.prevent="onDrop(index)"
        @dragend="onDragEnd"
      >
        <span v-if="!readonly" class="cursor-grab select-none text-slate-300" title="Kéo để sắp xếp" aria-hidden="true">⋮⋮</span>
        <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-xs font-bold" :class="item.is_optional ? 'bg-violet-50 text-violet-600' : 'bg-blue-50 text-blue-700'">
          <AdminIcon v-if="item.is_optional" name="star" :size="15" />
          <template v-else>{{ mainNumber(index) }}</template>
        </span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-semibold text-slate-700">{{ item.lesson_title }}</p>
          <p class="text-[11px] text-slate-400">{{ item.is_optional ? 'Chủ đề thêm · mở bất cứ lúc nào, không tính vào tiến độ' : 'Chủ đề chính · mở khi hoàn thành chủ đề trước' }}</p>
        </div>
        <label v-if="!readonly" class="flex shrink-0 cursor-pointer items-center gap-2 text-xs font-medium text-slate-500">
          <span class="hidden sm:inline">Chủ đề thêm</span>
          <input v-model="item.is_optional" type="checkbox" class="peer sr-only" :aria-label="`Đánh dấu ${item.lesson_title} là chủ đề thêm`" />
          <span class="relative h-5 w-9 rounded-full bg-slate-200 transition after:absolute after:left-0.5 after:top-0.5 after:h-4 after:w-4 after:rounded-full after:bg-white after:transition peer-checked:bg-violet-500 peer-checked:after:translate-x-4 peer-focus-visible:ring-2 peer-focus-visible:ring-violet-300"></span>
        </label>
        <div v-if="!readonly" class="flex shrink-0 items-center">
          <button type="button" class="rounded-lg px-1.5 py-1 text-slate-400 hover:bg-slate-100 disabled:opacity-30" :disabled="index === 0" :aria-label="`Đưa ${item.lesson_title} lên`" @click="move(index, index - 1)">↑</button>
          <button type="button" class="rounded-lg px-1.5 py-1 text-slate-400 hover:bg-slate-100 disabled:opacity-30" :disabled="index === items.length - 1" :aria-label="`Đưa ${item.lesson_title} xuống`" @click="move(index, index + 1)">↓</button>
          <button type="button" class="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600" :aria-label="`Bỏ ${item.lesson_title} khỏi lộ trình`" @click="remove(index)"><AdminIcon name="delete" :size="15" /></button>
        </div>
      </li>
    </ol>
    <div v-else class="px-6 py-12 text-center">
      <AdminIcon name="route" :size="26" class="mx-auto text-slate-300" />
      <p class="mt-2 font-semibold text-slate-600">Lộ trình chưa có chủ đề nào</p>
      <p class="mt-1 text-xs text-slate-400">Học viên ở cấp này sẽ thấy thông báo "Cô đang chuẩn bị nội dung" cho tới khi bạn thêm chủ đề.</p>
    </div>

    <div v-if="pickerOpen" class="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/45 p-4" @click.self="pickerOpen = false">
      <section class="flex max-h-[85dvh] w-full max-w-xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
        <header class="flex items-start justify-between border-b border-slate-100 px-5 py-4">
          <div><h3 class="font-bold text-slate-800">Thêm chủ đề</h3><p class="mt-1 text-xs text-slate-400">Chỉ bài học của bạn. Bài cần được duyệt, đã có âm thanh và có ít nhất 1 từ vựng được duyệt — bài chưa đủ điều kiện được làm mờ kèm lý do.</p></div>
          <button type="button" class="rounded-lg p-2 text-slate-400 hover:bg-slate-100" aria-label="Đóng" @click="pickerOpen = false"><AdminIcon name="close" /></button>
        </header>
        <label class="mx-5 mt-4 flex h-10 items-center gap-2 rounded-xl border border-slate-200 px-3 text-slate-400">
          <AdminIcon name="search" :size="16" />
          <input v-model="lessonSearch" class="min-w-0 flex-1 text-sm text-slate-700 outline-none" placeholder="Tìm bài học..." aria-label="Tìm bài học" />
        </label>
        <div class="mt-3 min-h-0 flex-1 overflow-y-auto px-2 pb-3">
          <p v-if="lessonsLoading" class="px-3 py-8 text-center text-sm text-slate-400">Đang tải bài học…</p>
          <p v-else-if="!availableLessons.length" class="px-3 py-8 text-center text-sm text-slate-400">{{ lessonSearch ? 'Không tìm thấy bài học phù hợp.' : 'Không còn bài học nào để thêm.' }}</p>
          <button
            v-for="lesson in availableLessons"
            v-else
            :key="lesson.id"
            type="button"
            class="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left"
            :class="lesson.selectable === false ? 'cursor-not-allowed opacity-60' : 'hover:bg-blue-50'"
            :disabled="lesson.selectable === false"
            :aria-label="lesson.selectable === false ? `${lesson.title} — chưa thêm được: ${lesson.unavailable_reason}` : `Thêm ${lesson.title}`"
            @click="addLesson(lesson)"
          >
            <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500"><AdminIcon name="book" :size="15" /></span>
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm font-semibold text-slate-700">{{ lesson.title }}</span>
              <span class="block text-[11px] text-slate-400">{{ lesson.category_name || 'Chưa phân loại' }} · {{ lesson.word_count }} từ đã duyệt</span>
              <span v-if="lesson.selectable === false" class="mt-0.5 flex items-center gap-1 text-[11px] font-semibold text-amber-700"><AdminIcon name="lock" :size="11" />{{ lesson.unavailable_reason }}</span>
            </span>
            <AdminIcon v-if="lesson.selectable !== false" name="plus" :size="16" class="text-blue-600" />
          </button>
        </div>
        <footer class="border-t border-slate-100 px-5 py-3 text-right">
          <button type="button" class="rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-700" @click="pickerOpen = false">Xong</button>
        </footer>
      </section>
    </div>
  </div>
</template>
