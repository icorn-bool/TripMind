import { createRouter, createWebHistory } from "vue-router";

// 首页直接导入（最常访问），其余路由懒加载
import HomeView from "../views/HomeView.vue";

const routes = [
  { path: "/tripmind", name: "tripmind", component: () => import("../views/TripMindView.vue"), meta: { title: "TripMind" } },
  { path: "/", name: "home", component: HomeView, meta: { title: "旅行规划" } },
  { path: "/sessions", name: "sessions", component: () => import("../views/SessionsView.vue"), meta: { title: "我的规划" } },
  { path: "/knowledge", name: "knowledge", component: () => import("../views/KnowledgeBaseView.vue"), meta: { title: "知识库" } },
  { path: "/config", name: "config", component: () => import("../views/ConfigView.vue"), meta: { title: "系统配置" } },
  { path: "/profile", name: "profile", component: () => import("../views/ProfileView.vue"), meta: { title: "我的画像" } },
  { path: "/admin", name: "admin", component: () => import("../views/AdminView.vue"), meta: { title: "管理后台" } },
  { path: "/login", name: "login", component: () => import("../views/LoginView.vue"), meta: { title: "登录", guest: true } },
  { path: "/register", name: "register", component: () => import("../views/RegisterView.vue"), meta: { title: "注册", guest: true } },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

export default router;
