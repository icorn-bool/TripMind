<script setup>
import { ref, watch, onMounted, computed } from "vue";
import { useRoute, useRouter } from "vue-router";
import { marked } from "marked";
import { sanitize } from "../utils/sanitize.js";
import api from "../services/api.js";
import { useSSE } from "../composables/useSSE.js";
import { useProfile } from "../composables/useProfile.js";
import { useAuth } from "../composables/useAuth.js";
import { useToast } from "../composables/useToast.js";
import QueryInput from "../components/QueryInput.vue";
import StatusTimeline from "../components/StatusTimeline.vue";
import PlanMeta from "../components/PlanMeta.vue";
import PlanDayCards from "../components/PlanDayCards.vue";
import PlanVersions from "../components/PlanVersions.vue";
import MultiPlanView from "../components/MultiPlanView.vue";
import EmptyState from "../components/EmptyState.vue";
import PlanFeedback from "../components/PlanFeedback.vue";
import TravelMap from "../components/TravelMap.vue";

marked.setOptions({ breaks: true, gfm: true });

const route = useRoute();
const router = useRouter();
const { isLoggedIn } = useAuth();
const { profile, buildHint, fetchProfile, updateProfile } = useProfile();
const toast = useToast();

const loading = ref(false);
const apiError = ref("");
const currentSessionId = ref(null);
const sessionTitle = ref("");
const historyMessages = ref([]);
const initialValues = ref({});
const profileHint = ref("");
const modifyMsg = ref("");
const modifyBaseContext = ref(null); // {label, planRaw} — 基于某版本修改
const modLoading = ref(false);
const multiLoading = ref(false);
const multiPlanRef = ref(null);
const showMultiPlan = ref(false);
const pendingAction = ref(null); // null | 'plan' | 'modify'

// ========== 用户画像 & 工具开关 ==========
const useProfilePrefs = ref(true); // 是否加载历史偏好
const useKnowledgeBase = ref(true); // 是否使用知识库 RAG
const showProfileEditor = ref(false);
const editTransport = ref("");
const editHotel = ref("");
const editCity = ref("");
const editStyles = ref("");

// ========== 版本管理 ==========
const planVersions = ref([]); // [{label, planRaw, planMeta, timestamp}]
const activeVersion = ref(0);

// 地图状态
const mapPoints = ref([]); // [{name, longitude, latitude, type, day, order}]
const mapActiveDay = ref(null);
const mapLoading = ref(false);

// 前端 AMap Geocoder 单例（独立于地图组件）
let _geocoder = null;
let _amapLoaded = false;
async function getGeocoder() {
  if (_geocoder) return _geocoder;
  const key = import.meta.env.VITE_AMAP_KEY;
  if (!key) return null;

  if (!_amapLoaded && !window.AMap) {
    // JSAPI 2.0 需要安全密钥配置
    const securityKey = import.meta.env.VITE_AMAP_SECURITY_KEY;
    if (securityKey) {
      window._AMapSecurityConfig = { securityJsCode: securityKey };
    }
    await new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = `https://webapi.amap.com/maps?v=2.0&key=${key}&plugin=AMap.Geocoder`;
      s.onload = resolve;
      s.onerror = reject;
      document.head.appendChild(s);
    });
    _amapLoaded = true;
  }

  // 等待 Geocoder 插件可用（最多 3 秒）
  for (let i = 0; i < 30; i++) {
    if (window.AMap?.Geocoder) break;
    await new Promise(r => setTimeout(r, 100));
  }

  if (window.AMap?.Geocoder) {
    _geocoder = new window.AMap.Geocoder({ city: "全国" });
    return _geocoder;
  }
  console.warn("[Map] AMap.Geocoder 插件未加载");
  return null;
}

