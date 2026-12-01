import { ref, onUnmounted } from "vue";
import { subscribeSSE } from "../services/api.js";
import api from "../services/api.js";

/**
 * SSE 进度流管理 composable（含澄清支持）
 */
export function useSSE() {
  const events = ref([]);
  const isRunning = ref(false);
  const error = ref("");
  const result = ref(null);
  const streamBuffer = ref("");
  const clarification = ref(null); // { question, extracted_state, session_id, task_id }
  let subscription = null;
  let currentTaskId = null;

  function start(taskId) {
    stop();
    events.value = [];
    error.value = "";
    result.value = null;
    streamBuffer.value = "";
    clarification.value = null;
    isRunning.value = true;
    currentTaskId = taskId;

    subscription = subscribeSSE(taskId, {
      onProgress: (data) => {
        events.value.push({ ...data, id: events.value.length + 1 });
      },
      onStream: (data) => {
        streamBuffer.value += data.chunk || "";
      },
      onComplete: (data) => {
        result.value = data;
        isRunning.value = false;
      },
      onClarification: (data) => {
        clarification.value = { ...data, task_id: currentTaskId };
        isRunning.value = false;
      },
      onError: (msg) => {
        error.value = msg;
        isRunning.value = false;
      },
    });
  }

  function stop() {
    if (subscription) {
      subscription.close();
      subscription = null;
    }
    isRunning.value = false;
  }

  /**
   * 提交澄清回复，启动新规划并自动订阅新 SSE 流
   */
  async function submitClarification(answer) {
    if (!clarification.value) return;
    const { task_id, session_id } = clarification.value;
    clarification.value = null;

    const { data } = await api.post("/api/plan/clarify", {
      task_id,
      answer,
      session_id,
    });

    if (data.task_id) {
      start(data.task_id);
    }
    return data;
  }

  onUnmounted(stop);

  return {
    events, isRunning, error, result, streamBuffer,
    clarification, start, stop, submitClarification,
  };
}
