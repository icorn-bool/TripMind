<script setup>
import { ref, computed } from "vue";
import { marked } from "marked";
import { sanitize } from "../utils/sanitize.js";
import api from "../services/api.js";
import { subscribeSSE } from "../services/api.js";

const emit = defineEmits(["close", "select-plan"]);

const plans = ref([]);
const loading = ref(false);
const activeTab = ref(0);
const showCompare = ref(false);
const progress = ref({}); // { plan_id: { status, name } }

async function generate(destination, startDate, endDate, budget, notes) {
  loading.value = true;
  plans.value = [];
  progress.value = {};

  try {
    // 尝试 SSE 流式生成
    const { data } = await api.post("/api/plan/multi-plan/stream", {
      destination, start_date: startDate, end_date: endDate,
      budget, notes, num_plans: 3,
    });

    if (data.task_id) {
      // SSE 流式模式
      subscribeSSE(data.task_id, {
        onProgress: (ev) => {
          if (ev.step === "plan_start" || ev.type === "plan_start") {
            // handled by custom events
          }
        },
        onComplete: () => {},
        onError: (msg) => {
          plans.value = [{ style: "错误", travel_plan: "生成失败: " + msg }];
          loading.value = false;
        },
        onStream: () => {},
      });

      // 也处理自定义事件类型（通过轮询 result）
      // 简化方案：直接用同步接口作为 fallback
      const pollResult = await pollTaskResult(data.task_id);
      if (pollResult && pollResult.plans) {
        plans.value = pollResult.plans;
      }
    }
  } catch {
    // fallback: 同步接口
    try {
      const { data } = await api.post("/api/plan/multi-plan", {
        destination, start_date: startDate, end_date: endDate,
        budget, notes, num_plans: 3,
      });
      plans.value = data.plans || [];
    } catch (e2) {
      plans.value = [{ style: "错误", travel_plan: "生成失败: " + (e2.response?.data?.detail || e2.message) }];
    }
  } finally {
    loading.value = false;
  }
}

async function pollTaskResult(taskId, maxWait = 120000) {
  const start = Date.now();
  while (Date.now() - start < maxWait) {
    try {
      const { data } = await api.get(`/api/plan/result/${taskId}`);
      if (data.status === "complete") return data.result;
      if (data.status === "error") return null;
    } catch { /* ignore */ }
    await new Promise(r => setTimeout(r, 2000));
  }
  return null;
}

// 从方案 Markdown 中提取关键指标
function extractMetrics(plan) {
  const text = plan.travel_plan || "";
  const metrics = {
    budget: plan.meta?.budget || 0,
    days: plan.meta?.travel_days || 0,
    transport: "",
    hotel: "",
    spots: 0,
  };
  // 简单正则提取
  const trainMatch = text.match(/高铁|火车|动车/);
  const flightMatch = text.match(/航班|飞机/);
  const driveMatch = text.match(/自驾|驾车/);
  if (trainMatch) metrics.transport = "高铁";
  else if (flightMatch) metrics.transport = "飞机";
  else if (driveMatch) metrics.transport = "自驾";
  else metrics.transport = "综合";

  const hotelMatch = text.match(/(经济型|舒适型|豪华型|民宿|青旅)/);
  if (hotelMatch) metrics.hotel = hotelMatch[1];

  metrics.spots = (text.match(/📍|景点|🏛️|🏞️/g) || []).length;
  return metrics;
}

const allMetrics = computed(() => plans.value.map(p => ({
  style: p.style,
  ...extractMetrics(p),
})));

function renderMd(text) {
  return sanitize(marked.parse(text || ""));
}

defineExpose({ generate });
</script>

