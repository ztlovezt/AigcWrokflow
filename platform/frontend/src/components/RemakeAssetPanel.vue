<script setup>
/**
 * RemakeAssetPanel —— R3「资产就绪：槽位绑定」的展开面板（2026-11-29）。
 *
 * **归属**：登记资产是 R3 的输入 → 挂在 R3 节点，点击 R3 卡片才展开。
 * 呈现范式**对齐 R1「深度拆解与人工复核」的展开效果**（`RemakePanel.vue`）：
 *   · 上半：**表格**（已登记资产逐条列出，事实来自后端 `/remake/status`）
 *   · 下半：**确认项**（登记表单：结论式的字段行 + 提交按钮）
 *
 * 口径纪律：
 *   - **前端不做本地判定**：「可用/不可用」由后端 `asset.usable` 给；
 *   - 登记是**不可变事实的登记**（同一 asset_id 不覆盖）——失败原因由后端给；
 *   - 槽位枚举与页面原表单一致（subject / setting / props）。
 */
import { computed, ref, watch } from 'vue'
import { get, post } from '../api/client'

const props = defineProps({
  runId: { type: [Number, String], default: null },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['updated'])

const assets = ref([])
const loading = ref(false)
const failed = ref(false)
const busy = ref(false)
const msg = ref('')
const err = ref('')
const errCode = ref('')

/** 登记表单（**默认值一律不给**——同 N1 复核口径：不预填等于替人填）。 */
const form = ref({
  asset_id: '', asset_type: 'character', origin: 'ref_frames',
  path: '', slot: 'subject', views: 'front', material_class: 'own',
})

const ASSET_SLOTS = [
  { value: 'subject', label: 'subject · 身份' },
  { value: 'setting', label: 'setting · 场景' },
  { value: 'props', label: 'props · 道具' },
]
const ASSET_ORIGINS = [
  { value: 'ref_frames', label: 'A 参考片自带帧' },
  { value: 'own', label: 'B 自有素材' },
  { value: 'external_gen', label: 'C 外部生图（默认拒绝）' },
]

async function load() {
  if (props.runId == null) { assets.value = []; return }
  loading.value = true
  failed.value = false
  const d = await get(`/runs/${props.runId}/remake/status`, `remakeStatus:${props.runId}`)
  loading.value = false
  if (!d || d.__error) { failed.value = true; assets.value = []; return }
  assets.value = d.assets || []
}

watch(() => props.runId, load, { immediate: true })

/** 已登记资产按槽位归类（R3 按槽位绑定资产，槽位是主维度）。 */
const rows = computed(() =>
  (assets.value || []).map((a) => ({
    asset_id: a.asset_id,
    asset_type: a.asset_type,
    origin: a.origin,
    slot: a.slot || '未指定槽位',
    sha256: (a.content_sha256 || '').slice(0, 12),
    usable: !!a.usable,
    material_class: a.material_class,
  })))

async function submit() {
  if (!form.value.asset_id || !form.value.path) {
    errCode.value = 'asset_fields_required'
    err.value = '资产 id 与路径都要填（资产是不可变事实，登记后不覆盖）'
    return
  }
  busy.value = true
  msg.value = ''
  err.value = ''
  errCode.value = ''
  const r = await post(`/runs/${props.runId}/remake/assets`, {
    asset_id: form.value.asset_id.trim(),
    asset_type: form.value.asset_type,
    path: form.value.path.trim(),
    origin: form.value.origin,
    views: [form.value.views],
    slot: form.value.slot,
    role: form.value.slot === 'subject' ? '身份参考图' : '场景参考图',
    material_class: form.value.material_class,
  })
  busy.value = false
  if (!r || r.blocked) {
    errCode.value = (r && r.reason_code) || 'backend_unreachable'
    err.value = (r && (r.reason_text || r.detail)) || '登记失败（后端不可达）'
    return
  }
  msg.value = `已登记资产 ${r.asset?.asset_id || form.value.asset_id}`
  // 表单清空（避免重复提交同一条）
  form.value = { ...form.value, asset_id: '', path: '' }
  emit('updated', r)
  await load()
}
</script>

<template>
  <div class="rap" data-cp-assets data-rnd-assets>
    <!-- ① 已登记资产（表格 · 对齐 R1 复核包表格的排布） -->
    <div class="rp-report" data-rap-report>
      <div class="rr-head">
        已登记资产（{{ rows.length }} 条）
        <span class="muted" style="font-weight: 400">
          来源优先级：A 参考片自带帧 → B 自有素材 → C 外部生图（默认拒绝）
        </span>
      </div>
      <div v-if="loading && !rows.length" class="muted" style="font-size: 12px">读取资产清单…</div>
      <div v-else-if="failed" class="muted" style="font-size: 12px">资产清单取不到（后端不可达）</div>
      <div v-else-if="!rows.length" class="muted" style="font-size: 12px">
        还没有登记资产（下面登记，或让 R3 自动取 N6 抽帧）
      </div>
      <div v-else class="rr-table-wrap" data-cp-asset-list>
        <table class="rr-table">
          <thead>
            <tr><th>资产 id</th><th>类型</th><th>来源</th><th>槽位</th><th>哈希</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.asset_id" :class="{ need: !r.usable }"
                :data-asset-row="r.asset_id">
              <td><b>{{ r.asset_id }}</b></td>
              <td>{{ r.asset_type }}</td>
              <td>{{ r.origin }}</td>
              <td>{{ r.slot }}</td>
              <td><code>{{ r.sha256 }}</code></td>
              <td>
                <span class="st" :class="r.usable ? 'DONE' : 'BLOCKED'">
                  {{ r.usable ? '可用' : '不可用' }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ② 登记资产（确认项 · 对齐 R1 复核表单的字段行 + 提交） -->
    <div class="rp-form" data-rap-form>
      <div class="rf-toolbar">
        <b>登记资产</b>
        <span class="muted" style="font-weight: 400">
          资产是不可变事实：同一 id 不覆盖，登记后即钉住哈希
        </span>
        <span class="spacer"></span>
        <span v-if="msg" class="rf-ok">{{ msg }}</span>
        <span v-if="err" class="rf-err" data-rap-error>⚠️ <b>{{ errCode }}</b> · {{ err }}</span>
      </div>

      <div class="rf-row">
        <label class="rf-field">
          <span>资产 id</span>
          <input v-model="form.asset_id" data-asset-id placeholder="AST-SUBJ-01" />
        </label>
        <label class="rf-field">
          <span>类型</span>
          <select v-model="form.asset_type" data-asset-type>
            <option value="character">character · 人物</option>
            <option value="scene">scene · 场景</option>
            <option value="prop">prop · 道具</option>
          </select>
        </label>
        <label class="rf-field">
          <span>来源</span>
          <select v-model="form.origin" data-asset-origin>
            <option v-for="o in ASSET_ORIGINS" :key="o.value" :value="o.value">{{ o.label }}</option>
          </select>
        </label>
        <label class="rf-field">
          <span>槽位</span>
          <select v-model="form.slot" data-asset-slot>
            <option v-for="s in ASSET_SLOTS" :key="s.value" :value="s.value">{{ s.label }}</option>
          </select>
        </label>
      </div>

      <div class="rf-row">
        <label class="rf-field wide">
          <span>路径（工作区相对路径）</span>
          <input v-model="form.path" data-asset-path placeholder="out/.../refs/frame.jpg" />
        </label>
      </div>

      <div class="rf-actions">
        <button class="btn primary sm" data-asset-submit
                :disabled="busy || disabled || runId == null" @click="submit">
          {{ busy ? '登记中…' : '登记资产' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rap { display: flex; flex-direction: column; gap: 12px; }
/* 表格与确认项的样式**沿用 R1 复核面板的类名与视觉**
   （rp-report / rr-table / rp-form / rf-field …）——同一套版式。 */
.rp-report { border: 1px solid var(--line); border-radius: 8px; padding: 9px 11px; background: var(--card); }
.rr-head { font-size: 12px; font-weight: 700; margin-bottom: 6px; display: flex; gap: 8px; flex-wrap: wrap; }
.rr-table-wrap { overflow-x: auto; }
.rr-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.rr-table th, .rr-table td {
  border-bottom: 1px solid var(--line);
  padding: 4px 6px;
  text-align: left;
  vertical-align: top;
}
.rr-table th { color: var(--muted); font-weight: 600; }
.rr-table tr.need { background: var(--amber-bg); }
.rp-form { border: 1px solid var(--line); border-radius: 8px; padding: 10px 12px; background: var(--bg); }
.rf-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.rf-row { display: flex; gap: 10px; flex-wrap: wrap; }
.rf-field { display: flex; flex-direction: column; gap: 3px; flex: 1; min-width: 140px; }
.rf-field.wide { min-width: 220px; }
.rf-field span { font-size: 11px; color: var(--muted); }
.rf-field input, .rf-field select, .rf-field textarea {
  border: 1px solid var(--line);
  border-radius: 6px;
  padding: 4px 8px;
  font-size: 12px;
  font-family: inherit;
}
.rf-actions { margin-top: 8px; }
.rf-ok { font-size: 12px; color: var(--green); }
.rf-err { font-size: 12px; color: var(--red); }
.st { font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 8px; }
.st.DONE { background: var(--green-bg); color: var(--green); }
.st.BLOCKED { background: var(--amber-bg); color: var(--amber); }
</style>
