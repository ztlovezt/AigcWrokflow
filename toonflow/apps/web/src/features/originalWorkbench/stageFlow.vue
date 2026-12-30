<template>
  <aside class="stageFlow" aria-label="制作流程">
    <header class="flowHeader">
      <div class="flowTitleWrap">
        <h2 class="flowTitle">制作流程</h2>
        <p class="flowHint">随时返回修改，旧版本保留</p>
      </div>
      <el-button class="flowCollapse" size="small" text @click="emit('collapse')">收起</el-button>
    </header>

    <p v-if="!stages.length" class="flowEmpty">尚未登记项目。</p>

    <!-- 「调整创作方式」折叠条（手册六章 / 2.1）：工作模式 · 合作档位 · 作品路线 -->
    <creatorSettings
      v-if="showCreatorSettings"
      :workflowMode="workflowMode"
      :collabMode="collabMode"
      :routeId="routeId"
      :positioning="positioning"
      :routeOriginId="routeOriginId"
      :workflowOptions="workflowOptions"
      :modeOptions="modeOptions"
      :routeOptions="routeOptions"
      :modeLabel="modeLabel"
      :workflowLabel="workflowLabel"
      :busy="busy"
      :note="note"
      @update:workflowMode="emit('update:workflowMode', $event)"
      @update:collabMode="emit('update:collabMode', $event)"
      @update:routeId="emit('update:routeId', $event)"
      @update:positioning="emit('update:positioning', $event)"
      @revertRoute="emit('revertRoute', $event)" />

    <nav class="flowNav" aria-label="九阶段导航">
      <div
        v-for="stage in stages"
        :key="stage.stage"
        class="flowItemWrap"
        :class="{
          flowItemCurrent: stage.stage === currentStageId,
          flowItemLocked: isLocked(stage),
          flowItemSkipped: stage.skipped,
          flowItemStale: stage.stale,
        }">
        <button
          type="button"
          class="flowItem"
          :aria-current="stage.stage === currentStageId ? 'step' : undefined"
          @click="emit('select', stage.stage)">
          <span class="flowItemId">{{ stage.stage }}</span>
          <span class="flowItemBody">
            <span class="flowItemName">{{ stage.name }}</span>
            <span class="flowItemState">{{ stateLabel(stage) }}</span>
          </span>
        </button>
        <!-- C13：已采用阶段可「返回修改」⇒ 切回当前锁（创建新 head，旧稿不覆盖） -->
        <el-button
          v-if="isLocked(stage)"
          class="flowReopen"
          size="small"
          text
          :disabled="stage.stage === currentStageId"
          :title="stage.stage === currentStageId ? '当前阶段' : '回到此阶段修改（旧稿保留在历史版本）'"
          @click.stop="emit('reopen', stage)">
          可返回修改
        </el-button>
      </div>
    </nav>
  </aside>
</template>

<script setup lang="ts">
import { computed } from "vue";
import type { StageRow } from "@/stores/originalWorkbench";
import creatorSettings from "./creatorSettings.vue";
import type { CreatorModeOption, CreatorRouteOption } from "./creatorSettings.vue";

const props = withDefaults(defineProps<{
  stages: StageRow[];
  currentStageId: string;
  showCreatorSettings?: boolean;
  workflowMode?: string;
  collabMode?: string;
  routeId?: string;
  /** 作品定位（A–E；空串 = 未设置）。**不是**作品路线。 */
  positioning?: string;
  routeOriginId?: string;
  workflowOptions?: CreatorModeOption[];
  modeOptions?: CreatorModeOption[];
  routeOptions?: CreatorRouteOption[];
  modeLabel?: string;
  workflowLabel?: string;
  busy?: boolean;
  note?: string;
}>(), {
  showCreatorSettings: false,
  workflowMode: "guided",
  collabMode: "beginner",
  routeId: "",
  positioning: "",
  routeOriginId: "",
  workflowOptions: () => [],
  modeOptions: () => [],
  routeOptions: () => [],
  modeLabel: "",
  workflowLabel: "",
  busy: false,
  note: "",
});

const emit = defineEmits<{
  (event: "select", stage: string): void;
  (event: "collapse"): void;
  (event: "reopen", stage: StageRow): void;
  (event: "update:workflowMode", value: string): void;
  (event: "update:collabMode", value: string): void;
  (event: "update:routeId", value: string): void;
  (event: "update:positioning", value: string): void;
  (event: "revertRoute", routeId: string): void;
}>();

/** 已锁稿 = 有一份当前产物且不是陈旧稿。 */
function isLocked(stage: StageRow): boolean {
  return stage.has_current_artifact && !stage.stale;
}

/**
 * 状态文案：**只用平台给的字段**，前端不推算完成态。
 * * 锁 ⇒ 「已采用」（绿勾只绑「确认采用」，M1）
 * * 跳过 ⇒ 「已跳过（未锁稿）」（**无绿勾**，M3）
 * * 陈旧 ⇒ 「需重做：<原因>」
 */
function stateLabel(stage: StageRow): string {
  if (stage.stale) return stage.stale_reason ? `需重做：${stage.stale_reason}` : "需重做";
  if (stage.skipped) return "已跳过（未锁稿）";
  if (stage.has_current_artifact) return "已采用";
  // ⚠️ 平台把「没有草稿」投影成 **空字典 `{}`（不是 null）** ⇒ 真值判断会误判成「有草稿」
  // ⇒ 一律看 `artifact_id`（与 `canAdopt`、`generateStage` 同一口径）。
  if (stage.latest_draft?.artifact_id) return "有草稿（未采用）";
  return "未开始";
}

const stages = computed(() => props.stages);
</script>

<style scoped lang="scss">
.stageFlow {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  overflow: hidden;
}

.flowHeader {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 14px 8px;
}

.flowTitleWrap {
  min-width: 0;
}

.flowTitle {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.flowHint {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.flowEmpty {
  margin: 0;
  padding: 8px 14px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.flowNav {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 4px 10px 14px;
  overflow-y: auto;
  flex: 1;
  min-height: 0;
}

.flowItemWrap {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 2px;
  border: 1px solid transparent;
  border-radius: var(--ui-radius, 8px);

  &:hover {
    background: var(--el-fill-color-lighter);
  }
}

/* 状态类挂在 wrapper 上（不再挂按钮本身）—— 「可返回修改」按钮是兄弟节点。 */
.flowItemWrap.flowItemCurrent {
  border-color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
}

.flowItemWrap.flowItemStale {
  border-color: var(--el-color-warning-light-5);
}

.flowItemWrap.flowItemSkipped {
  opacity: 0.82;
}

.flowItem {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 9px 10px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--ui-radius, 8px);
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease;

  &:hover {
    border-color: var(--el-color-primary-light-5);
  }

  &:focus-visible {
    outline: 2px solid var(--el-color-primary);
    outline-offset: 1px;
  }
}

.flowReopen {
  align-self: flex-start;
  margin-left: 10px;
  padding: 0 4px 2px;
  font-size: 11px;
}

.flowItemId {
  flex: none;
  min-width: 22px;
  font-size: 12px;
  font-weight: 600;
  color: var(--el-color-primary);
}

.flowItemBody {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.flowItemName {
  font-size: 13px;
  line-height: 1.4;
}

.flowItemState {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}
</style>
