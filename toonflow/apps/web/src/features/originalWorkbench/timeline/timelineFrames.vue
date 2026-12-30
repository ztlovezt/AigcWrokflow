<template>
  <div class="videoFrames" aria-hidden="true">
    <img
      v-for="frame in frameUrls"
      :key="frame.at"
      :src="frame.url"
      alt=""
      loading="lazy"
      decoding="async"
      draggable="false"
      @error="onFrameError(frame.at)" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";

const props = defineProps<{
  directory: string;
  path: string;
  /** 素材内的起点（秒）。 */
  start?: number;
  /** 片段时长（秒）。 */
  duration?: number;
}>();

const failed = ref<number[]>([]);

/**
 * 取帧位置：时长够长就取首、中、后三帧，否则只取首帧（洋子口径）。
 * 取三帧是让片段卡看起来像一条真实的胶片，而不是只有一张静止画面。
 */
const frameTimes = computed(() => {
  const start = Math.max(0, props.start ?? 0);
  const duration = Math.max(0, props.duration ?? 0);
  const times = duration >= 1 ? [start, start + duration * 0.5, start + duration * 0.85] : [start];
  return times.map(time => Math.round(Math.max(0, Math.min(86400, time)) * 100) / 100);
});

/**
 * 帧地址直指服务端抽帧接口；`<img loading="lazy">` 让浏览器自己按可见性取帧 ——
 * 抽帧要起 FFmpeg，不能一股脑全抽，但也不必自己实现可见性观察。
 */
const frameUrls = computed(() => {
  if (!props.path) return [];
  return frameTimes.value
    .filter(time => !failed.value.includes(time))
    .map(time => ({
      at: time,
      url: `/api/workspaces/media/frame?directory=${encodeURIComponent(props.directory)}&path=${encodeURIComponent(props.path)}&at=${time}`,
    }));
});

function onFrameError(at: number) {
  if (!failed.value.includes(at)) failed.value = [...failed.value, at];
}
</script>

<style scoped>
.videoFrames {
  pointer-events: none;
  display: flex;
  overflow: hidden;
}

.videoFrames img {
  object-fit: cover;
  flex: 1 1 0;
  width: 0;
  min-width: 0;
  height: 100%;
}
</style>
