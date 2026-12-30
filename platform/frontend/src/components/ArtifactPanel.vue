<script setup>
/**
 * 产物附件面板（方案 §3.1 ArtifactPanel）。
 *
 * 约束（§7 T1-20 中文附件语义）：
 *   - 中文附件名与「?」说明**只读后端** type_label / type_desc，前端不另写解释；
 *   - 工程名（contents/comments）降为次要位；
 *   - exists=false → 显示「附件已失效」文本，**不渲染死链**；
 *   - 下载走 artifact id 链接，路径安全由后端保证。
 */
import { computed } from 'vue'
import { fmtSize } from '../utils/format'

const props = defineProps({
  artifacts: { type: Array, default: () => [] },
  max: { type: Number, default: 0 }, // 0 = 不限
  owner: { type: String, default: '' },
})
const emit = defineEmits(['more', 'preview'])

/** 「?」说明：按 type 去重，内容来自后端 type_desc。 */
const helpRows = computed(() => {
  const seen = new Set()
  const rows = []
  for (const a of props.artifacts || []) {
    if (seen.has(a.type)) continue
    seen.add(a.type)
    if (!a.type_desc) continue
    rows.push({
      key: a.type,
      label: a.type_label || a.type,
      type: a.type,
      desc: a.type_desc,
    })
  }
  return rows
})

const shown = computed(() => {
  const list = props.artifacts || []
  return props.max > 0 ? list.slice(0, props.max) : list
})
const restCount = computed(() => (props.artifacts || []).length - shown.value.length)
</script>

<template>
  <div v-if="(artifacts || []).length" class="arts">
    <div v-for="(a, i) in shown" :key="a.id ?? i" class="art">
      <!-- 失效态：给状态说明，不渲染点了没反应的链接 -->
      <template v-if="a.exists === false">
        <span class="atype" :class="a.type">{{ a.type_label || a.type || '附件' }}</span>
        <span class="abad" title="文件已不在磁盘（可能被清理或移动）">附件已失效</span>
        <span class="ameta">{{ a.filename || '' }}</span>
      </template>
      <template v-else>
        <span class="atype" :class="a.type" :title="a.type_desc || ''">
          {{ a.type_label || a.type || '附件' }}
        </span>
        <a :href="a.download_url || '#'" download :title="`下载 ${a.filename || ''}`">
          {{ a.filename || a.path || '附件' }}
        </a>
        <span v-if="a.count_label || a.line_count != null || a.size_bytes != null" class="ameta">
          <template v-if="a.count_label">{{ a.count_label }}</template>
          <template v-else-if="a.line_count != null">{{ a.line_count }} 行</template>
          <template v-if="(a.count_label || a.line_count != null) && a.size_bytes != null"> · </template>
          <template v-if="a.size_bytes != null">{{ fmtSize(a.size_bytes) }}</template>
        </span>
        <!-- 只读行级预览：看得到真实数据行，不用先下载再打开 -->
        <button
          v-if="a.id != null"
          class="art-preview"
          :data-preview-artifact="a.id"
          :title="`预览 ${a.filename || ''} 的数据行`"
          @click.prevent="emit('preview', a)"
        >
          预览
        </button>
        <span class="ameta" :title="`工程字段名：${a.type}`">{{ a.type }}</span>
      </template>
    </div>

    <div v-if="restCount > 0" class="art-more">
      还有 {{ restCount }} 份 ·
      <a href="#" @click.prevent="emit('more', owner)">展开全部</a>
    </div>
  </div>
</template>

<style scoped>
.arts { margin-top: 6px; border-top: 1px dashed var(--line); padding-top: 5px; }
.art {
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-wrap: wrap;
  padding: 2px 0;
  font-size: 11px;
  line-height: 1.5;
}
.atype {
  flex: none;
  padding: 0 6px;
  border-radius: 8px;
  font-size: 10px;
  font-weight: 600;
  background: var(--purple-bg);
  color: var(--purple);
}
.atype.contents { background: var(--blue-bg); color: var(--blue); }
.atype.comments { background: var(--green-bg); color: var(--green); }
.atype.derived { background: var(--amber-bg); color: var(--amber); }
a {
  color: var(--blue);
  text-decoration: none;
  border-bottom: 1px dashed var(--blue);
  word-break: break-all;
  overflow-wrap: anywhere;
}
a:hover { background: var(--blue-bg); border-bottom-style: solid; }
.ameta { color: var(--muted); white-space: nowrap; }
.art-preview {
  flex: none;
  padding: 0 7px;
  border-radius: 8px;
  border: 1px solid var(--blue);
  background: var(--blue-bg);
  color: var(--blue);
  font-size: 10px;
  font-family: inherit;
  font-weight: 600;
  cursor: pointer;
  line-height: 1.6;
}
.art-preview:hover { background: var(--blue); color: #fff; }
.abad { color: var(--red); font-style: normal; }
.abad .atype { background: var(--red-bg); color: var(--red); }
.art-more { margin-top: 3px; font-size: 11px; }
.art-more a { color: var(--blue); text-decoration: none; border-bottom: 1px dashed var(--blue); }
.art-more a:hover { background: var(--blue-bg); }

@media (max-width: 560px) {
  .art { gap: 4px; }
  .ameta { white-space: normal; }
}
</style>
