<script setup>
/**
 * N5「派生指标与候选清单」交付物弹层（R26 阶段 1 产物的前端整合）。
 *
 * 归属：Run 列表的 N5 节点（节点卡徽标 / Run 卡片摘要条 / 产物附件区按钮）。
 * 数据源：GET /api/runs/{id}/n5/derive —— 后端只读扫描
 * output/review/<batch>/ 下 _derive_t1_v2.py 产出的三份文件。
 *
 * 硬约束：
 *   - **只读**：本弹层不发起任何写请求，不注册产物、不改节点状态、不推进流程；
 *   - **不另算结论**：集合级指标 / 候选状态分布 / 审计 / 校验全部直接渲染
 *     后端给出的汇总 JSON 分段；候选表格渲染 CSV 原始行，不在前端重排重算；
 *   - 交付物链接按白名单 key 由后端生成，前端不拼裸路径。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { get, post } from '../api/client'
import { fmtSize } from '../utils/format'
import ArtifactRowsPreview from './ArtifactRowsPreview.vue'
import WorkLinkCell from './WorkLinkCell.vue'
import { CANDIDATE_PLAIN_COLS, CANDIDATE_LINK_COLS } from '../constants/n5Columns'

const props = defineProps({
  visible: { type: Boolean, default: false },
  runId: { type: [Number, String], default: null },
})
const emit = defineEmits(['close', 'selected'])

const data = ref(null)
const loading = ref(false)
const failed = ref(false)
const preview = ref(null)
/** 选片状态（阶段 2：N6 人工选片闸门） */
const selectedId = ref('')
const selectBusy = ref(false)
const selectError = ref('')
/** 下载素材（= 发起 N6 深挖，由平台调度下载原视频 + 抽帧） */
const dlBusy = ref(false)
const dlMsg = ref('')
const dlError = ref('')
/** N6 交付物状态（用于「下载深挖视频」直链与状态回显） */
const n6Status = ref(null)
let dlTimer = null

// 候选表列定义在 src/constants/n5Columns.js（独立成文件才能被单测直接引用；
// `<script setup>` 不允许 export）。2026-11-13 起含「作品链接」列 ——
// aweme_url 是 CSV 原始行自带字段，这里只渲染、不在前端拼路径、不重算。

function fmtNum(v) {
  if (v == null || v === '') return '—'
  if (typeof v === 'number') return v.toLocaleString('zh-CN')
  return String(v)
}

const metrics = computed(() => Object.entries(data.value?.metrics || {}))
const statusDist = computed(() =>
  Object.entries(data.value?.candidate_stats?.['按状态分布'] || {}))
const candidateCount = computed(() =>
  data.value?.candidate_stats?.['候选条数'] ?? (data.value?.candidates || []).length)
const files = computed(() => data.value?.files || [])
const scopeRows = computed(() => Object.entries(data.value?.scope || {}))
const checkRows = computed(() => Object.entries(data.value?.checks || {}))

/** 当前选中的候选行（用于顶部已选横幅）。 */
const selectedRow = computed(
  () => (data.value?.candidates || []).find((r) => String(r.aweme_id) === selectedId.value) || null,
)

/**
 * 人工选片（阶段 2 / 梳理文档 §5.2、§六 G-2）：
 * 勾选一条候选 → 写入 Run.params.selected_aweme_id，作为「单条深挖（N6）」的素材。
 * 服务端做候选归属校验（不在候选清单里的 ID 会被拒），前端不绕过。
 */
