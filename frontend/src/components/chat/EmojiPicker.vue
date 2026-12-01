<script setup>
import { ref } from 'vue'

const emit = defineEmits(['select'])

const GROUPS = [
  { id: 'smile', label: 'Cảm xúc', emojis: ['😀', '😁', '😂', '🤣', '😊', '😍', '🥰', '😘', '😎', '🤩', '🤗', '🤔', '😮', '😢', '😭', '😡', '😴', '🥳', '😇', '🙃'] },
  { id: 'hands', label: 'Cử chỉ', emojis: ['👍', '👎', '👏', '🙌', '🙏', '👋', '✌️', '🤝', '💪', '👌', '☝️', '✍️'] },
  { id: 'study', label: 'Học tập', emojis: ['📚', '📖', '✏️', '📝', '🎓', '🏆', '⭐', '🌟', '🎯', '🔊', '🎤', '💯', '✅', '❓', '💡', '⏰'] },
  { id: 'fun', label: 'Vui vẻ', emojis: ['❤️', '💖', '🎉', '🎈', '🌈', '☀️', '🌸', '🐶', '🐱', '🐰', '🐻', '🍎', '🍭', '⚽', '🚀', '🎵'] },
]

const activeGroup = ref(GROUPS[0].id)
</script>

<template>
  <div class="w-72 rounded-2xl border border-slate-200 bg-white p-2 shadow-xl" role="dialog" aria-label="Chọn biểu tượng cảm xúc">
    <div class="mb-2 flex gap-1" role="tablist">
      <button
        v-for="group in GROUPS"
        :key="group.id"
        type="button"
        role="tab"
        class="flex-1 rounded-lg px-1 py-1 text-[10px] font-bold"
        :class="activeGroup === group.id ? 'bg-slate-100 text-slate-800' : 'text-slate-500 hover:bg-slate-50'"
        :aria-selected="activeGroup === group.id"
        @click="activeGroup = group.id"
      >{{ group.label }}</button>
    </div>
    <div class="grid grid-cols-8 gap-0.5">
      <button
        v-for="emoji in GROUPS.find((group) => group.id === activeGroup).emojis"
        :key="emoji"
        type="button"
        class="rounded-lg p-1 text-xl leading-none transition hover:bg-slate-100"
        :aria-label="`Chèn ${emoji}`"
        @click="emit('select', emoji)"
      >{{ emoji }}</button>
    </div>
  </div>
</template>
