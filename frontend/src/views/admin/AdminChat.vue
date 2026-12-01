<script setup>
import ChatShell from '../../components/chat/ChatShell.vue'
</script>

<template>
  <ChatShell
    variant="admin"
    title="Tin nhắn"
    subtitle="Trao đổi với Chuyên gia và Học sinh"
    :contact-roles="['EXPERT', 'STUDENT']"
    can-manage
  />
</template>
