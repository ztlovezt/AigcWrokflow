<script setup>
/**
 * 顶栏：待办 / 浏览器 / 预算 / 模式标识 / 动效开关。
 * 保持与原工作台完全一致的文案与语义色（阶段 1 等价迁移）。
 *
 * 阶段 3：动效开关是**宿主级**控制（§3.4 preferencesStore）——
 * 系统「减少动态效果」优先于默认播放；用户暂停可恢复。
 */
import { computed } from 'vue'
import { useWorkbenchStore } from '../stores/workbench'
import { usePreferencesStore } from '../stores/preferences'

const store = useWorkbenchStore()
const prefs = usePreferencesStore()

const browserLabel = computed(() => {
  const p = store.browser
  if (!p) return '未知'
  const base =
    p.state === 'ok' ? '✅ 已连接' : p.state === 'cdp_error' ? '⚠️ CDP 异常' : '⛔ 未启动'
  return p.state === 'ok' && p.login_ok === false ? base + '（未登录）' : base
})

const inboxBorder = computed(() =>
  store.inbox && store.inbox.total > 0 ? 'var(--amber)' : 'var(--line)',
)

/** 动效状态文案：系统减少动态 > 用户暂停 > 正常播放。 */
const motionLabel = computed(() => {
  if (prefs.systemReducedMotion) return '减少动态（系统）'
  return prefs.userPaused ? '动效已暂停' : '动效播放中'
})
</script>

<template>
  <div class="topbar">
    <span class="brand">流水线工作台</span>
    <span class="badge" id="b-inbox" :style="{ borderColor: inboxBorder }">
      🔔 待办 <b>{{ store.inboxTotal ?? '–' }}</b>
    </span>
    <span class="badge" id="b-browser">🌐 浏览器 <b>{{ browserLabel }}</b></span>
    <span class="badge budget-badge">💰 本月预算 <b>¥0/2000</b></span>
    <span class="spacer"></span>
    <span
      class="badge motion"
      id="b-motion"
      :title="
        prefs.systemReducedMotion
          ? '系统已开启「减少动态效果」——信息图一律静态呈现'
          : '切换信息图的动效播放'
      "
    >
      🎞 动效 <b id="motion-label">{{ motionLabel }}</b>
    </span>
    <el-button
      v-if="!prefs.systemReducedMotion"
      size="small"
      text
      type="primary"
      id="btn-toggle-motion-global"
      :aria-pressed="prefs.userPaused"
      @click="prefs.togglePause()"
    >
      {{ prefs.userPaused ? '播放动效' : '暂停动效' }}
    </el-button>
    <span class="mode" id="mode-tag">{{ store.modeText }}</span>
  </div>
</template>

<style scoped>
.topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  gap: 14px;
  align-items: center;
  padding: 10px 20px;
  background: var(--card);
  border-bottom: 1px solid var(--line);
}
.brand { font-weight: 700; font-size: 15px; white-space: nowrap; }
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 12px;
  border-radius: 14px;
  font-size: 13px;
  border: 1px solid var(--line);
  background: var(--bg);
  cursor: default;
  white-space: nowrap;
}
.badge b { font-weight: 600; }
.spacer { flex: 1; min-width: 0; }
.mode { font-size: 12px; color: var(--muted); white-space: nowrap; }
#b-browser b {
  display: inline-block;
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: bottom;
}

/* 阶段 4（P3-L6）：统一收敛 7 项顶栏的窄屏密度。
   原则：不换信息架构，只按视口逐步收紧间距／字号／次要项；
   900–1100px 不再提前换行，768px 仍保持一行，≤760px 才折行。 */
@media (max-width: 1100px) {
  .topbar { gap: 8px; padding: 9px 14px; }
  .brand { font-size: 14px; }
  .badge { gap: 4px; padding: 2px 8px; font-size: 12px; }
  .mode { font-size: 11px; }
}

/* 预算徽标是静态占位（/api/budget/month 属 M2），980px 以下先收起；
   待办／浏览器／动效控制／模式标识保留。 */
@media (max-width: 980px) {
  .budget-badge { display: none; }
}

@media (max-width: 760px) {
  .topbar { flex-wrap: wrap; row-gap: 8px; }
  .spacer { display: none; }
  .mode { margin-left: auto; }
}

@media (max-width: 560px) {
  .topbar { gap: 6px; padding: 8px 10px; }
  .mode { width: 100%; margin-left: 0; }
  #b-browser b { max-width: 110px; }
}
</style>
