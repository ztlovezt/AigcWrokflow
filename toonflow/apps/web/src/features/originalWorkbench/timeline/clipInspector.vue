<template>
  <aside class="clipInspector">
    <h3 class="inspectorTitle">选择一个片段进行剪辑</h3>
    <p v-if="!clip" class="inspectorEmpty">
      在时间线上点一个片段，这里会显示它的位置、裁切与轨道。
    </p>
    <template v-else>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorTrack">所在轨道</label>
        <el-select
          id="inspectorTrack"
          class="fieldControl"
          size="small"
          :model-value="clip.trackId"
          @update:model-value="value => patch({ trackId: String(value) })">
          <el-option v-for="track in tracks" :key="track.id" :label="track.name" :value="track.id" />
        </el-select>
      </div>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorPosition">时间线位置（秒）</label>
        <el-input-number
          id="inspectorPosition"
          class="fieldControl"
          size="small"
          :min="0"
          :step="0.1"
          :precision="2"
          :model-value="round(clip.start / fps)"
          @update:model-value="value => patchSeconds({ start: secondsToFrame(Number(value)) })" />
      </div>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorTrimStart">素材起点（秒）</label>
        <el-input-number
          id="inspectorTrimStart"
          class="fieldControl"
          size="small"
          :min="0"
          :step="0.1"
          :precision="2"
          :model-value="round(clip.trimStart)"
          @update:model-value="value => patch({ trimStart: Math.max(0, Number(value)) })" />
      </div>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorDuration">保留时长（秒）</label>
        <el-input-number
          id="inspectorDuration"
          class="fieldControl"
          size="small"
          :min="0.04"
          :step="0.1"
          :precision="2"
          :model-value="round(clip.duration / fps)"
          @update:model-value="value => patchSeconds({ duration: secondsToFrame(Number(value)) })" />
      </div>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorIn">入点（秒）</label>
        <el-input-number id="inspectorIn" class="fieldControl" size="small" disabled :model-value="round(clip.trimStart)" />
      </div>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorOut">出点（秒）</label>
        <el-input-number
          id="inspectorOut"
          class="fieldControl"
          size="small"
          disabled
          :model-value="round(clip.trimStart + clip.duration / fps)" />
      </div>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorColor">颜色</label>
        <el-color-picker
          id="inspectorColor"
          size="small"
          :model-value="clip.color || '#409eff'"
          @update:model-value="value => patch({ color: String(value) })" />
      </div>
      <div class="inspectorField">
        <label class="fieldLabel" for="inspectorVolume">音量</label>
        <el-slider
          id="inspectorVolume"
          class="fieldControl"
          :min="0"
          :max="1"
          :step="0.05"
          :model-value="clip.volume"
          @update:model-value="value => patch({ volume: Number(value) })" />
      </div>
      <label class="inspectorCheck">
        <el-checkbox
          :model-value="clip.muted"
          @update:model-value="value => patch({ muted: !!value })">片段静音</el-checkbox>
      </label>
      <p class="inspectorNote">
        {{ clip.mediaPath || "（无素材路径）" }}
      </p>
    </template>
  </aside>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { secToFrame, type TimelineClip, type TimelineTrack } from "./timelinePlan";

const props = defineProps<{
  clip: TimelineClip | null;
  tracks: TimelineTrack[];
  fps: number;
}>();

const emit = defineEmits<{
  patch: [patch: Partial<TimelineClip>];
}>();

const patch = (value: Partial<TimelineClip>) => emit("patch", value);
const round = (value: number) => Math.round(value * 100) / 100;
const secondsToFrame = (sec: number) => Math.max(1, secToFrame(sec, props.fps));

/** 位置与时长改的是帧，字段本身以帧为单位 ⇒ 这里做一次换算再回写。 */
function patchSeconds(changes: { start?: number; duration?: number }) {
  const next: Partial<TimelineClip> = {};
  if (changes.start !== undefined) next.start = changes.start;
  if (changes.duration !== undefined) next.duration = Math.max(1, changes.duration);
  patch(next);
}

const clipSeconds = computed(() => (props.clip ? props.clip.duration / props.fps : 0));
void clipSeconds;
</script>

<style scoped>
.clipInspector {
  width: 268px;
  flex: none;
  border-left: 1px solid var(--el-border-color-lighter);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow: auto;
  background: var(--el-bg-color);
}

.inspectorTitle {
  margin: 0;
  font-size: 13px;
  color: var(--el-text-color-primary);
}

.inspectorEmpty {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.7;
}

.inspectorField {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.fieldLabel {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.fieldControl {
  width: 100%;
}

.inspectorCheck {
  font-size: 12px;
  color: var(--el-text-color-regular);
}

.inspectorNote {
  margin: 0;
  font-size: 11px;
  color: var(--el-text-color-placeholder);
  word-break: break-all;
  line-height: 1.6;
}
</style>
