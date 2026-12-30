<template>
  <section class="cinedanceReview" aria-label="S09 CINEDANCE 三轮复核">
    <header class="reviewHeader">
      <strong class="reviewTitle">CINEDANCE 三轮复核</strong>
      <span class="reviewModel" v-if="modelLabel">{{ modelLabel }}</span>
    </header>

    <nav class="reviewTabs" role="tablist" aria-label="复核轮次">
      <button
        v-for="round in rounds"
        :key="round.key"
        class="reviewTab"
        :class="{ reviewTabActive: activeRound === round.key }"
        role="tab"
        type="button"
        :aria-selected="activeRound === round.key"
        @click="activeRound = round.key">
        <span class="reviewTabName">{{ round.name }}</span>
        <span class="reviewTabState">{{ roundState(round.key) }}</span>
      </button>
    </nav>

    <p class="reviewHint">{{ activeRoundHint }}</p>

    <!-- ① 镜头规划 -->
    <div v-show="activeRound === 'planning'" class="reviewBody">
      <div class="reviewBlock" v-if="timingAudit">
        <h4 class="reviewBlockTitle">一、时长复核（04 预算 → 05 初估 → 09 逐镜终估）</h4>
        <table class="reviewTable">
          <thead>
            <tr><th>场次</th><th>04 预算</th><th>05 初估</th><th>09 复核</th><th>说明</th></tr>
          </thead>
          <tbody>
            <tr v-for="row in timingAudit.rows ?? []" :key="row.scene_id">
              <td>{{ row.scene_id }}</td>
              <td>{{ sec(row.budget_sec) }}</td>
              <td>{{ sec(row.initial_sec) }}</td>
              <td>{{ sec(row.final_sec) }}</td>
              <td class="reviewCellWrap">{{ row.note || "—" }}</td>
            </tr>
          </tbody>
          <tfoot v-if="(timingAudit.rows ?? []).length">
            <tr>
              <td>合计</td>
              <td>{{ sec(timingAudit.total_budget_sec) }}</td>
              <td>{{ sec(timingAudit.total_initial_sec) }}</td>
              <td>{{ sec(timingAudit.total_final_sec) }}</td>
              <td class="reviewCellWrap">{{ timingAudit.total_final_sec ? totalNote : "" }}</td>
            </tr>
          </tfoot>
        </table>
      </div>

      <div class="reviewBlock" v-if="directorPlan">
        <h4 class="reviewBlockTitle">二、导演方案</h4>
        <dl class="reviewPairs">
          <dt>总拍法</dt><dd>{{ directorPlan.overall_approach || "—" }}</dd>
          <dt>主机位</dt><dd>{{ directorPlan.main_camera || "—" }}</dd>
          <dt>反应切镜</dt><dd>{{ directorPlan.reaction_coverage || "—" }}</dd>
          <dt>景别曲线</dt><dd>{{ directorPlan.shot_size_curve || "—" }}</dd>
          <dt>固定镜头理由</dt><dd>{{ directorPlan.fixed_shot_reasons?.join("；") || "—" }}</dd>
          <dt>运镜纪律</dt><dd>{{ directorPlan.camera_discipline || "—" }}</dd>
        </dl>
      </div>

      <div class="reviewBlock" v-if="spaceMap">
        <h4 class="reviewBlockTitle">三、场景空间图</h4>
        <dl class="reviewPairs">
          <dt>空间锚点</dt><dd>{{ spaceMap.anchors?.join("；") || "—" }}</dd>
          <dt>座位分配</dt><dd>{{ spaceMap.seating?.join("；") || "—" }}</dd>
          <dt>主轴线</dt><dd>{{ spaceMap.axis || "—" }}</dd>
          <dt>世界光源</dt><dd>{{ spaceMap.light_sources?.join("；") || "—" }}</dd>
          <dt>外部场景</dt><dd>{{ spaceMap.exteriors?.join("；") || "—" }}</dd>
        </dl>
      </div>

      <div class="reviewBlock">
        <h4 class="reviewBlockTitle">四、镜头清单<span class="reviewCount">{{ shots.length }} 镜</span></h4>
        <table class="reviewTable">
          <thead>
            <tr><th>镜头</th><th>时长</th><th>景别·机位·运动</th><th>目的 / 运动理由</th><th>首→尾状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="shot in shots" :key="shot.shot_id">
              <td class="reviewMono">{{ shot.shot_id }}</td>
              <td>{{ sec(shot.duration_sec) }}</td>
              <td class="reviewCellWrap">
                <div>{{ shot.shot_size }}{{ shot.angle ? " · " + shot.angle : "" }}</div>
                <div class="reviewDim">{{ shot.camera_move || "—" }}</div>
              </td>
              <td class="reviewCellWrap">
                <div>{{ shot.purpose || "—" }}</div>
                <div class="reviewDim">{{ shot.movement_reason || "" }}</div>
                <div v-if="shot.long_shot_reason" class="reviewWarn">{{ shot.long_shot_reason }}</div>
              </td>
              <td class="reviewCellWrap">
                <div>{{ shot.first_frame || "—" }}</div>
                <div class="reviewDim">→ {{ shot.last_frame || "—" }}</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="reviewBlock" v-if="ledgerRows.length">
        <h4 class="reviewBlockTitle">七、连续性台账</h4>
        <table class="reviewTable">
          <thead><tr><th>场次</th><th>状态</th><th>说明</th></tr></thead>
          <tbody>
            <tr v-for="row in ledgerRows" :key="row.scene_id">
              <td class="reviewMono">{{ row.scene_id }}</td>
              <td class="reviewCellWrap">{{ stateText(row.states) }}</td>
              <td class="reviewCellWrap">{{ row.note || "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="reviewBlock" v-if="consistency">
        <h4 class="reviewBlockTitle">八、一致性核对与声明</h4>
        <dl class="reviewPairs">
          <dt>台词逐字</dt><dd>{{ textOrDash(consistency.dialogue_verbatim) }}</dd>
          <dt>道具状态线</dt><dd>{{ textOrDash(consistency.prop_state_aligned) }}</dd>
          <dt>镜头语言检查</dt><dd>{{ textOrDash(consistency.shot_language_check) }}</dd>
          <dt>长时长理由</dt><dd>{{ consistency.long_shot_reasons?.join("；") || "—" }}</dd>
          <dt>空间与轴线</dt><dd>{{ textOrDash(consistency.axis_check) }}</dd>
          <dt>素材方式</dt><dd>{{ textOrDash(consistency.material_mode_declared) }}</dd>
          <dt>声明</dt><dd>{{ consistency.statement || "—" }}</dd>
        </dl>
      </div>
    </div>

    <!-- ② 生成单元 -->
    <div v-show="activeRound === 'units'" class="reviewBody">
      <p class="reviewWarn" v-if="dialogueWarnings.length">
        对白超载 {{ dialogueWarnings.length }} 个单元 —— 洋子口径：容量不足时**禁止加快语速硬塞**，
        请裁决（延长场次 / 按语义拆段 / 授权精简台词）。
      </p>
      <div class="reviewBlock">
        <h4 class="reviewBlockTitle">五、生成单元候选<span class="reviewCount">{{ units.length }} 单元</span></h4>
        <div class="reviewCompile">
          <el-button size="small" :loading="confirming" @click="confirmUnits">
            核对生成单元
          </el-button>
          <span class="reviewDim" v-if="confirmError">{{ confirmError }}</span>
          <span class="reviewDim" v-else-if="confirmDone">
            已确认 {{ units.length }} 个单元 —— 现在可以进入第 3 轮编译正式提示词。
          </span>
        </div>
        <p class="reviewNote" v-if="modelLabel">
          目标模型：{{ modelLabel }} —— 30 秒是单次任务**上限**，不是必须用满的目标。
        </p>
        <table class="reviewTable">
          <thead>
            <tr><th>单元</th><th>所含镜头</th><th>总时长</th><th>对白容量核对</th><th>组合理由</th></tr>
          </thead>
          <tbody>
            <tr v-for="unit in units" :key="unit.unit_id">
              <td class="reviewMono">{{ unit.unit_id }}</td>
              <td class="reviewCellWrap">
                {{ unit.shot_ids?.join("、") || "—" }}
                <span v-if="unit.confirmed" class="reviewDim">· 已确认</span>
              </td>
              <td>{{ sec(unit.total_duration_sec) }}</td>
              <td class="reviewCellWrap">
                <span v-if="unit.dialogue_chars" class="reviewMono">{{ unit.dialogue_chars }} 字</span>
                <span v-if="unit.dialogue_available_sec !== undefined" class="reviewDim">
                  / 可用 {{ sec(unit.dialogue_available_sec) }}
                </span>
                <div v-if="unit.dialogue_note" :class="unit.dialogue_ok ? 'reviewDim' : 'reviewWarn'">
                  {{ unit.dialogue_note }}
                </div>
                <!--
                  洋子口径：容量不足时**先报告冲突、让作者裁决**，禁止静默改镜头、
                  禁止加快语速硬塞。三个动作只把裁决意图递给对话 agent，
                  真正的改稿由 agent 另存新稿完成（不在这里直接改数据）。
                -->
                <div v-if="unit.dialogue_ok === false" class="reviewActions">
                  <el-button size="small" text @click="resolveDialogue(unit, 'extend')">延长时长</el-button>
                  <el-button size="small" text @click="resolveDialogue(unit, 'split')">按语义拆镜</el-button>
                  <el-button size="small" text @click="resolveDialogue(unit, 'trim')">授权精简台词</el-button>
                </div>
              </td>
              <td class="reviewCellWrap">{{ unit.group_reason || "—" }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="reviewBlock" v-if="referenceMap">
        <h4 class="reviewBlockTitle">六、素材方式与参考图</h4>
        <p class="reviewNote">方式：{{ modeLabel }}</p>
        <table class="reviewTable" v-if="referenceMap.assets?.length">
          <thead>
            <tr><th>素材</th><th>类型</th><th>唯一职责</th><th>必须保留</th><th>禁止影响</th></tr>
          </thead>
          <tbody>
            <tr v-for="asset in referenceMap.assets" :key="asset.asset_id">
              <td class="reviewMono">{{ asset.asset_id }}</td>
              <td>{{ asset.type || "—" }}</td>
              <td class="reviewCellWrap">{{ asset.sole_duty || "—" }}</td>
              <td class="reviewCellWrap">{{ asset.must_keep || "—" }}</td>
              <td class="reviewCellWrap">{{ asset.must_not_affect || "—" }}</td>
            </tr>
          </tbody>
        </table>
        <p class="reviewNote" v-if="referenceMap.note">{{ referenceMap.note }}</p>
        <p class="reviewWarn" v-if="referenceMap.visual_verified === false">视觉未验证 —— 无图任务只做文字空间核对。</p>
      </div>
    </div>

    <!-- ③ 模型专用提示词 -->
    <div v-show="activeRound === 'prompts'" class="reviewBody">
      <div class="reviewBlock">
        <h4 class="reviewBlockTitle">
          ③ 正式提示词
          <span class="reviewCount">{{ compiledUnitCount }} 条已编译</span>
        </h4>
        <div class="reviewCompile">
          <el-select v-model="selectedModel" size="small" class="reviewModelSelect" placeholder="视频提示词规则">
            <el-option v-for="item in modelOptions" :key="item.id" :label="item.label" :value="item.id" />
          </el-select>
          <el-button size="small" type="primary" :loading="compiling" @click="compilePrompts">
            按此规则编译提示词
          </el-button>
        </div>
        <p class="reviewNote" v-if="compileError">{{ compileError }}</p>
        <p class="reviewNote" v-else-if="compileDone">
          已按 {{ modelLabel }} 规则编译 {{ compiledCount }} 个单元 · {{ compiledShots }} 条提示词
          <template v-if="compiledVersionId"> · 另存 09 完整新稿 <span class="reviewMono">{{ compiledVersionId }}</span></template>
          （不自动采用、不提交视频生成）。
        </p>
        <p class="reviewNote">
          提示词必须按所选目标模型的格式编译（{{ modelLabel || "未选定模型" }}）；不同模型分别保存、分别确认。
          编译只填提示词，**不改镜头设计**；正式稿保存后，可到画布检查每条提示词与参考图，再选择生成。
        </p>

        <!-- 洋子口径：正式提示词**必须与 07 图像资产关联**（按图像的分镜资产生成对应视频）。 -->
        <div class="reviewBlock" v-if="assetLinkedUnits.length">
          <h4 class="reviewBlockTitle">生成单元 · 关联的 07 图像资产</h4>
          <p class="reviewNote">
            洋子口径：每个生成单元关联其覆盖场次的**已采用图像资产**；
            只有**已采用的角色参考图**作身份参考喂图（&lt;Picture 1&gt;），
            分镜图 / 场景图 / 道具图只登记职责、**不冒充首帧**。
          </p>
          <table class="reviewTable">
            <thead>
              <tr><th>单元</th><th>格式</th><th>关联资产（assetIds）</th><th>身份参考喂图</th></tr>
            </thead>
            <tbody>
              <tr v-for="unit in assetLinkedUnits" :key="unit.id">
                <td class="reviewMono">{{ unit.id }}</td>
                <td>{{ unit.prompt_format_kind || "—" }}</td>
                <td class="reviewCellWrap">
                  <span v-if="unit.assetIds?.length">{{ unit.assetIds.join("、") }}</span>
                  <span v-else class="reviewDim">无</span>
                </td>
                <td class="reviewCellWrap">
                  <span v-if="unit.identityRefs?.length" class="reviewMono">
                    {{ unit.identityRefs.join("、") }}
                  </span>
                  <span v-else class="reviewDim">无（文字生成 · 视觉未验证）</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <!-- 洋子口径：给对话 agent 的引导指令（可追溯）。 -->
        <div class="reviewBlock" v-if="compileGuidance || savedGuidance">
          <h4 class="reviewBlockTitle">给对话 agent 的引导指令</h4>
          <pre class="reviewPromptBody">{{ compileGuidance || savedGuidance }}</pre>
        </div>

        <div v-for="shot in promptShots" :key="shot.shot_id" class="reviewPrompt">
          <header class="reviewPromptHead">
            <span class="reviewMono">{{ shot.shot_id }}</span>
            <span class="reviewDim">{{ shot.shot_size }} · {{ sec(shot.duration_sec) }}</span>
            <span v-if="shot.prompt_version" class="reviewDim">{{ shot.prompt_version }}</span>
          </header>
          <pre class="reviewPromptBody">{{ shot.video_prompt || "（本轮尚未编译正式提示词）" }}</pre>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import axios from "axios";

type ShotRow = {
  shot_id?: string;
  ordinal?: number;
  scene_id?: string;
  shot_size?: string;
  camera_move?: string;
  angle?: string;
  purpose?: string;
  movement_reason?: string;
  first_frame?: string;
  last_frame?: string;
  long_shot_reason?: string;
  duration_sec?: number;
  video_prompt?: string;
  prompt_status?: string;
  prompt_version?: string;
  continuity_group?: string;
};

/** 洋子 `yoko-shots` 的一条（一个生成单元）。 */
type YokoShot = {
  id?: string;
  sceneId?: string;
  label?: string;
  assetIds?: string[];
  prompt?: string;
  duration?: number;
  ratio?: string;
  resolution?: string;
  providerId?: string;
  modelId?: string;
  promptStatus?: string;
  promptFormat?: string;
  material_mode?: string;
  prompt_format_kind?: string;
  identity_refs?: { asset_id?: string; label?: string; role?: string }[];
};

/** 面板里展示的编译单元（yoko-shots + 我方附加字段）。 */
type CompiledUnit = {
  id: string;
  assetIds: string[];
  prompt_format_kind: string;
  identityRefs: string[];
};

type UnitRow = {
  unit_id?: string;
  shot_ids?: string[];
  total_duration_sec?: number;
  dialogue_chars?: number;
  dialogue_available_sec?: number;
  dialogue_budget?: number[];
  dialogue_ok?: boolean;
  dialogue_note?: string;
  group_reason?: string;
  confirmed?: boolean;
};

type TimingRow = {
  scene_id?: string;
  budget_sec?: number;
  initial_sec?: number;
  final_sec?: number;
  note?: string;
};

type LedgerRow = { scene_id?: string; states?: Record<string, string>; note?: string };

type TimingAudit = {
  rows?: TimingRow[];
  total_budget_sec?: number;
  total_initial_sec?: number;
  total_final_sec?: number;
};

type DirectorPlan = {
  overall_approach?: string;
  main_camera?: string;
  reaction_coverage?: string;
  shot_size_curve?: string;
  fixed_shot_reasons?: string[];
  camera_discipline?: string;
};

type SpaceMap = {
  anchors?: string[];
  seating?: string[];
  axis?: string;
  light_sources?: string[];
  exteriors?: string[];
};

type ReferenceMap = {
  mode?: string;
  assets?: { asset_id?: string; type?: string; sole_duty?: string; must_keep?: string; must_not_affect?: string }[];
  visual_verified?: boolean;
  note?: string;
};

type ConsistencyCheck = {
  dialogue_verbatim?: boolean | string | null;
  prop_state_aligned?: boolean | string | null;
  shot_language_check?: string | boolean | null;
  long_shot_reasons?: string[];
  axis_check?: string | boolean | null;
  material_mode_declared?: boolean | string | null;
  statement?: string;
};

type Props = {
  payload: Record<string, unknown> | null;
  projectId?: string;
};

const props = defineProps<Props>();

/** 可选的视频模型（洋子口径：稳定模型 ID）。 */
const modelOptions = [
  { id: "seedance-2.5", label: "Seedance 2.5（最长 30 秒、多参考）" },
  { id: "seedance-2.0", label: "Seedance 2.0" },
  { id: "minimax-h3", label: "MiniMax H3（4–15 秒）" },
];

const selectedModel = ref("seedance-2.5");

/**
 * 模型下拉**跟随已保存的目标模型**。
 *
 * == 为什么 ==
 * 编译过的稿子里 `target_model_id` 才是**当前生效**的模型；
 * 下拉若停在默认值，会出现「下拉写着 Seedance 2.5、下面却提示 MiniMax H3」的矛盾。
 */
watch(() => props.payload?.target_model_id, (value) => {
  const id = String(value || "");
  if (id && modelOptions.some(item => item.id === id)) selectedModel.value = id;
}, { immediate: true });
const compiling = ref(false);
const compileError = ref("");
const compileDone = ref(false);
const compiledCount = ref(0);
const compiledShots = ref(0);
/** 洋子口径：另存 09 完整新稿的版本号（``minimax-h3-v001``）。 */
const compiledVersionId = ref("");
/** 洋子口径：给对话 agent 的引导指令。 */
const compileGuidance = ref("");
/** 编译出的生成单元（yoko-shots），用于展示**与 07 图像资产的关联**。 */
const compiledUnits = ref<CompiledUnit[]>([]);
const confirming = ref(false);
const confirmError = ref("");
const confirmDone = ref(false);

/**
 * 第 2 轮：**人工确认**生成单元（洋子门禁：确认之后才允许编译）。
 *
 * 确认的是**人的动作** ⇒ 走平台写入口，不在本地改状态。
 */
async function confirmUnits() {
  if (!props.projectId) {
    confirmError.value = "缺少项目标识，无法确认。";
    return;
  }
  confirming.value = true;
  confirmError.value = "";
  confirmDone.value = false;
  try {
    await axios.post("/api/filmBridge/workbench/confirmS09Units", {
      project_id: props.projectId,
      confirmed: true,
    });
    confirmDone.value = true;
    emit("compiled");
  } catch (err) {
    const cause = err as { response?: { data?: { message?: string } } };
    confirmError.value = cause.response?.data?.message || "确认失败：请求失败";
  } finally {
    confirming.value = false;
  }
}

/**
 * 第 3 轮：按所选模型规则编译正式提示词。
 *
 * ⚠️ **真实出网、消耗真实额度** —— 这是洋子口径里的独立动作，
 * 不是本地拼装；编译完由平台写回同一份 S09 产物（新 revision）。
 *
 * == 洋子口径的三件事 ==
 * ① 编译**必须与 07 图像资产关联**（平台按单元算好 `assetIds` 与格式）；
 * ② 输出 **`yoko-shots`**（promptStatus=compiled / promptFormat / modelId）；
 * ③ **另存 09 完整新稿**（`version_id`），**不自动采用、不提交视频生成**。
 */
async function compilePrompts() {
  if (!props.projectId) {
    compileError.value = "缺少项目标识，无法编译。";
    return;
  }
  compiling.value = true;
  compileError.value = "";
  compileDone.value = false;
  try {
    const { data } = await axios.post<{
      code: number;
      data?: {
        unit_count?: number;
        shot_count?: number;
        version_id?: string;
        guidance?: string;
        yoko_shots?: YokoShot[];
        reference_unit_count?: number;
        text_unit_count?: number;
        asset_count?: number;
      };
      message?: string;
    }>("/api/filmBridge/workbench/compileS09Prompts", {
      project_id: props.projectId,
      model_id: selectedModel.value,
    });
    compiledCount.value = data.data?.unit_count ?? 0;
    compiledShots.value = data.data?.shot_count ?? 0;
    compiledVersionId.value = data.data?.version_id ?? "";
    compileGuidance.value = data.data?.guidance ?? "";
    compiledUnits.value = (data.data?.yoko_shots ?? []).map(item => ({
      id: String(item.id ?? ""),
      assetIds: (item.assetIds ?? []).map(String),
      prompt_format_kind: String(item.prompt_format_kind ?? ""),
      identityRefs: (item.identity_refs ?? []).map(r => String(r.asset_id ?? "")),
    }));
    compileDone.value = true;
    emit("compiled", {
      guidance: compileGuidance.value,
      versionId: compiledVersionId.value,
      unitCount: compiledCount.value,
      shotCount: compiledShots.value,
      referenceUnitCount: data.data?.reference_unit_count ?? 0,
      textUnitCount: data.data?.text_unit_count ?? 0,
      assetCount: data.data?.asset_count ?? 0,
    });
  } catch (err) {
    const cause = err as { response?: { data?: { message?: string } } };
    compileError.value = cause.response?.data?.message || "编译失败：请求失败";
  } finally {
    compiling.value = false;
  }
}

/** 编译完成事件（带**引导指令**，供父组件推入对话流 —— 洋子口径）。 */
type CompiledPayload = {
  guidance: string;
  versionId: string;
  unitCount: number;
  shotCount: number;
  referenceUnitCount: number;
  textUnitCount: number;
  assetCount: number;
};

const emit = defineEmits<{
  (event: "compiled", payload?: CompiledPayload): void;
  /** 对白超载裁决：把「延长 / 拆镜 / 精简」的选择递给父组件，由它推进对话流。 */
  (event: "resolveDialogue", payload: { unitId: string; action: "extend" | "split" | "trim"; chars?: number; availableSec?: number; budget?: number[]; note?: string }): void;
}>();

/** 复核轮次（洋子口径：镜头规划 → 生成单元 → 模型专用提示词）。 */
const rounds = [
  { key: "planning", name: "① 镜头规划" },
  { key: "units", name: "② 生成单元" },
  { key: "prompts", name: "③ 正式提示词" },
];

const activeRound = ref("planning");

const shots = computed<ShotRow[]>(() => {
  const list = props.payload?.shots;
  return Array.isArray(list) ? (list as ShotRow[]) : [];
});

const units = computed<UnitRow[]>(() => {
  const list = props.payload?.generation_units;
  return Array.isArray(list) ? (list as UnitRow[]) : [];
});

const promptShots = computed<ShotRow[]>(() => shots.value.filter(shot => (shot.video_prompt || "").trim()));

/** 已编译的生成单元数（洋子口径：promptStatus=compiled）。 */
const compiledUnitCount = computed(() => {
  const compiled = props.payload?.compiled_prompts as { items?: unknown[] } | undefined;
  if (Array.isArray(compiled?.items) && compiled.items.length) return compiled.items.length;
  return compiledUnits.value.length;
});

/**
 * 编译出的生成单元（**与 07 图像资产的关联**）。
 *
 * == 为什么优先读 payload ==
 * 编译响应只在**当次**返回；刷新页面后要从 `payload.compiled_prompts.items`
 * 还原（那里存了 `assetIds` / `identity_refs` / `prompt_format_kind`）。
 */
const assetLinkedUnits = computed<CompiledUnit[]>(() => {
  const compiled = props.payload?.compiled_prompts as { items?: YokoShot[] } | undefined;
  const items = Array.isArray(compiled?.items) ? compiled.items : [];
  if (items.length) {
    return items.map(item => ({
      id: String(item.id ?? ""),
      assetIds: (item.assetIds ?? []).map(String),
      prompt_format_kind: String(item.prompt_format_kind ?? ""),
      identityRefs: (item.identity_refs ?? []).map(r => String(r.asset_id ?? "")),
    }));
  }
  return compiledUnits.value;
});

/** 洋子口径的引导指令（优先用**已保存**的版本，刷新后仍可见）。 */
const savedGuidance = computed(() => {
  const versions = props.payload?.prompt_versions as { guidance?: string }[] | undefined;
  if (!Array.isArray(versions) || !versions.length) return "";
  const last = versions[versions.length - 1];
  return String(last?.guidance || "");
});

const timingAudit = computed<TimingAudit | null>(() => {
  const value = props.payload?.timing_audit;
  return value && typeof value === "object" ? (value as TimingAudit) : null;
});

const directorPlan = computed<DirectorPlan | null>(() => {
  const value = props.payload?.director_plan;
  return value && typeof value === "object" ? (value as DirectorPlan) : null;
});

const spaceMap = computed<SpaceMap | null>(() => {
  const value = props.payload?.scene_space_map;
  return value && typeof value === "object" ? (value as SpaceMap) : null;
});

const referenceMap = computed<ReferenceMap | null>(() => {
  const value = props.payload?.reference_map;
  return value && typeof value === "object" ? (value as ReferenceMap) : null;
});

const consistency = computed<ConsistencyCheck | null>(() => {
  const value = props.payload?.consistency_check;
  return value && typeof value === "object" ? (value as ConsistencyCheck) : null;
});

const ledgerRows = computed<LedgerRow[]>(() => {
  const ledger = props.payload?.continuity_ledger as { rows?: LedgerRow[] } | undefined;
  return Array.isArray(ledger?.rows) ? ledger.rows : [];
});

/** 对白超载单元（洋子口径：写冲突报告让人裁决，不静默改镜头）。 */
const dialogueWarnings = computed(() => {
  const list = props.payload?.dialogue_warnings;
  return Array.isArray(list) ? (list as { unit_id?: string; note?: string }[]) : [];
});

const modelLabel = computed(() => {
  const label = props.payload?.target_model_label;
  if (typeof label === "string" && label.trim()) return label.trim();
  const id = props.payload?.target_model_id;
  return typeof id === "string" ? id : "";
});

const activeRoundHint = computed(() => {
  if (activeRound.value === "planning") {
    return "第 1 轮：导演方案 / 场景空间图 / 镜头清单 / 时长复核 / 连续性台账 —— 确认后进入生成单元。";
  }
  if (activeRound.value === "units") {
    return "第 2 轮：按目标模型编组的生成单元候选与素材职责 —— 逐单元核对后进入正式提示词。";
  }
  return "第 3 轮：按所选模型格式编译的正式视频提示词 —— 确认后才能作为视频生成输入。";
});

const totalNote = computed(() => {
  const total = timingAudit.value?.total_final_sec ?? 0;
  return total ? `全片约 ${Math.round(total)} 秒` : "";
});

const modeLabel = computed(() => {
  const mode = referenceMap.value?.mode ?? "";
  if (mode === "text_generation") return "文字生成";
  if (mode === "strict_first_frame") return "严格首帧";
  if (mode === "character_reference") return "人物／剧情图参考";
  return "—";
});

function roundState(key: string): string {
  if (key === "planning") return shots.value.length ? `${shots.value.length} 镜` : "待整理";
  if (key === "units") {
    if (!units.value.length) return "待核对";
    const confirmed = units.value.filter(unit => unit.confirmed).length;
    return confirmed === units.value.length
      ? `${units.value.length} 单元 · 已确认`
      : `${units.value.length} 单元 · 已确认 ${confirmed}`;
  }
  const compiled = promptShots.value.filter(shot => shot.prompt_status === "compiled").length;
  if (compiled) return `${compiled} 条已编译`;
  return promptShots.value.length ? `${promptShots.value.length} 条待编译` : "待编译";
}

function sec(value: number | undefined): string {
  if (typeof value !== "number" || Number.isNaN(value)) return "—";
  return `${value}s`;
}

/**
 * 对白超载裁决：把作者的选择递上去，**不在面板里直接改数据**。
 *
 * 洋子口径：容量不足时先报告冲突、让作者裁决，禁止静默改镜头、禁止加快语速硬塞；
 * 真正的改稿由对话 agent 另存新稿完成（保留镜头 ID 与全部台词）。
 */
function resolveDialogue(unit: UnitRow, action: "extend" | "split" | "trim") {
  emit("resolveDialogue", {
    unitId: unit.unit_id ?? "",
    action,
    chars: unit.dialogue_chars,
    availableSec: unit.dialogue_available_sec,
    budget: unit.dialogue_budget,
    note: unit.dialogue_note,
  });
}

/** 有些字段模型可能给布尔（是/否），统一渲染成文字。 */
function textOrDash(value: string | boolean | null | undefined): string {
  if (typeof value === "string" && value.trim()) return value;
  if (value === true) return "已核对";
  if (value === false) return "未通过";
  return "—";
}

function stateText(states: Record<string, string> | undefined): string {
  if (!states || !Object.keys(states).length) return "—";
  return Object.entries(states)
    .map(([key, value]) => `${key}：${value}`)
    .join("；");
}
</script>

<style scoped lang="scss">
.cinedanceReview { display: flex; flex-direction: column; gap: 8px; }
.reviewHeader { display: flex; align-items: baseline; gap: 8px; }
.reviewTitle { font-size: 13px; }
.reviewModel { font-size: 11px; color: var(--el-text-color-secondary); }
.reviewTabs { display: flex; flex-wrap: wrap; gap: 4px; }
.reviewTab { display: flex; flex-direction: column; align-items: flex-start; gap: 1px; padding: 5px 8px; border: 1px solid var(--el-border-color-lighter); border-radius: var(--ui-radius, 8px); background: var(--el-bg-color); cursor: pointer; font: inherit; }
.reviewTabActive { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.reviewTabName { font-size: 12px; }
.reviewTabState { font-size: 10px; color: var(--el-text-color-secondary); }
.reviewHint, .reviewNote { margin: 0; font-size: 11px; color: var(--el-text-color-secondary); line-height: 1.7; }
.reviewCompile { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.reviewModelSelect { width: 240px; }
.reviewBody { display: flex; flex-direction: column; gap: 10px; }
.reviewBlock { display: flex; flex-direction: column; gap: 5px; }
.reviewBlockTitle { margin: 0; font-size: 12px; display: flex; align-items: baseline; gap: 6px; }
.reviewCount { font-size: 10px; font-weight: normal; color: var(--el-text-color-secondary); }
.reviewTable { width: 100%; border-collapse: collapse; font-size: 11px; }
.reviewTable th, .reviewTable td { padding: 4px 6px; border: 1px solid var(--el-border-color-lighter); text-align: left; vertical-align: top; }
.reviewTable th { background: var(--el-fill-color-lighter); font-weight: 600; }
.reviewCellWrap { word-break: break-word; }
.reviewPairs { display: grid; grid-template-columns: 84px 1fr; gap: 3px 8px; margin: 0; font-size: 11px; }
.reviewPairs dt { color: var(--el-text-color-secondary); }
.reviewPairs dd { margin: 0; word-break: break-word; line-height: 1.7; }
.reviewMono { font-family: monospace; }
.reviewDim { color: var(--el-text-color-secondary); font-size: 10px; }
.reviewWarn { color: var(--el-color-warning); font-size: 10px; }

/* 裁决按钮：紧跟对白容量结论，让作者就地决定怎么处理超载。 */
.reviewActions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;

  .el-button { padding: 0; font-size: 11px; }
}
.reviewPrompt { border: 1px solid var(--el-border-color-lighter); border-radius: var(--ui-radius, 8px); overflow: hidden; }
.reviewPromptHead { display: flex; align-items: baseline; gap: 8px; padding: 4px 6px; background: var(--el-fill-color-lighter); font-size: 11px; }
.reviewPromptBody { margin: 0; padding: 6px 8px; font-size: 11px; line-height: 1.75; white-space: pre-wrap; word-break: break-word; max-height: 240px; overflow: auto; }
</style>
