// P5-05 测试用 **mock WorkBuddy CLI**（如实标注：本地模拟 WorkBuddy CLI 的输出契约，非真实 CLI）。
// 契约：`--print --output-format json <prompt>` ⇒ stdout 输出 {"result":"..."}，exit 0。
// 异常模式（由 prompt 内容触发，供异常路径用例）：
//   含 __slow__      ⇒ sleep 10s（超时/取消用例）
//   含 __ratelimit__ ⇒ stderr "429 rate limited"，exit 1（限流 ⇒ 显式失败，不切付费）
//   含 __badjson__   ⇒ stdout 非 JSON（parse_error 用例）
//   含 __authreq__   ⇒ stdout "Authentication required. Please use /login command..."（未登录用例）
const args = process.argv.slice(2);
const prompt = args[args.length - 1] ?? "";

if (prompt.includes("__slow__")) {
  await new Promise(resolve => setTimeout(resolve, 10_000));
  console.log(JSON.stringify({ result: "slow-done" }));
  process.exit(0);
}
if (prompt.includes("__ratelimit__")) {
  console.error("HTTP 429 rate limited: too many requests");
  process.exit(1);
}
if (prompt.includes("__badjson__")) {
  console.log("this is not json at all <<<");
  process.exit(0);
}
if (prompt.includes("__authreq__")) {
  console.log("Authentication required. Please use /login command to sign in to your account");
  process.exit(0);
}
console.log(JSON.stringify({ result: `ok:${prompt.slice(0, 40)}` }));
