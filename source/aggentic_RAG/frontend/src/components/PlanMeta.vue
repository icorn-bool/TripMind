<script setup>
const props = defineProps({
  meta: { type: Object, default: null },
});
</script>

<template>
  <div v-if="meta" class="meta-card card">
    <h3 class="meta-title">📍 行程摘要</h3>

    <!-- 路线行：出发地 → 目的地 -->
    <div v-if="meta.origin || meta.destination" class="meta-route">
      <span v-if="meta.origin" class="meta-chip origin">
        <span class="chip-icon">🚀</span>{{ meta.origin }}
      </span>
      <span v-if="meta.origin && meta.destination" class="route-arrow">→ → →</span>
      <span v-if="meta.destination" class="meta-chip dest">
        <span class="chip-icon">📍</span>{{ meta.destination }}
      </span>
    </div>

    <!-- 信息标签网格 -->
    <div class="meta-grid">
      <div v-if="meta.travel_date" class="meta-item">
        <span class="item-icon">📅</span>
        <span class="item-label">出发</span>
        <span class="item-value">{{ meta.travel_date }}</span>
      </div>
      <div v-if="meta.travel_days" class="meta-item">
        <span class="item-icon">🗓️</span>
        <span class="item-label">天数</span>
        <span class="item-value">{{ meta.travel_days }}天</span>
      </div>
      <div v-if="meta.budget" class="meta-item">
        <span class="item-icon">💰</span>
        <span class="item-label">预算</span>
        <span class="item-value">{{ meta.budget }}元</span>
      </div>
      <div v-if="meta.query_mode" class="meta-item">
        <span class="item-icon">🧠</span>
        <span class="item-label">模式</span>
        <span class="item-value">{{ meta.query_mode === 'simple' ? '快速查询' : '完整规划' }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.meta-card {
  padding: var(--s-4) var(--s-5);
}
.meta-title {
  margin: 0 0 var(--s-3);
  font-size: 1rem;
  font-weight: 600;
}
.meta-route {
  display: flex;
  align-items: center;
  gap: var(--s-3);
  margin-bottom: var(--s-3);
  flex-wrap: wrap;
}
.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--s-1);
  padding: var(--s-1) var(--s-3);
  border-radius: var(--r-xl);
  font-weight: 600;
  font-size: 0.9rem;
}
.meta-chip.origin {
  background: var(--c-info-bg);
  color: var(--c-info);
}
.meta-chip.dest {
  background: var(--c-primary-bg);
  color: var(--c-primary);
}
.chip-icon {
  font-size: 0.85rem;
}
.route-arrow {
  color: var(--c-text-muted);
  font-size: 0.85rem;
  letter-spacing: 2px;
}
.meta-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(130px, 1fr));
  gap: var(--s-2);
}
.meta-item {
  display: flex;
  align-items: center;
  gap: var(--s-2);
  padding: var(--s-2) var(--s-3);
  background: var(--c-bg);
  border-radius: var(--r-sm);
  font-size: 0.85rem;
}
.item-icon {
  font-size: 1rem;
  flex-shrink: 0;
}
.item-label {
  color: var(--c-text-muted);
  font-size: 0.75rem;
}
.item-value {
  font-weight: 600;
  color: var(--c-text);
  margin-left: auto;
}
</style>
