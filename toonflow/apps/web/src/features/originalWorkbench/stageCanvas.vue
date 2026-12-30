<template>
  <aside class="stageCanvas" aria-label="项目画布">
    <header class="canvasHeader">
      <div class="canvasTabs" role="tablist" aria-label="右栏页签">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          type="button"
          role="tab"
          class="canvasTab"
          :class="{ canvasTabActive: tab.key === activeKey }"
          :aria-selected="tab.key === activeKey"
          @click="emit('update:activeKey', tab.key)">
          {{ tab.label }}
        </button>
      </div>
      <el-button class="canvasClose" size="small" text @click="emit('close')">关闭</el-button>
    </header>

    <div class="canvasBody">
      <!-- v-show：切页签不销毁组件，已填 Run ID / 候选展开态 / 滚动位置保留（1.4-⑤） -->
      <section v-show="activeKey === 'docs'" role="tabpanel" aria-label="成果文档" class="canvasPanel">
        <slot name="docs" />
      </section>
      <section v-show="activeKey === 'shots'" role="tabpanel" aria-label="视频镜头" class="canvasPanel">
        <slot name="shots" />
      </section>
    </div>
  </aside>
</template>

<script setup lang="ts">
import type { CanvasTabKey } from "./types";

const props = withDefaults(defineProps<{
  activeKey?: CanvasTabKey;
}>(), { activeKey: "docs" });

const emit = defineEmits<{
  (event: "update:activeKey", key: CanvasTabKey): void;
  (event: "close"): void;
}>();

/** 右栏页签（切**右栏内容**）—— 与顶栏三页签（切中栏）是两套东西（C4）。
 * 「本剧资产库」不在这里：它是右上角入口 + 独立弹窗（负责人 2026-12-20）。 */
const tabs: { key: CanvasTabKey; label: string }[] = [
  { key: "docs", label: "成果文档" },
  { key: "shots", label: "视频镜头" },
];
</script>

<style scoped lang="scss">
.stageCanvas {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  overflow: hidden;
  border-left: 1px solid var(--el-border-color-lighter);
}

.canvasHeader {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.canvasTabs {
  display: flex;
  gap: 4px;
  min-width: 0;
  overflow-x: auto;
}

.canvasTab {
  flex: none;
  padding: 5px 9px;
  border: 1px solid transparent;
  border-radius: var(--ui-radius, 8px);
  background: transparent;
  color: var(--el-text-color-secondary);
  font-size: 12px;
  cursor: pointer;
  white-space: nowrap;

  &:hover {
    color: var(--el-text-color-primary);
  }

  &:focus-visible {
    outline: 2px solid var(--el-color-primary);
    outline-offset: 1px;
  }
}

.canvasTabActive {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-weight: 600;
}

.canvasBody {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}

.canvasPanel {
  padding: 10px;
}
</style>
