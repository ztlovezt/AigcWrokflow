/**
 * preferencesStore —— 用户偏好（方案 §3.4）。
 *
 * 职责：reducedMotion / 用户暂停偏好。
 * 关键约束：
 *   - 由**宿主页面**控制 SVG 表现，不把脚本写入 SVG；
 *   - 系统「减少动态效果」优先于默认播放（prefers-reduced-motion）。
 *
 * 阶段 1 边界：SMIL 宿主属阶段 3，本阶段仅落地偏好状态的读取与持久化，
 * 不引入任何 SVG 渲染逻辑。
 */
import { defineStore } from 'pinia'

const KEY = 'workbench-prefs'

function readStored() {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? JSON.parse(raw) : {}
  } catch (e) {
    return {}
  }
}

export const usePreferencesStore = defineStore('preferences', {
  state: () => ({
    /** 用户显式暂停动效（手动开关）。 */
    userPaused: false,
    /** 系统级「减少动态效果」——优先于默认播放。 */
    systemReducedMotion: false,
  }),

  getters: {
    /** 最终是否应播放动效：系统减少动态 > 用户暂停 > 默认播放。 */
    motionAllowed(state) {
      if (state.systemReducedMotion) return false
      return !state.userPaused
    },
  },

  actions: {
    init() {
      const stored = readStored()
      this.userPaused = !!stored.userPaused
      if (typeof window !== 'undefined' && window.matchMedia) {
        const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
        this.systemReducedMotion = mq.matches
        const onChange = (e) => {
          this.systemReducedMotion = e.matches
        }
        if (mq.addEventListener) mq.addEventListener('change', onChange)
        else if (mq.addListener) mq.addListener(onChange)
      }
    },
    togglePause() {
      this.userPaused = !this.userPaused
      this.persist()
    },
    persist() {
      try {
        localStorage.setItem(KEY, JSON.stringify({ userPaused: this.userPaused }))
      } catch (e) {
        /* localStorage 不可用时忽略 */
      }
    },
  },
})
