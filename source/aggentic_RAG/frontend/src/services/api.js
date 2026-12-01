import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || "",
  timeout: 0,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

/**
 * 订阅 SSE 流，获取 Agent 实时进度
 */
export function subscribeSSE(taskId, { onProgress = () => {}, onComplete = () => {}, onError = () => {}, onStream = () => {}, onClarification = () => {} } = {}) {
  const base = import.meta.env.VITE_API_BASE || "";
  const token = localStorage.getItem("token") || "";
  // EventSource 不支持自定义 header，通过 query parameter 传递 token
  const url = `${base}/api/plan/stream/${taskId}?token=${encodeURIComponent(token)}`;
  const es = new EventSource(url);
  let finished = false;

  const finish = (fn) => {
    if (finished) return;
    finished = true;
    fn();
    es.close();
  };

  es.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      switch (data.type) {
        case "progress":
          onProgress(data);
          break;
        case "stream":
          onStream(data);
          break;
        case "complete": {
          const payload = data.result || {};
          if (data.session_id != null) {
            payload.session_id = data.session_id;
          }
          finish(() => onComplete(payload));
          break;
        }
        case "clarification":
          finish(() => onClarification(data));
          break;
        case "error":
          finish(() => onError(data.error || "Agent 执行出错"));
          break;
        default:
          break;
      }
    } catch {
      // ignore parse errors
    }
  };

  es.onerror = async () => {
    if (finished) return;
    // 部分环境下 complete 后 close 也会触发 error，先轮询结果
    try {
      const { data } = await api.get(`/api/plan/result/${taskId}`);
      if (data.status === "complete") {
        finish(() =>
          onComplete({
            travel_plan: data.travel_plan,
            meta: data.meta,
            session_id: data.session_id,
          })
        );
        return;
      }
      if (data.status === "error") {
        finish(() => onError(data.error || "Agent 执行出错"));
        return;
      }
    } catch {
      // ignore
    }
    finish(() => onError("SSE 连接中断，请确认后端已启动或稍后重试"));
  };

  return {
    close: () => {
      finished = true;
      es.close();
    },
  };
}

export default api;
