<script setup>
/**
 * TravelMap — 高德地图行程可视化组件
 *
 * Props:
 *   points: [{ name, longitude, latitude, type?, day?, order? }]
 *   routes: [{ from, to, path: [[lng,lat],...], transport? }]  (可选，驾车路线 polyline)
 *   activeDay: number | null  (当前选中的天数，高亮该天的点和路线)
 *
 * Events:
 *   @point-click(point)  — 用户点击地图标记
 */
import { ref, watch, onMounted, onBeforeUnmount, nextTick } from "vue";

const props = defineProps({
  points: { type: Array, default: () => [] },
  routes: { type: Array, default: () => [] },
  activeDay: { type: Number, default: null },
});

const emit = defineEmits(["point-click"]);

const mapContainer = ref(null);
const mapReady = ref(false);
const mapError = ref("");
const playing = ref(false);
const playDay = ref(0);

let map = null;
let markers = [];
let polylines = [];
let infoWindow = null;

// 颜色方案
const DAY_COLORS = ["#1890ff", "#52c41a", "#fa8c16", "#eb2f96", "#722ed1", "#13c2c2", "#f5222d", "#faad14"];
function dayColor(day) {
  return DAY_COLORS[(day || 0) % DAY_COLORS.length];
}

// 动态加载高德地图 JS API（兼容 2.0 安全密钥和 1.4 普通 Key）
function loadAMap() {
  return new Promise((resolve, reject) => {
    if (window.AMap) { resolve(window.AMap); return; }
    const key = import.meta.env.VITE_AMAP_KEY;
    if (!key) { reject(new Error("未配置 VITE_AMAP_KEY")); return; }

    console.log("[TravelMap] 加载高德地图 JSAPI, key:", key.slice(0, 8) + "...");

    // JSAPI 2.0（安全密钥可选）
    const securityCode = import.meta.env.VITE_AMAP_SECURITY_KEY || import.meta.env.VITE_AMAP_SECURITY_CODE;
    if (securityCode) {
      window._AMapSecurityConfig = { securityJsCode: securityCode };
    }

    const script = document.createElement("script");
    script.src = `https://webapi.amap.com/maps?v=2.0&key=${key}`;
    script.onload = () => {
      if (window.AMap) {
        console.log("[TravelMap] 高德地图 2.0 加载成功");
        resolve(window.AMap);
      } else {
        reject(new Error("高德地图脚本加载完成但 AMap 对象不存在"));
      }
    };
    script.onerror = () => reject(new Error("高德地图脚本网络加载失败，请检查网络或 Key 配置"));
    document.head.appendChild(script);
  });
}

onMounted(async () => {
  try {
    const AMap = await loadAMap();

    // JSAPI 2.0 插件需通过 AMap.plugin() 加载
    await new Promise((resolve) => {
      AMap.plugin(["AMap.Scale", "AMap.ToolBar"], resolve);
    });

    map = new AMap.Map(mapContainer.value, {
      zoom: 10,
      viewMode: "2D",
      resizeEnable: true,
    });

    if (AMap.Scale) map.addControl(new AMap.Scale());
    if (AMap.ToolBar) map.addControl(new AMap.ToolBar({ position: "RB" }));
    infoWindow = new AMap.InfoWindow({ offset: new AMap.Pixel(0, -30) });
    mapReady.value = true;
    renderPoints();
  } catch (e) {
    mapError.value = e.message || "地图加载失败";
  }
});

onBeforeUnmount(() => {
  if (map) { map.destroy(); map = null; }
});

// 监听 points 和 activeDay 变化
watch(() => [props.points, props.activeDay], () => {
  if (mapReady.value) renderPoints();
}, { deep: true });

/**
 * 使用 AMap.Geocoder 批量地理编码（前端直接调用，不走后端）
 * @param {Array} places - [{name, day, order}]
 * @param {string} city - 城市名（提高精度）
 * @returns {Promise<Array>} - [{name, longitude, latitude, day, order}]
 */
async function geocodePlaces(places, city = "") {
  if (!map || !window.AMap) return [];

  return new Promise((resolve) => {
    const geocoder = new window.AMap.Geocoder({ city: city || "全国" });
    const results = [];
    let done = 0;

    if (places.length === 0) { resolve([]); return; }

    places.forEach((place) => {
      geocoder.getLocation(place.name, (status, result) => {
        if (status === "complete" && result.geocodes && result.geocodes.length > 0) {
          const loc = result.geocodes[0].location;
          results.push({
            name: place.name,
            longitude: loc.lng,
            latitude: loc.lat,
            day: place.day,
            order: place.order,
          });
        }
        done++;
        if (done === places.length) {
          resolve(results);
        }
      });
    });

    // 超时保护
    setTimeout(() => resolve(results), 10000);
  });
}