// 从方案 Markdown 提取景点名称，前端直接地理编码
async function enrichPlanWithGeo(planRaw) {
  if (!planRaw) { mapLoading.value = false; return; }

  mapLoading.value = true;
  try {
    // 提取 ## 第N天 后面的景点/餐厅名称
    const dayBlocks = planRaw.split(/(?=##\s*第\d+天)/);
    const places = [];
    const seenNames = new Set();

    dayBlocks.forEach((block) => {
      const dayMatch = block.match(/##\s*第(\d+)天/);
      const day = dayMatch ? parseInt(dayMatch[1]) : null;
      if (!day) return;

      const boldMatches = block.matchAll(/\*\*([^*]+)\*\*/g);
      let order = 0;
      for (const m of boldMatches) {
        let name = m[1].trim();
        // 清理：去掉括号内容、价格、时间等
        name = name.replace(/[（(][^)）]*[)）]/g, "").trim();
        name = name.replace(/\d+[\s]*元/g, "").trim();

        // 必须是 2-12 个中文字符（排除英文长句、数字串等）
        if (!/^[一-龥&·\s]{2,12}$/.test(name)) continue;

        // 排除非地名的高频词
        const skipWords = [
          "上午", "下午", "晚上", "中午", "早上", "傍晚", "夜间",
          "推荐", "安排", "建议", "行程", "方案", "预算", "合计", "费用",
          "特别", "注意", "提示", "交通", "住宿", "美食", "餐饮",
          "本帮菜", "各类", "疯狂", "肠胃", "保护", "边逛", "最后",
          "景点", "购物", "自由活动", "返程", "出发", "精简", "应急",
          "行李", "随身", "携带", "准备", "下载", "提前", "预约",
          "购买", "门票", "入园", "排队", "避坑", "攻略", "小贴士",
          "必看", "必玩", "必吃", "费用", "开销", "省钱",
          "小孩", "出行", "选项", "儿童", "亲子", "老人",
          "带小", "适合", "需要", "可以", "比较", "非常",
          "全天", "体力", "分配", "安全", "看护", "适当",
        ];
        if (skipWords.some(w => name.includes(w))) continue;
        if (/^\d/.test(name)) continue; // 排除数字开头
        if (/[早午晚餐逛游买吃喝玩乐购]$/.test(name)) continue; // 排除动作后缀
        if (seenNames.has(name)) continue;
        seenNames.add(name);
        places.push({ name, day, order: order++ });
      }
    });

    // 兜底：如果没提取到景点，至少把目的地城市标上
    if (places.length === 0) {
      const dest = planMeta.value?.destination || planMeta.value?.meta?.destination;
      if (dest) {
        places.push({ name: dest, day: null, order: 0 });
      }
    }

    console.log("[Map] 提取到", places.length, "个地点:", places.map(p => p.name));

    if (places.length === 0) {
      mapPoints.value = [];
      return;
    }

    // 前端 AMap Geocoder 直接编码
    const city = planMeta.value?.destination || planMeta.value?.meta?.destination || "";
    const geocoder = await getGeocoder();

    if (!geocoder) {
      console.warn("[Map] AMap Geocoder 不可用，跳过地图");
      mapPoints.value = [];
      return;
    }

    const results = await new Promise((resolve) => {
      const out = [];
      let done = 0;
      if (places.length === 0) { resolve([]); return; }
      places.forEach((place) => {
        geocoder.getLocation(city + " " + place.name, (status, result) => {
          if (status === "complete" && result.geocodes?.length > 0) {
            const loc = result.geocodes[0].location;
            out.push({ name: place.name, longitude: loc.lng, latitude: loc.lat, day: place.day, order: place.order });
          }
          done++;
          if (done === places.length) resolve(out);
        });
      });
      setTimeout(() => resolve(out), 8000);
    });

    console.log("[Map] 前端地理编码结果:", results.length, "个有效点");
    mapPoints.value = results;
  } catch (e) {
    console.error("[Map] 地理编码失败:", e);
    mapPoints.value = [];
  } finally {
    mapLoading.value = false;
  }
}

const travelPlanRaw = computed(() => planVersions.value[activeVersion.value]?.planRaw || "");
const planMeta = computed(() => planVersions.value[activeVersion.value]?.planMeta || null);
const travelPlanHtml = computed(() => {
  const raw = travelPlanRaw.value;
  return raw ? sanitize(marked.parse(raw)) : "";
});

// 方案变化时自动地理编码
watch(travelPlanRaw, (raw) => {
  if (raw && raw.length > 100) {
    enrichPlanWithGeo(raw);
  } else {
    mapPoints.value = [];
    mapLoading.value = false;
  }
}, { immediate: true });

const { events, isRunning, error: sseError, result, streamBuffer, clarification, submitClarification, start: startSSE } = useSSE();

// 流式预览 — debounce marked.parse (每 200ms 最多一次)
const streamingHtml = ref("");
let _streamTimer = null;

// 流式预览 HTML（throttled）
watch(streamBuffer, (buf) => {
  if (_streamTimer) return;
  _streamTimer = setTimeout(() => {
    _streamTimer = null;
    streamingHtml.value = buf ? sanitize(marked.parse(buf)) : "";
  }, 200);
}, { immediate: true });

// 当流式完成，清空预览 HTML
watch(isRunning, (running) => {
  if (!running) {
    streamingHtml.value = "";
  }
});

// 澄清交互
const clarificationAnswer = ref("");
async function onClarifySubmit() {
  if (!clarificationAnswer.value.trim()) return;
  const answer = clarificationAnswer.value.trim();
  clarificationAnswer.value = "";
  loading.value = true;
  try {
    await submitClarification(answer);
  } catch (e) {
    apiError.value = e.response?.data?.detail || e.message || "提交失败";
    loading.value = false;
  }
}

// 当前有效会话 ID
const effectiveSessionId = computed(() => {
  if (currentSessionId.value) return currentSessionId.value;
  const q = route.query.session;
  if (q == null || q === "") return null;
  const n = Number(q);
  return Number.isFinite(n) && n > 0 ? n : null;
});

const canModify = computed(
  () => isLoggedIn.value && !!effectiveSessionId.value && !!travelPlanRaw.value
);

onMounted(async () => {
  if (isLoggedIn.value) {
    await fetchProfile();
    if (useProfilePrefs.value) {
      profileHint.value = buildHint();
    }
    syncEditorFromProfile();
  }
});

function syncEditorFromProfile() {
  const p = profile.value;
  if (!p) return;
  editTransport.value = p.preferred_transport || "";
  editHotel.value = p.preferred_hotel_level || "";
  editCity.value = p.common_departure_city || "";
  const tags = p.travel_style_tags || [];
  editStyles.value = tags.join("、");
}

async function saveProfile() {
  try {
    const styles = editStyles.value
      .split(/[,，、\s]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    await updateProfile({
      preferred_transport: editTransport.value,
      preferred_hotel_level: editHotel.value,
      common_departure_city: editCity.value,
      travel_style_tags: styles,
    });
    await fetchProfile();
    profileHint.value = useProfilePrefs.value ? buildHint() : "";
    showProfileEditor.value = false;
    toast.success("偏好已保存");
  } catch {
    toast.error("保存失败");
  }
}

watch(isLoggedIn, async (logged) => {
  if (logged && route.query.session) {
    await fetchProfile();
    profileHint.value = buildHint();
    await loadSession(Number(route.query.session));
  }
});

watch(
  () => route.query.session,
  async (sid) => {
    if (sid != null && sid !== "") {
      await loadSession(Number(sid));
    }
  },
  { immediate: true }
);

function parseMetaField(meta) {
  if (!meta) return {};
  if (typeof meta === "string") {
    try { return JSON.parse(meta || "{}"); } catch { return {}; }
  }
  return meta;
}

function metaToFormValues(meta) {
  return {
    origin: meta.origin || "",
    destination: meta.destination || "",
    startDate: meta.travel_date || "",
    endDate: meta.end_date || "",
    budget: meta.budget ?? null,
    notes: "",
  };
}

function parseUserMeta(lastMsg) {
  if (!lastMsg) return {};
  const meta = parseMetaField(lastMsg.meta);
  const content = lastMsg.content || "";
  const m = content.match(/从(\S+?)到(\S+?)(?:旅游|玩|规划)/);
  let origin = meta.origin || "";
  let destination = meta.destination || "";
  if (m) { origin = origin || m[1]; destination = destination || m[2]; }
  return {
    origin, destination,
    startDate: meta.travel_date || "",
    endDate: meta.end_date || "",
    budget: meta.budget ?? null,
    notes: meta.preferences?.[0] || "",
  };
}

async function loadSession(sid) {
  if (!sid || !Number.isFinite(sid)) return;
  currentSessionId.value = sid;

  if (!isLoggedIn.value) {
    toast.error("请先登录后查看历史会话");
    router.push({ path: "/login", query: { redirect: route.fullPath } });
    return;
  }

  try {
    const { data } = await api.get(`/api/sessions/${sid}`);
    currentSessionId.value = data.id;
    sessionTitle.value = data.title || "未命名规划";
    historyMessages.value = Array.isArray(data.messages) ? data.messages : [];

    const lastAssistant = [...historyMessages.value].reverse().find((m) => m.role === "assistant");
    const lastUser = [...historyMessages.value].reverse().find((m) => m.role === "user");

    const meta = parseMetaField(lastAssistant?.meta) || parseMetaField(lastUser?.meta) || {};
    initialValues.value = { ...metaToFormValues(meta), ...parseUserMeta(lastUser) };
    if (meta.destination && !initialValues.value.destination) initialValues.value.destination = meta.destination;
    if (meta.origin && !initialValues.value.origin) initialValues.value.origin = meta.origin;

    // 加载历史会话时重置版本列表
    if (lastAssistant?.content) {
      planVersions.value = [{
        label: "v1",
        planRaw: lastAssistant.content,
        planMeta: Object.keys(meta).length ? meta : null,
        timestamp: null,
      }];
      activeVersion.value = 0;
    } else {
      planVersions.value = [];
      activeVersion.value = 0;
    }
  } catch (e) {
    const msg = e.response?.data?.detail || "加载会话失败";
    toast.error(msg);
    if (e.response?.status === 401) {
      router.push({ path: "/login", query: { redirect: route.fullPath } });
    } else if (e.response?.status === 404) {
      currentSessionId.value = null;
      router.replace({ path: "/" });
    }
  }
}

function startNew() {
  currentSessionId.value = null;
  sessionTitle.value = "";
  historyMessages.value = [];
  initialValues.value = {};
  planVersions.value = [];
  activeVersion.value = 0;
  showMultiPlan.value = false;
  modifyBaseContext.value = null;
  router.replace({ path: "/" });
}

function applyPlanResult(val) {
  if (!val) return;
  const plan = val.travel_plan || "";
  const meta = val.meta || null;

  // 追加新版本（不覆盖旧版）
  planVersions.value.push({
    label: `v${planVersions.value.length + 1}`,
    planRaw: plan,
    planMeta: meta,
    timestamp: new Date(),
  });
  activeVersion.value = planVersions.value.length - 1;

  if (val.session_id) {
    currentSessionId.value = val.session_id;
    router.replace({ query: { session: String(val.session_id) } });
  }
}

function onVersionSwitch(idx) {
  activeVersion.value = idx;
  modifyBaseContext.value = null;
}

function onVersionModify(idx) {
  const v = planVersions.value[idx];
  if (!v) return;
  modifyBaseContext.value = { label: v.label, planRaw: v.planRaw };
  activeVersion.value = planVersions.value.length - 1; // 切到最新版
  // 聚焦到修改输入框
  setTimeout(() => {
    document.querySelector(".modify-input")?.focus();
  }, 100);
}

watch(result, async (val) => {
  if (!val) return;
  applyPlanResult(val);

  if (val.session_id) {
    try {
      const { data } = await api.get(`/api/sessions/${val.session_id}`);
      if (Array.isArray(data.messages)) historyMessages.value = data.messages;
      if (data.title) sessionTitle.value = data.title;
    } catch { /* 静默失败 */ }
  }

  loading.value = false;
  modLoading.value = false;
  const action = pendingAction.value;
  pendingAction.value = null;
  modifyBaseContext.value = null;
  if (action === "modify") {
    modifyMsg.value = "";
    toast.success("方案已修改");
  } else {
    toast.success("方案生成完成");
  }
});

watch(sseError, (val) => {
  if (val) {
    apiError.value = val;
    loading.value = false;
    modLoading.value = false;
    pendingAction.value = null;
    toast.error(val);
  }
});

async function onFormSubmit(formData) {
  if (!isLoggedIn.value) {
    toast.error("请先登录，规划结果才会保存到「我的规划」");
    router.push({ path: "/login", query: { redirect: route.fullPath } });
    return;
  }

  loading.value = true;
  apiError.value = "";
  pendingAction.value = "plan";
  modifyBaseContext.value = null;

  // 新规划时清空版本列表
  planVersions.value = [];
  activeVersion.value = 0;

  let queryOverride = "";
  if (currentSessionId.value && formData.notes && !formData.destination && !formData.budget && !formData.startDate) {
    queryOverride = formData.notes;
  }

  const builtQuery =
    [
      formData.origin && formData.destination ? `从${formData.origin}到${formData.destination}旅游` : "",
      formData.destination && !formData.origin ? `去${formData.destination}旅游` : "",
      queryOverride,
      formData.notes && !queryOverride ? formData.notes : "",
    ].filter(Boolean).join("，") || queryOverride || formData.notes || "";

  if (!builtQuery.trim()) {
    apiError.value = "请填写目的地或修改说明";
    loading.value = false;
    pendingAction.value = null;
    return;
  }

  const body = {
    query: builtQuery,
    origin: formData.origin || null,
    destination: formData.destination || null,
    start_date: formData.startDate || null,
    end_date: formData.endDate || null,
    budget: formData.budget || null,
    notes: formData.notes || null,
    session_id: effectiveSessionId.value || null,
    skip_profile: !useProfilePrefs.value,
    skip_rag: !useKnowledgeBase.value,
    history: historyMessages.value.length > 0
      ? historyMessages.value.map((m) => ({ role: m.role, content: m.content }))
      : null,
  };

  try {
    const { data } = await api.post("/api/plan/stream", body);
    if (data.session_id) currentSessionId.value = data.session_id;
    startSSE(data.task_id);
  } catch (e) {
    apiError.value = e.response?.data?.detail || e.message || "请求失败";
    loading.value = false;
    pendingAction.value = null;
    toast.error(apiError.value);
  }
}

async function runModifyStream(message, modifyTarget = "") {
  if (!isLoggedIn.value) {
    toast.error("请先登录后再修改方案");
    router.push({ path: "/login", query: { redirect: route.fullPath } });
    return;
  }

  const sid = effectiveSessionId.value;
  if (!sid) {
    toast.error("当前没有可修改的会话，请先生成方案或从「我的规划」打开历史记录");
    return;
  }
  if (!message?.trim()) {
    toast.error("请输入修改意见");
    return;
  }
  if (!travelPlanRaw.value) {
    toast.error("请先生成或加载旅行方案");
    return;
  }

  modLoading.value = true;
  pendingAction.value = "modify";
  apiError.value = "";
  toast.info("正在提交修改，请稍候…");

  const body = { message: message.trim(), modify_target: modifyTarget };

  try {
    const { data } = await api.post(`/api/plan/modify/stream?session_id=${sid}`, body);
    if (data.session_id) currentSessionId.value = data.session_id;
    startSSE(data.task_id);
  } catch (streamErr) {
    try {
      const { data } = await api.post(`/api/plan/modify?session_id=${sid}`, body);
      if (data.success && data.travel_plan) {
        applyPlanResult({ travel_plan: data.travel_plan, session_id: data.session_id || sid });
        modifyMsg.value = "";
        modifyBaseContext.value = null;
        toast.success("方案已修改");
      } else {
        throw new Error("修改未返回有效方案");
      }
    } catch (syncErr) {
      const detail = syncErr.response?.data?.detail || streamErr.response?.data?.detail || syncErr.message || "修改失败";
      toast.error(detail);
      apiError.value = detail;
    } finally {
      modLoading.value = false;
      pendingAction.value = null;
    }
  }
}

async function onModify() {
  const msg = modifyMsg.value.trim();
  if (!msg) {
    toast.error("请输入修改意见");
    return;
  }
  // 如果基于某版本修改，在消息前加上版本上下文
  let fullMsg = msg;
  if (modifyBaseContext.value) {
    fullMsg = `基于${modifyBaseContext.value.label}的方案进行修改：${msg}`;
  }
  await runModifyStream(fullMsg, "");
}

async function onDayModify({ day, message }) {
  await runModifyStream(`第${day}天：${message}`, `day_${day}`);
}

async function onMultiPlan() {
  multiLoading.value = true;
  try {
    await multiPlanRef.value?.generate(
      planMeta.value?.destination || "", null, null, planMeta.value?.budget || null, ""
    );
    showMultiPlan.value = true;
  } finally {
    multiLoading.value = false;
  }
}

const modifyPlaceholder = computed(() => {
  if (modifyBaseContext.value) {
    return `基于 ${modifyBaseContext.value.label} 修改：请描述你的修改意见…`;
  }
  return "全局修改建议，如：预算改为5000…";
});
</script>

<template>
  <div class="page">
    <div v-if="effectiveSessionId" class="session-banner">
      <span>
        📋 继续规划：<strong>{{ sessionTitle }}</strong> ·
        {{ historyMessages.length }} 条记录
      </span>
      <button type="button" class="btn btn-sm" @click="startNew">+ 新建规划</button>
    </div>

    <!-- 用户偏好区域 -->
    <div v-if="isLoggedIn && !effectiveSessionId" class="profile-section">
      <div class="profile-row">
        <label class="profile-toggle">
          <input type="checkbox" v-model="useProfilePrefs" @change="profileHint = useProfilePrefs ? buildHint() : ''" />
          <span>加载历史偏好</span>
        </label>
        <label class="profile-toggle">
          <input type="checkbox" v-model="useKnowledgeBase" />
          <span>使用知识库</span>
        </label>
        <button
          v-if="useProfilePrefs"
          class="btn btn-sm"
          @click="showProfileEditor = !showProfileEditor; if (showProfileEditor) syncEditorFromProfile()"
        >
          {{ showProfileEditor ? '收起' : '编辑偏好' }}
        </button>
      </div>
      <div v-if="useProfilePrefs && profileHint && !showProfileEditor" class="profile-hint">{{ profileHint }}</div>

      <!-- 偏好编辑器 -->
      <div v-if="showProfileEditor && useProfilePrefs" class="profile-editor card mt-2">
        <div class="editor-grid">
          <div class="editor-field">
            <label>常住城市</label>
            <input v-model="editCity" class="input" placeholder="如：上海" />
          </div>
          <div class="editor-field">
            <label>偏好交通</label>
            <select v-model="editTransport" class="input">
              <option value="">不限</option>
              <option value="高铁">高铁</option>
              <option value="自驾">自驾</option>
              <option value="飞机">飞机</option>
            </select>
          </div>
          <div class="editor-field">
            <label>住宿标准</label>
            <select v-model="editHotel" class="input">
              <option value="">不限</option>
              <option value="经济型">经济型</option>
              <option value="舒适型">舒适型</option>
              <option value="豪华型">豪华型</option>
            </select>
          </div>
          <div class="editor-field">
            <label>旅行风格</label>
            <input v-model="editStyles" class="input" placeholder="亲子游、美食、文化（逗号分隔）" />
          </div>
        </div>
        <div class="flex gap-1 mt-2">
          <button class="btn btn-primary btn-sm" @click="saveProfile">保存偏好</button>
          <button class="btn btn-sm" @click="showProfileEditor = false">取消</button>
        </div>
      </div>
    </div>

    <div v-if="!isLoggedIn" class="login-hint">
      <span>未登录：规划结果不会保存。</span>
      <router-link :to="{ path: '/login', query: { redirect: route.fullPath } }">去登录</router-link>
    </div>

    <QueryInput :disabled="loading || isRunning" :initial-values="initialValues" @submit="onFormSubmit" />

    <p v-if="apiError" class="text-error text-sm mt-2">{{ apiError }}</p>
    <StatusTimeline v-if="events.length && (isRunning || !travelPlanRaw)" :events="events" />

    <!-- 澄清交互卡片 -->
    <div v-if="clarification" class="clarification-card card mt-2">
      <div class="clarification-header">
        <span>💬</span>
        <span class="clarification-label">需要补充信息</span>
      </div>
      <p class="clarification-question">{{ clarification.question }}</p>
      <div class="clarification-input-row">
        <input
          v-model="clarificationAnswer"
          class="input"
          placeholder="请输入补充信息..."
          @keyup.enter="onClarifySubmit"
        />
        <button class="btn btn-primary btn-sm" @click="onClarifySubmit" :disabled="!clarificationAnswer.trim()">
          发送
        </button>
      </div>
    </div>

    <!-- 流式输出预览（方案生成过程中实时显示，同时隐藏旧方案） -->
    <div v-if="isRunning && streamBuffer" class="streaming-preview card mt-2">
      <div class="streaming-header">
        <span class="streaming-label">
          🤖 正在生成{{ planVersions.length > 0 ? `第 ${planVersions.length + 1} 版` : '' }}方案…
        </span>
      </div>
      <div class="streaming-content markdown-body" v-html="streamingHtml"></div>
      <span class="streaming-cursor">▊</span>
    </div>

    <EmptyState
      v-if="!travelPlanRaw && !loading && !isRunning && !apiError"
      icon="✈️"
      title="开始规划你的旅程"
      description="填写出发地、目的地和日期，AI 将为你生成完整的旅行方案"
    />

    <!-- 方案展示区域（流式期间旧方案仍可查看） -->
    <template v-if="travelPlanRaw">
      <!-- 版本切换 -->
      <PlanVersions
        :versions="planVersions"
        :active-index="activeVersion"
        @switch="onVersionSwitch"
        @modify="onVersionModify"
      />

      <PlanMeta :meta="planMeta" />
      <PlanDayCards :travel-plan="travelPlanRaw" @modify="onDayModify" />

      <!-- 地图可视化 -->
      <div v-if="mapLoading" class="mt-2 text-muted text-sm" style="padding:var(--s-2) 0">🗺️ 正在加载地图…</div>
      <TravelMap
        v-else-if="mapPoints.length > 0"
        :points="mapPoints"
        :active-day="mapActiveDay"
        @point-click="(pt) => { if (pt.day) mapActiveDay = pt.day; }"
      />

      <!-- 反馈组件 -->
      <PlanFeedback :session-id="effectiveSessionId" />

      <!-- 修改输入栏 -->
      <div class="card mt-2 modify-bar">
        <div class="modify-base-hint" v-if="modifyBaseContext">
          <span>📌 基于 <strong>{{ modifyBaseContext.label }}</strong> 修改</span>
          <button class="btn btn-sm" @click="modifyBaseContext = null">取消</button>
        </div>
        <div class="flex gap-2 items-center flex-wrap">
          <input
            v-model="modifyMsg"
            class="input modify-input"
            style="flex: 1; min-width: 200px"
            :placeholder="modifyPlaceholder"
            :disabled="modLoading || isRunning"
            @keyup.enter="onModify"
          />
          <button
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="!modifyMsg.trim() || modLoading || isRunning || !canModify"
            @click="onModify"
          >
            {{ modLoading || (pendingAction === 'modify' && isRunning) ? "修改中…" : "修改" }}
          </button>
          <button type="button" class="btn btn-sm" :disabled="multiLoading" @click="onMultiPlan">
            方案对比
          </button>
        </div>
        <p v-if="!canModify" class="modify-hint text-sm mt-1">
          <template v-if="!isLoggedIn">登录并生成方案后可使用修改功能。</template>
          <template v-else-if="!effectiveSessionId">请等待方案生成完成，或从「我的规划」打开历史会话。</template>
        </p>
      </div>
    </template>

    <MultiPlanView ref="multiPlanRef" />
  </div>
</template>

<style scoped>
.session-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-4);
  padding: var(--s-3) var(--s-5);
  border-radius: var(--r-md);
  background: var(--c-primary-bg);
  border: 1px solid #bfdbfe;
  font-size: 0.875rem;
  margin-bottom: var(--s-4);
}
.profile-hint {
  padding: var(--s-2) var(--s-4);
  border-radius: var(--r-sm);
  background: var(--c-success-bg);
  border: 1px solid #bbf7d0;
  font-size: 0.85rem;
  color: var(--c-success);
  margin-bottom: var(--s-3);
}
.profile-section {
  margin-bottom: var(--s-3);
}
.profile-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-3);
  padding: var(--s-2) var(--s-4);
  background: var(--c-bg);
  border-radius: var(--r-sm);
}
.profile-toggle {
  display: flex;
  align-items: center;
  gap: var(--s-2);
  font-size: 0.85rem;
  cursor: pointer;
  user-select: none;
}
.profile-toggle input[type="checkbox"] {
  accent-color: var(--c-primary);
  width: 16px;
  height: 16px;
}
.profile-editor {
  padding: var(--s-4) var(--s-5);
}
.editor-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--s-3);
}
@media (max-width: 640px) {
  .editor-grid { grid-template-columns: 1fr; }
}
.editor-field label {
  display: block;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--c-text-secondary);
  margin-bottom: var(--s-1);
}
.login-hint {
  padding: var(--s-2) var(--s-4);
  margin-bottom: var(--s-3);
  font-size: 0.85rem;
  color: var(--c-text-secondary);
  background: #fff7ed;
  border: 1px solid #fed7aa;
  border-radius: var(--r-sm);
}
.login-hint a {
  margin-left: 0.5rem;
  color: var(--c-primary);
}
.modify-hint {
  color: var(--c-text-secondary);
}
.modify-bar {
  padding: var(--s-3) var(--s-5);
}
.modify-base-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-2);
  padding: var(--s-2) var(--s-3);
  margin-bottom: var(--s-2);
  background: var(--c-warning-bg);
  border-radius: var(--r-sm);
  font-size: 0.85rem;
  color: var(--c-warning);
}