async function toggleSelect(row) {
  const id = String(row.aweme_id || '').trim()
  if (!id) return
  if (selectedId.value === id) {
    // 再次点击 = 取消选择（需服务端 clear）。
    // 二次确认（2026-11-14）：误点一次就会抹掉 selected_aweme_id，
    // 而它是 N6/N7 交付物与 Run 的关联键 —— 服务端在已产出时也会拒（has_deliverables）。
    const ok = window.confirm(
      '确认取消这条深挖素材的选择吗？\n\n' +
        '若该内容已完成深挖/拉片，取消会让已产出的交付物失去关联（服务端会拦截）。',
    )
    if (!ok) return
    selectBusy.value = true
    selectError.value = ''
    const r = await post(`/runs/${props.runId}/n6/select`, { clear: true })
    selectBusy.value = false
    if (!r || r.blocked) {
      selectError.value = (r && (r.reason_text || r.detail)) || '取消选择失败（后端不可达）'
      return
    }
    selectedId.value = ''
    emit('selected', '')
    return
  }
  selectBusy.value = true
  selectError.value = ''
  const r = await post(`/runs/${props.runId}/n6/select`, { aweme_id: id })
  selectBusy.value = false
  if (!r || r.blocked) {
    selectError.value = (r && (r.reason_text || r.detail)) || '选片失败（后端不可达）'
    return
  }
  selectedId.value = id
  emit('selected', id)
}

watch(
  () => [props.visible, props.runId],
  async ([vis, id]) => {
    if (!vis || id == null) return
    loading.value = true
    failed.value = false
    data.value = null
    preview.value = null
    selectError.value = ''
    dlMsg.value = ''
    dlError.value = ''
    const d = await get(`/runs/${id}/n5/derive`, `n5Derive:${id}`)
    loading.value = false
    if (!d) {
      failed.value = true
      return
    }
    data.value = d
    // 回显已选片（服务端 Run.params.selected_aweme_id）
    const n6 = await get(`/runs/${id}/n6/status`, `n6Status:${id}`)
    n6Status.value = n6
    selectedId.value = (n6 && n6.aweme_id) || ''
  },
  { immediate: true },
)

/**
 * 下载素材（= 发起 N6 单条深挖）。
 *
 * 动作由**前端承接**：点一下就发起，平台调度 scripts/07_media/fetch_video.py
 * 下载原视频并按时长比例抽帧；本弹层轮询执行态，产出后回显「查看深挖结果」
 * 与「下载深挖视频」直链（深挖交付物本身在 N6 节点查看）。
 */
async function downloadMaterial() {
  if (props.runId == null) return
  dlBusy.value = true
  dlError.value = ''
  dlMsg.value = ''
  const r = await post(`/runs/${props.runId}/n6/start`, {})
  dlBusy.value = false
  if (!r || r.blocked) {
    dlError.value =
      (r && (r.reason_text || r.reason || r.detail)) || '发起深挖失败（后端不可达）'
    return
  }
  dlMsg.value = '已开始下载素材（下载 + 抽帧约 1–3 分钟），完成后此处出现下载链接。'
  pollDownload()
}

/** 轮询执行态：结束即停表并刷新 N6 交付物状态。 */
function pollDownload() {
  stopDownloadPoll()
  dlTimer = setInterval(async () => {
    const st = await get(`/runs/${props.runId}/n6/exec-status`, `n6Exec:${props.runId}`)
    if (!st || !st.running) {
      stopDownloadPoll()
      const n6 = await get(`/runs/${props.runId}/n6/status`, `n6Status:${props.runId}`)
      n6Status.value = n6
      if (st && st.phase === 'failed') {
        dlError.value = `深挖失败：${st.error || '未知原因'}`
        dlMsg.value = ''
      } else if (n6 && n6.available) {
        dlMsg.value = '深挖完成：帧清单与下载入口已就绪。'
      }
    }
  }, 2000)
}

function stopDownloadPoll() {
  if (dlTimer) {
    clearInterval(dlTimer)
    dlTimer = null
  }
}

onBeforeUnmount(stopDownloadPoll)

function openPreview(f) {
  if (!f.rows_url) return
  preview.value = { label: f.label, filename: f.filename, rowsUrl: f.rows_url }
}
</script>