defineExpose({ geocodePlaces });

function renderPoints() {
  if (!map || !window.AMap) return;

  // 清除旧标记
  markers.forEach(m => map.remove(m));
  polylines.forEach(p => map.remove(p));
  markers = [];
  polylines = [];

  const validPoints = props.points.filter(p => p.longitude && p.latitude);
  if (validPoints.length === 0) return;

  const filtered = props.activeDay != null
    ? validPoints.filter(p => p.day === props.activeDay)
    : validPoints;

  // 绘制标记
  filtered.forEach((pt, idx) => {
    const color = dayColor(pt.day);
    const icon = pt.type === "hotel" ? "🏨" : pt.type === "station" ? "🚉" : "📍";

    const marker = new window.AMap.Marker({
      position: [pt.longitude, pt.latitude],
      title: pt.name,
      label: {
        content: `<span style="background:${color};color:#fff;padding:2px 6px;border-radius:4px;font-size:12px;white-space:nowrap">${icon} ${pt.name}</span>`,
        direction: "top",
      },
      extData: pt,
    });

    marker.on("click", () => {
      infoWindow.setContent(`<div style="padding:8px"><b>${pt.name}</b><br/>${pt.type === "hotel" ? "住宿" : pt.type === "station" ? "车站" : "景点"}${pt.day ? ` · 第${pt.day}天` : ""}</div>`);
      infoWindow.open(map, marker.getPosition());
      emit("point-click", pt);
    });

    map.add(marker);
    markers.push(marker);
  });

  // 绘制路线（同一天的点按 order 连线）
  if (props.activeDay != null) {
    const dayPoints = filtered.filter(p => p.order != null).sort((a, b) => a.order - b.order);
    if (dayPoints.length >= 2) {
      const path = dayPoints.map(p => [p.longitude, p.latitude]);
      const polyline = new window.AMap.Polyline({
        path,
        strokeColor: dayColor(props.activeDay),
        strokeWeight: 4,
        strokeStyle: "dashed",
        lineJoin: "round",
      });
      map.add(polyline);
      polylines.push(polyline);
    }
  }

  // 绘制已有路线（驾车路线 polyline）
  props.routes.forEach(r => {
    if (r.path && r.path.length >= 2) {
      const polyline = new window.AMap.Polyline({
        path: r.path,
        strokeColor: "#1890ff",
        strokeWeight: 3,
        strokeOpacity: 0.7,
      });
      map.add(polyline);
      polylines.push(polyline);
    }
  });

  // 自动缩放
  if (filtered.length > 0) {
    map.setFitView(markers, false, [60, 60, 60, 60]);
  }
}

// 逐日播放
function startPlay() {
  if (!props.points.length) return;
  const days = [...new Set(props.points.filter(p => p.day).map(p => p.day))].sort();
  if (days.length === 0) return;

  playing.value = true;
  playDay.value = 0;

  function showNext() {
    if (playDay.value >= days.length) {
      playing.value = false;
      return;
    }
    // 触发父组件更新 activeDay
    emit("point-click", { day: days[playDay.value], type: "play" });
    playDay.value++;
    setTimeout(showNext, 3000);
  }
  showNext();
}

function stopPlay() {
  playing.value = false;
}
</script>

<template>
  <div class="travel-map-wrapper">
    <div v-if="mapError" class="map-error">
      <span>🗺️</span> {{ mapError }}
    </div>
    <template v-else>
      <div ref="mapContainer" class="map-container" />
      <div class="map-controls">
        <button v-if="!playing" class="btn btn-sm" @click="startPlay" title="逐日播放">
          ▶ 播放
        </button>
        <button v-else class="btn btn-sm btn-secondary" @click="stopPlay">
          ⏸ 暂停
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.travel-map-wrapper {
  position: relative;
  width: 100%;
}
.map-container {
  width: 100%;
  height: 400px;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid var(--c-border, #e8e8e8);
}
.map-error {
  padding: var(--s-6);
  text-align: center;
  color: var(--c-text-muted, #999);
  background: var(--c-bg, #fafafa);
  border-radius: 8px;
  border: 1px dashed var(--c-border, #e8e8e8);
}
.map-controls {
  position: absolute;
  bottom: 12px;
  right: 12px;
  display: flex;
  gap: var(--s-1);
}
@media (max-width: 768px) {
  .map-container { height: 50vh; }
}
</style>
