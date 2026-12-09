<script setup>
/**
 * Danh sách tài liệu đính kèm (dùng chung: trang chủ đề, thẻ từ vựng, trang luyện tập).
 * Audio, video nghe xem ngay trên trang; ảnh và PDF mở tab mới; docx, pptx, xlsx, zip... tải về.
 */
import { ref, watch } from 'vue'
import AdminIcon from '../admin/AdminIcon.vue'
import { fileExtension, formatFileSize, resourceKind } from '../../services/studentLessonResourceService'

const props = defineProps({
  items: { type: Array, default: () => [] },
})

const opened = ref(null) // id học liệu audio / video đang mở trình phát
watch(() => props.items, () => { opened.value = null })

const KIND_INFO = {
  audio: { icon: 'volume', label: 'Âm thanh', tone: 'bg-violet-50 text-violet-700' },
  video: { icon: 'play', label: 'Video', tone: 'bg-rose-50 text-rose-600' },
  image: { icon: 'image', label: 'Hình ảnh', tone: 'bg-emerald-50 text-emerald-700' },
  viewable: { icon: 'book', label: 'Tài liệu', tone: 'bg-sky-50 text-sky-700' },
  download: { icon: 'library', label: 'Tài liệu', tone: 'bg-amber-50 text-amber-800' },
}
const infoOf = (item) => KIND_INFO[resourceKind(item)]
const metaOf = (item) => [fileExtension(item) || infoOf(item).label, formatFileSize(item.fileSize)].join(' · ')
const playable = (item) => ['audio', 'video'].includes(resourceKind(item))
const toggle = (item) => { opened.value = opened.value === item.id ? null : item.id }
</script>

<template>
  <ul class="space-y-2">
    <li v-for="item in items" :key="item.id" class="rounded-2xl border border-slate-100 bg-white p-3">
      <div class="flex flex-wrap items-center gap-3">
        <span class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl" :class="infoOf(item).tone" aria-hidden="true">
          <AdminIcon :name="infoOf(item).icon" :size="18" />
        </span>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-bold text-kids-text" :title="item.name">{{ item.name }}</p>
          <p class="text-[11px] font-semibold text-slate-400">{{ metaOf(item) }}</p>
        </div>
        <div class="flex shrink-0 flex-wrap gap-2">
          <button
            v-if="playable(item)"
            type="button"
            class="rounded-xl bg-kids-primary px-3 py-2 text-xs font-extrabold text-kids-text hover:brightness-95"
            :aria-expanded="opened === item.id"
            @click="toggle(item)"
          >
            {{ opened === item.id ? 'Đóng' : (resourceKind(item) === 'audio' ? 'Nghe' : 'Xem video') }}
          </button>
          <a
            v-else-if="resourceKind(item) !== 'download'"
            :href="item.url"
            target="_blank"
            rel="noopener"
            class="rounded-xl bg-kids-primary px-3 py-2 text-xs font-extrabold text-kids-text hover:brightness-95"
          >
            Xem
          </a>
          <a
            :href="item.downloadUrl"
            rel="noopener"
            class="rounded-xl border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50"
            :aria-label="`Tải về ${item.name}`"
          >
            Tải về
          </a>
        </div>
      </div>
      <audio v-if="opened === item.id && resourceKind(item) === 'audio'" :src="item.url" controls autoplay class="mt-3 w-full">
        Trình duyệt chưa hỗ trợ phát âm thanh.
      </audio>
      <video v-if="opened === item.id && resourceKind(item) === 'video'" :src="item.url" controls autoplay playsinline class="mt-3 max-h-80 w-full rounded-xl bg-black">
        Trình duyệt chưa hỗ trợ phát video.
      </video>
      <a v-if="resourceKind(item) === 'image'" :href="item.url" target="_blank" rel="noopener" class="mt-3 block">
        <img :src="item.url" :alt="item.name" loading="lazy" class="max-h-48 rounded-xl border border-slate-100 object-contain" />
      </a>
    </li>
  </ul>
</template>
