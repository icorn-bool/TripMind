<script setup>
import { computed } from "vue";
import { sanitize } from "../utils/sanitize.js";

const props = defineProps({
  html: { type: String, default: "" },
});

const safeHtml = computed(() => sanitize(props.html || ""));
</script>

<template>
  <div v-if="html" class="card">
    <h3 class="section-title">旅行方案</h3>
    <article class="markdown-body" v-html="safeHtml" />
  </div>
</template>

<style scoped>
.section-title {
  margin: 0 0 0.75rem;
  font-size: 1rem;
}
</style>
