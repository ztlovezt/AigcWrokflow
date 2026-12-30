/**
 * 前端入口。
 *
 * 约束（方案 §2.3「本地自包含」）：
 *   - 所有运行时资源随构建产物本地提供；无外部字体、CDN 或网络图片依赖；
 *   - Element Plus 主题变量对齐工作台语义色（见 styles/tokens.css）。
 *
 * 阶段 4（L-1 / P2-L1 / P3-L1）：Element Plus 由全量注册改为**按需引入**——
 * 只注册本工作台实际使用的组件与对应样式，vendor chunk 从 944 KB 明显下降；
 * 业务组件零改动，行为由 SPA 等价回归 81 条继续守住。
 */
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import {
  ElAlert,
  ElButton,
  ElCheckbox,
  ElDescriptions,
  ElDescriptionsItem,
  ElDialog,
  ElIcon,
  ElPagination,
  ElProgress,
  ElRadioButton,
  ElRadioGroup,
  ElTable,
  ElTableColumn,
  ElTag,
  ElTooltip,
} from 'element-plus'

import 'element-plus/es/components/alert/style/css.mjs'
import 'element-plus/es/components/button/style/css.mjs'
import 'element-plus/es/components/checkbox/style/css.mjs'
import 'element-plus/es/components/descriptions/style/css.mjs'
import 'element-plus/es/components/dialog/style/css.mjs'
import 'element-plus/es/components/icon/style/css.mjs'
import 'element-plus/es/components/pagination/style/css.mjs'
import 'element-plus/es/components/progress/style/css.mjs'
import 'element-plus/es/components/radio/style/css.mjs'
import 'element-plus/es/components/table/style/css.mjs'
import 'element-plus/es/components/tag/style/css.mjs'
import 'element-plus/es/components/tooltip/style/css.mjs'

import App from './App.vue'
import './styles/tokens.css'

const app = createApp(App)
app.use(createPinia())
for (const comp of [
  ElAlert,
  ElButton,
  ElCheckbox,
  ElDescriptions,
  ElDescriptionsItem,
  ElDialog,
  ElIcon,
  ElPagination,
  ElProgress,
  ElRadioButton,
  ElRadioGroup,
  ElTable,
  ElTableColumn,
  ElTag,
  ElTooltip,
]) {
  app.component(comp.name, comp)
}
app.mount('#app')
