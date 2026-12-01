<script setup>
import { ref, onMounted } from "vue";
import api from "../services/api.js";
import { useAuth } from "../composables/useAuth.js";
import { useRouter } from "vue-router";
import EmptyState from "../components/EmptyState.vue";

const { isLoggedIn, isAdmin } = useAuth();
const router = useRouter();

const loading = ref(true);
const error = ref("");
const data = ref(null);
const ragStats = ref(null);

onMounted(async () => {
  if (!isLoggedIn.value || !isAdmin.value) {
    router.push("/login");
    return;
  }
  try {
    const [dashRes, ragRes] = await Promise.all([
      api.get("/api/admin/dashboard"),
      api.get("/api/admin/rag-stats"),
    ]);
    data.value = dashRes.data;
    ragStats.value = ragRes.data;
  } catch (e) {
    error.value = e.response?.data?.detail || e.message;
  } finally {
    loading.value = false;
  }
});

function fmtCost(v) {
  return v < 0.01 ? "< 0.01" : v.toFixed(2);
}
function fmtTokens(v) {
  if (v >= 1000000) return (v / 1000000).toFixed(1) + "M";
  if (v >= 1000) return (v / 1000).toFixed(1) + "K";
  return v;
}
</script>

<template>
  <div class="page">
    <h2 style="font-size:1.3rem;font-weight:700;margin-bottom:var(--s-2)">管理员仪表盘</h2>
    <p class="text-muted text-sm mb-3">成本追踪 · 安全监控 · 系统统计</p>

    <div v-if="loading" class="text-center text-muted" style="padding:var(--s-12) 0">加载中…</div>
    <EmptyState v-else-if="error" icon="⚠️" title="加载失败" :description="error" />

    <template v-else-if="data">
      <!-- 顶部统计卡片 -->
      <div class="stat-cards">
        <div class="stat-card">
          <div class="stat-icon">💰</div>
          <div class="stat-value">¥{{ fmtCost(data.cost.total_cost) }}</div>
          <div class="stat-label">总 LLM 费用</div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">🔢</div>
          <div class="stat-value">{{ fmtTokens(data.cost.total_prompt_tokens + data.cost.total_completion_tokens) }}</div>
          <div class="stat-label">总 Token 消耗</div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">📞</div>
          <div class="stat-value">{{ data.cost.total_calls }}</div>
          <div class="stat-label">LLM 调用次数</div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">👥</div>
          <div class="stat-value">{{ data.stats.users }}</div>
          <div class="stat-label">注册用户</div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">📋</div>
          <div class="stat-value">{{ data.stats.sessions }}</div>
          <div class="stat-label">会话总数</div>
        </div>
        <div class="stat-card">
          <div class="stat-icon">📚</div>
          <div class="stat-value">{{ ragStats?.total_chunks || 0 }}</div>
          <div class="stat-label">知识库条目</div>
        </div>
      </div>

      <!-- 模型费用分布 -->
      <div class="card mb-2">
        <h3 class="card-title">🧠 模型费用分布</h3>
        <table class="data-table" v-if="data.model_costs.length">
          <thead><tr><th>模型</th><th>调用次数</th><th>费用(元)</th><th>输入Token</th><th>输出Token</th></tr></thead>
          <tbody>
            <tr v-for="m in data.model_costs" :key="m.model">
              <td><code>{{ m.model }}</code></td>
              <td>{{ m.calls }}</td>
              <td>¥{{ fmtCost(m.cost) }}</td>
              <td>{{ fmtTokens(m.prompt_tokens) }}</td>
              <td>{{ fmtTokens(m.completion_tokens) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="text-muted text-sm">暂无费用数据</p>
      </div>

      <!-- 模块费用分布 -->
      <div class="card mb-2" v-if="data.module_costs.length">
        <h3 class="card-title">📊 模块费用分布</h3>
        <div class="bar-chart">
          <div v-for="m in data.module_costs" :key="m.module" class="bar-row">
            <span class="bar-label">{{ m.module }}</span>
            <div class="bar-track">
              <div class="bar-fill" :style="{ width: Math.min(100, (m.cost / (data.cost.total_cost || 1)) * 100) + '%' }" />
            </div>
            <span class="bar-value">¥{{ fmtCost(m.cost) }} ({{ m.calls }}次)</span>
          </div>
        </div>
      </div>

      <!-- 每日费用趋势 -->
      <div class="card mb-2" v-if="data.daily_costs.length">
        <h3 class="card-title">📈 近 7 天费用趋势</h3>
        <div class="bar-chart">
          <div v-for="d in data.daily_costs" :key="d.day" class="bar-row">
            <span class="bar-label">{{ d.day.slice(5) }}</span>
            <div class="bar-track">
              <div class="bar-fill" :style="{ width: Math.min(100, (d.cost / Math.max(...data.daily_costs.map(x=>x.cost), 0.001)) * 100) + '%' }" />
            </div>
            <span class="bar-value">¥{{ fmtCost(d.cost) }} ({{ d.calls }}次)</span>
          </div>
        </div>
      </div>

      <!-- 最近调用记录 -->
      <div class="card mb-2">
        <h3 class="card-title">📝 最近 10 次 LLM 调用</h3>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>时间</th><th>模型</th><th>模块</th><th>输入</th><th>输出</th><th>费用</th></tr></thead>
            <tbody>
              <tr v-for="(r, i) in data.recent_calls" :key="i">
                <td class="text-sm">{{ r.time?.slice(5, 16) }}</td>
                <td><code>{{ r.model }}</code></td>
                <td>{{ r.module || '-' }}</td>
                <td>{{ fmtTokens(r.prompt_tokens) }}</td>
                <td>{{ fmtTokens(r.completion_tokens) }}</td>
                <td>¥{{ r.cost.toFixed(4) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 安全监控 -->
      <div class="card mb-2">
        <h3 class="card-title">🛡️ 安全监控</h3>
        <div v-if="data.safety.by_type.length" class="safety-summary">
          <span v-for="s in data.safety.by_type" :key="s.type" class="badge" :class="s.type === 'prompt_injection' ? 'badge-error' : 'badge-warning'">
            {{ s.type === 'prompt_injection' ? '注入拦截' : s.type === 'sensitive_content' ? '敏感内容' : s.type }}: {{ s.count }}
          </span>
        </div>
        <p v-else class="text-muted text-sm">暂无安全事件</p>
        <div v-if="data.safety.recent.length" class="table-wrap mt-2">
          <table class="data-table">
            <thead><tr><th>时间</th><th>类型</th><th>内容摘要</th><th>处理</th></tr></thead>
            <tbody>
              <tr v-for="(s, i) in data.safety.recent" :key="i">
                <td class="text-sm">{{ s.time?.slice(5, 16) }}</td>
                <td>{{ s.type }}</td>
                <td class="text-sm">{{ s.content?.slice(0, 50) }}</td>
                <td>{{ s.action }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- RAG 知识库 -->
      <div class="card">
        <h3 class="card-title">📚 RAG 知识库</h3>
        <div class="kv"><span>总条目数</span><code>{{ ragStats?.total_chunks || 0 }}</code></div>
        <div class="kv"><span>来源文件数</span><code>{{ ragStats?.source_count || 0 }}</code></div>
        <div v-if="ragStats?.sources?.length" class="mt-2">
          <p class="text-sm text-muted mb-1">来源文件：</p>
          <div class="source-list">
            <span v-for="s in ragStats.sources" :key="s" class="source-tag">{{ s.split(/[/\\]/).pop() }}</span>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.stat-cards {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: var(--s-3); margin-bottom: var(--s-4);
}
.stat-card {
  background: var(--c-bg); border-radius: 10px; padding: var(--s-3);
  text-align: center; border: 1px solid var(--c-border-light);
}
.stat-icon { font-size: 1.5rem; margin-bottom: var(--s-1); }
.stat-value { font-size: 1.3rem; font-weight: 700; color: var(--c-primary); }
.stat-label { font-size: .75rem; color: var(--c-text-muted); margin-top: 2px; }

.data-table { width: 100%; border-collapse: collapse; font-size: .82rem; }
.data-table th, .data-table td { padding: 6px 10px; border-bottom: 1px solid var(--c-border-light); text-align: left; }
.data-table th { font-weight: 600; color: var(--c-text-secondary); font-size: .75rem; }
.table-wrap { overflow-x: auto; }

.bar-chart { display: flex; flex-direction: column; gap: var(--s-2); }
.bar-row { display: flex; align-items: center; gap: var(--s-2); }
.bar-label { min-width: 80px; font-size: .8rem; color: var(--c-text-secondary); text-align: right; }
.bar-track { flex: 1; height: 18px; background: var(--c-border-light); border-radius: 4px; overflow: hidden; }
.bar-fill { height: 100%; background: var(--c-primary); border-radius: 4px; transition: width .3s ease; min-width: 2px; }
.bar-value { min-width: 120px; font-size: .75rem; color: var(--c-text-muted); }

.safety-summary { display: flex; gap: var(--s-2); flex-wrap: wrap; }
.badge { padding: 2px 8px; border-radius: 10px; font-size: .75rem; font-weight: 500; }
.badge-error { background: #fff2f0; color: #cf1322; border: 1px solid #ffa39e; }
.badge-warning { background: #fffbe6; color: #d48806; border: 1px solid #ffe58f; }

.source-list { display: flex; flex-wrap: wrap; gap: var(--s-1); }
.source-tag {
  padding: 2px 8px; background: var(--c-bg); border: 1px solid var(--c-border-light);
  border-radius: 4px; font-size: .72rem; color: var(--c-text-secondary);
}

.kv { display: flex; align-items: center; justify-content: space-between; padding: 6px 0; border-bottom: 1px solid var(--c-border-light); font-size: .875rem; }
.kv:last-child { border-bottom: none; }
.kv span { color: var(--c-text-secondary); }
.kv code { font-size: .8rem; background: var(--c-bg); padding: 2px 8px; border-radius: 4px; color: var(--c-primary); }
</style>
