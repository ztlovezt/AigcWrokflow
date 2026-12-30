import type { NodeMediaModel } from "@toonflow/nodes-scaffold/runtime";
import { getVideoRatios } from "@toonflow/providers";

/**
 * 模型没有声明 durationResolutionMap 时的通用档位。
 *
 * ACT: 本地 ComfyUI 工作流模型不声明档位，但请求仍然需要时长与分辨率。
 * 这里给出通用档兜底，且这些档位不会被节点的归一化逻辑清空。
 * 上限：模型真实能力仍由供应商在生成时校验，这里只保证「选得到、选得留得住」。
 */
export const fallbackDurations = [2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30];
export const fallbackResolutions = ["480p", "720p", "1080p"];

/** 模型是否声明了时长/分辨率档位。声明了才按模型能力收敛，没声明则保留用户选择。 */
export function hasDurationResolutions(model?: NodeMediaModel) {
  return (model?.durationResolutionMap ?? []).length > 0;
}

/** 时长档位：模型声明的优先，否则用通用兜底档。重拍片段受可截取区间限制。 */
export function getDurationOptions(model?: NodeMediaModel, retake = false) {
  const declared = [...new Set((model?.durationResolutionMap ?? []).flatMap(item => item.duration))].sort((left, right) => left - right);
  const list = declared.length ? declared : [...fallbackDurations];
  return retake ? list.filter(duration => duration >= 4 && duration <= 30) : list;
}

/** 某个时长下可选的分辨率档位；模型没声明档位时用通用兜底档。 */
export function getResolutionOptions(model?: NodeMediaModel, duration?: number) {
  const rows = model?.durationResolutionMap ?? [];
  const forDuration = duration === undefined
    ? []
    : [...new Set(rows.filter(item => item.duration.includes(duration)).flatMap(item => item.resolution))];
  const list = forDuration.length
    ? forDuration
    : rows.length
      ? [...new Set(rows.flatMap(item => item.resolution))]
      : [...fallbackResolutions];
  return list.sort((left, right) => (Number.parseFloat(left) || Infinity) - (Number.parseFloat(right) || Infinity));
}

/**
 * 当前时长与分辨率下可选的比例。
 * 模型未声明比例能力时，额外保留用户已选的比例（面板提供 21:9 等更多常用比例），
 * 否则刚点选的比例会被收敛掉。
 */
export function getRatioOptions(model: NodeMediaModel | undefined, duration?: number, resolution?: string, current?: string) {
  const ratios = getVideoRatios(model?.durationResolutionMap, duration, resolution);
  if (!hasDurationResolutions(model) && current && !ratios.includes(current)) return [...ratios, current];
  return ratios;
}
