import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// 阶段 4：生产构建切换到现有工作台入口（方案 §12.5 第 1 项）。
// workbench-vue/ 作为并存产物目录继续保留一个验收周期，之后移除。
const OUT_DIR = fileURLToPath(new URL('../core/static/workbench/', import.meta.url))

export default defineConfig({
  plugins: [vue()],
  // 资源基路径 = 构建产物的静态托管路径。
  // 构建目录是 platform/core/static/workbench/，故资源引用必须是
  // /static/workbench/assets/... —— 否则 Django 静态托管会 404。
  base: '/static/workbench/',
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    strictPort: false,
    proxy: {
      // 开发态代理 /api 到 Django；生产态保持同源（构建产物由 Django 静态托管）
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: false,
      },
    },
  },
  build: {
    outDir: OUT_DIR,
    emptyOutDir: true,
    // 报告详情与 SVG 能力按需分包（方案 §2.3）。
    // 注意：element-plus 不得放入数组式 manualChunks——那会把整包入口强制打进 vendor，
    // 破坏按需引入的 tree-shaking（阶段 4 L-1 实测：941 KB vs 按需后大幅下降）。
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-vue': ['vue', 'pinia'],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['tests/**/*.spec.js'],
    // 并行执行时，vite-node 的外部模块缓存会往同一临时目录写同一文件，
    // 在 Windows + fs shim 环境下偶发 EPERM（测试全过但退出码为 1，会误判门禁失败）。
    // 串行执行规避该竞态；本套件规模小，代价可忽略。
    fileParallelism: false,
  },
})
