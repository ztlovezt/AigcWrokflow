import { computed, type Ref } from "vue";
import type { NodeInputValue } from "@toonflow/nodes-scaffold/values";

/** 内嵌式本地参考：文件已存在于工作区，节点只保存相对路径，不依赖连线。 */
export type LocalReference = {
  id: string;
  name: string;
  dataType: "IMAGE" | "AUDIO";
  url: string;
  mimeType: string;
};

/** 本地参考在引用列表中的占位来源标记，用于与连线参考区分。 */
export const localReferenceSource = "local";

/** 参考项可携带的显示名；连线参考由源节点提供标签，本地参考用文件名。 */
export type LabeledReferenceValue = NodeInputValue & { label?: string };

export function isLocalReference(item: NodeInputValue) {
  return item.source === localReferenceSource;
}

/** 本地参考的引用键与连线引用同构，便于复用同一套排序与去重逻辑。 */
export function localReferenceKey(item: { source: string; sourceHandle: string }) {
  return encodeURIComponent(JSON.stringify([item.source, item.sourceHandle]));
}

/** 把本地参考转成引用列表用的输入项；source 固定为 local，sourceHandle 承载本地 id。 */
export function toLocalInputValue(reference: LocalReference): LabeledReferenceValue {
  return {
    dataType: reference.dataType,
    value: { url: reference.url, mimeType: reference.mimeType },
    source: localReferenceSource,
    sourceHandle: reference.id,
    label: reference.name,
  };
}

/**
 * 管理节点数据里的内嵌式本地参考。
 * 引用编号由调用方与连线参考合并后统一分配，这里只负责存取与类型过滤。
 */
export function useLocalReferences(data: Ref<{ localReferences?: LocalReference[] }>) {
  const references = computed(() => data.value.localReferences ?? []);
  const images = computed(() => references.value.filter(item => item.dataType === "IMAGE"));
  const audios = computed(() => references.value.filter(item => item.dataType === "AUDIO"));

  function setReferences(items: LocalReference[]) {
    data.value.localReferences = items;
  }

  function addReferences(items: LocalReference[]) {
    setReferences([...references.value, ...items]);
  }

  function removeReference(id: string) {
    setReferences(references.value.filter(item => item.id !== id));
  }

  return { references, images, audios, setReferences, addReferences, removeReference };
}
