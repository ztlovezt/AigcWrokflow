<template>
  <el-popover v-model:visible="settingsVisible" trigger="click" placement="top-start" width="min(360px, calc(100vw - 24px))" :disabled="disabled" :showArrow="false" :popperStyle="{ padding: '14px' }" :transition="'none'">
    <template #reference>
      <el-button class="settingsButton" text size="small" :disabled="disabled" :aria-expanded="settingsVisible" aria-label="视频生成设置">
        <span class="ratioShape" :style="ratioStyle(ratio)" aria-hidden="true" />
        <span>{{ [ratio, resolution && !retake && !workflowResolution ? resolution : "", duration && !retake ? `${duration}秒` : ''].filter(Boolean).join(' · ') }}</span>
        <component :is="settingsVisible ? IconChevronDown : IconChevronUp" :size="14" aria-hidden="true" />
      </el-button>
    </template>
    <div class="generationSettings nodrag nopan nowheel" @pointerdown.stop @mousedown.stop @dblclick.stop @keydown.stop @wheel.stop>
      <div v-if="modes.length" class="sectionLabel">生成模式</div>
      <el-select v-if="modes.length" v-model="mode" :disabled="disabled" :teleported="false" popperClass="canvasNodeSelectPopper" aria-label="视频生成模式">
        <el-option v-for="item in modes" :key="item.value" :value="item.value" :label="item.label" />
      </el-select>
      <div v-if="!retake" class="sectionLabel">时长</div>
      <el-select v-if="!retake" v-model="duration" :disabled="disabled" :teleported="false" popperClass="canvasNodeSelectPopper" aria-label="视频时长" placeholder="选择时长">
        <el-option v-for="item in durations" :key="item" :value="item" :label="`${item}秒`" />
      </el-select>
      <div class="resolutionHead">
        <span class="sectionLabel">分辨率</span>
        <span class="sectionHintInline">按当前模型配置</span>
      </div>
      <div class="resolutionOptions" role="group" aria-label="视频分辨率">
        <el-button
          class="resolutionButton"
          :disabled="disabled"
          :aria-pressed="workflowResolution"
          @click="workflowResolution = true">沿用工作流</el-button>
        <el-button
          v-for="item in resolutions"
          :key="item"
          class="resolutionButton"
          :disabled="disabled"
          :aria-pressed="!workflowResolution && resolution === item"
          @click="selectResolution(item)">
          {{ item }}
        </el-button>
      </div>
      <div v-if="showRatios && !retake" class="sectionLabel">画幅比例</div>
      <div v-if="showRatios && !retake" class="ratioOptions" role="group" aria-label="常用画幅比例">
        <el-button
          v-for="item in commonRatios"
          :key="item"
          class="ratioButton"
          :disabled="disabled"
          :aria-label="`比例 ${item}`"
          :aria-pressed="ratio === item"
          @click="ratio = item">
          <span class="ratioContent">
            <span class="ratioShape" :style="ratioStyle(item)" aria-hidden="true" />
            <span>{{ item }}</span>
          </span>
        </el-button>
      </div>
      <div v-if="showRatios && !retake" class="moreRatios">
        <el-button class="moreToggle" text :disabled="disabled" :aria-expanded="moreVisible" @click="moreVisible = !moreVisible">
          {{ moreVisible ? '收起更多比例' : '更多 / 自定义' }}
          <component :is="moreVisible ? IconChevronUp : IconChevronDown" :size="14" aria-hidden="true" />
        </el-button>
        <div v-if="moreVisible" class="moreRatioBody">
          <div v-if="extraRatios.length" class="ratioOptions extraRatioOptions" role="group" aria-label="更多画幅比例">
            <el-button
              v-for="item in extraRatios"
              :key="item"
              class="ratioButton"
              :disabled="disabled"
              :aria-label="`比例 ${item}`"
              :aria-pressed="ratio === item"
              @click="ratio = item">
              <span class="ratioContent">
                <span class="ratioShape" :style="ratioStyle(item)" aria-hidden="true" />
                <span>{{ item }}</span>
              </span>
            </el-button>
          </div>
          <div class="customRatio">
            <el-input v-model="customRatio" :disabled="disabled" placeholder="宽:高" aria-label="自定义画幅比例" @keyup.enter="applyCustomRatio" />
            <el-button :disabled="disabled || !customRatio" @click="applyCustomRatio">应用</el-button>
          </div>
        </div>
      </div>
      <div v-if="model?.audio === 'optional'" class="audioOption">
        <span class="sectionLabel">生成音频</span>
        <el-switch v-model="generateAudio" :disabled="disabled" aria-label="生成音频" />
      </div>
      <modelForm v-model="other" :rules="model?.rules" :disabled="disabled" />
      <p class="settingsNote">分辨率按当前模型提供；沿用工作流时由供应商使用已导入工作流的尺寸。</p>
    </div>
  </el-popover>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { ElButton, ElPopover, ElSelect, ElOption, ElSwitch, ElInput, ElMessage } from "element-plus";
