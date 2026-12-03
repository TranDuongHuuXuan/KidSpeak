<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AdminIcon from '../../components/admin/AdminIcon.vue'
import PathTopicEditor from '../../components/expert/PathTopicEditor.vue'
import { LEVELS, expertLearningPathService } from '../../services/expertLearningPathService'
import { notifyExpert } from '../../services/expertService'

const route = useRoute()
const router = useRouter()
const standardPaths = ref([])
const personalPaths = ref([])
const loading = ref(false)
const errorMessage = ref('')
const activeLevel = ref(LEVELS.some((l) => l.value === route.query.level) ? route.query.level : 'BASIC')
const detail = ref(null)
const detailLoading = ref(false)
const infoSaving = ref(false)
const info = reactive({ title: '', description: '', goal: '', duration: '' })

const activePath = computed(() => standardPaths.value.find((path) => path.level === activeLevel.value))

async function loadPaths() {
  loading.value = true
  errorMessage.value = ''
  try {
    const paths = await expertLearningPathService.list() || []
    standardPaths.value = paths.filter((path) => path.path_type === 'STANDARD')
    personalPaths.value = paths.filter((path) => path.path_type === 'PERSONAL' && path.status !== 'ARCHIVED')
  } catch (error) {
    errorMessage.value = error.message || 'Không thể tải lộ trình học tập.'
  } finally {
    loading.value = false
  }
}

function fillInfo(path) {
  info.title = path?.title || ''
  info.description = path?.description || ''
  info.goal = path?.goal || ''
  info.duration = path?.duration || ''
}

async function loadDetail() {
  if (!activePath.value) return
  detail.value = null
  detailLoading.value = true
  try {
    detail.value = await expertLearningPathService.get(activePath.value.id)
    fillInfo(detail.value)
  } catch (error) {
    notifyExpert(error.message || 'Không thể tải chi tiết lộ trình.', 'error')
  } finally {
    detailLoading.value = false
  }
}

watch(activePath, (path, previous) => {
  if (path && path.id !== previous?.id) loadDetail()
})
watch(activeLevel, (level) => {
  router.replace({ query: { ...route.query, level } })
})

function syncSummary(updated) {
  detail.value = updated
  const index = standardPaths.value.findIndex((path) => path.id === updated.id)
  if (index >= 0) standardPaths.value[index] = { ...standardPaths.value[index], ...updated }
}

async function saveInfo() {
  if (!info.title.trim()) {
    notifyExpert('Vui lòng nhập tên lộ trình.', 'error')
    return
  }
  infoSaving.value = true
  try {
    const updated = await expertLearningPathService.update(detail.value.id, {
      title: info.title.trim(),
      description: info.description.trim() || null,
      goal: info.goal.trim() || null,
      duration: info.duration ? Number(info.duration) : null,
    })
    syncSummary(updated)
    fillInfo(updated)
    notifyExpert('Đã cập nhật thông tin lộ trình.')
  } catch (error) {
    notifyExpert(error.message || 'Không thể cập nhật lộ trình.', 'error')
  } finally {
    infoSaving.value = false
  }
}

onMounted(loadPaths)
</script>

<template>
  <section class="space-y-6 p-4 sm:p-7 lg:p-8">
    <div>
      <p class="text-sm font-semibold text-blue-600">KidSpeak · Giảng viên</p>
      <h2 class="mt-1 text-2xl font-extrabold tracking-tight text-slate-800 sm:text-3xl">Lộ trình học tập</h2>
      <p class="mt-2 max-w-3xl text-sm leading-6 text-slate-500">Ba lộ trình chuẩn dùng chung cho mọi học viên của bạn. Học viên hoàn thành 100% chủ đề chính với điểm trung bình từ 70 sẽ tự động lên cấp tiếp theo.</p>
    </div>

    <div v-if="errorMessage" class="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
      {{ errorMessage }} <button type="button" class="ml-1 font-semibold underline" @click="loadPaths">Thử lại</button>
    </div>

    <div role="tablist" aria-label="Cấp độ lộ trình" class="flex gap-2 overflow-x-auto rounded-2xl border border-slate-200 bg-white p-1.5 shadow-sm">
      <button
        v-for="level in LEVELS"
        :key="level.value"
        role="tab"
        type="button"
        :aria-selected="activeLevel === level.value"
        class="flex flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-xl px-4 py-2.5 text-sm font-semibold transition"
        :class="activeLevel === level.value ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-500 hover:bg-slate-50'"
        @click="activeLevel = level.value"
      >
        {{ level.label }}
        <span class="rounded-full px-2 py-0.5 text-[10px]" :class="activeLevel === level.value ? 'bg-white/20' : 'bg-slate-100 text-slate-500'">
          {{ standardPaths.find((p) => p.level === level.value)?.main_topic_count ?? 0 }} chủ đề
        </span>
      </button>
    </div>

    <div v-if="(loading && !standardPaths.length) || (detailLoading && !detail)" class="space-y-3">
      <div v-for="index in 3" :key="index" class="h-16 animate-pulse rounded-2xl bg-slate-100"></div>
    </div>

    <div v-else-if="detail" class="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <PathTopicEditor :path="detail" @saved="syncSummary" />

      <form class="h-fit space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm" @submit.prevent="saveInfo">
        <div><h3 class="font-bold text-slate-800">Thông tin lộ trình</h3><p class="mt-1 text-xs text-slate-400">Hiển thị cho học viên ở cấp này.</p></div>
        <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Tên lộ trình<span class="text-rose-500"> *</span>
          <input v-model="info.title" required maxlength="255" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400" />
        </label>
        <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Mô tả
          <textarea v-model="info.description" rows="3" class="w-full rounded-xl border border-slate-200 p-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400"></textarea>
        </label>
        <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Mục tiêu học tập
          <textarea v-model="info.goal" rows="2" class="w-full rounded-xl border border-slate-200 p-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400"></textarea>
        </label>
        <label class="block space-y-1.5 text-xs font-semibold text-slate-600">Thời lượng dự kiến (tuần)
          <input v-model="info.duration" type="number" min="1" class="h-10 w-full rounded-xl border border-slate-200 px-3 text-sm font-normal text-slate-700 outline-none focus:border-blue-400" />
        </label>
        <button type="submit" :disabled="infoSaving" class="w-full rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60">{{ infoSaving ? 'Đang lưu…' : 'Lưu thông tin' }}</button>

        <div class="border-t border-slate-100 pt-4 text-xs text-slate-500">
          <p class="font-semibold text-slate-600">Lộ trình riêng</p>
          <p class="mt-1">Bạn đang có {{ personalPaths.length }} lộ trình riêng cho học viên. Quản lý trong hồ sơ từng học viên.</p>
          <RouterLink :to="{ name: 'ExpertStudents' }" class="mt-2 inline-flex items-center gap-1 font-semibold text-blue-600 hover:text-blue-700">Đến danh sách học viên <AdminIcon name="arrow" :size="14" /></RouterLink>
        </div>
      </form>
    </div>
  </section>
</template>