/* 流式预览 */
.streaming-preview {
  position: relative;
  padding: var(--s-4) var(--s-5);
  border-left: 3px solid var(--c-primary);
  background: var(--c-primary-bg);
  animation: fadeIn 0.3s ease;
}
.streaming-header {
  margin-bottom: var(--s-2);
}
.streaming-label {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--c-primary);
}
.streaming-content {
  font-size: 0.9rem;
  line-height: 1.7;
  max-height: 60vh;
  overflow-y: auto;
}
.streaming-cursor {
  display: inline-block;
  color: var(--c-primary);
  font-weight: bold;
  animation: stream-blink 0.7s step-end infinite;
}
@keyframes stream-blink {
  0%, 100% { opacity: 1; }
  50% { opacity: 0; }
}
/* 澄清交互卡片 */
.clarification-card {
  padding: var(--s-4) var(--s-5);
  border-left: 3px solid var(--c-warning, #f0ad4e);
  background: #fffbe6;
  animation: fadeIn 0.3s ease;
}
.clarification-header {
  display: flex;
  align-items: center;
  gap: var(--s-2);
  margin-bottom: var(--s-2);
}
.clarification-label {
  font-weight: 600;
  font-size: 0.9rem;
  color: var(--c-text);
}
.clarification-question {
  font-size: 0.9rem;
  line-height: 1.6;
  margin-bottom: var(--s-3);
  color: var(--c-text-secondary);
}
.clarification-input-row {
  display: flex;
  gap: var(--s-2);
}
.clarification-input-row .input {
  flex: 1;
}
</style>