import { IconChevronDown, IconChevronUp } from "@tabler/icons-vue";
import type { NodeMediaModel } from "@toonflow/nodes-scaffold/runtime";
import modelForm from "@toonflow/node-shared/modelForm";
import { getDurationOptions, getResolutionOptions, hasDurationResolutions } from "../generationOptions";

// 片段重拍的时长由选区决定、比例跟随原视频，不提供这两项选择。
const props = defineProps<{ model?: NodeMediaModel; disabled?: boolean; ratios: string[]; retake?: boolean }>();
const settingsVisible = ref(false);
const duration = defineModel<number | undefined>("duration", { required: true });
const resolution = defineModel<string>("resolution", { required: true });
// 沿用工作流：分辨率不写入请求，由供应商按已导入工作流保存的尺寸出片。
const workflowResolution = defineModel<boolean>("workflowResolution", { required: true });
const ratio = defineModel<string>("ratio", { required: true });
const mode = defineModel<string>("mode", { required: true });
const generateAudio = defineModel<boolean>("generateAudio", { required: true });
const other = defineModel<Record<string, unknown>>("other", { required: true });
const moreVisible = ref(false);
const customRatio = ref("");
// 常用比例是界面呈现分组，不代表模型能力；模型不支持的比例一律不列出。
const commonRatioNames = ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"];
const extraRatioNames = ["3:2", "2:3", "4:5", "5:4", "9:21", "2:1", "1:2", "1:3", "3:1", "9:16"];
const modeLabels: Record<string, string> = {
  text: "文生视频", singleImage: "单图参考", startEndRequired: "首尾帧必填", endFrameOptional: "尾帧可选", startFrameOptional: "首帧可选",
};
const modes = computed(() => (props.model?.mode ?? []).map(item => ({
  value: JSON.stringify(item),
  label: Array.isArray(item) ? "混合参考" : modeLabels[item] ?? item,
})));
/**
 * 时长 / 分辨率的选项口径（**必须有得选，不能因为模型没声明就整块消失**）：
 * ① 模型 `durationResolutionMap` 声明了档位 ⇒ 优先用模型档位（模型能力是硬约束）；
 * ② 模型没声明（例如本地 ComfyUI 工作流没填 durationResolutionMap）⇒ 用通用常用档位兜底，
 *    并把当前节点已设的值也放进列表，保证已有配置不会「显示不出来」。
 */
const durations = computed(() => {
  const list = [...getDurationOptions(props.model, props.retake)];
  if (duration.value && !list.includes(duration.value)) list.push(duration.value);
  return list.sort((a, b) => a - b);
});
const resolutions = computed(() => {
  const list = [...getResolutionOptions(props.model, duration.value)];
  if (resolution.value && !list.includes(resolution.value)) list.push(resolution.value);
  return list;
});
/**
 * ACT: 「沿用工作流」始终提供（语义就是请求里不带 resolution，让供应商/工作流用自己的尺寸），
 * 不再以「模型声明了档位」为前提 —— 否则没声明档位的本地工作流模型永远看不到这个按钮。
 */
