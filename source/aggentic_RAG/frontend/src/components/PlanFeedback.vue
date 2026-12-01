<script setup>
import { ref, watch, onMounted } from "vue";
import api from "../services/api.js";

const props = defineProps({
  sessionId: { type: [Number, String], default: null },
});

const currentRating = ref(0); // -1, 0, 1
const comment = ref("");
const submitted = ref(false);
const loading = ref(false);

// 加载已有反馈
watch(
  () => props.sessionId,
  async (sid) => {
    if (!sid) return;
    try {
      const { data } = await api.get(`/api/feedback/${sid}`);
      if (data) {
        currentRating.value = data.rating;
        comment.value = data.comment || "";
        submitted.value = true;
      } else {
        currentRating.value = 0;
        comment.value = "";
        submitted.value = false;
      }
    } catch {
      // 静默失败
    }
  },
  { immediate: true }
);

function setRating(val) {
  if (submitted.value && currentRating.value === val) return; // 已提交同分，不重复
  currentRating.value = currentRating.value === val ? 0 : val;
}

async function submitFeedback() {
  if (!props.sessionId || currentRating.value === 0) return;
  loading.value = true;
  try {
    await api.post("/api/feedback", {
      session_id: Number(props.sessionId),
      rating: currentRating.value,
      comment: comment.value || "",
    });
    submitted.value = true;
  } catch {
    // 静默失败
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div v-if="sessionId" class="feedback-card card mt-2">
    <div class="feedback-header">
      <span class="feedback-label">这个方案对你有帮助吗？</span>
      <div class="feedback-actions">
        <button
          type="button"
          class="feedback-btn"
          :class="{ active: currentRating === 1, submitted: submitted && currentRating === 1 }"
          title="有帮助"
          @click="setRating(1)"
        >
          👍
        </button>
        <button
          type="button"
          class="feedback-btn"
          :class="{ active: currentRating === -1, submitted: submitted && currentRating === -1 }"
          title="没帮助"
          @click="setRating(-1)"
        >
          👎
        </button>
      </div>
    </div>

    <div v-if="currentRating !== 0" class="feedback-body">
      <input
        v-model="comment"
        class="input feedback-input"
        placeholder="补充说明（可选）"
        maxlength="500"
        :disabled="loading"
        @keyup.enter="submitFeedback"
      />
      <button
        type="button"
        class="btn btn-primary btn-sm"
        :disabled="loading"
        @click="submitFeedback"
      >
        {{ loading ? "提交中…" : submitted ? "更新" : "提交" }}
      </button>
    </div>

    <p v-if="submitted" class="feedback-thanks text-sm">感谢你的反馈！</p>
  </div>
</template>

<style scoped>
.feedback-card {
  padding: var(--s-3) var(--s-5);
}
.feedback-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--s-3);
}
.feedback-label {
  font-size: 0.875rem;
  color: var(--c-text-secondary);
}
.feedback-actions {
  display: flex;
  gap: var(--s-2);
}
.feedback-btn {
  background: none;
  border: 1.5px solid var(--c-border);
  border-radius: var(--r-sm);
  padding: 4px 10px;
  font-size: 1.1rem;
  cursor: pointer;
  transition: all 0.15s;
  line-height: 1;
}
.feedback-btn:hover {
  border-color: var(--c-primary);
  background: var(--c-primary-bg);
}
.feedback-btn.active {
  border-color: var(--c-primary);
  background: var(--c-primary-bg);
  transform: scale(1.15);
}
.feedback-btn.submitted {
  border-color: var(--c-success);
  background: var(--c-success-bg);
}
.feedback-body {
  display: flex;
  gap: var(--s-2);
  margin-top: var(--s-3);
  align-items: center;
}
.feedback-input {
  flex: 1;
  min-width: 0;
}
.feedback-thanks {
  margin-top: var(--s-2);
  color: var(--c-success);
}
</style>
