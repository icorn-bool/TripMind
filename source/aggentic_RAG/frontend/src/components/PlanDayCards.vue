<script setup>
import { ref, computed } from "vue";
import { marked } from "marked";
import { sanitize } from "../utils/sanitize.js";

const props = defineProps({
  travelPlan: { type: String, default: "" },
});
const emit = defineEmits(["modify"]);

const modifyDay = ref(null);
const modifyMsg = ref("");
const expandedMap = ref({});

function isExpanded(idx) {
  return expandedMap.value[idx] !== false;
}
function toggleExpand(idx) {
  expandedMap.value = { ...expandedMap.value, [idx]: !isExpanded(idx) };
}

const DAY_COLORS = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#be185d"];
function dayColor(day) {
  if (!day) return DAY_COLORS[0];
  return DAY_COLORS[(day - 1) % DAY_COLORS.length];
}

function extractTitle(raw) {
  const m = raw.match(/^#{2,3}\s+(.+)/m);
  if (!m) return "";
  return m[1].replace(/[*_`~]/g, "").trim();
}

/**
 * 解析逻辑：只按 ## 二级标题分割，### 子标题保留在父 section 内
 * 这样 "第1天" 下的 "景点推荐"、"美食推荐"、"行程安排" 都在同一张卡片里
 */
const segments = computed(() => {
  const raw = props.travelPlan;
  if (!raw) return [];

  // 只按 \n## 分割（不按 ### 分割）
  const sections = raw.split(/\n(?=##\s)/);
  const parts = [];

  for (const sec of sections) {
    if (!sec.trim()) continue;
    const m = sec.match(/第\s*(\d+)\s*天|Day\s*(\d+)/i);
    const day = m ? (parseInt(m[1] || m[2]) || null) : null;
    const title = extractTitle(sec);
    parts.push({ day, title, html: sanitize(marked.parse(sec)), raw: sec });
  }

  if (parts.length === 0 && raw.trim()) {
    return [{ day: null, title: "", html: sanitize(marked.parse(raw)), raw, isOverview: true }];
  }
  return parts;
});

function openModify(day) {
  modifyDay.value = day;
  modifyMsg.value = "";
}
function submitModify() {
  if (!modifyMsg.value.trim()) return;
  emit("modify", { day: modifyDay.value, message: modifyMsg.value.trim() });
  modifyDay.value = null;
  modifyMsg.value = "";
}
</script>

<template>
  <div v-if="segments.length" class="plan-days">
    <div
      v-for="(seg, i) in segments"
      :key="i"
      class="day-card card"
      :style="{ '--day-color': dayColor(seg.day) }"
    >
      <div class="day-header" @click="toggleExpand(i)">
        <div class="day-header-left">
          <span class="day-badge" v-if="seg.day">{{ seg.day }}</span>
          <span class="day-title">
            {{ seg.isOverview ? '📋 概览' : seg.day ? `第 ${seg.day} 天` : seg.title || '📌 详情' }}
          </span>
        </div>
        <span class="day-toggle">{{ isExpanded(i) ? '▾' : '▸' }}</span>
      </div>
      <div v-show="isExpanded(i)" class="day-body">
        <article class="markdown-body" v-html="seg.html" />
        <button v-if="seg.day" class="btn btn-sm mt-2" @click="openModify(seg.day)">✏️ 修改该天</button>
      </div>
    </div>

    <!-- 修改弹窗 -->
    <div v-if="modifyDay" class="modify-overlay" @click.self="modifyDay = null">
      <div class="modify-dialog card">
        <h4>修改第 {{ modifyDay }} 天</h4>
        <input
          v-model="modifyMsg"
          class="input mt-1"
          placeholder="如：少安排一个景点，太累了"
          @keyup.enter="submitModify"
        />
        <div class="flex gap-1 mt-1">
          <button class="btn btn-primary btn-sm" @click="submitModify">提交</button>
          <button class="btn btn-sm" @click="modifyDay = null">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.plan-days {
  display: flex;
  flex-direction: column;
  gap: var(--s-2);
}
.day-card {
  padding: 0;
  overflow: hidden;
  border-left: 4px solid var(--day-color, var(--c-primary));
}
.day-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--s-3) var(--s-5);
  cursor: pointer;
  user-select: none;
  transition: background var(--t-fast);
}
.day-header:hover {
  background: var(--c-bg);
}
.day-header-left {
  display: flex;
  align-items: center;
  gap: var(--s-3);
}
.day-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border-radius: var(--r-sm);
  background: var(--day-color, var(--c-primary));
  color: #fff;
  font-weight: 700;
  font-size: 0.85rem;
  flex-shrink: 0;
}
.day-title {
  font-weight: 600;
  font-size: 0.95rem;
}
.day-toggle {
  font-size: 0.8rem;
  color: var(--c-text-muted);
}
.day-body {
  padding: 0 var(--s-5) var(--s-5);
  animation: fadeIn 0.25s ease;
}
.modify-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.3);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 200;
}
.modify-dialog {
  width: 400px;
  max-width: 90vw;
}
</style>