<template>
  <div v-if="plans.length > 0 || loading" class="multi-plan card">
    <div class="mp-header">
      <h3>方案对比</h3>
      <div class="mp-actions">
        <button v-if="plans.length > 1" class="btn btn-sm" @click="showCompare = !showCompare">
          {{ showCompare ? '查看方案' : '并排对比' }}
        </button>
        <button class="btn btn-sm btn-secondary" @click="emit('close')">✕</button>
      </div>
    </div>

    <div v-if="loading" class="mp-loading">
      <div class="spinner" />
      <span>正在并行生成多个方案…</span>
    </div>

    <template v-else>
      <!-- 方案切换 Tab -->
      <div class="tabs">
        <button v-for="(p, i) in plans" :key="i"
          :class="['tab', { active: activeTab === i, error: p.error }]"
          @click="activeTab = i">
          {{ p.style }}
          <span v-if="p.error" class="tab-error">⚠️</span>
        </button>
      </div>

      <!-- 并排对比表格 -->
      <div v-if="showCompare" class="compare-table-wrap">
        <table class="compare-table">
          <thead>
            <tr>
              <th>维度</th>
              <th v-for="(p, i) in plans" :key="i" :class="{ active: activeTab === i }">
                {{ p.style }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>预算</td>
              <td v-for="(m, i) in allMetrics" :key="i">{{ m.budget ? m.budget + '元' : '-' }}</td>
            </tr>
            <tr>
              <td>天数</td>
              <td v-for="(m, i) in allMetrics" :key="i">{{ m.days || '-' }}天</td>
            </tr>
            <tr>
              <td>交通方式</td>
              <td v-for="(m, i) in allMetrics" :key="i">{{ m.transport || '-' }}</td>
            </tr>
            <tr>
              <td>住宿标准</td>
              <td v-for="(m, i) in allMetrics" :key="i">{{ m.hotel || '-' }}</td>
            </tr>
            <tr>
              <td>景点数量</td>
              <td v-for="(m, i) in allMetrics" :key="i">~{{ m.spots }}个</td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 方案详情 -->
      <div v-if="!showCompare && plans[activeTab]" class="plan-content">
        <div v-if="plans[activeTab].error" class="plan-error">
          ⚠️ {{ plans[activeTab].error }}
        </div>
        <article v-else class="markdown-body" v-html="renderMd(plans[activeTab].travel_plan)" />
      </div>
    </template>
  </div>
</template>

<style scoped>
.multi-plan { margin-top: var(--s-3); animation: fadeIn 0.3s ease; }
.mp-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: var(--s-3); }
.mp-header h3 { margin: 0; font-size: 1rem; }
.mp-actions { display: flex; gap: var(--s-1); }
.mp-loading { display: flex; align-items: center; gap: var(--s-2); padding: var(--s-4); color: var(--c-text-muted); }
.spinner { width: 18px; height: 18px; border: 2px solid var(--c-border); border-top-color: var(--c-primary); border-radius: 50%; animation: spin 0.8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.tabs { display: flex; gap: 0; margin-bottom: var(--s-3); border: 1px solid var(--c-border); border-radius: 8px; overflow: hidden; }
.tab { flex: 1; padding: 8px 12px; border: none; background: #fff; font-size: .85rem; cursor: pointer; transition: all .15s; }
.tab:not(:last-child) { border-right: 1px solid var(--c-border); }
.tab.active { background: var(--c-primary); color: #fff; font-weight: 600; }
.tab.error { color: var(--c-error); }
.tab-error { font-size: .7rem; }

.compare-table-wrap { overflow-x: auto; margin-bottom: var(--s-3); }
.compare-table { width: 100%; border-collapse: collapse; font-size: .85rem; }
.compare-table th, .compare-table td { padding: 8px 12px; border: 1px solid var(--c-border-light); text-align: center; }
.compare-table th { background: var(--c-bg); font-weight: 600; }
.compare-table th.active { background: var(--c-primary-bg); color: var(--c-primary); }
.compare-table td:first-child { text-align: left; font-weight: 500; background: var(--c-bg); }

.plan-content { max-height: 600px; overflow-y: auto; }
.plan-error { padding: var(--s-3); color: var(--c-error); background: #fff2f0; border-radius: 6px; }
</style>
