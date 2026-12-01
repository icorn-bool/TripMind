<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { marked } from "marked";
import api from "../services/api.js";
import { useAuth } from "../composables/useAuth.js";
import { sanitize } from "../utils/sanitize.js";
import TravelMap from "../components/TravelMap.vue";

const { token, isLoggedIn } = useAuth();
const route = useRoute(), router = useRouter();
function localDate(offset) {
  const date = new Date(); date.setDate(date.getDate() + offset);
  return `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,"0")}-${String(date.getDate()).padStart(2,"0")}`;
}
const form = ref({ destination:"杭州", origin:"", start_date:localDate(1), end_date:localDate(2), travelers:1, budget:2000,
  preferences:"历史文化，自然风光", transport:"walking", needs_lodging:true, indoor_only:false, activities_per_day:2, daily_start:"09:00", daily_end:"18:00" });
const workflow = ref("v2"), busy = ref(false), editing = ref(false), error = ref("");
const plan = ref(null), saved = ref([]), versions = ref([]), currentVersion = ref(1), selectedVersion = ref(1);
const progress = ref([]), legacy = ref(""), pendingJob = ref(""), cursor = ref(0);
const editMode = ref("natural"), editMessage = ref("第二天下午改成室内博物馆，其他天不变，预算不要增加");
const targetId = ref(""), keyword = ref("博物馆"), indoors = ref(true);
let controller = null;
const nodeNames = { coordinator:"确认需求", attraction:"筛选景点", weather:"分析天气", collector:"汇总来源", route:"查询路线", budget:"分析费用", planner:"安排日程", validator:"校验规则" };
const money = (value) => Number(value).toLocaleString("zh-CN", { maximumFractionDigits:2 });
const legacyHtml = computed(() => sanitize(marked.parse(legacy.value || "")));
const allActivities = computed(() => (plan.value?.days || []).flatMap((day, index) => day.activities.map(activity => ({ ...activity, dayIndex:index }))));
const points = computed(() => allActivities.value.map((a,index) => ({name:a.name, longitude:a.longitude, latitude:a.latitude, day:a.dayIndex+1, order:index+1})));
const hasMap = !!import.meta.env.VITE_AMAP_KEY;
const isCurrent = computed(() => plan.value && plan.value.version === currentVersion.value);
function message(exc) {
  const detail = exc.response?.data?.detail;
  return Array.isArray(detail) ? detail.map(x => x.msg).join("；") : detail || exc.message || "请求未完成，请稍后重试";
}
function mapLink(activity) { return `https://uri.amap.com/marker?position=${activity.longitude},${activity.latitude}&name=${encodeURIComponent(activity.name)}`; }
async function refreshSaved() {
  if (!isLoggedIn.value) return;
  const {data} = await api.get("/api/tripmind/plans"); saved.value = data;
}
async function refreshVersions() {
  if (!plan.value) return;
  const {data} = await api.get(`/api/tripmind/plans/${plan.value.plan_id}/versions`);
  versions.value = data; currentVersion.value = data[0]?.version || plan.value.version; selectedVersion.value = plan.value.version;
}
async function openPlan(id) {
  error.value = "";
  try {
    const {data} = await api.get(`/api/tripmind/plans/${id}`);
    plan.value = data; legacy.value = ""; targetId.value = data.days[0]?.activities[0]?.activity_id || "";
    await refreshVersions();
    if (route.query.plan !== id) await router.replace({path:"/tripmind", query:{plan:id}});
  } catch (exc) { error.value = message(exc); }
}
async function acceptPlan(value) {
  plan.value = value; currentVersion.value = value.version; selectedVersion.value = value.version;
  targetId.value = value.days[0]?.activities[0]?.activity_id || "";
  await Promise.all([refreshSaved(), refreshVersions()]);
  await router.replace({path:"/tripmind", query:{plan:value.plan_id}});
}
async function stream(url, legacyMode = false) {
  controller?.abort(); controller = new AbortController();
  const response = await fetch((import.meta.env.VITE_API_BASE || "") + url, {headers:{Authorization:`Bearer ${token.value}`}, signal:controller.signal});
  if (!response.ok) throw new Error("无法连接进度流，请刷新登录状态后重试");
  const reader = response.body.getReader(), decoder = new TextDecoder();
  let buffer = "", finished = false;
  while (!finished) {
    const {done,value} = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, {stream:true});
    let split;
    while ((split = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0,split); buffer = buffer.slice(split+2);
      const id = block.split("\n").find(line => line.startsWith("id: "));
      if (id) cursor.value = Number(id.slice(4));
      const data = block.split("\n").find(line => line.startsWith("data: "));
      if (!data) continue;
      const event = JSON.parse(data.slice(6));
      if (event.type === "progress") {
        progress.value.push({ label:nodeNames[event.node] || event.status || "规划中", status:event.passed === false ? "检测到冲突，正在修复" : event.status === "complete" ? "完成" : "进行中" });
      } else if (event.type === "complete") {
        finished = true; pendingJob.value = "";
        if (legacyMode) legacy.value = event.result?.travel_plan || "";
        else await acceptPlan(event.plan);
      } else if (event.type === "error" || event.type === "clarification") {
        pendingJob.value = ""; throw new Error(event.message || event.error || event.question || "请补充需求后重试");
      }
    }
  }
  await reader.cancel();
  if (!finished) throw new Error("进度连接已中断，可重新连接或从已保存行程中查看结果");
}
async function submit() {
  if (!isLoggedIn.value) { error.value = "请先登录或注册，行程会保存到你的账号"; return; }
  busy.value = true; error.value = ""; progress.value = []; legacy.value = ""; plan.value = null;
  try {
    const request = { ...form.value, travelers:Number(form.value.travelers), budget:String(form.value.budget), activities_per_day:Number(form.value.activities_per_day),
      preferences:form.value.preferences.split(/[，,、]/).map(x=>x.trim()).filter(Boolean) };
    if (workflow.value === "v1") {
      const {data} = await api.post("/api/plan/stream", { destination:request.destination, origin:request.origin, start_date:request.start_date, end_date:request.end_date, budget:Number(request.budget),
        notes:`${request.travelers}人，偏好${request.preferences.join("、")}；价格仅作估算，请明确未核实数据` });
      await stream(`/api/plan/stream/${data.task_id}`, true);
    } else {
      const {data} = await api.post("/api/tripmind/jobs", request);
      pendingJob.value = data.job_id; cursor.value = 0;
      await stream(`/api/tripmind/jobs/${data.job_id}/events`);
    }
  } catch (exc) { if (exc.name !== "AbortError") error.value = message(exc); }
  finally { busy.value = false; }
}
async function reconnect() {
  if (!pendingJob.value) return;
  busy.value = true; error.value = "";
  try { await stream(`/api/tripmind/jobs/${pendingJob.value}/events?after=${cursor.value}`); }
  catch(exc) { error.value = message(exc); }
  finally { busy.value = false; }
}
async function edit() {
  if (!isCurrent.value) { error.value = "请先读取最新版本再修改"; return; }
  editing.value = true; error.value = "";
  try {
    const path = `/api/tripmind/plans/${plan.value.plan_id}`;
    let response;
    if (editMode.value === "natural") response = await api.post(path+"/revise", {expected_version:currentVersion.value, message:editMessage.value});
    else {
      const target = allActivities.value.find(a=>a.activity_id === targetId.value);
      if (!target) throw new Error("请选择需要替换的活动");
      response = await api.post(path+"/modify", {expected_version:currentVersion.value, day_index:target.dayIndex, activity_id:target.activity_id, keyword:keyword.value, indoor_only:indoors.value, keep_budget:true});
    }
    await acceptPlan(response.data);
  } catch(exc) { error.value = message(exc); }
  finally { editing.value = false; }
}
async function previewVersion() {
  error.value = "";
  try { const {data} = await api.get(`/api/tripmind/plans/${plan.value.plan_id}/versions/${selectedVersion.value}`); plan.value = data; }
  catch(exc) { error.value = message(exc); }
}
async function restoreVersion() {
  editing.value = true; error.value = "";
  try {
    const {data} = await api.post(`/api/tripmind/plans/${plan.value.plan_id}/restore`, {expected_version:currentVersion.value, target_version:Number(selectedVersion.value)});
    await acceptPlan(data);
  } catch(exc) { error.value = message(exc); }
  finally { editing.value = false; }
}
function download() {
  const url = URL.createObjectURL(new Blob([JSON.stringify(plan.value,null,2)], {type:"application/json"}));
  const link = document.createElement("a"); link.href = url; link.download = `TripMind-${plan.value.request.destination}-v${plan.value.version}.json`; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
onMounted(async () => {
  try { const {data} = await api.get("/api/tripmind/settings"); workflow.value = data.default_workflow; } catch { /* keep explicit V2 default */ }
  if (isLoggedIn.value) { await refreshSaved().catch(exc=>{error.value=message(exc);}); if(route.query.plan) await openPlan(route.query.plan); }
});
watch(()=>route.query.plan, id => { if(id && isLoggedIn.value && plan.value?.plan_id !== id) openPlan(id); });
watch(isLoggedIn, value => { if(value) refreshSaved().catch(()=>{}); else {saved.value=[];plan.value=null;} });
onBeforeUnmount(()=>controller?.abort());
</script>

<template>
  <main class="tripmind-page">
    <div class="intro"><div><span class="eyebrow">TRIPMIND · 智能旅行规划</span><h1>把想去的地方，安排成可执行的每一天</h1><p>国内单城市 2–7 天 · 景点和路线有来源 · 费用明细可核算 · 修改可回退</p></div><span class="mode-badge">DeepSeek + 高德</span></div>
    <div v-if="!isLoggedIn" class="notice">请先 <router-link to="/login">登录</router-link> 或 <router-link to="/register">注册</router-link>，生成的行程和历史版本会保存在你的账号下。</div>
    <div v-if="error" role="alert" class="error-box">{{ error }} <button v-if="pendingJob && !busy" @click="reconnect">重新连接进度</button></div>
    <div class="workspace">
      <aside>
        <form class="panel request-form" @submit.prevent="submit">
          <h2>这次想怎样出发？</h2>
          <label>规划方式<select v-model="workflow"><option value="v2">TripMind 结构化规划</option><option value="v1">原版文本规划</option></select></label>
          <label>目的地城市<input v-model.trim="form.destination" required maxlength="30" placeholder="如：杭州" /></label>
          <div class="two-cols"><label>开始日期<input v-model="form.start_date" type="date" required /></label><label>结束日期<input v-model="form.end_date" type="date" required /></label></div>
          <div class="two-cols"><label>人数<input v-model="form.travelers" type="number" min="1" max="20" required /></label><label>总预算（元）<input v-model="form.budget" type="number" min="1" max="1000000" step="0.01" required /></label></div>
          <label>兴趣偏好<input v-model="form.preferences" maxlength="200" placeholder="用逗号分隔，如：历史文化，自然风光" /></label>
          <div class="two-cols"><label>交通方式<select v-model="form.transport"><option value="walking">步行为主</option><option value="transit">公共交通</option><option value="driving">驾车 / 网约车</option></select></label><label>每日景点<select v-model="form.activities_per_day"><option :value="1">1 个 · 轻松</option><option :value="2">2 个 · 适中</option><option :value="3">3 个 · 紧凑</option></select></label></div>
          <div class="two-cols"><label>每日开始<input v-model="form.daily_start" type="time" required /></label><label>每日结束<input v-model="form.daily_end" type="time" required /></label></div>
          <label class="check"><input v-model="form.needs_lodging" type="checkbox" />预算中计入住宿</label>
          <label class="check"><input v-model="form.indoor_only" type="checkbox" />只安排室内场馆</label>
          <p class="muted">预算为全体旅行者在目的地的费用估算，不含往返大交通和购物。票价、房价、开放时间需出行前核实。</p>
          <button class="primary" type="submit" :disabled="busy || !isLoggedIn">{{ busy ? '正在整理你的行程…' : '生成旅行计划' }}</button>
        </form>
        <section class="panel saved-list"><h2>已保存行程 <button class="text-btn" @click="refreshSaved">刷新</button></h2><p v-if="!saved.length" class="muted">生成后会出现在这里。</p><button v-for="item in saved" :key="item.plan_id" class="saved-item" :class="{chosen:plan?.plan_id===item.plan_id}" @click="openPlan(item.plan_id)"><strong>{{ item.destination }} <small>v{{ item.version }}</small></strong><span>{{ item.start_date }} → {{ item.end_date }}</span></button></section>
      </aside>
      <section class="results">
        <section v-if="progress.length" class="panel progress-panel" aria-live="polite"><h2>规划进度</h2><ol><li v-for="(step,i) in progress.slice(-12)" :key="i"><span>{{ step.label }}</span><small>{{ step.status }}</small></li></ol></section>
        <section v-if="legacy" class="panel prose" v-html="legacyHtml" />
        <section v-if="!plan && !legacy && !busy" class="panel empty"><span>🧭</span><h2>先说目的地，其余交给规划</h2><p>你会看到每日安排、真实地图路线、费用估算，以及每条信息的来源。时间或预算无法满足时，系统会说明原因。</p></section>
        <template v-if="plan">
          <section class="panel plan-header"><div><span class="eyebrow">{{ plan.request.start_date }} — {{ plan.request.end_date }}</span><h2>{{ plan.request.destination }} · {{ plan.days.length }} 日行程 <small>v{{ plan.version }}</small></h2><p>{{ plan.change_summary }}</p></div><div class="passed">规则校验通过<br/><small>费用仍为估算</small></div></section>
          <section class="panel"><div class="section-title"><h2>版本与导出</h2><button @click="download">下载 JSON</button></div><div class="version-controls"><select aria-label="历史版本" v-model="selectedVersion" @change="previewVersion"><option v-for="version in versions" :key="version.version" :value="version.version">版本 {{ version.version }} · {{ version.change_summary }}</option></select><button :disabled="editing || isCurrent" @click="restoreVersion">恢复所选版本</button><button @click="openPlan(plan.plan_id)">读取最新</button></div><p v-if="!isCurrent" class="notice">正在查看历史快照。恢复会创建新版本，原有历史仍保留；来源数据不会自动刷新。</p></section>
          <section class="panel budget"><div class="section-title"><h2>费用估算 · {{ plan.request.travelers }} 人</h2><strong>¥{{ money(plan.costs.estimated_min) }}–{{ money(plan.costs.estimated_max) }}</strong></div><p class="muted">{{ plan.costs.scope }}。输入预算 ¥{{ money(plan.request.budget) }}。</p><div class="cost-grid"><div v-for="cost in plan.costs.items" :key="cost.category"><span>{{ ({food:'餐饮',lodging:'住宿',local_transport:'市内交通',tickets:'门票'})[cost.category] }}</span><strong>¥{{ money(cost.estimated_min) }}–{{ money(cost.estimated_max) }}</strong><small>{{ cost.assumptions }}</small></div></div><ul class="notes"><li v-for="note in plan.costs.recommendations" :key="note">{{ note }}</li></ul></section>
          <section v-if="hasMap" class="panel"><h2>地点分布</h2><TravelMap :points="points" /></section>
          <section v-for="(day,dayIndex) in plan.days" :key="day.date" class="panel day-card"><div class="section-title"><h2>第 {{ dayIndex+1 }} 天 <small>{{ day.date }}</small></h2><span v-if="day.weather.status==='forecast'" class="weather">{{ day.weather.data.dayweather }} · {{ day.weather.data.nighttemp }}–{{ day.weather.data.daytemp }}℃</span><span v-else class="muted">该日期暂无有效天气预报</span></div>
            <div v-for="(activity,index) in day.activities" :key="activity.activity_id" class="activity"><div v-if="index && day.transfers[index-1]" class="transfer">{{ ({walking:'步行',driving:'驾车',transit:'公共交通'})[day.transfers[index-1].mode] }}约 {{ day.transfers[index-1].duration_minutes }} 分钟 · {{ (day.transfers[index-1].distance_meters/1000).toFixed(1) }} 公里；另留至少 15 分钟缓冲</div><div class="activity-body"><div class="activity-time">{{ activity.start_time.slice(0,5) }}<span>— {{ activity.end_time.slice(0,5) }}</span></div><div><h3>{{ activity.name }} <small>{{ activity.indoor ? '室内参观' : '室外 / 综合景区' }}</small></h3><p>{{ activity.reason }}</p><div class="activity-meta"><span>开放时间与预约未核实</span><a :href="mapLink(activity)" target="_blank" rel="noopener noreferrer">在高德打开 ↗</a></div></div></div></div>
            <details><summary>当日建议与数据说明</summary><ul class="notes"><li v-for="note in day.notes" :key="note">{{ note }}</li></ul></details>
          </section>
          <section class="panel edit-panel"><h2>只调整需要改变的部分</h2><div class="edit-tabs"><button :class="{selected:editMode==='natural'}" @click="editMode='natural'">直接描述修改</button><button :class="{selected:editMode==='target'}" @click="editMode='target'">选择活动替换</button></div><form @submit.prevent="edit"><template v-if="editMode==='natural'"><label>修改要求<textarea v-model="editMessage" required maxlength="1000" rows="3" placeholder="例如：第二天下午换博物馆；或整体改到11月2日；或取消住宿并把预算改为500元" /></label></template><template v-else><label>要替换的活动<select v-model="targetId"><option v-for="activity in allActivities" :key="activity.activity_id" :value="activity.activity_id">第{{ activity.dayIndex+1 }}天 {{ activity.start_time.slice(0,5) }} · {{ activity.name }}</option></select></label><label>替代地点关键词<input v-model="keyword" required maxlength="50" placeholder="例如：博物馆" /></label><label class="check"><input v-model="indoors" type="checkbox" />替代活动必须在室内</label></template><p class="muted">支持替换单个活动，或整体改期、调整预算与住宿。改期保持原天数并重查天气，费用调整保留活动；未满足预算或时间规则时保留原方案。</p><button class="primary" :disabled="editing || !isCurrent">{{ editing ? '正在核对修改…' : '校验并保存新版本' }}</button></form></section>
          <section class="panel sources"><details><summary>查看数据来源（{{ plan.references.length }} 条）</summary><ul><li v-for="source in plan.references" :key="source.source_id"><strong>{{ source.fields.name || source.fields.title || ({weather:'天气预报',route:'地图路线',poi:'地点信息',local_guide:'本地攻略'})[source.source_type] }}</strong><span>{{ source.provider }} · {{ new Date(source.retrieved_at).toLocaleString() }}</span><a v-if="source.source_url" :href="source.source_url" target="_blank" rel="noopener noreferrer">查看来源 ↗</a></li></ul></details></section>
        </template>
      </section>
    </div>
  </main>
</template>

<style scoped>
.tripmind-page{max-width:1280px;margin:0 auto;padding:34px 24px 90px;color:#18333d}.intro{display:flex;align-items:center;justify-content:space-between;gap:20px;margin-bottom:26px}.eyebrow{font-size:12px;font-weight:700;letter-spacing:1.5px;color:#16786f}.intro h1{font-size:28px;line-height:1.4;margin:9px 0}.intro p{color:#62747c;font-size:14px}.mode-badge,.passed{background:#e8f5f0;color:#176c55;border-radius:12px;padding:12px 16px;font-size:13px;white-space:nowrap}.workspace{display:grid;grid-template-columns:330px minmax(0,1fr);gap:24px}aside,.results{display:flex;flex-direction:column;gap:20px}.panel{background:white;border:1px solid #dce7e7;border-radius:16px;padding:24px;box-shadow:0 6px 24px #18333d04}.panel h2{font-size:19px;margin:0 0 16px}.panel h3{font-size:17px;margin:0 0 8px}.panel p{font-size:14px;line-height:1.7;margin:8px 0}.panel small{font-size:12px;font-weight:400;color:#637980}.request-form label,.edit-panel label{display:flex;flex-direction:column;gap:7px;font-size:13px;font-weight:600;margin:14px 0}.panel input,.panel select,.panel textarea{width:100%;box-sizing:border-box;padding:10px 11px;border:1px solid #cfdddd;border-radius:8px;background:#fff;color:#203f48;font:inherit;min-width:0}.panel textarea{resize:vertical}.panel input:focus,.panel select:focus,.panel textarea:focus{outline:2px solid #75bfb5;outline-offset:1px}.two-cols{display:grid;grid-template-columns:1fr 1fr;gap:10px}.request-form .check,.edit-panel .check{flex-direction:row;align-items:center;gap:9px;font-weight:400}.check input{width:16px}.muted{color:#6c7f86;font-size:12px!important;line-height:1.65}.panel button,.error-box button{cursor:pointer;border:1px solid #cadcda;border-radius:8px;padding:9px 13px;background:#fff;color:#275951;font:inherit;font-size:13px}.panel button:disabled{opacity:.5;cursor:default}.panel .primary{width:100%;background:#157a70;color:#fff;border-color:#157a70;padding:12px;font-weight:700;margin-top:10px}.notice{border-radius:10px;background:#eff7f8;padding:14px 16px;font-size:13px;line-height:1.6;margin-bottom:18px}.error-box{border:1px solid #efc6bb;background:#fff1ec;color:#923a26;border-radius:10px;padding:14px 18px;margin-bottom:20px;line-height:1.6}.saved-list h2{display:flex;justify-content:space-between;align-items:center}.panel .text-btn{padding:3px 8px;border:0}.saved-item{display:flex;flex-direction:column;text-align:left;gap:5px;width:100%;margin-top:10px;background:#f7faf9!important}.saved-item.chosen{border-color:#168377}.saved-item span{font-size:12px;color:#6b7b80}.empty{text-align:center;padding:80px 32px;color:#59757c}.empty>span{font-size:48px}.empty h2{margin-top:22px}.empty p{max-width:440px;margin:0 auto}.section-title,.plan-header{display:flex;justify-content:space-between;align-items:center;gap:14px}.section-title h2{margin-bottom:0}.section-title{margin-bottom:16px}.plan-header h2{margin:8px 0;font-size:26px}.plan-header p{max-width:520px}.passed{font-weight:700;text-align:center}.passed small{color:#327a66}.version-controls{display:flex;gap:10px;flex-wrap:wrap}.version-controls select{flex:1;min-width:160px}.cost-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:18px 0}.cost-grid>div{display:flex;flex-direction:column;gap:8px;padding:16px;border-radius:10px;background:#f5f8f7}.cost-grid span{font-size:13px}.cost-grid strong{font-size:20px}.cost-grid small{font-size:11px;line-height:1.6}.notes{padding-left:20px;font-size:13px;color:#64767e;line-height:1.8}.weather{font-size:13px;background:#f0f7fc;padding:6px 10px;border-radius:8px}.activity-body{display:grid;grid-template-columns:95px minmax(0,1fr);gap:16px;padding:19px 0}.activity-time{font-weight:700;color:#287b71;font-size:16px}.activity-time span{display:block;font-size:12px;color:#7a8a90;margin-top:5px}.activity h3 small{display:inline-block;font-size:11px;background:#eef4f3;padding:3px 6px;border-radius:5px;margin-left:6px}.activity-meta{display:flex;flex-wrap:wrap;gap:12px;color:#8b7a58;font-size:12px}.activity-meta a{color:#218477}.transfer{border-left:2px solid #cee6de;padding:8px 14px;font-size:12px;color:#6a7d84;background:#f8fbfa}.day-card summary,.sources summary{cursor:pointer;color:#476e76;font-size:13px}.edit-tabs{display:flex;gap:8px;margin-bottom:14px}.edit-tabs .selected{background:#e4f3ef;border-color:#72aea4}.sources ul{list-style:none;padding:0;margin:16px 0 0}.sources li{display:flex;flex-wrap:wrap;gap:8px;font-size:12px;padding:10px 0;border-bottom:1px solid #edf2f2}.sources span{color:#72848a}.sources a{margin-left:auto;color:#218477}.progress-panel ol{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:1fr 1fr;gap:9px 18px}.progress-panel li{display:flex;justify-content:space-between;gap:10px;font-size:13px}.progress-panel small{color:#278779}.prose{overflow-wrap:anywhere}.prose :deep(table){width:100%;border-collapse:collapse}.prose :deep(td),.prose :deep(th){padding:8px;border:1px solid #dce7e7}@media(max-width:980px){.workspace{grid-template-columns:290px minmax(0,1fr)}.panel{padding:18px}.cost-grid{grid-template-columns:1fr}}@media(max-width:740px){.tripmind-page{padding:22px 14px 100px}.workspace{grid-template-columns:1fr}.intro{display:block}.intro h1{font-size:23px}.mode-badge{display:inline-block;margin-top:10px}.cost-grid{grid-template-columns:1fr 1fr}.section-title,.plan-header{align-items:flex-start}.plan-header h2{font-size:23px}.activity-body{grid-template-columns:74px minmax(0,1fr);gap:10px}.weather{font-size:11px}.section-title h2{font-size:17px}.progress-panel ol{grid-template-columns:1fr}}
</style>
