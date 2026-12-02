<script setup>
import { computed, ref, watch } from 'vue'
import AdminModal from '../admin/AdminModal.vue'
import { TOPICS, VOCABULARIES } from '../../data/learningResourceMock'

const props = defineProps({ modelValue: Boolean, resource: { type: Object, default: null } })
const emit = defineEmits(['update:modelValue', 'confirm'])

// Bước 1: chọn chủ đề → "Dùng cho chủ đề này" | "Chọn cho từ vựng"
// Bước 2: chọn từ vựng → "Xác nhận gửi duyệt"
const step = ref(1)
const topicId = ref('')
const useForTopic = ref(false)
const vocabId = ref('')

const topic = computed(() => TOPICS.find((t) => t.id === topicId.value))
const vocabs = computed(() => VOCABULARIES.filter((v) => v.topicId === topicId.value))
const vocab = computed(() => VOCABULARIES.find((v) => v.id === vocabId.value))
const canConfirm = computed(() => (step.value === 1 ? useForTopic.value && !!topic.value : !!vocab.value))

watch(() => props.modelValue, (open) => {
  if (open) {
    step.value = 1
    topicId.value = ''
    useForTopic.value = false
    vocabId.value = ''
  }
})

watch(topicId, () => {
  useForTopic.value = false
  vocabId.value = ''
})

function goVocab() {
  useForTopic.value = false
  step.value = 2
}

function submit() {
  if (!canConfirm.value) return
  const target = step.value === 1
    ? { kind: 'topic', id: topic.value.id, name: topic.value.name }
    : { kind: 'vocab', id: vocab.value.id, name: vocab.value.word }
  emit('confirm', { id: props.resource.id, target })
  emit('update:modelValue', false)
}
</script>

<template>
  <AdminModal :model-value="modelValue" title="Sử dụng học liệu" size="max-w-lg" @update:model-value="emit('update:modelValue', $event)" @submit="submit">
    <div v-if="resource" class="space-y-4">
      <p class="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-600">Học liệu: <b class="text-slate-800">{{ resource.name }}</b></p>

      <ol class="flex items-center gap-2 text-xs font-semibold" aria-label="Các bước">
        <li class="flex items-center gap-1.5" :class="step === 1 ? 'text-blue-700' : 'text-slate-400'"><span class="flex h-5 w-5 items-center justify-center rounded-full" :class="step === 1 ? 'bg-blue-600 text-white' : 'bg-slate-200'">1</span> Chọn chủ đề</li>
        <li class="h-px w-6 bg-slate-200"></li>
        <li class="flex items-center gap-1.5" :class="step === 2 ? 'text-blue-700' : 'text-slate-400'"><span class="flex h-5 w-5 items-center justify-center rounded-full" :class="step === 2 ? 'bg-blue-600 text-white' : 'bg-slate-200'">2</span> Chọn từ vựng</li>
      </ol>

      <template v-if="step === 1">
        <label class="block">
          <span class="text-sm font-semibold text-slate-700">Chủ đề</span>
          <select v-model="topicId" class="mt-1.5 h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm outline-none focus:border-blue-400">
            <option value="" disabled>-- Chọn chủ đề --</option>
            <option v-for="item in TOPICS" :key="item.id" :value="item.id">{{ item.name }}</option>
          </select>
        </label>
        <div v-if="topicId" class="grid gap-2 sm:grid-cols-2">
          <button type="button" class="rounded-xl border px-4 py-3 text-sm font-semibold transition" :class="useForTopic ? 'border-blue-600 bg-blue-600 text-white' : 'border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100'" :aria-pressed="useForTopic" @click="useForTopic = true">Dùng cho chủ đề này</button>
          <button type="button" class="rounded-xl border border-slate-200 px-4 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50" @click="goVocab">Chọn cho từ vựng</button>
        </div>
        <p v-if="useForTopic" class="text-xs text-slate-500">Học liệu sẽ áp dụng cho chủ đề “{{ topic?.name }}” sau khi Admin duyệt.</p>
      </template>

      <template v-else>
        <div class="flex items-center justify-between gap-2">
          <span class="text-sm font-semibold text-slate-700">Từ vựng trong “{{ topic?.name }}”</span>
          <button type="button" class="shrink-0 text-xs font-semibold text-blue-600 hover:underline" @click="step = 1">← Quay lại</button>
        </div>
        <p v-if="!vocabs.length" class="rounded-xl border border-dashed border-slate-300 px-4 py-6 text-center text-sm text-slate-500">Chủ đề này chưa có từ vựng.</p>
        <ul v-else class="max-h-64 space-y-2 overflow-y-auto" role="radiogroup" aria-label="Danh sách từ vựng">
          <li v-for="item in vocabs" :key="item.id">
            <label class="flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-2.5 transition" :class="vocabId === item.id ? 'border-blue-500 bg-blue-50' : 'border-slate-200 hover:bg-slate-50'">
              <input v-model="vocabId" type="radio" name="vocab" :value="item.id" class="h-4 w-4 accent-blue-600" />
              <span class="font-semibold text-slate-800">{{ item.word }}</span>
              <span class="text-sm text-slate-500">{{ item.meaning }}</span>
            </label>
          </li>
        </ul>
      </template>
    </div>
    <template #actions>
      <button type="submit" :disabled="!canConfirm" class="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-40">Xác nhận gửi duyệt</button>
    </template>
  </AdminModal>
</template>
