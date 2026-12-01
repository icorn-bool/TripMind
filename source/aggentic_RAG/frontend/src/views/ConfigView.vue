<script setup>
import { ref, onMounted } from "vue";
import api from "../services/api.js";
import EmptyState from "../components/EmptyState.vue";
import { useToast } from "../composables/useToast.js";
import { useAuth } from "../composables/useAuth.js";
const { isAdmin, checkAdmin } = useAuth();

const { success, error: toastError } = useToast();

const config = ref(null);
const modelConfig = ref(null);
const availableModels = ref([]);
const loading = ref(true);
const saving = ref(false);
const error = ref("");

onMounted(async () => {
  await checkAdmin();
  try {
    const [configRes, modelsRes] = await Promise.all([
      api.get("/api/config"),
      api.get("/api/config/models"),
    ]);
    config.value = configRes.data;
    modelConfig.value = modelsRes.data.models || {};
    availableModels.value = modelsRes.data.available_models || [];
  } catch (e) {
    error.value = e.message || "获取配置失败";
  } finally {
    loading.value = false;
  }
});

async function saveModels() {
  saving.value = true;
  try {
    const { data } = await api.put("/api/config/models", { models: modelConfig.value });
    modelConfig.value = data.models;
    success("模型配置已保存");
  } catch (e) {
    toastError("保存失败: " + (e.response?.data?.detail || e.message));
  } finally {
    saving.value = false;
  }
}

// 模块显示顺序和中文名
const moduleOrder = [
  { key: "planner", label: "需求提取", icon: "🤖", desc: "理解用户输入，提取目的地/预算等" },
  { key: "deep_strategy", label: "深度策略", icon: "🧠", desc: "复杂场景的任务分解与路线规划" },
  { key: "react_thought", label: "ReAct 决策", icon: "🔍", desc: "决定调用哪个工具、传什么参数" },
  { key: "synthesizer", label: "方案生成", icon: "✨", desc: "汇总所有信息生成最终旅行方案" },
  { key: "preference", label: "偏好提取", icon: "👤", desc: "从方案中学习用户偏好" },
  { key: "deep_optimization", label: "深度优化", icon: "⚡", desc: "预算分析、风险评估、替代方案" },
];
</script>

<template>
  <div class="page">
    <h2 style="font-size:1.3rem;font-weight:700;margin-bottom:var(--s-2)">系统配置</h2>
    <p class="text-muted text-sm mb-3">查看系统参数，编辑各模块使用的 AI 模型</p>

    <div v-if="loading" class="text-center text-muted" style="padding:var(--s-12) 0">加载中…</div>
    <EmptyState v-else-if="error" icon="⚠️" title="获取配置失败" :description="error" />

    <template v-else>
      <!-- 模型配置编辑器 -->
      <div class="card mb-2">
        <h3 class="card-title">🧠 模型配置</h3>
        <p class="text-muted text-sm mb-3">为每个 Agent 模块选择不同的 AI 模型和温度</p>

        <div class="model-grid">
          <div v-for="mod in moduleOrder" :key="mod.key" class="model-row">
            <div class="model-info">
              <span class="model-icon">{{ mod.icon }}</span>
              <div>
                <div class="model-label">{{ mod.label }}</div>
                <div class="model-desc">{{ mod.desc }}</div>
              </div>
            </div>
            <div class="model-controls">
              <select
                v-if="modelConfig?.[mod.key]"
                v-model="modelConfig[mod.key].model"
                class="input model-select"
              >
                <option v-for="m in availableModels" :key="m" :value="m">{{ m }}</option>
              </select>
              <div class="temp-control" v-if="modelConfig?.[mod.key]">
                <label class="temp-label">温度</label>
                <input
                  type="range"
                  v-model.number="modelConfig[mod.key].temperature"
                  min="0" max="1" step="0.1"
                  class="temp-slider"
                />
                <span class="temp-value">{{ modelConfig[mod.key].temperature }}</span>
              </div>
            </div>
          </div>
        </div>

        <p v-if="!isAdmin" class="text-muted mt-2">当前为只读配置；全局模型设置由管理员维护。</p>
        <button class="btn btn-primary mt-3" @click="saveModels" :disabled="saving || !isAdmin">
          {{ saving ? "保存中…" : "保存模型配置" }}
        </button>
      </div>

      <!-- 系统信息（只读） -->
      <div class="card mb-2">
        <h3 class="card-title">LLM 模型</h3>
        <div class="kv"><span>主模型</span><code>{{ config.llm?.model }}</code></div>
        <div class="kv"><span>深度分析模型</span><code>{{ config.llm?.analysis_model }}</code></div>
      </div>
      <div class="card mb-2">
        <h3 class="card-title">RAG 知识库</h3>
        <div class="kv"><span>分块大小</span><code>{{ config.rag?.chunk_size }}</code></div>
        <div class="kv"><span>检索数量</span><code>{{ config.rag?.search_k }}</code></div>
        <div class="kv"><span>批处理</span><code>{{ config.rag?.batch_size }}</code></div>
        <div class="kv"><span>数据库路径</span><code style="font-size:.75rem">{{ config.rag?.persist_dir }}</code></div>
      </div>
      <div class="card">
        <h3 class="card-title">MCP 服务</h3>
        <div class="kv"><span>配置文件</span><code style="font-size:.75rem">{{ config.mcp?.config_path }}</code></div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.kv {
  display: flex; align-items: center; justify-content: space-between;
  padding: 8px 0; border-bottom: 1px solid var(--c-border-light);
  font-size: .875rem;
}
.kv:last-child { border-bottom: none; }
.kv span { color: var(--c-text-secondary); }
.kv code {
  font-size: .8rem; background: var(--c-bg); padding: 2px 8px;
  border-radius: 4px; color: var(--c-primary); font-family: var(--font-mono);
}

/* 模型配置编辑器 */
.model-grid { display: flex; flex-direction: column; gap: var(--s-3); }
.model-row {
  display: flex; align-items: center; justify-content: space-between;
  padding: var(--s-3); background: var(--c-bg); border-radius: 8px;
  gap: var(--s-3); flex-wrap: wrap;
}
.model-info { display: flex; align-items: center; gap: var(--s-2); min-width: 200px; }
.model-icon { font-size: 1.3rem; }
.model-label { font-weight: 600; font-size: .9rem; }
.model-desc { font-size: .75rem; color: var(--c-text-muted); }
.model-controls { display: flex; align-items: center; gap: var(--s-3); flex-wrap: wrap; }
.model-select { min-width: 160px; font-size: .82rem; }
.temp-control { display: flex; align-items: center; gap: var(--s-1); }
.temp-label { font-size: .75rem; color: var(--c-text-muted); white-space: nowrap; }
.temp-slider { width: 80px; accent-color: var(--c-primary); }
.temp-value {
  font-size: .8rem; font-weight: 600; color: var(--c-primary);
  min-width: 28px; text-align: center;
}
</style>