<template>
  <div v-if="visible" class="n5-modal" @click.self="emit('close')">
    <div class="n5-box" role="dialog" aria-modal="true" aria-label="N5 派生指标与候选清单">
      <span class="n5-close" @click="emit('close')">×</span>
      <h3>派生指标与候选清单（N5）</h3>
      <div class="muted n5-sub">
        Run #{{ runId }} · 批次 <code>{{ data?.batch || '—' }}</code> ·
        只读回看，不注册产物、不推进节点
      </div>

      <div v-if="loading" class="empty">加载中…</div>
      <div v-else-if="failed" class="empty">取不到 N5 交付物（后端不可达）</div>
      <div v-else-if="data && !data.available" class="n5-none">
        {{ data.reason_text || '暂无 N5 派生交付物' }}
        <div class="muted" style="margin-top: 6px; font-size: 11px">
          需先完成 N4.5 产物分析，再运行阶段 1 的派生脚本产出三份文件。
        </div>
      </div>

      <template v-else-if="data">
        <!-- ① 集合级指标：逐项渲染汇总 JSON，不重算 -->
        <div class="n5-sec">
          <h4>集合级指标 <span class="muted">（来自派生汇总口径，与 N4.5 同源）</span></h4>
          <div class="n5-metrics">
            <div v-for="([k, v], i) in metrics" :key="k" class="n5-metric">
              <span class="nm-k">{{ k }}</span>
              <span class="nm-v">{{ fmtNum(v) }}</span>
            </div>
          </div>
        </div>

        <!-- ② 候选清单：状态分布 + 原始行 -->
        <div class="n5-sec">
          <h4>候选清单（{{ candidateCount }} 条）</h4>
          <div class="n5-chips">
            <span v-for="([k, v], i) in statusDist" :key="k" class="n5-chip">
              {{ k }} <b>{{ v }}</b>
            </span>
          </div>
          <el-table :data="data.candidates || []" border size="small" max-height="330"
                    v-if="(data.candidates || []).length">
            <!-- 选片列（阶段 2）：勾选一条候选，作为「单条深挖（N6）」的素材 -->
            <el-table-column label="选为深挖素材" width="96" align="center" fixed="left">
              <template #default="{ row }">
                <el-checkbox
                  :model-value="selectedId === String(row.aweme_id || '')"
                  :disabled="selectBusy"
                  :data-select-aweme="row.aweme_id"
                  @change="toggleSelect(row)"
                />
              </template>
            </el-table-column>
            <el-table-column type="index" label="#" width="46" />
            <el-table-column
              v-for="c in CANDIDATE_PLAIN_COLS"
              :key="c.prop"
              :prop="c.prop"
              :label="c.label"
              :min-width="c.width"
              show-overflow-tooltip
            />
            <!-- 作品链接：渲染 CSV 原始行的 aweme_url（后端已给，前端不拼路径）。
                 用 WorkLinkCell 与报告「原帖」列保持同一组件、同一纪律。 -->
            <el-table-column
              v-for="c in CANDIDATE_LINK_COLS"
              :key="c.prop"
              :label="c.label"
              :min-width="c.width"
            >
              <template #default="{ row }">
                <WorkLinkCell :row="{ aweme_url: row[c.prop] }" />
              </template>
            </el-table-column>
          </el-table>
          <div v-else class="muted" style="font-size: 11px">本批未产出候选行。</div>

          <!-- 选片说明（阶段 2）：明确告知选中后的用途与去向 -->
          <div class="n5-select-note">
            <b>选片说明：</b>勾选一条候选后，该内容将作为
            <b>「单条深挖（下载抽帧）」</b>的素材——平台据此下载原视频并按时长比例抽取 9 帧，
            产出「视频 + 帧目录 + 抽帧清单」，供下一步「拉片表与生产 brief（N7）」逐帧填写。
            <br />
            <span class="muted">
              选片是你的业务判断（是不是同赛道？值不值得花 30 分钟拆？）；
              服务端会校验该内容确实在本批候选清单内，不会选到清单之外的作品。
              再次点击已勾选的内容可取消选择。
            </span>
          </div>

          <!-- 已选横幅 -->
          <div v-if="selectedRow" class="n5-picked">
            <span class="np-label">已选为深挖素材</span>
            <span class="np-id">{{ selectedRow.aweme_id }}</span>
            <span class="np-title">{{ selectedRow.title }}</span>
            <span class="muted" style="font-size: 11.5px">
              · 分组 {{ selectedRow['分组'] }} · 依据 {{ selectedRow['入选依据'] }}
            </span>
            <!-- 下载素材：前端承接这个动作——发起 N6 深挖（下载原视频 + 抽帧） -->
            <a
              v-if="n6Status && n6Status.available && n6Status.video && n6Status.video.exists"
              class="np-dl"
              :href="n6Status.video.url"
              download
              title="下载深挖后的原视频"
            >
              下载深挖视频
            </a>
            <button
              v-else
              id="btn-download-material"
              class="btn sm np-btn"
              :disabled="dlBusy"
              :data-download-material="selectedRow.aweme_id"
              title="下载这条素材的原视频并按时长比例抽帧（平台调度 N6）"
              @click="downloadMaterial"
            >
              {{ dlBusy ? '正在发起…' : '下载素材' }}
            </button>
          </div>
          <div v-if="dlMsg" class="n5-dl-msg">{{ dlMsg }}</div>
          <div v-if="dlError" class="n5-select-err">⚠️ {{ dlError }}</div>
          <div v-if="selectError" class="n5-select-err">⚠️ {{ selectError }}</div>

          <p class="muted n5-note">
            每条候选都带「入选依据」、来源分组与作品链接；完整 21 列请下载或用下方「预览」查看。
            选中后到「单条深挖（N6）」步骤即可看到该内容的深挖进度与抽帧结果。
          </p>
        </div>

        <!-- ③ 三份交付物：下载 + CSV 行级只读预览 -->
        <div class="n5-sec">
          <h4>交付物（{{ files.length }} 份）</h4>
          <div v-for="f in files" :key="f.key" class="n5-file">
            <span class="nf-label">{{ f.label }}</span>
            <template v-if="f.exists">
              <a :href="f.download_url" download :title="`下载 ${f.filename}`">{{ f.filename }}</a>
              <span class="muted nf-meta">
                <template v-if="f.rows != null">{{ f.rows }} 行</template>
                <template v-if="f.size_bytes != null"> · {{ fmtSize(f.size_bytes) }}</template>
              </span>
              <button v-if="f.rows_url" class="btn sm ghost nf-preview"
                      :title="`预览 ${f.label} 的数据行`" @click="openPreview(f)">预览</button>
            </template>
            <span v-else class="nf-bad" title="文件已不在磁盘">附件已失效</span>
            <div class="muted nf-desc">{{ f.desc }}</div>
          </div>
        </div>

        <!-- ④ 口径与校验（可折叠，避免主视图被长文本占满） -->
        <details class="n5-sec n5-details">
          <summary>口径说明与校验（{{ scopeRows.length + checkRows.length }} 项）</summary>
          <div v-for="([k, v], i) in scopeRows" :key="'s' + k" class="n5-kv">
            <span>{{ k }}</span><span>{{ v }}</span>
          </div>
          <div v-for="([k, v], i) in checkRows" :key="'c' + k" class="n5-kv">
            <span>{{ k }}</span><span>{{ v }}</span>
          </div>
        </details>
      </template>

      <!-- CSV 行级预览（只读，复用既有分页 + 关键字筛选组件） -->
      <div v-if="preview" class="n5-pv" @click.self="preview = null">
        <div class="n5-pv-box" role="dialog" aria-modal="true" aria-label="N5 数据行预览">
          <div class="n5-pv-head">
            <h4>数据行预览 · {{ preview.label }}</h4>
            <span class="muted">{{ preview.filename }}</span>
            <span class="n5-close" @click="preview = null">×</span>
          </div>
          <ArtifactRowsPreview :key="preview.rowsUrl" :rows-url="preview.rowsUrl" />
          <p class="muted n5-note">只读预览：分页与筛选都走后端逐行扫描，不会把整文件读入前端。</p>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.n5-modal {
  position: fixed; inset: 0; z-index: 55;
  background: rgba(20, 18, 14, 0.45);
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.n5-box {
  background: var(--card); border-radius: 12px;
  width: 100%; max-width: 1040px; max-height: 88vh; overflow: auto; padding: 18px 20px;
}
.n5-box h3 { font-size: 16px; margin-bottom: 4px; }
.n5-sub { font-size: 11px; margin-bottom: 10px; }
.n5-close { float: right; cursor: pointer; color: var(--muted); font-size: 20px; line-height: 1; }
.n5-none { padding: 16px; border-radius: 8px; background: var(--amber-bg); color: var(--amber); font-size: 12px; }
.n5-sec { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--line); }
.n5-sec h4 { font-size: 13px; margin-bottom: 8px; color: var(--blue); font-weight: 700; }
.n5-sec h4 .muted { font-size: 11px; font-weight: 400; }
.n5-metrics { display: grid; grid-template-columns: repeat(auto-fill, minmax(132px, 1fr)); gap: 8px; }
.n5-metric {
  display: flex; flex-direction: column; gap: 2px;
  padding: 7px 9px; border-radius: 8px;
  background: var(--gray-bg); border: 1px solid var(--line);
}
.nm-k { font-size: 11px; color: var(--muted); }
.nm-v { font-size: 15px; font-weight: 700; color: var(--text); }
.n5-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.n5-chip {
  font-size: 11px; padding: 2px 9px; border-radius: 10px;
  background: var(--purple-bg); color: var(--purple); border: 1px solid var(--line);
}
.n5-chip b { color: var(--blue); }
.n5-file {
  display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px;
  padding: 5px 0; font-size: 12px; border-bottom: 1px dashed var(--line);
}
.n5-file:last-child { border-bottom: none; }
.nf-label {
  flex: none; padding: 0 7px; border-radius: 8px; font-size: 10px; font-weight: 600;
  background: var(--amber-bg); color: var(--amber);
}
.n5-file a { color: var(--blue); text-decoration: none; border-bottom: 1px dashed var(--blue); word-break: break-all; }
.n5-file a:hover { background: var(--blue-bg); border-bottom-style: solid; }
.nf-meta { font-size: 11px; white-space: nowrap; }
.nf-preview { margin-left: auto; }
.nf-bad { color: var(--red); font-size: 11px; }
.nf-desc { flex-basis: 100%; font-size: 11px; line-height: 1.6; }
.n5-note { font-size: 11px; margin-top: 8px; line-height: 1.7; }
/* 选片说明与已选横幅（阶段 2） */
.n5-select-note {
  margin-top: 8px; padding: 8px 10px; border-radius: 8px;
  background: var(--blue-bg); border: 1px solid var(--blue);
  font-size: 11.5px; line-height: 1.75; color: var(--text);
}
.n5-picked {
  display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap;
  margin-top: 8px; padding: 6px 10px; border-radius: 8px;
  background: var(--green-bg); border: 1px solid var(--green);
  font-size: 12px;
}
.np-label { flex: none; font-size: 10.5px; font-weight: 700; color: var(--green); }
.np-id { font-family: Consolas, monospace; font-size: 11.5px; color: var(--text); }
.np-title { font-size: 12px; color: var(--text); max-width: 320px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.np-btn { margin-left: auto; flex: none; }
.np-dl {
  margin-left: auto; flex: none; font-size: 11.5px; color: var(--green);
  text-decoration: none; border-bottom: 1px dashed var(--green);
}
.np-dl:hover { background: var(--green-bg); border-bottom-style: solid; }
.n5-dl-msg { margin-top: 6px; font-size: 11.5px; color: var(--green); }
.n5-select-err { margin-top: 6px; font-size: 12px; color: var(--red); }
.n5-details summary { cursor: pointer; font-size: 13px; font-weight: 700; color: var(--blue); }
.n5-kv { display: flex; gap: 12px; font-size: 11px; padding: 3px 0; line-height: 1.6; }
.n5-kv span:first-child { flex: none; width: 150px; color: var(--muted); }
.n5-pv {
  position: fixed; inset: 0; z-index: 60;
  background: rgba(20, 18, 14, 0.45);
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.n5-pv-box {
  background: var(--card); border-radius: 12px;
  width: 100%; max-width: 1040px; max-height: 86vh; overflow: auto; padding: 16px 18px;
}
.n5-pv-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 8px; }
.n5-pv-head h4 { font-size: 14px; font-weight: 700; }
.n5-pv-head .muted { font-size: 11px; word-break: break-all; }
.n5-pv-head .n5-close { margin-left: auto; float: none; }
@media (max-width: 560px) {
  .n5-metrics { grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); }
  .n5-kv span:first-child { width: 110px; }
}
</style>
