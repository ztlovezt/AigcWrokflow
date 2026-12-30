<template>
  <div
    v-if="active"
    class="canvasActionBar"
    :class="{ canvasActionBarLeft: placement === 'bottom-left' }"
    role="toolbar"
    aria-label="画布操作"
    @pointerdown.stop
    @click.stop
    @dblclick.stop
    @wheel.stop>
    <el-button
      class="canvasActionBarButton"
      text
      :type="selectedTool === 'select' ? 'primary' : 'default'"
      :aria-pressed="selectedTool === 'select'"
      :disabled="!ready"
      aria-label="选择"
      @click="selectedTool = 'select'">
      <span class="canvasActionBarContent">
        <icon-marquee2 :size="18" aria-hidden="true" />
        <span class="canvasActionBarLabel">选择</span>
      </span>
    </el-button>
    <el-button
      class="canvasActionBarButton"
      text
      :type="selectedTool === 'hand' ? 'primary' : 'default'"
      :aria-pressed="selectedTool === 'hand'"
      :disabled="!ready"
      aria-label="平移"
      @click="selectedTool = 'hand'">
      <span class="canvasActionBarContent">
        <icon-hand-stop :size="18" aria-hidden="true" />
        <span class="canvasActionBarLabel">平移</span>
      </span>
    </el-button>
    <el-button class="canvasActionBarButton" text :disabled="!ready" aria-label="剪刀" @click="emit('cut')">
      <span class="canvasActionBarContent">
        <icon-scissors :size="18" aria-hidden="true" />
        <span class="canvasActionBarLabel">剪刀</span>
      </span>
    </el-button>
    <el-button class="canvasActionBarButton" text :disabled="!ready" aria-label="适应" @click="emit('fit')">
      <span class="canvasActionBarContent">
        <icon-focus-centered :size="18" aria-hidden="true" />
        <span class="canvasActionBarLabel">适应</span>
      </span>
    </el-button>
    <el-button class="canvasActionBarButton" text :disabled="!ready" aria-label="查找" @click="emit('search')">
      <span class="canvasActionBarContent">
        <icon-search :size="18" aria-hidden="true" />
        <span class="canvasActionBarLabel">查找</span>
      </span>
    </el-button>
  </div>
</template>

<script setup lang="ts">
import { IconMarquee2, IconHandStop, IconScissors, IconFocusCentered, IconSearch } from "@tabler/icons-vue";
import type { CanvasPointerTool } from "@/pages/workspace/components/canvasToolButtons.vue";

withDefaults(defineProps<{
  active?: boolean;
  ready?: boolean;
  placement?: "bottom-right" | "bottom-left";
}>(), { active: true, ready: true, placement: "bottom-right" });
const emit = defineEmits<{ cut: []; fit: []; search: [] }>();
// 与宿主内核共享指针工具状态；defineModel 同时提供 update:selectedTool 事件。
const selectedTool = defineModel<CanvasPointerTool>("selectedTool", { default: "move" });
</script>

<style scoped lang="scss">
.canvasActionBar {
  position: absolute;
  right: 16px;
  bottom: 16px;
  z-index: 6;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px;
  max-width: calc(100% - 32px);
  padding: 4px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--ui-radius-large);
  background: color-mix(in srgb, var(--el-bg-color-overlay) 70%, transparent);
  backdrop-filter: blur(6px);
  box-shadow: var(--el-box-shadow-light);
  user-select: none;

  &.canvasActionBarLeft {
    right: auto;
    left: 16px;
  }
}

.canvasActionBarButton.el-button {
  width: 46px;
  height: auto;
  margin: 0;
  padding: 4px 2px;
  font-size: 12px;
  line-height: 16px;
}

.canvasActionBarContent {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  width: 100%;
}

.canvasActionBarLabel {
  font-size: 12px;
  line-height: 16px;
  white-space: nowrap;
}

// 窄画布改为竖排，避免五个按钮挤占画布底部。
@container canvasWorkspace (max-width: 560px) {
  .canvasActionBar {
    flex-direction: column;
    flex-wrap: nowrap;
  }
}

// 侧栏布局下 Agent 圆钮占据画布右下角，操作栏左移避让。
:global(.sideToolbar) .canvasActionBar {
  right: 60px;
}
</style>
