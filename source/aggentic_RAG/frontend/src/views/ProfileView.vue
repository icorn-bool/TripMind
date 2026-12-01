<script setup>
import { ref, onMounted } from "vue";
import { useProfile } from "../composables/useProfile.js";
import { useAuth } from "../composables/useAuth.js";
import { useRouter } from "vue-router";
import EmptyState from "../components/EmptyState.vue";

const { isLoggedIn } = useAuth();
const { profile, fetchProfile, updateProfile, buildHint } = useProfile();
const router = useRouter();

const loading = ref(true);
const editing = ref(false);
const saving = ref(false);

// 编辑表单
const form = ref({
  common_departure_city: "",
  preferred_transport: "",
  preferred_hotel_level: "",
  preferred_attraction_types: "",
  travel_style_tags: "",
  budget_min: 0,
  budget_max: 0,
});

const transportOptions = ["不限", "高铁", "自驾", "飞机"];
const hotelOptions = ["不限", "经济型", "舒适型", "豪华型"];

onMounted(async () => {
  if (!isLoggedIn.value) {
    router.push("/login");
    return;
  }
  await fetchProfile();
  syncForm();
  loading.value = false;
});

function syncForm() {
  const p = profile.value || {};
  form.value = {
    common_departure_city: p.common_departure_city || "",
    preferred_transport: p.preferred_transport || "",
    preferred_hotel_level: p.preferred_hotel_level || "",
    preferred_attraction_types: Array.isArray(p.preferred_attraction_types)
      ? p.preferred_attraction_types.join("、") : "",
    travel_style_tags: Array.isArray(p.travel_style_tags)
      ? p.travel_style_tags.join("、") : "",
    budget_min: p.budget_range?.min || 0,
    budget_max: p.budget_range?.max || 0,
  };
}

function startEdit() {
  syncForm();
  editing.value = true;
}

function cancelEdit() {
  editing.value = false;
}

async function saveProfile() {
  saving.value = true;
  try {
    const updates = {
      common_departure_city: form.value.common_departure_city,
      preferred_transport: form.value.preferred_transport,
      preferred_hotel_level: form.value.preferred_hotel_level,
      preferred_attraction_types: form.value.preferred_attraction_types
        ? form.value.preferred_attraction_types.split(/[、,，]/).map(s => s.trim()).filter(Boolean) : [],
      travel_style_tags: form.value.travel_style_tags
        ? form.value.travel_style_tags.split(/[、,，]/).map(s => s.trim()).filter(Boolean) : [],
      budget_range: {
        min: Number(form.value.budget_min) || 0,
        max: Number(form.value.budget_max) || 0,
      },
    };
    await updateProfile(updates);
    await fetchProfile();
    editing.value = false;
  } finally {
    saving.value = false;
  }
}

function displayList(val) {
  if (Array.isArray(val)) return val.join("、") || "未设置";
  return val || "未设置";
}

function displayBudget(br) {
  if (!br || (!br.min && !br.max)) return "未设置";
  return `${br.min || 0} - ${br.max || 0} 元`;
}

const hint = ref("");
onMounted(async () => {
  setTimeout(() => { hint.value = buildHint(); }, 500);
});
</script>

