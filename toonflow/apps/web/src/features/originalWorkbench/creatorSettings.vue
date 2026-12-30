<template>
  <section class="creatorSettings" aria-label="调整创作方式">
    <button
      type="button"
      class="settingsToggle"
      :aria-expanded="expanded"
      aria-controls="creatorSettingsBody"
      @click="toggle">
      <span class="settingsToggleLabel">{{ currentModeLabel }}</span>
      <span class="settingsToggleHint">调整创作方式</span>
      <span class="settingsToggleArrow" :class="{ settingsToggleArrowOpen: expanded }" aria-hidden="true">▾</span>
    </button>

    <div v-show="expanded" id="creatorSettingsBody" class="settingsBody">
      <!-- 工作模式：标签直接用平台返回的 workflow_label（不另写中文映射） -->
      <div class="settingsBlock">
        <span class="settingsLabel">工作模式</span>
        <el-select
          class="settingsSelect"
          :model-value="workflowMode"
          size="small"
          :disabled="busy"
          aria-label="工作模式"
          @change="emit('update:workflowMode', String($event))">
          <el-option
            v-for="option in workflowOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value" />
        </el-select>
      </div>

      <!-- 合作档位 -->
      <div class="settingsBlock">
        <span class="settingsLabel">合作档位</span>
        <el-select
          class="settingsSelect"
          :model-value="collabMode"
          size="small"
          :disabled="busy"
          aria-label="合作档位"
          @change="emit('update:collabMode', String($event))">
          <el-option
            v-for="option in modeOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value" />
        </el-select>
      </div>

      <!-- 作品路线：受控词表（单一真相在平台 config/film/routes.json） -->
      <div class="settingsBlock">
        <span class="settingsLabel">作品路线</span>
        <el-select
          class="settingsSelect"
          :model-value="routeId"
          size="small"
          :disabled="busy"
          aria-label="作品路线"
          @change="emit('update:routeId', String($event))">
          <el-option
            v-for="option in routeOptions"
            :key="option.id"
            :label="option.label"
            :value="option.id" />
        </el-select>
        <!-- 切回原路线（BUG-05：让切路线**可逆**）—— 只在「当前路线 ≠ 原路线」时出现 -->
        <el-button
          v-if="canRevertRoute"
          size="small"
          text
          :disabled="busy"
          title="切回原路线：清除因路线变更而标脏的阶段，产物与路线重新一致"
          @click="emit('revertRoute', routeOriginId)">
          切回原路线
        </el-button>
      </div>

      <!-- **作品定位**（批次 B · M3）：A–E 写法定位。
           ⚠️ 与「作品路线」严格区分：路线决定画幅/时长，定位决定**写法**。 -->
      <div class="settingsBlock">
        <span class="settingsLabel">作品定位</span>
        <el-select
          class="settingsSelect"
          :model-value="positioning"
          size="small"
          :disabled="busy"
          aria-label="作品定位"
          @change="emit('update:positioning', String($event))">
          <el-option
            v-for="option in positioningOptions"
            :key="option.value || 'none'"
            :label="option.label"
            :value="option.value" />
        </el-select>
      </div>

      <p v-if="note" class="settingsNote">{{ note }}</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { positioningOptions } from "@/stores/originalWorkbench";

export type CreatorModeOption = { value: string; label: string };
export type CreatorRouteOption = { id: string; label: string };

const props = withDefaults(defineProps<{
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
  (event: "update:workflowMode", value: string): void;
  (event: "update:collabMode", value: string): void;
  (event: "update:routeId", value: string): void;
  (event: "update:positioning", value: string): void;
  (event: "revertRoute", routeId: string): void;
}>();

/** 当前路线 ≠ 原路线 ⇒ 可「切回原路线」（把 route_changed 的标脏清掉）。 */
const canRevertRoute = computed(() =>
  !!props.routeOriginId && props.routeOriginId !== props.routeId);

/** 折叠态持久化（方案 §3.1）。 */
const storageKey = "toonflow.originalWorkbench.creatorSettings";

function readExpanded(): boolean {
  try {
    return localStorage.getItem(storageKey) !== "collapsed";
  } catch {
    return true;
  }
}

const expanded = ref(readExpanded());

function persist() {
  try {
    localStorage.setItem(storageKey, expanded.value ? "expanded" : "collapsed");
  } catch {
    // 浏览器禁用本地存储时忽略：不阻断工作台主流程。
  }
}

function toggle() {
  expanded.value = !expanded.value;
  persist();
}

/** 折叠头上显示当前档位（手册六章：折叠条上能看到自己处在哪一档）。 */
const currentModeLabel = computed(() => {
  const label = props.modeLabel || props.collabMode;
  const workflow = props.workflowLabel || props.workflowMode;
  return `${label} · ${workflow}`;
});
</script>

<style scoped lang="scss">
.creatorSettings {
  /* 父容器 `.stageFlow` 是 flex 列 ⇒ 本块**不参与收缩**，否则展开内容会被
     下方的阶段列表压住（实测：折叠条展开时「工作模式」那几行被盖住）。 */
  flex: none;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--ui-radius, 8px);
  background: var(--el-bg-color);
  overflow: hidden;
}

.settingsToggle {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 9px 11px;
  border: 0;
  background: transparent;
  color: var(--el-text-color-primary);
  text-align: left;
  cursor: pointer;

  &:hover {
    background: var(--el-fill-color-lighter);
  }

  &:focus-visible {
    outline: 2px solid var(--el-color-primary);
    outline-offset: -2px;
  }
}

.settingsToggleLabel {
  font-size: 13px;
  font-weight: 600;
}

.settingsToggleHint {
  flex: 1;
  font-size: 11px;
  color: var(--el-text-color-tertiary);
}

.settingsToggleArrow {
  font-size: 11px;
  color: var(--el-text-color-tertiary);
  transition: transform 0.15s ease;
}

.settingsToggleArrowOpen {
  transform: rotate(180deg);
}

.settingsBody {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 4px 11px 11px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.settingsBlock {
  display: flex;
  align-items: center;
  gap: 8px;
}

.settingsLabel {
  min-width: 56px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.settingsSelect {
  flex: 1;
  min-width: 0;
}

.settingsNote {
  margin: 0;
  font-size: 11px;
  color: var(--el-text-color-secondary);
}
</style>
