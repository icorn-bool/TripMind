<script setup>
const props = defineProps({
  versions: { type: Array, default: () => [] },
  activeIndex: { type: Number, default: 0 },
});
const emit = defineEmits(["switch", "modify"]);

function timeStr(ts) {
  if (!ts) return "";
  const d = new Date(ts);
  return d.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
}
</script>

<template>
  <div v-if="versions.length > 1" class="versions-bar">
    <div class="versions-list">
      <button
        v-for="(v, i) in versions"
        :key="i"
        class="version-tab"
        :class="{ active: i === activeIndex }"
        @click="emit('switch', i)"
      >
        <span class="version-label">{{ v.label }}</span>
        <span class="version-time">{{ timeStr(v.timestamp) }}</span>
      </button>
    </div>
    <button
      v-if="activeIndex < versions.length - 1"
      class="btn btn-sm restore-btn"
      @click="emit('switch', versions.length - 1)"
    >
      回到最新版
    </button>
  </div>
</template>

<style scoped>
.versions-bar {
  display: flex;
  align-items: center;
  gap: var(--s-3);
  padding: var(--s-2) var(--s-4);
  background: var(--c-bg);
  border-radius: var(--r-md);
  margin-bottom: var(--s-2);
  overflow-x: auto;
}
.versions-list {
  display: flex;
  gap: var(--s-1);
  flex: 1;
  min-width: 0;
}
.version-tab {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: var(--s-1) var(--s-3);
  border: 1.5px solid var(--c-border);
  border-radius: var(--r-sm);
  background: var(--c-surface);
  cursor: pointer;
  transition: all var(--t-fast);
  flex-shrink: 0;
}
.version-tab:hover {
  border-color: var(--c-primary-light);
  background: var(--c-primary-bg);
}
.version-tab.active {
  border-color: var(--c-primary);
  background: var(--c-primary-bg);
  box-shadow: 0 0 0 1px var(--c-primary);
}
.version-label {
  font-weight: 600;
  font-size: 0.85rem;
  color: var(--c-text);
}
.version-tab.active .version-label {
  color: var(--c-primary);
}
.version-time {
  font-size: 0.7rem;
  color: var(--c-text-muted);
}
.restore-btn {
  flex-shrink: 0;
  white-space: nowrap;
}
</style>
