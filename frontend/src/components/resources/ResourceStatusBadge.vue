<script setup>
import { STATUS_META } from '../../data/learningResourceMock'
defineProps({ status: { type: String, required: true } })
</script>

<template>
  <span class="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset" :class="(STATUS_META[status] || STATUS_META.none).cls">
    <span class="h-1.5 w-1.5 rounded-full bg-current"></span>{{ (STATUS_META[status] || STATUS_META.none).label }}
  </span>
</template>
