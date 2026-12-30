<script setup>
/**
 * WorkLinkCell —— 作品的原帖入口（打开作品详情页）。
 *
 * 2026-11-13 变更：原先此处同时渲染「打开原帖｜打开内容」两个入口，
 * 但两者功能实质重合（内容直链指向的就是同一条作品的视频），
 * 且内容直链是抖音 CDN 的**带签名一次性链接**（Referer 防盗链 + 时效），
 * 稳定性远不如详情页 —— 故按决定**只保留「原帖」一列**，内容直链不再呈现。
 *
 * 为什么仍然抽成独立组件：
 *   Element Plus 的 `el-table-column` 作用域插槽在 jsdom 下拿不到 `row`
 *   （`Cannot destructure property 'row' of 'undefined'`），
 *   链接渲染逻辑放在组件里才能做真正的单元测试。
 *
 * 数据来源：`aweme_url` = `https://www.douyin.com/video/{aweme_id}`
 * （作品详情页，不经 CDN，不受 Referer 防盗链影响，长期有效）。
 */
defineProps({
  /** 一行作品：{ aweme_id, title, aweme_url } */
  row: { type: Object, default: () => ({}) },
})
</script>

<template>
  <span class="work-links">
    <a
      v-if="row.aweme_url"
      :href="row.aweme_url"
      target="_blank"
      rel="noopener"
      title="打开作品详情页">打开原帖</a>
    <span v-else class="dim">—</span>
  </span>
</template>

<style scoped>
.work-links {
  white-space: nowrap;
}
.work-links a {
  color: var(--blue);
  cursor: pointer;
}
</style>