// 模型声明了比例能力时按能力过滤；没声明时提供完整常用比例，避免用户选不到刚加的档。
const modelDeclaresRatios = computed(() => hasDurationResolutions(props.model));
const commonRatios = computed(() => modelDeclaresRatios.value ? commonRatioNames.filter(item => props.ratios.includes(item)) : [...commonRatioNames]);
const extraRatios = computed(() => {
  const names = modelDeclaresRatios.value ? extraRatioNames.filter(item => props.ratios.includes(item)) : extraRatioNames;
  return names.filter(item => !commonRatioNames.includes(item));
});
const showRatios = computed(() => commonRatios.value.length + extraRatios.value.length > 0);

function selectResolution(value: string) {
  workflowResolution.value = false;
  resolution.value = value;
}

function applyCustomRatio() {
  const value = customRatio.value.trim();
  const parts = value.split(":").map(part => Number(part.trim()));
  if (parts.length !== 2 || !parts.every(part => Number.isSafeInteger(part) && part > 0)) {
    ElMessage.warning("请输入「宽:高」格式的比例，例如 16:9");
    return;
  }
  const name = `${parts[0]}:${parts[1]}`;
  // 自定义比例只校验格式；模型是否支持由生成请求的实际返回结果告知用户。
  ratio.value = name;
  customRatio.value = "";
}

function ratioStyle(value: string) {
  const [width, height] = value.split(":").map(Number);
  const aspect = width / height;
  if (!Number.isFinite(aspect) || aspect <= 0) return { display: "none" };
  return { width: `${16 * Math.min(aspect, 1)}px`, height: `${16 * Math.min(1 / aspect, 1)}px` };
}
</script>

<style scoped lang="scss">
.ratioShape {
  display: inline-block;
  flex-shrink: 0;
  border: 1px solid currentColor;
  border-radius: 2px;
  box-sizing: border-box;
}

.settingsButton {
  flex-shrink: 0;
  :deep(> span) { gap: 6px; }
}

.generationSettings {
  text-align: left;

  .sectionLabel {
    margin-bottom: 8px;
    color: var(--el-text-color-secondary);
    font-size: 12px;
    font-weight: 500;
  }

  .resolutionHead {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    margin-bottom: 8px;

    .sectionLabel { margin-bottom: 0; }
    .sectionHintInline {
      color: var(--el-text-color-placeholder);
      font-size: 11px;
    }
  }

  > .el-select { margin-bottom: 14px; }

  .resolutionOptions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 2px;

    .resolutionButton {
      height: 30px;
      margin: 0;
      padding: 0 12px;
      color: var(--el-text-color-secondary);
      --el-button-bg-color: var(--el-fill-color-light);
      --el-button-hover-bg-color: var(--el-fill-color);
      --el-button-hover-text-color: var(--el-text-color-primary);
      --el-button-hover-border-color: var(--el-border-color-darker);

      &[aria-pressed="true"] {
        color: var(--el-text-color-primary);
        border-color: var(--el-text-color-regular);
        background: var(--el-fill-color);
      }
    }
  }

  .ratioOptions {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 8px;

    .ratioButton {
      height: 60px;
      margin: 0;
      padding: 8px 4px;
      color: var(--el-text-color-secondary);
      --el-button-bg-color: var(--el-fill-color-light);
      --el-button-hover-bg-color: var(--el-fill-color);
      --el-button-hover-text-color: var(--el-text-color-primary);
      --el-button-hover-border-color: var(--el-border-color-darker);

      &[aria-pressed="true"] {
        color: var(--el-text-color-primary);
        border-color: var(--el-text-color-regular);
        background: var(--el-fill-color);
      }

      .ratioContent {
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 8px;
        font-size: 12px;
      }
    }
  }

  .moreRatios {
    margin-top: 8px;

    .moreToggle {
      margin: 0;
      padding: 0;
      font-size: 12px;
      :deep(> span) { gap: 4px; }
    }

    .moreRatioBody {
      margin-top: 10px;

      .extraRatioOptions { margin-bottom: 10px; }

      .customRatio {
        display: flex;
        align-items: center;
        gap: 8px;

        .el-input { flex: 1; min-width: 0; }
      }
    }
  }

  .audioOption {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 14px;
    .sectionLabel { margin: 0; }
  }

  .settingsNote {
    margin: 14px 0 0;
    padding-top: 12px;
    border-top: 1px solid var(--el-border-color-lighter);
    color: var(--el-text-color-placeholder);
    font-size: 11px;
    line-height: 18px;
  }
}
</style>
