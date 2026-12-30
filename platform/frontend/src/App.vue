<script setup>
/**
 * 应用根组件 —— 只挂载工作台页面。
 * 单页应用，不引入 Vue Router（方案 §4.7：本期不引入新导航）。
 */
import WorkbenchPage from './views/WorkbenchPage.vue'
</script>

<template>
  <WorkbenchPage />
</template>
