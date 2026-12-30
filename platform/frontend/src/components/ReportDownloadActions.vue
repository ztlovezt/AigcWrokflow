<script setup>
/**
 * ReportDownloadActions —— 报告、结构化结果、统计明细下载（方案 §3.1）。
 *
 * 约束：
 *   - 保持白名单与路径安全——只渲染后端给出的、available=true 的已知产物链接；
 *   - 产物失效时给**文本提示**，不渲染死链（§5.3「附件失效时显示真实错误」）；
 *   - 下载是**独立的显式动作**——打开预览不自动触发下载（§5.1）。
 */
import { computed } from 'vue'

const props = defineProps({
  downloads: { type: Array, default: () => [] },
})

const items = computed(() => props.downloads || [])
const available = computed(() => items.value.filter((x) => x.available))
const unavailable = computed(() => items.value.filter((x) => !x.available))
</script>

<template>
  <div class="downloads">
    <span class="label">下载</span>
    <template v-if="available.length">
      <a
        v-for="d in available"
        :key="d.key"
        class="dl-btn"
        :href="d.url"
        download
      >{{ d.label }}</a>
    </template>
    <span v-else class="muted">（本批次产物均已失效）</span>

    <span v-for="d in unavailable" :key="'x' + d.key" class="missing">
      {{ d.label }}已失效
    </span>
  </div>
</template>

<style scoped>
.downloads { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.label { font-size: 12px; color: var(--muted); }
.dl-btn {
  display: inline-block;
  padding: 4px 12px;
  border-radius: 6px;
  border: 1px solid var(--blue);
  color: var(--blue);
  background: #fff;
  font-size: 12.5px;
  text-decoration: none;
  font-weight: 600;
}
.dl-btn:hover { background: var(--blue-bg); }
.missing { font-size: 11.5px; color: var(--red); }
</style>
