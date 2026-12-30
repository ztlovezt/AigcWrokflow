import type { RouteRecordRaw } from "vue-router";

// ACT: P6-06 构建期开关。关闭时不注册会员页路由 —— 路由记录被移除后，
// 其动态 import() 的页面 chunk 不会进入产物（tree-shaking 对动态 import 同样成立）。
// 与服务端闸门是**逻辑与**：服务端关 → 整体关；构建关 → 整体关。
declare const __FEATURE_FLAGS__: { MEMBERSHIP_ENABLED: boolean; PAYMENTS_ENABLED: boolean; ACCOUNT_MODE: string };

function flagEnabled(name: "MEMBERSHIP_ENABLED" | "PAYMENTS_ENABLED"): boolean {
  // ACT: 构建期未注入时按关闭处理（fail-closed）。
  return typeof __FEATURE_FLAGS__ !== "undefined" && __FEATURE_FLAGS__[name] === true;
}

/** 会员面页面（用户 / 供应商 / 模型路由 / 价格 / 系统配置 / 数据源映射）。 */
const membershipRoutes: RouteRecordRaw[] = [
  { path: "users", name: "multiTenantUsers", component: () => import("./pages/users.vue") },
  { path: "providers", name: "multiTenantProviders", component: () => import("./pages/providers.vue") },
  { path: "sourceMapping", name: "multiTenantSourceMapping", component: () => import("./pages/sourceMapping.vue") },
  { path: "models", name: "multiTenantModels", component: () => import("./pages/models.vue") },
  { path: "prices", name: "multiTenantPrices", component: () => import("./pages/prices.vue") },
  { path: "configuration", name: "multiTenantConfiguration", component: () => import("./pages/configuration.vue") },
];

export const adminRoutes: RouteRecordRaw[] = [
  { path: "", redirect: { name: "multiTenantOverview" } },
  { path: "overview", name: "multiTenantOverview", component: () => import("./pages/overview.vue") },
  ...(flagEnabled("MEMBERSHIP_ENABLED") ? membershipRoutes : []),
  { path: ":pathMatch(.*)*", redirect: { name: "multiTenantOverview" } },
];
