// ACT: P6-06 关闭态硬闸。三开关在**进程启动时读取一次**并缓存为不可变常量：
// 环境变量改后不重启仍按启动时的值判定，禁止热重载（热重载会产生「部分请求已过闸、部分没过」的中间态）。
// 取值缺失 / 非法一律按**关闭**处理（fail-closed），绝不按开启处理。
// 依据：docs/legal/MEMBERSHIP-BOUNDARY.md §4.2/§4.5、负责人拍板 D18（三开关定名定值）。

import { isEnabled } from "./mode";

export type accountMode = "local" | "multiTenant";

export type featureFlags = {
  accountMode: accountMode;
  membershipEnabled: boolean;
  paymentsEnabled: boolean;
};

function readBoolean(name: string): boolean {
  const raw = process.env[name];
  // ACT: 只接受显式的 true/false；其余取值（含拼写错误）一律按关闭处理并告警。
  if (raw === undefined || raw === "") return false;
  const value = raw.trim().toLowerCase();
  if (value === "true") return true;
  if (value === "false") return false;
  console.warn(`[featureFlags] ${name} 取值无效（${raw}），按关闭处理`);
  return false;
}

function readAccountMode(): accountMode {
  const raw = process.env.ACCOUNT_MODE?.trim();
  if (raw === undefined || raw === "") return "local";
  if (raw.toLowerCase() === "local") return "local";
  if (raw.toLowerCase() === "multitenant") return "multiTenant";
  console.warn(`[featureFlags] ACCOUNT_MODE 取值无效（${raw}），按 local 处理`);
  return "local";
}

// ACT: 模块加载即读取一次，之后不再读取环境变量 —— 改环境变量必须重启进程才生效。
export const featureFlags: featureFlags = Object.freeze({
  accountMode: readAccountMode(),
  membershipEnabled: readBoolean("MEMBERSHIP_ENABLED"),
  paymentsEnabled: readBoolean("PAYMENTS_ENABLED"),
});

/** 会员能力（注册 / 建号 / 会话 / 管理后台会员页）是否放行。 */
export function membershipAllowed(): boolean {
  return featureFlags.membershipEnabled;
}

/** 支付计费能力（充值 / 预占 / 结算 / 定价 / 余额读取）是否放行。 */
export function paymentsAllowed(): boolean {
  return featureFlags.paymentsEnabled;
}

/** 路径归一：去掉查询串与尾斜线并转小写（Express 路由本身大小写不敏感）。 */
function normalizePath(url: string): string {
  return url.split("?")[0]!.replace(/\/+$/, "").toLowerCase();
}

/**
 * 路由组级闸门：关闭态统一拒绝 /api/multiTenant 私有端点。
 *
 * - 与上游 `multiTenantEnabled` 是**逻辑与**：任一为关即关（纵深防御，上游开关被误置 true 也拦得住）。
 * - 白名单仅 3 个无副作用只读端点：GET /status、GET /state、GET /user/session（供前端渲染「未开启」态）。
 * - 闸门在鉴权**之前**：未授权直调也统一得到 403，不泄露端点存在性差异（MEMBERSHIP-BOUNDARY §3.2.2）。
 * - 响应码统一 403 + 同一 message。
 */
export function multiTenantGate(req: { method: string; originalUrl: string }) {
  const path = normalizePath(req.originalUrl);
  const readOnly =
    (req.method === "GET" && path === "/api/multitenant/status")
    || (req.method === "GET" && path === "/api/multitenant/state")
    || (req.method === "GET" && path === "/api/multitenant/user/session");
  if (readOnly) return;
  // ACT: 会员面与支付面各自判定；两者都关闭时全部私有端点 403。
  const paymentPath = path.startsWith("/api/multitenant/billing/")
    || path === "/api/multitenant/models/save"
    || path === "/api/multitenant/models/cloud"
    || path === "/api/multitenant/providers/save";
  const allowed = paymentPath ? paymentsAllowed() : membershipAllowed();
  if (allowed && isEnabled()) return;
  throw Object.assign(new Error("会员与支付能力在当前构建中未开放"), { status: 403, code: "FEATURE_GATED_OFF" });
}
