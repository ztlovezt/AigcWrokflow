<script setup>
/**
 * 浏览器调试通道 —— 三态探测 + 登录态预检 + 三步修复（方案 §3.1）。
 *
 * 约束：平台只探测与引导，不代劳启动 GUI（方案 §1.3）。
 * 修复步骤文案来自后端 preflight.steps，前端不硬编码。
 */
import { computed } from 'vue'
import { useWorkbenchStore } from '../stores/workbench'

const store = useWorkbenchStore()

const dotCls = computed(() => {
  const p = store.browser
  if (!p) return 'unk'
  return p.state === 'ok' ? 'ok' : p.state === 'no_listen' ? 'unk' : 'err'
})

const loginText = computed(() => {
  const pre = store.preflight
  if (!pre) return '未校验'
  if (pre.login_state === 'logged_in') return '已登录'
  if (pre.login_state === 'expired') return '登录态失效'
  return '未校验'
})

const showSteps = computed(() => {
  const pre = store.preflight
  const p = store.browser
  const steps = (pre && pre.steps && pre.steps.length) ? pre.steps : []
  if (!steps.length) return false
  return !pre || pre.blocking || !p || p.state !== 'ok' || p.login_ok === false
})
</script>

<template>
  <div>
    <div class="probe-line" id="browser-line">
      <span v-if="store.browser">
        <span class="ok-dot" :class="dotCls"></span>状态：<b>{{ store.browser.state }}</b>
      </span>
      <span v-else>探测失败（离线）</span>
      <span v-if="store.browser">CDP：{{ store.browser.cdp_ok ? '通' : '不通' }}</span>
      <span>登录态：{{ loginText }}</span>
      <span v-if="store.browser" class="muted">{{ store.browser.detail || '' }}</span>
      <span v-if="store.preflight && store.preflight.persisted" class="muted">· 曾扫过码</span>
    </div>

    <div class="steps" id="browser-steps" v-show="showSteps">
      <div v-for="x in (store.preflight && store.preflight.steps) || []" :key="x.n" class="step">
        <span class="num">{{ x.n }}</span>
        <div>
          <b>{{ x.title }}</b>
          <code v-if="x.cmd">{{ x.cmd }}</code>
          <div class="muted">{{ x.hint || '' }}</div>
        </div>
      </div>
      <div class="step">
        <span class="num">✓</span>
        <div>
          <span class="btn" id="btn-reprobe" @click="store.renderBrowser()">重新探测</span>
          <span class="muted">　确认显示「登录态就绪」后再启动任务</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.steps { display: flex; flex-direction: column; gap: 10px; margin-top: 12px; }
.step { display: flex; gap: 10px; align-items: flex-start; }
.num {
  flex: none;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--blue);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
}
code {
  display: block;
  margin-top: 6px;
  padding: 8px 10px;
  background: #26241f;
  color: #e8e6e1;
  border-radius: 6px;
  font-size: 12px;
  word-break: break-all;
  user-select: all;
}
.probe-line { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.ok-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 4px;
  vertical-align: middle;
}
.ok-dot.ok { background: var(--green); }
.ok-dot.err { background: var(--red); }
.ok-dot.unk { background: var(--gray); }
</style>
