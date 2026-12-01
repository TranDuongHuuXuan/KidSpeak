<script setup>
import ChatShell from '../../components/chat/ChatShell.vue'
</script>

<template>
  <!-- Học sinh chỉ chủ động nhắn cho Chuyên gia; tin của Quản trị viên vẫn hiện và trả lời được. -->
  <ChatShell
    variant="kids"
    title="Tin nhắn"
    subtitle="Trò chuyện cùng thầy cô"
    :contact-roles="['EXPERT']"
  />
</template>
