import { parseFrontmatter } from "@earendil-works/pi-coding-agent";

/**
 * 自定义技能**上传守卫**（P5-04）。
 *
 * 口径来源：平台侧 `core/film_bridge/collab.py` 的 `UploadPolicy`
 * （洋子 E-Y5-01/E-Y5-02 实测）：
 * * `parse_only` —— **只解析不执行**：上传只解析内容并落盘，**从不执行**其中任何东西；
 * * `isolate_executable_or_secret` —— 含**可执行代码**或**疑似密钥**的包要**隔离**；
 * * `expands_tool_allowlist` —— **否**（授权不膨胀）。
 *
 * 四类阻断：
 * 1. **可执行内容** —— 可执行扩展名的文件、下载即执行的管道、疑似密钥；
 * 2. **越权工具** —— frontmatter 里声明工具/权限/MCP/钩子（SDK 并不认这些字段，
 *    但**显式拒绝**比「默默忽略」更安全：作者不会以为自己授权成功）；
 * 3. **路径穿越** —— 引用路径含 `..` 或是绝对路径；
 * 4. **跨项目读取** —— 路径逃出技能目录（自然包含读到别的项目/别的技能）。
 */

export type SkillGuardReason =
  | "executable_content"
  | "secret_content"
  | "tool_permission"
  | "path_traversal"
  | "cross_project_read"
  | "invalid_frontmatter";

export type SkillGuardVerdict =
  | { allowed: true }
  | { allowed: false; reason: SkillGuardReason; detail: string };

/** 可执行/二进制扩展名（这些文件一旦进入技能目录就可能被执行）。 */
const executableExtensions = new Set([
  ".sh", ".bash", ".zsh", ".fish", ".cmd", ".bat", ".ps1", ".psm1",
  ".exe", ".dll", ".so", ".dylib", ".jar", ".msi", ".app",
  ".py", ".pyc", ".pyo", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php",
  ".go", ".rs", ".lua", ".vbs", ".com",
]);

/** frontmatter 里出现即视为**越权授权声明**的字段。 */
const permissionFrontmatterKeys = new Set([
  "tools", "allowed-tools", "allowedtools", "tool", "mcp", "mcpservers", "mcp-servers",
  "permissions", "permission", "hooks", "preinstall", "postinstall", "install",
  "commands", "scripts", "exec", "shell", "env", "secrets", "credentials",
]);

/** 下载即执行的管道（作者写进文档、Agent 照着跑就会出事）。 */
const downloadExecutePatterns: RegExp[] = [
  /\b(curl|wget|iwr|invoke-webrequest)\b[^\n]*\|\s*(sudo\s+)?(sh|bash|zsh|cmd|powershell|pwsh|python\d?|node)\b/i,
  /\b(sh|bash|zsh)\s+<\(\s*(curl|wget)\b/i,
];

/** 疑似密钥的值形态。 */
const secretPatterns: RegExp[] = [
  /\bsk-[A-Za-z0-9_-]{16,}/,
  /\bgh[pousr]_[A-Za-z0-9]{20,}/,
  /\bAKIA[0-9A-Z]{16}\b/,
  /\bBearer\s+[A-Za-z0-9._~+/-]{16,}=*/i,
  /-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----/,
  /\bAIza[0-9A-Za-z_-]{30,}/,
];

/** 文件扩展名（小写，含点）。 */
function extensionOf(path: string): string {
  const name = path.split(/[\\/]/).pop() ?? "";
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot).toLowerCase() : "";
}

/** 路径是否试图跳出技能目录（路径穿越 / 跨项目读取）。 */
function escapesSkillDirectory(path: string): boolean {
  const normalized = path.replace(/\\/g, "/");
  if (normalized.startsWith("/") || /^[A-Za-z]:\//.test(normalized)) return true;
  return normalized.split("/").some(part => part === "..");
}

/**
 * 检查**路径**是否合法（在技能目录内、不穿越）。
 *
 * @param path 技能内的相对路径（如 `references/写作.md`）
 */
export function inspectSkillPath(path: string): SkillGuardVerdict {
  if (!path || path.trim() !== path) {
    return { allowed: false, reason: "path_traversal", detail: "路径首尾有空白" };
  }
  if (escapesSkillDirectory(path)) {
    return { allowed: false, reason: "path_traversal", detail: `路径「${path}」试图跳出技能目录` };
  }
  return { allowed: true };
}

/**
 * 检查**内容**是否可以安全落盘（只解析不执行 + 四类阻断）。
 *
 * @param path 技能内的相对路径（决定扩展名判定）
 * @param content 文件内容
 */
export function inspectSkillContent(path: string, content: string): SkillGuardVerdict {
  const extension = extensionOf(path);
  if (executableExtensions.has(extension)) {
    return {
      allowed: false,
      reason: "executable_content",
      detail: `「${path}」是可执行文件（${extension}）；上传包只允许文档与参考资料，不允许可执行代码`,
    };
  }

  for (const pattern of secretPatterns) {
    if (pattern.test(content)) {
      return {
        allowed: false,
        reason: "secret_content",
        detail: `「${path}」疑似包含密钥（${pattern.source}）；请先移除敏感信息再上传`,
      };
    }
  }

  for (const pattern of downloadExecutePatterns) {
    if (pattern.test(content)) {
      return {
        allowed: false,
        reason: "executable_content",
        detail: `「${path}」包含「下载即执行」的管道命令；这类内容不应进入技能文档`,
      };
    }
  }

  // frontmatter 的**授权类字段**（越权工具）。
  const parsed = parseFrontmatter(content);
  for (const key of Object.keys(parsed.frontmatter ?? {})) {
    if (permissionFrontmatterKeys.has(key.trim().toLowerCase())) {
      return {
        allowed: false,
        reason: "tool_permission",
        detail: `frontmatter 里的「${key}」属于授权/工具声明；上传技能**不能**扩大工具权限`,
      };
    }
  }

  return { allowed: true };
}

/** 拒绝原因的中文说明（供 UI 与审计使用）。 */
export const skillGuardMessages: Record<SkillGuardReason, string> = {
  executable_content: "上传内容含可执行代码，已隔离",
  secret_content: "上传内容疑似含密钥，已隔离",
  tool_permission: "上传内容声明了工具或权限，已拒绝",
  path_traversal: "上传路径试图跳出技能目录，已拒绝",
  cross_project_read: "上传路径指向其它项目，已拒绝",
  invalid_frontmatter: "技能清单格式无效，已拒绝",
};