<template>
  <div class="page">
    <h2 style="font-size:1.3rem;font-weight:700;margin-bottom:var(--s-2)">我的旅行画像</h2>
    <p class="text-muted text-sm mb-3">系统会自动从您的旅行方案中学习偏好，您也可以手动编辑</p>

    <div v-if="loading" class="text-center text-muted" style="padding:var(--s-12) 0">加载中…</div>
    <EmptyState v-else-if="!isLoggedIn" icon="🔒" title="请先登录" description="登录后可查看和编辑您的旅行画像" />

    <template v-else>
      <!-- 只读展示 -->
      <div v-if="!editing" class="card mb-2">
        <div class="profile-grid">
          <div class="profile-item">
            <span class="profile-icon">🏠</span>
            <span class="profile-label">常住城市</span>
            <span class="profile-value">{{ profile?.common_departure_city || '未设置' }}</span>
          </div>
          <div class="profile-item">
            <span class="profile-icon">🚄</span>
            <span class="profile-label">偏好交通</span>
            <span class="profile-value">{{ profile?.preferred_transport || '未设置' }}</span>
          </div>
          <div class="profile-item">
            <span class="profile-icon">🏨</span>
            <span class="profile-label">住宿标准</span>
            <span class="profile-value">{{ profile?.preferred_hotel_level || '未设置' }}</span>
          </div>
          <div class="profile-item">
            <span class="profile-icon">🎯</span>
            <span class="profile-label">偏好景点</span>
            <span class="profile-value">{{ displayList(profile?.preferred_attraction_types) }}</span>
          </div>
          <div class="profile-item">
            <span class="profile-icon">🏷️</span>
            <span class="profile-label">旅行风格</span>
            <span class="profile-value">{{ displayList(profile?.travel_style_tags) }}</span>
          </div>
          <div class="profile-item">
            <span class="profile-icon">💰</span>
            <span class="profile-label">预算范围</span>
            <span class="profile-value">{{ displayBudget(profile?.budget_range) }}</span>
          </div>
        </div>
        <div v-if="profile?.profile_summary" class="profile-summary">
          <span class="profile-icon">📝</span>
          <span>{{ profile.profile_summary }}</span>
        </div>
        <button class="btn btn-primary mt-3" @click="startEdit">编辑偏好</button>
      </div>

      <!-- 编辑表单 -->
      <div v-else class="card mb-2">
        <h3 class="card-title mb-3">编辑旅行偏好</h3>
        <div class="edit-grid">
          <label class="edit-field">
            <span>常住城市</span>
            <input v-model="form.common_departure_city" class="input" placeholder="如：上海" />
          </label>
          <label class="edit-field">
            <span>偏好交通</span>
            <select v-model="form.preferred_transport" class="input">
              <option v-for="o in transportOptions" :key="o" :value="o">{{ o }}</option>
            </select>
          </label>
          <label class="edit-field">
            <span>住宿标准</span>
            <select v-model="form.preferred_hotel_level" class="input">
              <option v-for="o in hotelOptions" :key="o" :value="o">{{ o }}</option>
            </select>
          </label>
          <label class="edit-field">
            <span>偏好景点类型</span>
            <input v-model="form.preferred_attraction_types" class="input" placeholder="自然风光、历史文化（顿号分隔）" />
          </label>
          <label class="edit-field">
            <span>旅行风格</span>
            <input v-model="form.travel_style_tags" class="input" placeholder="深度游、美食（顿号分隔）" />
          </label>
          <div class="edit-field edit-budget">
            <span>预算范围（元）</span>
            <div class="budget-row">
              <input v-model.number="form.budget_min" type="number" class="input" placeholder="最低" min="0" />
              <span class="budget-sep">—</span>
              <input v-model.number="form.budget_max" type="number" class="input" placeholder="最高" min="0" />
            </div>
          </div>
        </div>
        <div class="edit-actions mt-3">
          <button class="btn btn-primary" @click="saveProfile" :disabled="saving">
            {{ saving ? '保存中…' : '保存' }}
          </button>
          <button class="btn btn-secondary" @click="cancelEdit" :disabled="saving">取消</button>
        </div>
      </div>

      <!-- 提示 -->
      <div v-if="hint && !editing" class="hint-bar">
        {{ hint }}
      </div>
    </template>
  </div>
</template>

<style scoped>
.profile-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: var(--s-3);
}
.profile-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.profile-icon { font-size: 1.1rem; }
.profile-label { font-size: .8rem; color: var(--c-text-muted); }
.profile-value { font-size: .9rem; font-weight: 500; }
.profile-summary {
  margin-top: var(--s-3);
  padding-top: var(--s-3);
  border-top: 1px solid var(--c-border-light);
  display: flex;
  align-items: flex-start;
  gap: var(--s-2);
  font-size: .85rem;
  color: var(--c-text-secondary);
}
.edit-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: var(--s-3);
}
.edit-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: .85rem;
  color: var(--c-text-secondary);
}
.budget-row {
  display: flex;
  align-items: center;
  gap: var(--s-2);
}
.budget-sep { color: var(--c-text-muted); }
.edit-actions {
  display: flex;
  gap: var(--s-2);
}
.hint-bar {
  margin-top: var(--s-2);
  padding: var(--s-2) var(--s-3);
  background: #e6f7ff;
  border: 1px solid #91d5ff;
  border-radius: 6px;
  font-size: .82rem;
  color: #0050b3;
}
</style>
