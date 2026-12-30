<template>
  <div class="studioSurface studioPage">
    <studioChrome />
    <main class="studioContent">
      <div class="originalWorkbench">
        <header class="workbenchHeader">
          <h1>原创工作台</h1>
          <div class="headerTools">
            <el-button size="small" @click="assetLibraryVisible = true">本剧资产库</el-button>
            <el-button size="small" @click="directorStyleVisible = true">导演风格与色卡</el-button>
            <el-button size="small" @click="openCanvasFullscreen">资产画布全屏</el-button>
            <el-button size="small" @click="openCanvasWindow">画布独立窗口</el-button>
            <el-button size="small" @click="openLogs">日志</el-button>
            <p class="readonlyBadge" role="status">九阶段纵切 · 出稿与采用走平台证据链</p>
          </div>
        </header>

        <section class="projectBar" aria-label="项目登记">
          <el-select
            class="projectSwitch"
            :model-value="projectId"
            :loading="projectListLoading"
            placeholder="切换最近项目"
            aria-label="切换最近项目"
            @change="onSwitchProject">
            <el-option
              v-for="row in projectList"
              :key="row.project_id"
              :label="`${row.display_name || row.project_id}（${row.stage_progress.locked}/${row.stage_progress.total} 已采用）`"
              :value="row.project_id" />
          </el-select>
          <label class="projectLabel" for="projectIdInput">工作区</label>
          <el-input
            id="projectIdInput"
            v-model="workspaceKey"
            class="projectInput"
            placeholder="输入工作区标识（账号/容器前缀 + 目录），平台登记后回传 project_id"
            clearable
            @keyup.enter="registerAndLoad"
          />
          <el-button type="primary" :loading="loading" @click="registerAndLoad">登记并加载</el-button>
          <span v-if="projectListError" class="projectListError">{{ projectListError }}</span>
        </section>

        <p v-if="projectId" class="projectIdLine">
          project_id：<code>{{ projectId }}</code><span v-if="justRegistered">（本次登记回传）</span>
        </p>

        <el-alert
          v-if="presenceOthers.length"
          class="presenceAlert"
          type="warning"
          :closable="false"
          show-icon
          :title="`检测到 ${presenceOthers.length} 个其他窗口正在操作同一项目。为避免互相覆盖，请只在一个窗口中编辑，其余窗口只读查看。`"
        />

        <el-alert
          v-if="error"
          class="errorAlert"
          type="error"
          :title="error"
          :closable="true"
          @close="error = ''"
        />

        <!-- ── 三栏容器（Phase 1 · 1.2）──────────────────────────────────
             几何按 2026-12-12 视觉取证实测：左 24.9% / 中 53.8% / 右 21.3%。
             栏宽比例只用 CSS 变量表达；左栏把手是**原生 range input**
             （自带 a11y 与键盘操作，值域 248–440，双击复位 = 设回 Max）。
        -->
        <div
          class="workbenchColumns"
          :class="{ workbenchColumnsFocused: focusMode }"
          :style="{
            '--col-left': `${leftWidth}px`,
            '--col-left-ratio': `${leftWidthRatio}%`,
            '--col-right': `${rightWidth}px`,
            '--col-right-ratio': `${rightWidthRatio}%`,
          }">
          <!-- 左栏：制作流程 -->
          <div class="column columnLeft" v-show="!leftCollapsed">
            <!-- 左栏「制作流程」+「调整创作方式」折叠条（2.1：三组控制已搬进左栏） -->
            <stageFlow
              :stages="overview?.stages ?? []"
              :currentStageId="currentStageId"
              :showCreatorSettings="!!projectId"
              :workflowMode="workflowMode"
              :collabMode="collabMode"
              :routeId="routeId"
              :positioning="positioning"
              :routeOriginId="routeOriginId"
              :workflowOptions="workflowOptions"
              :modeOptions="modeOptions"
              :routeOptions="routeOptions"
              :modeLabel="overview?.collab.cooperation_label ?? ''"
              :workflowLabel="overview?.collab.workflow_label ?? ''"
              :busy="!!busyControl"
              :note="controlNote"
              @select="selectStage"
              @collapse="leftCollapsed = true"
              @reopen="reopenStage"
              @update:workflowMode="onWorkflowPick"
              @update:collabMode="onModePick"
              @update:routeId="onRoutePick"
              @update:positioning="onPositioningPick"
              @revertRoute="onRevertRoute" />

            <section v-if="projectId" class="paletteBar" aria-label="导演风格与色卡">
              <div class="controlBlock">
                <span class="controlLabel">导演风格与色卡</span>
                <el-select
                  v-model="selectedPalettes"
                  multiple
                  collapse-tags
                  collapse-tags-tooltip
                  size="small"
                  class="controlSelect"
                  placeholder="选择色卡（可多选，冲突会提示）"
                  :disabled="!!busyControl">
                  <el-option
                    v-for="card in palettesCatalog"
                    :key="card.id"
                    :label="`${card.name}（v${card.version}）`"
                    :value="card.id" />
                </el-select>
                <el-button size="small" :loading="busyControl === 'palettes'" @click="applyPalettes">应用色卡</el-button>
              </div>
              <div class="controlBlock">
                <el-input
                  v-model="paletteImportText"
                  class="controlInput"
                  type="textarea"
                  :rows="2"
                  placeholder='自定义色卡（JSON，只解析不执行）：{"id":"myCard","name":"…","params":{…}}'
                  :disabled="!!busyControl" />
                <el-button size="small" :loading="busyControl === 'paletteImport'" @click="importPalette">导入色卡</el-button>
              </div>
              <p v-if="paletteNote" class="controlNote">{{ paletteNote }}</p>
            </section>

            <section v-if="projectId" class="paletteBar" aria-label="逐阶段技能勾选">
              <div class="controlBlock">
                <span class="controlLabel">逐阶段技能</span>
                <el-select v-model="skillStage" size="small" class="stageSelect" :disabled="!!busyControl">
                  <el-option v-for="stage in skillStages" :key="stage" :label="stage" :value="stage" />
                </el-select>
                <el-select
                  v-model="skillPicksCurrent"
                  multiple
                  collapse-tags
                  collapse-tags-tooltip
                  size="small"
                  class="controlSelect"
                  :placeholder="`勾选注入 ${skillStage} 的方法（未勾选则该阶段提示词逐字不变）`"
                  :disabled="!!busyControl || skillCatalogLoading">
                  <el-option
                    v-for="item in skillCatalogForStage"
                    :key="item.id"
                    :label="`${item.id} ${item.name_cn}${item.preferred_stage !== skillStage && item.preferred_stage !== '通用' ? '（常用 ' + item.preferred_stage + '）' : ''}`"
                    :value="item.id" />
                </el-select>
                <el-button size="small" :loading="busyControl === 'skillSave'" @click="saveSkillSelection">保存勾选</el-button>
                <el-button size="small" text :loading="busyControl === 'skillPreview'" @click="previewSkillInject">预演注入</el-button>
              </div>
              <p v-if="skillNote" class="controlNote">{{ skillNote }}</p>
            </section>

            <section v-if="projectId" class="importBar" aria-label="导入起步材料">
              <div class="controlBlock">
                <span class="controlLabel">起步材料</span>
                <el-select v-model="importKind" size="small" class="controlSelect" :disabled="!!busyControl">
                  <el-option label="已有剧本" value="existing_script" />
                  <el-option label="已有素材" value="existing_asset" />
                  <el-option label="T1 简报" value="t1_brief" />
                </el-select>
              </div>
              <el-input
                v-model="importContent"
                class="controlInput"
                type="textarea"
                :rows="3"
                placeholder="粘贴起步材料正文（导入不创建锁稿）"
                :disabled="!!busyControl" />
              <div class="controlBlock">
                <el-input v-model="importVersion" class="controlInput" placeholder="版本标签（可选）" :disabled="!!busyControl" />
                <el-button size="small" :loading="busyControl === 'import'" @click="applyImport">导入</el-button>
              </div>
              <p v-if="controlNote" class="controlNote">{{ controlNote }}</p>
            </section>

            <section v-if="projectId" class="briefBar" aria-label="一句话创意">
              <label class="projectLabel" for="briefInput">一句话创意</label>
              <el-input
                id="briefInput"
                v-model="brief"
                class="projectInput"
                type="textarea"
                :rows="2"
                placeholder="首阶段出稿用的一句话创意（对话区发灵感时会自动填到这里）；后续阶段会自动带上已锁上游"
              />
            </section>
          </div>

          <!-- 左栏把手：原生 range（键盘可达、双击复位） -->
          <div class="columnDivider">
            <input
              class="dividerRange"
              type="range"
              :min="leftWidthMin"
              :max="leftWidthMax"
              :value="leftWidth"
              aria-label="调整九阶段流程栏宽度"
              title="左右拖动调宽；双击恢复默认宽度"
              @input="onLeftWidthInput"
              @dblclick="resetLeftWidth" />
          </div>

          <!-- 中栏：创作对话 -->
          <div class="column columnCenter">
            <stageChat
              ref="chatRef"
              v-model:chatModel="chatModel"
              :messages="chatMessages"
              :stageId="currentStage?.stage ?? ''"
              :stageName="currentStage?.name ?? ''"
              :contentText="contentText"
              :contentLoading="stageContentLoading"
              :contentError="stageContentError"
              :busy="!!busyStage"
              :contentExpanded="contentExpanded"
              :canAdopt="contentReady && !!currentStage?.latest_draft?.artifact_id"
              :draft="chatDraft"
              :focused="focusMode"
              :inputPlaceholder="chatInputPlaceholder"
              @update:draft="onDraftInput"
              @submit="submitChat"
              @generate="regenerateStage"
              @clarify="clarifyStage"
              @regenerate="prefillRegenerate"
              @adopt="adoptCurrentStage"
              @abandon="abandonGeneration"
              @cancel-generate="cancelGeneration"
              @toggleContent="contentExpanded = !contentExpanded"
              @toggleFocus="toggleFocus"
              @open-artifact="openReviewArtifact" />

            <!-- 完整稿审阅（洋子范式）：阶段产物出稿后弹窗展示，
                 底部三个出口：**稍后再看 / 仅采用这一版 / 采用并继续到下一阶段**。
                 ⚠️ 关闭**不会**采用，也**不会**推进阶段。 -->
            <stageReviewDialog
              v-model="review.visible"
              :stageId="review.stageId"
              :stageName="review.stageName"
              :contentText="review.contentText"
              :documentText="review.documentText"
              :payload="review.payload"
              :projectId="projectId"
              :artifactId="review.artifactId"
              :canEdit="review.canEdit"
              :nextStageId="review.nextStageId"
              :nextStageName="review.nextStageName"
              :canAdopt="review.canAdopt"
              :busy="!!busyStage"
              :saveRevision="saveRevision"
              :publishToCanvas="publishStageAssetsToCanvas"
              @adopt="reviewAdopt"
              @adopt-and-continue="reviewAdoptAndContinue"
              @compiled="onCinedanceCompiled"
              @resolve-dialogue="onCinedanceResolveDialogue" />

            <!-- ComfyUI 配置助手（洋子画布顶栏同位按钮）：只管连接与模型，不做业务编排。 -->
            <comfyUiSetupDialog v-model="comfySetupVisible" />

            <article v-if="currentStage" class="currentStageCard">
              <header class="stageHead">
                <span class="stageId">{{ currentStage.stage }}</span>
                <span class="stageName">{{ currentStage.name }}</span>
                <span v-if="currentStage.required" class="tag required">必做</span>
                <span v-else-if="currentStage.skippable" class="tag skippable">可跳</span>
                <span v-if="currentStage.has_current_artifact && !currentStage.stale" class="tag selected">✓ 已采用</span>
                <span v-else-if="currentStage.skipped" class="tag skippedTag">已跳过（未锁稿）</span>
              </header>

              <dl class="stageFacts">
                <div class="factRow">
                  <dt>当前产物</dt>
                  <dd>{{ currentStage.has_current_artifact ? `revision ${currentStage.artifact_revision}` : "无" }}</dd>
                </div>
                <div v-if="currentStage.stale" class="factRow staleRow">
                  <dt>状态</dt>
                  <dd>已失效 · {{ currentStage.stale_reason }}{{ currentStage.stale_blocking ? " · 阻断" : "" }}</dd>
                </div>
                <div v-else-if="currentStage.has_current_artifact" class="factRow">
                  <dt>状态</dt>
                  <dd>当前有效 · 已采用锁稿</dd>
                </div>
                <div v-else class="factRow">
                  <dt>状态</dt>
                  <dd>未采用{{ currentStage.latest_draft?.artifact_id ? " · 有草稿" : " · 无稿" }}</dd>
                </div>
                <div v-if="currentStage.skipped" class="factRow">
                  <dt>跳过</dt>
                  <dd>{{ currentStage.skip_reason }} · 批准人 {{ currentStage.skip_approved_by }}</dd>
                </div>
              </dl>

              <div class="stageActions">
                <el-button
                  type="primary"
                  :loading="busyStage === currentStage.stage"
                  :disabled="!contentReady"
                  @click="adoptCurrentStage">
                  确认当前稿 / 采用
                </el-button>
                <el-button
                  :loading="busyStage === currentStage.stage"
                  @click="prefillRegenerate">
                  修改本阶段
                </el-button>
                <el-button
                  v-if="currentStage.skippable"
                  :loading="busyStage === currentStage.stage"
                  @click="skipStage">
                  {{ skipCopy.button }}
                </el-button>
                <el-button size="small" @click="openVersions(currentStage.stage)">历史版本</el-button>
              </div>

              <p v-if="stageFeedback[currentStage.stage]" class="stageFeedback">
                {{ stageFeedback[currentStage.stage] }}
              </p>
            </article>

            <nav class="stageStepNav" aria-label="上一步 / 下一步">
              <el-button size="small" :disabled="!prevStage" @click="goStage(prevStage)">← 上一步</el-button>
              <span class="stageStepHint">
                第 {{ currentStageIndex + 1 }} / {{ overview?.stages.length ?? 0 }} 步
              </span>
              <el-button size="small" :disabled="!nextStage" @click="goStage(nextStage)">下一步 →</el-button>
            </nav>

            <section v-if="versionsFor" class="versionPanel" aria-label="历史版本">
              <header class="versionHead">
                <h3>历史版本 · {{ versionsFor }}</h3>
                <el-button size="small" text @click="versionsFor = ''">关闭</el-button>
              </header>
              <p v-if="versionsNote" class="versionNote">{{ versionsNote }}</p>
              <table class="compareTable">
                <thead>
                  <tr>
                    <th>版本</th>
                    <th>操作人</th>
                    <th>原因</th>
                    <th>时间</th>
                    <th>对比</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in versions" :key="row.lock_id">
                    <td>r{{ row.revision }}</td>
                    <td>{{ row.operator }}</td>
                    <td>{{ row.reason }}</td>
                    <td>{{ row.created_at }}</td>
                    <td>
                      <el-checkbox
                        :model-value="compareIds.includes(row.lock_id)"
                        @change="toggleCompare(row.lock_id)" />
                    </td>
                    <td>
                      <el-button size="small" text @click="restoreVersion(row.lock_id, versionsFor)">回到此版</el-button>
                    </td>
                  </tr>
                </tbody>
              </table>

              <section v-if="compareOpen && compareRows.length" class="comparePanel" aria-label="版本对比">
                <header class="versionHead">
                  <h4>{{ compareLabel }} · {{ compareDiffCount }} 处不同</h4>
                  <el-button size="small" text @click="compareOpen = false">关闭</el-button>
                </header>
                <table class="compareTable">
                  <thead>
                    <tr>
                      <th>字段</th>
                      <th>{{ compareLeftLabel }}</th>
                      <th>{{ compareRightLabel }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="row in compareRows" :key="row.path" :class="{ changed: row.changed }">
                      <td class="comparePath">{{ row.path }}</td>
                      <td class="compareValue">{{ row.left }}</td>
                      <td class="compareValue">{{ row.right }}</td>
                    </tr>
                  </tbody>
                </table>
              </section>
            </section>
          </div>

          <!-- 右栏把手：原生 range（键盘可达、双击复位）；向左拖 ⇒ 右栏变宽 -->
          <div class="columnDivider columnDividerRight" v-show="!rightCollapsed">
            <input
              class="dividerRange"
              type="range"
              :min="rightWidthMin"
              :max="rightWidthMax"
              :value="rightRangeValue"
              aria-label="调整右侧项目画布栏宽度"
              title="左右拖动调宽；双击恢复默认宽度"
              @input="onRightWidthInput"
              @dblclick="resetRightWidth" />
          </div>

          <!-- 右栏：项目画布 -->
          <div class="column columnRight" v-show="!rightCollapsed">
            <stageCanvas v-model:activeKey="canvasTab" @close="rightCollapsed = true">
              <template #docs>
                <stageDocs
                  v-if="projectId"
                  ref="stageDocsRef"
                  :projectId="projectId"
                  :stages="overview?.stages ?? []"
                  :currentStageId="currentStageId"
                  @restore="restoreVersion" />
              </template>
              <template #shots>
                <shotWall operator="本人" :projectId="projectId" />
              </template>
            </stageCanvas>
          </div>
        </div>

        <p v-if="leftCollapsed" class="columnRestore">
          <el-button size="small" @click="leftCollapsed = false">展开制作流程</el-button>
        </p>
        <p v-if="rightCollapsed" class="columnRestore">
          <el-button size="small" @click="rightCollapsed = false">打开资产画布</el-button>
        </p>

        <!-- 画布全屏（C15）：复用既有 /workspace 画布能力，**不新造画布引擎**。
             原作顶栏「资产画布」页签即此入口（实测：点击后三栏收起、进入纯画布视图）。 -->
        <div v-if="canvasFullscreen" class="canvasFullscreen">
          <header class="fullscreenBar">
            <strong>资产画布</strong>
            <div class="fullscreenActions" role="toolbar" aria-label="画布操作">
              <el-button size="small" @click="assetLibraryVisible = true">本剧资产库</el-button>
              <el-button size="small" @click="showCanvasTimeline">剪辑时间线</el-button>
              <el-button size="small" @click="comfySetupVisible = true">ComfyUI 配置助手</el-button>
              <el-button size="small" :disabled="!fullscreenCanvasReady" @click="arrangeCanvasNodes">整理布局</el-button>
              <el-button size="small" @click="openReviewForCurrentStage">阅读与确认当前稿</el-button>
              <el-button size="small" @click="openCanvasWindow">画布独立窗口</el-button>
              <el-button size="small" :disabled="!canvasWindowOpen" @click="closeCanvasWindow">收回画布窗口</el-button>
              <el-button size="small" type="primary" @click="exitCanvasFullscreen">退出画布全屏</el-button>
            </div>
          </header>
          <div class="fullscreenBody">
            <section v-if="canvasFullscreenView === 'timeline'" class="fullscreenTimeline">
              <timelineEditor
                v-if="activeDirectory"
                :directory="activeDirectory"
                :project-id="projectId"
                operator="本人" />
              <p v-else class="fullscreenHint">
                请先在画布工作区里选中一个项目目录，再使用剪辑时间线。<br />
                （媒体池与镜头表只依赖工作区目录；平台项目登记只影响镜头采用与达芬奇导出。）
              </p>
            </section>
            <canvasPanel
              v-else
              ref="fullscreenCanvasRef"
              class="fullscreenCanvas"
              :active="canvasFullscreen"
              :settingsVisible="false" />
          </div>
        </div>
      </div>
    </main>

    <el-drawer v-model="logsVisible" title="操作日志（中文 · 密钥已打码）" size="46%" direction="rtl">
      <div class="logsPanel">
        <p class="logsHint">重复提交可能重复扣费，请勿重复点击出稿按钮；复制日志时已自动对密钥/授权码打码。</p>
        <div class="logsToolbar">
          <el-input v-model="logsWorkspace" size="small" class="logsWorkspaceInput" placeholder="工作区名（如 e2e_y1_demo）" />
          <el-button size="small" :loading="logsLoading" @click="loadLogs">刷新</el-button>
        </div>
        <el-empty v-if="!logsLoading && !logs.length" description="暂无日志（选择工作区后刷新）" />
        <div v-for="(entry, i) in logs" :key="i" class="logEntry">
          <div class="logHead">
            <span class="logTool">{{ entry.tool_label }}</span>
            <span class="logOutcome" :class="`outcome-${entry.outcome}`">{{ entry.outcome_label }}</span>
            <span class="logTime">{{ entry.at }}</span>
            <el-button size="small" text @click="copyLog(entry)">复制</el-button>
          </div>
          <p v-if="entry.reason" class="logReason">原因：{{ entry.reason }}</p>
          <p v-if="entry.advice" class="logAdvice">建议：{{ entry.advice }}</p>
          <pre v-if="entry.args" class="logArgs">{{ formatArgs(entry.args) }}</pre>
        </div>
      </div>
    </el-drawer>

    <!-- 本剧资产库（洋子口径：弹窗，min(1280px,96vw) / top 3vh）。 -->
    <el-dialog
      v-model="assetLibraryVisible"
      title="本剧资产库"
      width="min(1280px, 96vw)"
      top="3vh"
      append-to-body
      class="assetLibraryDialog"
      :style="{ maxHeight: '94vh' }"
      @open="assetLibraryRef?.refresh()">
      <assetLibrary
        v-if="activeDirectory"
        ref="assetLibraryRef"
        :directory="activeDirectory"
        :project-id="projectId"
        @goto-canvas="gotoCanvasNode"
        @view-board="onViewBoard" />
      <p v-else class="fullscreenHint">请先在画布工作区里选中一个项目目录。</p>
    </el-dialog>

    <!-- 导演风格与色卡（洋子口径：弹窗，可挂载资料包并预览风格）。 -->
    <directorStyleDialog v-model="directorStyleVisible" v-model:root="directorLibraryRoot" />
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { storeToRefs } from "pinia";
import { useRoute } from "vue-router";
import axios from "axios";
import { ElMessage, ElMessageBox } from "element-plus";
import studioChrome from "@/components/studioChrome.vue";
import { findNodeModel } from "@toonflow/nodes-scaffold/nodeAi";
import { modelChoices, settingsStorage } from "@/stores/settings";
import assetLibrary from "./assetLibrary.vue";
import directorStyleDialog from "@toonflow/node-shared/directorStyleDialog";
import shotWall from "./shotWall.vue";
import timelineEditor from "./timeline/timelineEditor.vue";
import canvasPanel from "@/pages/workspace/panels/canvas/index.vue";
import stageFlow from "./stageFlow.vue";
import stageChat from "./stageChat.vue";
import stageCanvas from "./stageCanvas.vue";
import stageDocs from "./stageDocs.vue";
import stageReviewDialog from "./stageReviewDialog.vue";
import type { CinedanceCompiledPayload } from "./stageReviewDialog.vue";
import comfyUiSetupDialog from "./comfyUiSetupDialog.vue";
import { mergeAssetsIntoCanvas, readStageAssetEntries, type CanvasAssetNode } from "./stageAssets";
import { mergeShotsIntoCanvas, readShotCanvasItems, type CanvasEdge } from "./stageShots";
import type { CanvasTabKey } from "./types";
import {
  describeApiError, draftArtifactTitle, stageContentText, useOriginalWorkbenchStore, workspaceKeyForDirectory,
} from "@/stores/originalWorkbench";
import type {
  ApiEnvelope, AdoptResult, ClarifyResult, CompareRow, GenerateResult, StageArtifact, StageRow, VersionRow,
} from "@/stores/originalWorkbench";
import useWorkspaceFiles from "@/lib/workspaceFiles";
import { readCanvasFiles } from "@/pages/workspace/panels/canvas/canvasFiles";
import { useWorkspaceStore } from "@/stores/workspace";

/* ── 状态统一由 store 接管（Phase 1 · 步骤 1.1）─────────────────────────
 * 取数与改状态都搬进 `useOriginalWorkbenchStore`；本组件只保留**写动作**
 * （出稿 / 采用 / 跳过 / 切路线 / 约束 / 导入），**语义一条不改**。
 */
const store = useOriginalWorkbenchStore();
const {
  workspaceKey, projectId, justRegistered, brief, overview, loading, error,
  busyStage, stageFeedback, currentStageId, stageContentLoading, stageContentError,
  collabMode, workflowMode, routeId, routeCatalog, routeOriginId, importKind, importContent,
  importVersion, busyControl, controlNote, versionsFor, versions, versionsNote,
  compareIds, compareOpen, projectList, projectListLoading, projectListError,
  chatMessages, currentStage, currentStageIndex, prevStage, nextStage,
  contentReady, contentText, contentDocument, contentPayload, visibleArtifact,
  positioning, decisionSummary, agentState,
  stageArtifact,
} = storeToRefs(store);

/** 画布文件所在的工作目录（与画布面板同源：同一个 Pinia 当前项目）。 */
const workspaceStore = useWorkspaceStore();

const {
  loadOverview, loadStageContent, selectStage, registerAndLoad, restoreLastProject,
  switchProject, loadProjectList, pushMessage, loadAgentState, savePositioning,
} = store;

/* P5-01 逐阶段技能勾选（71 项目录；未勾选 ⇒ 该阶段提示词逐字不变） */
type SkillItem = { id: string; name_cn: string; name_en: string; summary: string; preferred_stage: string; library_file: string };
const skillStages = ["S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09"];
const skillCatalog = ref<SkillItem[]>([]);
const skillCatalogLoading = ref(false);
const skillStage = ref("S01");
const skillSelection = ref<Record<string, string[]>>({});
const skillNote = ref("");
const skillCatalogForStage = computed(() => {
  const stage = skillStage.value;
  return [...skillCatalog.value].sort((a, b) => {
    const score = (item: SkillItem) => (item.preferred_stage === stage ? 0 : item.preferred_stage === "通用" ? 1 : 2);
    return score(a) - score(b) || a.id.localeCompare(b.id);
  });
});
const skillPicksCurrent = computed<string[]>({
  get: () => skillSelection.value[skillStage.value] ?? [],
  set: ids => { skillSelection.value = { ...skillSelection.value, [skillStage.value]: ids }; },
});
async function loadSkillCatalog() {
  skillCatalogLoading.value = true;
  try {
    const { data } = await axios.get<ApiEnvelope<{ items: SkillItem[] }>>("/api/filmBridge/skills/catalog");
    skillCatalog.value = data.data.items;
  } catch {
    // 目录加载失败不打扰主流程，面板显示为空。
  } finally {
    skillCatalogLoading.value = false;
  }
}
async function loadSkillSelection() {
  if (!projectId.value) return;
  try {
    const { data } = await axios.get<ApiEnvelope<{ selection: Record<string, string[]> }>>(
      "/api/filmBridge/skills/selection", { params: { project_id: projectId.value } });
    skillSelection.value = data.data.selection ?? {};
  } catch {
    // 读不回按空勾选处理（与平台零上下文语义一致）。
  }
}
async function saveSkillSelection() {
  if (!projectId.value || busyControl.value) return;
  busyControl.value = "skillSave";
  skillNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ payload: { payload_hash: string } }>>(
      "/api/filmBridge/skills/selection",
      { project_id: projectId.value, selection: skillSelection.value });
    skillNote.value = `已保存逐阶段勾选（载荷 hash ${data.data.payload.payload_hash.slice(0, 12)}…）；未勾选的阶段提示词逐字不变。`;
  } catch (error) {
    skillNote.value = `保存技能勾选失败：${describeApiError(error)}`;
  } finally {
    busyControl.value = "";
  }
}
async function previewSkillInject() {
  if (!projectId.value || busyControl.value) return;
  busyControl.value = "skillPreview";
  skillNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ block_chars: number; block_sha256: string }>>(
      "/api/filmBridge/skills/injectPreview",
      { project_id: projectId.value, stage: skillStage.value });
    skillNote.value = data.data.block_chars > 0
      ? `${skillStage.value} 注入预演：${data.data.block_chars} 字符，hash ${data.data.block_sha256.slice(0, 12)}…（与出稿同一装配函数）`
      : `${skillStage.value} 未勾选 ⇒ 出稿提示词逐字不变（零上下文保证）。`;
  } catch (error) {
    skillNote.value = `预演技能注入失败：${describeApiError(error)}`;
  } finally {
    busyControl.value = "";
  }
}

/* T-07 跨窗口冲突提示（只读提示，不自动合并）：
   心跳登记本窗口正在看的项目；同项目出现其他活跃窗口时给出横幅。 */
const presenceWindowId = crypto.randomUUID();
const presenceOthers = ref<{ windowId: string; panel: string }[]>([]);
let presenceTimer: ReturnType<typeof setInterval> | undefined;
const presenceHeaders = { headers: { "x-toonflow-workspace": "1" } };
async function presenceHeartbeat() {
  if (!projectId.value) return;
  try {
    const { data } = await axios.post<{ data: { conflict: boolean; others: { windowId: string; panel: string }[] } }>(
      "/api/workspaces/presence",
      { windowId: presenceWindowId, directory: `original-workbench:${projectId.value}`, panel: "original-workbench" },
      presenceHeaders,
    );
    presenceOthers.value = data.data.others;
  } catch {
    // presence 失败是提示级故障，不打扰主流程。
  }
}
function startPresence() {
  stopPresence();
  if (!projectId.value) return;
  void presenceHeartbeat();
  presenceTimer = setInterval(() => void presenceHeartbeat(), 10_000);
}
function stopPresence() {
  if (presenceTimer) clearInterval(presenceTimer);
  presenceTimer = undefined;
  presenceOthers.value = [];
}
watch(projectId, () => { startPresence(); void loadSkillSelection(); });
onBeforeUnmount(() => {
  stopPresence();
  void axios.delete("/api/workspaces/presence", { params: { windowId: presenceWindowId }, ...presenceHeaders }).catch(() => {});
});

/* 九阶段入口与刷新恢复 */
const route = useRoute();

/* ── 布局状态（Phase 1 · 1.2）──────────────────────────────────────────
 * 左栏宽度用**像素**存（原生 range 的值域就是像素，见 C14）；
 * 只存比例不成立 —— range 的 min/max 是固定像素。
 */
const leftWidthMin = 248;
const leftWidthMax = 440;
const leftWidthDefault = 440;
/** 24.9% 是实测基准；把手值仍保持 248–440（与原作一致），按比例映射后布局。 */
const leftWidthRatio = computed(() => (leftWidth.value / leftWidthMax * 24.9).toFixed(2));
const leftWidth = ref(leftWidthDefault);
/* 右栏宽度：与左栏同构（像素值域 + 原生 range 把手）。
 * 交互与左栏**镜像**：左栏把手往右拖 ⇒ 左栏变宽；右栏把手往左拖 ⇒ 右栏变宽。
 * 统一口径 =「边缘跟随指针」：把手在栏的哪一侧，往那边拖就是把那条边往外拉。
 * 默认值映射回 21.3%（与原「右栏固定 21.3%」完全一致），可调区间 15.1%–34%。 */
const rightWidthMin = 440;
const rightWidthMax = 990;
const rightWidthDefault = 620;
const rightWidthRatio = computed(() => (rightWidth.value / rightWidthMax * 34).toFixed(2));
const rightWidth = ref(rightWidthDefault);
/**
 * range 的滑块位置与栏宽**镜像**。
 *
 * 原生 range 的拖拽方向固定（往左拖 ⇒ 值变小），而右栏要「往左拖 ⇒ 栏变宽」，
 * 所以把滑块位置取反：滑块最左 = 最宽。
 * 这样键盘（← 键）与拖拽给出**同一个**语义：把手朝哪边推，栏就朝哪边长。
 */
const rightRangeValue = computed(() => rightWidthMax - (rightWidth.value - rightWidthMin));
const leftCollapsed = ref(false);
const rightCollapsed = ref(false);
const focusMode = ref(false);
const contentExpanded = ref(false);
/**
 * 完整稿审阅窗口的上下文（洋子范式：阶段产物完成后弹出）。
 *
 * 既承载**当前阶段**的草稿（可采用），也承载**历史产物**（只读查看）。
 */
const review = reactive({
  visible: false,
  stageId: "",
  stageName: "",
  contentText: "",
  documentText: "",
  /** S09：结构化产物正文（三轮复核面板的数据源）。 */
  payload: null as Record<string, unknown> | null,
  /** 正在审阅的 artifact —— 编辑修订必须明确改的是哪一版。 */
  artifactId: 0,
  /** 只有「当前稿」允许编辑；历史稿只读。 */
  canEdit: false,
  nextStageId: "",
  nextStageName: "",
  canAdopt: false,
});
const canvasTab = ref<CanvasTabKey>("docs");
/** 画布全屏（C15）：三栏收起 → 进入全屏画布 → 顶栏可唤回。 */
const canvasFullscreen = ref(false);
/**
 * 画布全屏里显示哪一块（洋子口径：同一页面内切换视图，不新开页面）。
 * * `canvas`   —— 画布本体；
 * * `assets`   —— 本剧资产（角色·场景·道具·分镜图）的生成与采用面板；
 * * `timeline` —— 剪辑时间线（我方对应「镜头墙」：视频镜头 / 一键拼接 / 导出成片）。
 */
const canvasFullscreenView = ref<"canvas" | "timeline">("canvas");
/** 本剧资产库弹窗（洋子口径：独立弹窗，不占右栏；负责人 2026-12-20）。 */
const assetLibraryVisible = ref(false);
/**
 * 当前工作区目录。
 *
 * 两个来源：路由上的 `?directory=`（首页「开始创作」带过来）与工作区 store 的当前项目。
 * 以前只认 store，于是**从首页直接进工作台**时 store 里还没有项目 ⇒
 * 资产库与剪辑时间线整块不渲染（表现为「点开是空的」）。
 */
const activeDirectory = computed(() => {
  const fromQuery = typeof route.query.directory === "string" ? route.query.directory : "";
  return fromQuery || workspaceStore.project?.directory || "";
});
const fullscreenCanvasRef = ref<InstanceType<typeof canvasPanel>>();
/** 本剧资产库弹窗面板（候选板操作后要让它重读一次）。 */
const assetLibraryRef = ref<InstanceType<typeof assetLibrary>>();
/** 导演风格与色卡弹窗（洋子原版功能复刻：挂载资料包 + 预览导演风格）。 */
const directorStyleVisible = ref(false);
const directorLibraryRoot = ref("");
const comfySetupVisible = ref(false);
/** 独立画布窗口的句柄（用于「收回画布窗口」）。 */
const canvasWindowRef = ref<Window | null>(null);
const canvasWindowOpen = ref(false);
const chatRef = ref<InstanceType<typeof stageChat>>();
const stageDocsRef = ref<InstanceType<typeof stageDocs>>();
// U16（负责人裁决 ①）：当前**正在跑的出稿作业**（job_id + 阶段）——
// 「不再等待」只停本端等待；「取消出稿」才真取消平台作业。
const activeJobId = ref("");
const activeJobStage = ref("");
const chatDraft = ref("");
/** 对话栏模型选择（与首页大输入卡片同一个 `modelPopover`；WorkBuddy 会员模型走 CLI 订阅通道）。 */
const chatModelStorageKey = "toonflow.originalWorkbench.chatModel";
const chatModel = ref(settingsStorage.getItem(chatModelStorageKey) ?? "");
watch(chatModel, value => {
  try { settingsStorage.setItem(chatModelStorageKey, value); } catch { /* 存储不可用时仅保留内存态 */ }
});
const chatModelIdentity = computed(() => findNodeModel(modelChoices.value, chatModel.value));
/**
 * 对话区输入是否**已被声明为「本阶段修改指令」**（由「修改本阶段」按钮预填）。
 *
 * 用来区分两条通道：普通输入在首阶段首稿时是**创意 brief**；
 * 而「修改本阶段」预填的文本**永远是指令**（哪怕在 S01 首稿时）。
 */
const chatDraftIsInstruction = ref(false);
/** 最近一次「修改本阶段」预填的指令模板（用于识别用户是否改写了它）。 */
const prefillInstructionText = ref("");

/**
 * 对话区输入变化。
 *
 * 用户**自己动过**输入框 ⇒ 这句话是他当下给 AI 的请求
 * ⇒ 首阶段首稿时按**创意 brief** 处理（洋子手册：阶段 01 在对话区发灵感）。
 * 「修改本阶段」预填的文本不算（它由 `prefillRegenerate` 单独标记为指令）。
 */
function onDraftInput(value: string) {
  chatDraft.value = value;
  // 用户改掉了预填的指令模板 ⇒ 回到「这是用户自己的请求」（首阶段首稿时按创意 brief 处理）。
  if (chatDraftIsInstruction.value && !value.startsWith(prefillInstructionText.value)) {
    chatDraftIsInstruction.value = false;
  }
}

/**
 * 对话区输入框提示语 —— 按当前阶段的**真实语义**给。
 *
 * 首阶段首稿：这里写的是**创意**（洋子手册：阶段 01 在对话区发灵感）；
 * 其余情况：这里写的是**本阶段修改指令**。
 */
const chatInputPlaceholder = computed(() => {
  const stage = currentStage.value;
  // 与 `generateStage` 同一口径：平台的 `latest_draft` 空值是 `{}` ⇒ 看 `artifact_id`。
  const firstDraft = stage && !stage.has_current_artifact && !stage.latest_draft?.artifact_id;
  if (stage?.stage === "S01" && firstDraft) {
    return "Enter发送，Shift + Enter换行；这里写你的故事灵感，AI 据此出「故事立项书」";
  }
  return "Enter发送，Shift + Enter换行；本阶段修改指令会单独传给 AI";
});

/** 「修改本阶段」：只预填输入框，不自动发送（BUG-01）。 */
function prefillRegenerate() {
  const stage = currentStage.value;
  if (!stage) return;
  chatDraft.value = `请只修改 ${stage.stage} ${stage.name}，其他内容保持不变：`;
  // 预填的文本**是指令**，不是创意 ⇒ 首阶段首稿时也不能被当成 brief。
  prefillInstructionText.value = chatDraft.value;
  chatDraftIsInstruction.value = true;
  void chatRef.value?.focusInput();
}

/** 专注对话与画布全屏是两种不同视图，互不叠加（BUG-08）。 */
function toggleFocus() {
  focusMode.value = !focusMode.value;
  if (focusMode.value) canvasFullscreen.value = false;
}
function openCanvasFullscreen() {
  canvasFullscreen.value = true;
  canvasFullscreenView.value = "canvas";
  focusMode.value = false;
}

/** 退出画布全屏：回到三栏（洋子口径「退出画布全屏」）。 */
function exitCanvasFullscreen() {
  canvasFullscreen.value = false;
  canvasFullscreenView.value = "canvas";
}

/** 画布全屏里切到剪辑时间线（洋子：同一页面内切换视图）。 */
function showCanvasTimeline() {
  canvasFullscreenView.value = "timeline";
}

/** 画布就绪（整理布局等动作要等内核 ready）。 */
const fullscreenCanvasReady = computed(() => !!fullscreenCanvasRef.value?.canvasReady);

/**
 * 从资产库跳到画布上的某个节点（生成/修改都在画布上做）。
 *
 * 顺序很重要：先切到画布视图（画布内核此时才挂载），再等 `canvasReady`，
 * 最后才定位节点 —— 否则节点还没进 DOM，定位会落空。
 */
async function gotoCanvasNode(nodeId: string) {
  assetLibraryVisible.value = false;
  canvasFullscreen.value = true;
  canvasFullscreenView.value = "canvas";
  const deadline = Date.now() + 8000;
  while (Date.now() < deadline) {
    if (fullscreenCanvasReady.value) break;
    await new Promise(resolve => setTimeout(resolve, 120));
  }
  if (!fullscreenCanvasRef.value) return;
  const located = await fullscreenCanvasRef.value.focusNode(nodeId);
  if (!located) ElMessage.warning("画布上找不到这个资产节点，可能已被删除。");
}

/**
 * 候选板（洋子「画布待选区」）：
 * * 带路径 + `visible=true`  ⇒ 把这些候选**建到画布上**并打上 `onCandidateBoard` 标记（「放到待选区」/「全部待选图上画布」）；
 * * 带路径 + `visible=false` ⇒ 取消这些图的待选区标记（「移出待选区」，文件保留）；
 * * 不带路径 ⇒ 只是切到画布待选区（「查看画布待选区」）。
 */
async function onViewBoard(paths?: string[], visible = true) {
  assetLibraryVisible.value = false;
  canvasFullscreen.value = true;
  canvasFullscreenView.value = "canvas";
  const deadline = Date.now() + 8000;
  while (Date.now() < deadline) {
    if (fullscreenCanvasReady.value) break;
    await new Promise(resolve => setTimeout(resolve, 120));
  }
  const panel = fullscreenCanvasRef.value;
  if (!paths?.length || !panel) return;
  if (!visible) {
    const removed = panel.removeFromBoard(paths);
    if (removed) ElMessage.success(`已把 ${removed} 项移出画布待选区。`);
    else ElMessage.warning("画布待选区里没有找到这些图。");
  } else {
    const created = await panel.addCandidateNodes(paths);
    if (created) ElMessage.success(`已把 ${created} 张候选图放到画布待选区。`);
  }
  // 候选板状态在**画布文件**里 ⇒ 必须先落盘，服务端才读得到新状态。
  await panel.flushSave?.();
  // 候选板状态变了 ⇒ 让资产库面板重读一次（同时复位忙碌态）。
  assetLibraryRef.value?.refresh();
}

/** 整理布局：交给画布内核的自动排布（按连通分组分行）。 */
async function arrangeCanvasNodes() {
  const panel = fullscreenCanvasRef.value;
  if (!panel?.canvasReady) {
    ElMessage.warning("画布尚未就绪，稍后再试。");
    return;
  }
  await panel.arrangeNodes();
}

const layoutStorageKey = "toonflow.originalWorkbench.layout";

function persistLayout() {
  try {
    localStorage.setItem(layoutStorageKey, JSON.stringify({
      leftWidth: leftWidth.value,
      rightWidth: rightWidth.value,
      leftCollapsed: leftCollapsed.value,
      rightCollapsed: rightCollapsed.value,
    }));
  } catch {
    // 浏览器禁用本地存储时忽略：不阻断工作台主流程。
  }
}

function restoreLayout() {
  try {
    const raw = localStorage.getItem(layoutStorageKey);
    if (!raw) return;
    const saved = JSON.parse(raw) as { leftWidth?: number; rightWidth?: number; leftCollapsed?: boolean; rightCollapsed?: boolean };
    if (typeof saved.leftWidth === "number" && saved.leftWidth >= leftWidthMin && saved.leftWidth <= leftWidthMax) {
      leftWidth.value = saved.leftWidth;
    }
    if (typeof saved.rightWidth === "number" && saved.rightWidth >= rightWidthMin && saved.rightWidth <= rightWidthMax) {
      rightWidth.value = saved.rightWidth;
    }
    if (typeof saved.leftCollapsed === "boolean") leftCollapsed.value = saved.leftCollapsed;
    if (typeof saved.rightCollapsed === "boolean") rightCollapsed.value = saved.rightCollapsed;
  } catch {
    // 存储不可用或内容损坏 ⇒ 用默认值，不阻断。
  }
}

function onLeftWidthInput(event: Event) {
  const value = Number((event.target as HTMLInputElement).value);
  if (!Number.isFinite(value)) return;
  leftWidth.value = value;
  persistLayout();
}

function onRightWidthInput(event: Event) {
  const value = Number((event.target as HTMLInputElement).value);
  if (!Number.isFinite(value)) return;
  // 滑块位置与栏宽镜像（见 rightRangeValue）。
  rightWidth.value = rightWidthMax - (value - rightWidthMin);
  persistLayout();
}

/** 双击 ⇒ 恢复默认宽度（= range 的 Max，与原作一致）。 */
function resetLeftWidth() {
  leftWidth.value = leftWidthDefault;
  persistLayout();
}

/** 双击 ⇒ 恢复默认宽度（与左栏同口径）。 */
function resetRightWidth() {
  rightWidth.value = rightWidthDefault;
  persistLayout();
}

/* ── 写动作（Phase 0 已验收的语义，一条不改）───────────────────────────── */

async function goStage(stage: StageRow | null) {
  if (!stage) return;
  await selectStage(stage.stage);
}

/**
 * 跳过文案映射（2.4 / E7）：**按钮文案与弹窗标题共用这一份** ⇒ 不可能再不一致。
 *
 * * S03 ⇒「跳过本可选步骤」（手册七章）
 * * S06 ⇒「跳过 / 进入 07 LIRA」（手册明文）
 *
 * 说明文案也随阶段变化：S06 额外说明「只出体检报告，不改 05 已锁剧本」
 * （手册六章 06 的「黄金保护机制」）。
 */
const skipCopy = computed(() => {
  const stage = currentStage.value;
  if (!stage) return { button: "跳过本可选步骤", title: "跳过本可选步骤", hint: "" };
  if (stage.stage === "S06") {
    return {
      button: "跳过 / 进入 07 LIRA",
      title: "跳过 / 进入 07 LIRA",
      // ElMessageBox 的 message 是**纯文本**（不渲染 Markdown）⇒ 这里不能用 `**`。
      hint: "跳过 06 只出体检报告，不改 05 已锁剧本；下游阶段按已锁 05 继续。",
    };
  }
  return { button: "跳过本可选步骤", title: "跳过本可选步骤", hint: "" };
});

/** 跳过本可选步骤：原因与批准人必填（M5：手册不要求但平台 schema 要求）。 */
async function skipStage() {
  const stage = currentStage.value;
  if (!stage || !stage.skippable) return;
  let reason = "";
  let approvedBy = "";
  const copy = skipCopy.value;
  try {
    const reasonResult = await ElMessageBox.prompt(
      `跳过 ${stage.stage} ${stage.name} 需要说明原因（必填，会随记录留痕）。${copy.hint}`,
      copy.title,
      {
        confirmButtonText: "下一步",
        cancelButtonText: "取消",
        inputPlaceholder: "如：现实向题材，无需架空规则",
        inputValidator: value => !!value.trim() || "请填写原因",
      },
    );
    reason = reasonResult.value.trim();
    const approverResult = await ElMessageBox.prompt(
      "记录批准人（必填，人工闸门不代签）。",
      copy.title,
      {
        confirmButtonText: "确认跳过",
        cancelButtonText: "取消",
        inputValue: "本人",
        inputValidator: value => !!value.trim() || "请填写批准人",
      },
    );
    approvedBy = approverResult.value.trim();
  } catch {
    return; // 用户取消
  }
  busyStage.value = stage.stage;
  error.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ record_artifact_id: number }>>(
      "/api/filmBridge/workbench/skip",
      { project_id: projectId.value, stage: stage.stage, reason, approved_by: approvedBy },
    );
    stageFeedback.value = {
      ...stageFeedback.value,
      [stage.stage]: `已跳过（未锁稿）· 记录 ${data.data.record_artifact_id} · 批准人 ${approvedBy}`,
    };
    await loadOverview();
  } catch (err) {
    stageFeedback.value = { ...stageFeedback.value, [stage.stage]: `跳过失败：${describeApiError(err)}` };
    error.value = describeApiError(err);
  } finally {
    busyStage.value = "";
  }
}

/**
 * 出稿（Phase 1 · 1.3 支持**本阶段修改指令**）。
 *
 * `instruction` 与 `brief` **严格分开**：brief 在平台侧恒以「一句话创意」出现，
 * 且只进 S01 的 required_inputs；把改稿指令塞进 brief ⇒ 模型当成新创意 ⇒
 * 改稿回路不生效（方案 §1 C1）。
 *
 * == S01 的对话区输入是**创意**，不是指令（2026-12-12 E2E 修）==
 * 洋子手册【阶段 01 概念锚定】：「如果你有现成故事灵感，**直接在底部输入框发送**」
 * ⇒ 首阶段的对话输入**就是**一句话创意 ⇒ 必须走 `brief`
 * （平台 S01 的 `required_inputs.theme` 只来自 `brief`；S01 没有上游，
 * `brief` 缺失时平台只能回 400 `brief_missing`）。
 *
 * == 何时算「首阶段的创意输入」==
 * 以**平台侧**为准：本阶段**还没出过稿**（`has_current_artifact` 为假）
 * ⇒ 这是首稿，对话输入是创意；
 * 首稿之后（S01 已有稿 / S02+）⇒ 对话输入是**修改指令**。
 *
 * 返回**带判别**的结果（U16）：`draft` = 出了稿；`cancelled` = 用户取消了（**不是失败**）；
 * `failed` = 失败。
 */
async function generateStage(
  stage: string,
  stageRequest = "",
  mode: "draft" | "clarify" = "draft",
): Promise<{ kind: "draft" | "clarify" | "cancelled" | "failed"; text: string; artifactId?: number } | null> {
  if (!projectId.value) {
    error.value = "请先登记项目";
    return null;
  }
  const request = stageRequest.trim();
  const stageRow = overview.value?.stages.find(s => s.stage === stage);
  // ⚠️ 平台把「没有草稿」序列化成 **`{}`（空对象）而不是 `null`** ⇒
  // 真值判断会误判成「有草稿」⇒ 一律看 `artifact_id`（与 `canAdopt` 同一口径）。
  const hasDraft = !!stageRow?.latest_draft?.artifact_id;
  const isFirstDraft = !stageRow?.has_current_artifact && !hasDraft;
  // 首阶段首稿 ⇒ 对话输入是创意 brief；且「一句话创意」框里已有内容时以框为准（框 = 已确立的主题）。
  const chatIsCreative = stage === "S01" && isFirstDraft && !brief.value.trim() && !chatDraftIsInstruction.value;
  const effectiveBrief = chatIsCreative ? request : brief.value.trim();
  // ⚠️ 对话输入在**首稿**时是创意（进 brief），之后是修改指令（进 instruction）。
  // 对齐轮与出稿轮**同一口径**（对齐轮同样需要事实来源）。
  const effectiveInstruction = chatIsCreative ? "" : request;

  if (stage === "S01" && isFirstDraft && !effectiveBrief) {
    error.value = "S01 需要一句话创意：请在对话区输入你的故事灵感（或填左栏「一句话创意」）后点「出稿」";
    stageFeedback.value = { ...stageFeedback.value, [stage]: `出稿失败：${error.value}` };
    return null;
  }
  if (chatIsCreative) {
    // 回填「一句话创意」框 ⇒ 对话区与左栏显示的是**同一份**创意（单一真相）。
    brief.value = request;
  }

  busyStage.value = stage;
  error.value = "";
  try {
    // 路线三参数随出稿一起送（B5 闭合）——不传则平台读项目已存路线。
    const route = routeCatalog.value?.routes.find(r => r.id === routeId.value);
    // U16（负责人裁决 ①）：出稿走**作业制** —— 立即拿到 job_id，后台出稿。
    // ⇒ 用户可以「不再等待」（只停本端等待）或「取消出稿」（真取消）。
    const selected = chatModelIdentity.value;
    const { data: started } = await axios.post<ApiEnvelope<{ job_id: string }>>(
      "/api/filmBridge/workbench/generateJob",
      {
        project_id: projectId.value,
        stage,
        brief: effectiveBrief,
        ...(selected?.providerId === "workbuddyCli" ? { provider_id: "workbuddyCli", model_id: selected.modelId } : {}),
        ...(route ? {
          route_id: route.id,
          target_duration_sec: route.target_duration_sec,
          aspect_ratio: route.aspect_ratio,
        } : {}),
        ...(effectiveInstruction ? { instruction: effectiveInstruction } : {}),
        // **出稿模式**（批次 B）：`clarify` = 对齐轮（自由文本、零落库）；
        // `draft` = 出稿轮（结构化产物）。缺省不传 ⇒ 平台按 draft 处理。
        ...(mode === "clarify" ? { mode: "clarify" as const } : {}),
      },
    );
    const jobId = started.data.job_id;
    activeJobId.value = jobId;
    activeJobStage.value = stage;
    const outcome = await pollJob(jobId, stage);
    activeJobId.value = "";
    if (outcome.status === "succeeded" && outcome.result) {
      const r = outcome.result as GenerateResult & ClarifyResult;
      // ⚠️ **对齐轮**结果：自由文本，**没有 artifact** ⇒ 不能报「已出稿」。
      if (r.kind === "clarification") {
        stageFeedback.value = { ...stageFeedback.value, [stage]: "已对齐（等你拍板）" };
        await loadAgentState();
        return { kind: "clarify", text: r.reply || "" };
      }
      const summary = `artifact ${r.artifact_id} · ${r.llm_calls} 次出网 · ${Math.round(r.elapsed_ms / 1000)}s`;
      stageFeedback.value = { ...stageFeedback.value, [stage]: `已出稿 · ${summary}` };
      await loadOverview();
      await loadAgentState();
      return { kind: "draft", text: summary, artifactId: r.artifact_id };
    }
    if (outcome.status === "cancelled") {
      // ⚠️ **取消不是失败**：不推「出稿失败」，也不谎称出了稿。
      stageFeedback.value = { ...stageFeedback.value, [stage]: "已取消出稿（未落库、未锁稿）" };
      await loadOverview();
      return { kind: "cancelled", text: "已取消出稿（未落库、未锁稿）" };
    }
    const reason = outcome.error?.reason_text || (mode === "clarify" ? "对齐失败" : "出稿失败");
    error.value = reason;
    stageFeedback.value = { ...stageFeedback.value, [stage]: `出稿失败：${reason}` };
    return { kind: "failed", text: reason };
  } catch (err) {
    const reason = describeApiError(err);
    stageFeedback.value = { ...stageFeedback.value, [stage]: `出稿失败：${reason}` };
    error.value = reason;
    return { kind: "failed", text: reason };
  } finally {
    busyStage.value = "";
    activeJobId.value = "";
  }
}

/**
 * 轮询作业状态（**每 1 秒**一次）。
 *
 * ⚠️ 「不再等待」时**不停止轮询**，只把 `busyStage` 让出来（转圈停掉）——
 * 作业继续在平台跑，**完成后仍会更新阶段反馈并刷新总览**
 * ⇒ 用户回来就能看到结果（这正是「不再等待」的真实语义）。
 */
async function pollJob(jobId: string, stage: string): Promise<{ status: string; result?: unknown; error?: { reason_text?: string } }> {
  // 上限 30 分钟 —— 超时按失败处理（不无限轮询）。
  const deadline = Date.now() + 30 * 60 * 1000;
  while (Date.now() < deadline) {
    const { data } = await axios.get<ApiEnvelope<{ status: string; result?: unknown; error?: { reason_text?: string } }>>(
      "/api/filmBridge/workbench/generateJobStatus",
      { params: { project_id: projectId.value, job_id: jobId } },
    );
    const job = data.data;
    if (job.status !== "running") return job;
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  return { status: "failed", error: { reason_text: "等待超时（作业仍在平台后台跑，可稍后刷新总览查看）" } };
}

/**
 * U16 ②「不再等待」：**只停本端等待**，不取消平台作业。
 *
 * ⚠️ 必须**说清楚**：平台可能仍在出稿并落库 ⇒ 结果会出现在该阶段的草稿里。
 */
function abandonGeneration() {
  if (!activeJobId.value) return;
  busyStage.value = "";
  ElMessage({
    type: "info",
    message: "已停止等待。若本轮触发了出稿，平台可能仍在后台完成，结果会出现在该阶段的草稿里。",
    duration: 6000,
  });
}

/** U16 ①「取消出稿」：**真取消**平台作业（出网途中断流 / 出网后丢弃，不落库也不锁稿）。 */
async function cancelGeneration() {
  if (!activeJobId.value) return;
  const jobId = activeJobId.value;
  const stage = activeJobStage.value;
  try {
    await axios.post("/api/filmBridge/workbench/generateJobCancel", {
      project_id: projectId.value,
      job_id: jobId,
    });
    busyStage.value = "";
    if (stage) {
      stageFeedback.value = { ...stageFeedback.value, [stage]: "已取消出稿（未落库、未锁稿）" };
    }
    ElMessage({ type: "success", message: "已取消出稿：不会产生产物，也不会锁稿。", duration: 4000 });
  } catch (err) {
    ElMessage.error(`取消失败：${describeApiError(err)}`);
  }
}

/**
 * 中栏「说一句话 → AI 写稿」回路（Phase 1 · 1.3）。
 *
 * 用户输入 ⇒ **首阶段首稿**时作创意 brief、**其余**作本阶段修改指令
 * （通道归属见 `generateStage`）；出稿成功后把**这一稿的正文**写进消息流
 * （**内存态**，不落库）——用户当场就能在对话栏审阅。
 *
 * ⚠️ **失败时只推失败消息**（2026-12-12 E2E 修）：原先无条件推「已出稿」，
 * 于是 400 `brief_missing` 也显示「已出稿，请核对正文后采用」——**假成功**。
 */
/**
 * 从对话输入里识别「用户想去哪个阶段」。
 *
 * == 为什么需要 ==
 * 用户在 **S07** 阶段输入「继续 S08ACTING 表演设计」，期望的是**推进到 S08 出稿**；
 * 而此前一律按**当前阶段**出稿 ⇒ 又出了一份 S07（实测：作业 stage_id=S07，
 * 产出 artifact 465，而 S08 从未出稿）。这是「产物不推进」的直接原因。
 *
 * == 识别口径（宁可漏，不可错切）==
 * ① **阶段编号** `S01`–`S09` ⇒ 命中即采用（最明确）。
 *    ⚠️ 不能用 `\bS0(\d)\b` ——「S08ACTING」里 8 与 A 都是单词字符，`\b` 不成立；
 *    改为「前面不是字母数字、后面不是数字」。
 * ② **阶段名** ⇒ 用 overview 里的真实名字派生核心中文词做包含匹配，
 *    且**必须同时出现推进意图词**（继续/推进/切到/进入/开始/出稿/生成…），
 *    免得「图像资产做得不错」这类随口一提被当成要切阶段。
 */
function resolveStageIntent(text: string): string | null {
  const raw = text.trim();
  if (!raw) return null;
  const byCode = raw.match(/(?<![A-Za-z0-9])S0([1-9])(?![0-9])/i);
  if (byCode) return `S0${byCode[1]}`;
  const intentWords = /(继续|推进|切到|切至|进入|开始|转到|去做|出稿|生成|做一版|出一下)/;
  if (!intentWords.test(raw)) return null;
  const stages = overview.value?.stages ?? [];
  for (const stage of stages) {
    if (!stage.name) continue;
    // 去掉括号补充说明与英文词，剩下的中文连续段就是这个阶段的可识别核心词。
    const keywords = stage.name.replace(/[（(][^）)]*[）)]/g, " ").match(/[一-龥]{2,}/g) ?? [];
    if (keywords.some(keyword => raw.includes(keyword))) return stage.stage;
  }
  return null;
}

async function submitChat(draft: string) {
  // 用户明确指向另一个阶段 ⇒ 先切过去，再在**那个阶段**出稿。
  const intent = resolveStageIntent(draft);
  const switched = !!intent && intent !== currentStageId.value;
  if (switched) await selectStage(intent as string);
  const stage = currentStage.value;
  if (!stage) return;
  chatDraft.value = "";
  chatDraftIsInstruction.value = false;
  pushMessage({ role: "user", text: draft, stage: stage.stage });
  // ⚠️ **档位随动**（M5）：新手档默认先对齐（先给候选再出稿）；
  // 进阶/高手默认直接出稿（不默认先列选项再停下等选择）。
  // 已有稿之后的「修改本阶段」一律直接出稿。
  // ⚠️ **跨阶段推进不走对齐轮**：用户说「继续 S08」是要那个阶段的稿，
  // 不是要一轮方案讨论 ⇒ 切阶段触发的出稿一律直接出稿。
  const hasDraft = !!stage.latest_draft?.artifact_id || !!stage.has_current_artifact;
  const mode = !switched && !hasDraft && collabMode.value === "beginner" ? "clarify" : "draft";
  const outcome = await generateStage(stage.stage, draft, mode);
  pushDraftOutcome(stage, outcome);
}

/**
 * 出稿结果 → 对话区的一条 AI 消息（**唯一出口**）。
 *
 * == 草稿正文直接写进这条消息 ==
 * 手册七章：「当 AI 在对话框里写完这一步的方案后……」——
 * 用户要的是**在对话栏就能审阅这一稿**，不是只看到一句「已出稿」。
 * 正文与正文面板共用 `contentText`（同一份口径，不会两处不一样）。
 *
 * ⚠️ **失败时只推失败消息**（2026-12-12 E2E 修）：原先无条件推「已出稿」，
 * 于是 400 `brief_missing` 也显示「已出稿，请核对正文后采用」——**假成功**。
 */
function pushDraftOutcome(
  stage: StageRow,
  outcome: { kind: "draft" | "clarify" | "cancelled" | "failed"; text: string; artifactId?: number } | null,
) {
  if (!outcome || outcome.kind === "failed") {
    pushMessage({
      role: "ai",
      text: `出稿失败：${error.value || outcome?.text || "未知原因"}`,
      stage: stage.stage,
    });
    return;
  }
  if (outcome.kind === "cancelled") {
    // 取消 ≠ 失败，也 ≠ 出了稿 —— 如实说。
    pushMessage({ role: "ai", text: "已取消出稿（未落库、未锁稿）。", stage: stage.stage });
    return;
  }
  // ⚠️ **对齐轮**：这是**讨论**不是产物 ⇒ 不展开正文面板、不说「已出稿」。
  if (outcome.kind === "clarify") {
    pushMessage({
      role: "ai",
      text: `${outcome.text}\n\n—— 以上是对齐建议，不是成品稿。选一个方向后点「按当前对齐出稿」，或直接回「选 A」。`,
      stage: stage.stage,
    });
    return;
  }
  // 出稿后**弹出完整稿审阅**（洋子范式）。
  //
  // == 为什么正文不再塞进这条消息 ==
  // 整份正文内联进对话历史，会和上下文挤在同一块滚动区里 ——
  // 用户报「阶段展示面与对话历史完全重叠，根本看不清楚」。
  // 洋子的做法是：**完整稿进独立审阅窗口**，对话里只留一句结果摘要。
  // ⚠️ 同时收起对话栏内的联读正文区（`contentExpanded`），否则同一份正文
  // 在两个地方各出现一次 —— 那正是「重叠」的另一半。
  contentExpanded.value = false;
  openReviewForCurrentStage();
  // 出稿记录统一带 artifact_id + 主标题（固定机制）：
  // * artifact_id ⇒ 「打开完整稿」按钮（回溯入口）；
  // * artifactTitle ⇒ 卡片标题显示阶段全名 + artifact 号，不再只写笼统「已出稿」。
  // 二者与刷新后从平台会话回填的历史稿**同一格式**。
  const artifactId = outcome.artifactId;
  pushMessage({
    role: "ai",
    ...(artifactId ? {
      artifact_id: artifactId,
      artifactTitle: draftArtifactTitle(stage.name, artifactId),
    } : {}),
    text: `${stage.stage} ${stage.name} 已出稿（${outcome.text}）。`
      + "完整稿已弹出，请在审阅窗口里核对；"
      + "满意就点「仅采用这一版」锁稿，或「采用并继续到下一阶段」。",
    stage: stage.stage,
  });
}

/**
 * 「对齐方案」：**先讨论，再出稿**（批次 B 的两段式）。
 *
 * == 为什么要有这一步 ==
 * 此前是「一句话 → 直接出 JSON 稿」，模型只能填表 ⇒ 死板。
 * 洋子的做法是「先给判断 + 候选 + 推荐理由，作者拍板后才出正式稿」。
 * 这一步就是那个**对齐轮**：自由文本、**零落库**、不锁稿。
 */
async function clarifyStage() {
  const stage = currentStage.value;
  if (!stage) return;
  const draft = chatDraft.value.trim();
  if (draft) {
    chatDraft.value = "";
    chatDraftIsInstruction.value = false;
    pushMessage({ role: "user", text: draft, stage: stage.stage });
  }
  const outcome = await generateStage(stage.stage, draft, "clarify");
  pushDraftOutcome(stage, outcome);
}

/**
 * 首页带一句话创意进入 ⇒ **进入即在 S01 对齐方案**（用户不用把创意再敲一遍）。
 *
 * == 为什么必须自动出稿 ==
 * 首页「九阶段」已经把创意带来了；工作台若只把它放进「一句话创意」框就停下，
 * 对话栏会一片空白 —— 用户看不到任何稿子，只能自己再发一次。
 * 手册七章阶段 01：「如果你有现成故事灵感，直接在底部输入框发送」——
 * 创意已由首页提交 ⇒ 这一步由工作台代为发起。
 *
 * == 防重复扣费 ==
 * 只在**本次新建项目**（`justRegistered`）且 S01 **确实没有稿**时触发一次：
 * 刷新 / 重进同一项目不再出稿（`register` 幂等 ⇒ `created=false`）。
 */
async function autoDraftFirstStage() {
  const stage = overview.value?.stages.find(s => s.stage === "S01");
  if (!stage) return;
  if (stage.has_current_artifact || stage.latest_draft?.artifact_id) return;
  const creative = brief.value.trim();
  if (!creative) return;
  pushMessage({ role: "user", text: creative, stage: "S01" });
  // ⚠️ **默认走对齐轮**（不是直接出 JSON 稿）：这是本次要修的「死板」根因之一。
  const outcome = await generateStage("S01", "", "clarify");
  pushDraftOutcome(stage, outcome);
}

/**
 * 「出稿」：用当前项目上下文出一稿。
 *
 * ⚠️ 对话区里**已输入但还没发送**的内容**也要用上**（2026-12-12 E2E 修）：
 * 原先这里恒传空指令 ⇒ 用户「在对话区输入灵感 → 点出稿」等于**什么都没发**
 * （输入原封不动留着，平台只收到空 brief ⇒ 400 `brief_missing`）。
 */
async function regenerateStage() {
  const stage = currentStage.value;
  if (!stage) return;
  const draft = chatDraft.value.trim();
  if (draft) {
    chatDraft.value = "";
    chatDraftIsInstruction.value = false;
    pushMessage({ role: "user", text: draft, stage: stage.stage });
  }
  const outcome = await generateStage(stage.stage, draft);
  pushDraftOutcome(stage, outcome);
}

/** 「确认当前稿 / 采用」——沿用 Phase 0 的采用语义（证据链 + 人工闸门）。 */
async function adoptCurrentStage() {
  const stage = currentStage.value;
  if (!stage) return;
  // ⚠️ 采用**用户正在看的那一版**（`visibleArtifact`：已采用的 current 优先，
  //    否则最新草稿）—— 与正文同源。早先固定用 `stage.latest_draft.artifact_id`，
  //    而对话区正文取的是 `visibleArtifact` ⇒ 两者可能不是同一版 ⇒
  //    用户点「确认当前稿」却锁了另一版（实测：正文是 469，锁的是 468）。
  await adoptStage(stage, visibleArtifact.value?.artifact_id);
  const feedback = stageFeedback.value[stage.stage] ?? "";
  if (feedback.includes("已采用")) {
    pushMessage({
      role: "ai",
      text: `${stage.stage} ${stage.name} 已采用（锁稿）。下一阶段现在可以出稿了。`,
      stage: stage.stage,
    });
  }
}

/**
 * 采用（锁稿）：Phase 0 已验收的语义，含**盲点采用防线**与 `approved_by`。
 *
 * @param artifactId **要采用的哪一版**。不传 = 采用「最新未采用草稿」。
 *   ⚠️ 必须让调用方显式给出**它正在展示的那一版**：
 *   审阅弹窗里看的是某一版（`review.artifactId`），若这里固定用
 *   `stage.latest_draft.artifact_id`，就会**采用用户没在看的那一版**
 *   （实测：弹窗审阅 artifact 469，采用却锁了 468）。
 *
 * @returns 是否真的锁稿成功（取消或失败 ⇒ false）。
 *   「采用并继续到下一阶段」要靠它决定**要不要推进** —— 采用没成功就不许跳阶段。
 */
async function adoptStage(stage: StageRow, artifactId?: number): Promise<boolean> {
  const targetId = artifactId ?? stage.latest_draft?.artifact_id ?? 0;
  if (!projectId.value || !targetId) return false;
  // ⚠️ 盲点采用防线（M2）：正文**没加载出来**就不许采用。
  if (stage.stage === currentStageId.value && !contentReady.value) {
    error.value = "当前稿正文尚未载入，不能采用。";
    return false;
  }
  let approvedBy = "本人";
  try {
    const result = await ElMessageBox.prompt(
      `采用 ${stage.stage} ${stage.name} 的当前稿 revision ${stage.artifact_revision ?? "?"}？`,
      "确认采用",
      {
        confirmButtonText: "确认采用",
        cancelButtonText: "取消",
        inputValue: approvedBy,
        inputPlaceholder: "批准人（人工闸门不代签）",
        inputValidator: value => !!value.trim() || "请填写批准人",
      },
    );
    approvedBy = result.value.trim();
  } catch {
    return false; // 用户取消
  }
  busyStage.value = stage.stage;
  error.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<AdoptResult>>(
      "/api/filmBridge/workbench/adopt",
      {
        project_id: projectId.value,
        stage: stage.stage,
        artifact_id: targetId,
        operator: "本人",
        approved_by: approvedBy,
      },
    );
    stageFeedback.value = {
      ...stageFeedback.value,
      [stage.stage]: `已采用 · lock ${data.data.lock_id} r${data.data.lock_revision} · 批准人 ${approvedBy}`,
    };
    await loadOverview();
    return true;
  } catch (err) {
    stageFeedback.value = { ...stageFeedback.value, [stage.stage]: `采用失败：${describeApiError(err)}` };
    error.value = describeApiError(err);
    return false;
  } finally {
    busyStage.value = "";
  }
}

/**
 * 审阅弹窗「仅采用这一版」：采用当前稿（锁稿），**不推进**阶段。
 *
 * 洋子的对应动作是 `wt(false)`（采用但不续做下一个阶段）。
 */
async function reviewAdopt() {
  const stage = overview.value?.stages?.find((row) => row.stage === review.stageId);
  if (!stage) return;
  review.visible = false;
  // ⚠️ 采用**弹窗正在审阅的那一版**（`review.artifactId`），
  //    不是「最新未采用草稿」—— 否则会采用用户没在看的那一版。
  await adoptStage(stage, review.artifactId);
}

/**
 * 审阅弹窗「采用并继续到 {下一阶段}」：采用当前稿后切到下一阶段。
 *
 * 洋子的对应动作是 `wt(true)`（采用并续做）。
 * ⚠️ **采用没成功就不推进** —— 否则会出现「阶段没锁稿却跳到下一阶段」的脏状态。
 */
async function reviewAdoptAndContinue(nextStageId: string) {
  const stage = overview.value?.stages?.find((row) => row.stage === review.stageId);
  if (!stage) return;
  review.visible = false;
  // 同上：采用**弹窗正在审阅的那一版**。
  const adopted = await adoptStage(stage, review.artifactId);
  if (adopted && nextStageId) await selectStage(nextStageId);
}

/** 打开当前阶段的完整稿审阅窗口（出稿完成后自动弹；也可手动再打开）。 */
function openReviewForCurrentStage() {
  const stage = currentStage.value;
  if (!stage) return;
  review.stageId = stage.stage;
  review.stageName = stage.name;
  review.contentText = contentText.value;
  review.documentText = contentDocument.value;
  review.payload = contentPayload.value;
  // ⚠️ artifactId 必须与**正文同源**（`visibleArtifact`：已采用的 current 优先，
  //    否则最新草稿）—— 早先取 `latest_draft.artifact_id`，而正文取的是
  //    `visibleArtifact` ⇒ 两者可能**不是同一版** ⇒「编辑修订」会改错版本。
  review.artifactId = visibleArtifact.value?.artifact_id ?? 0;
  // 当前阶段的最新稿才允许编辑；历史稿在 openReviewArtifact 里单独判。
  review.canEdit = review.artifactId > 0;
  review.nextStageId = nextStage.value?.stage ?? "";
  review.nextStageName = nextStage.value?.name ?? "";
  review.canAdopt = contentReady.value && review.artifactId > 0;
  review.visible = true;
}

/**
 * 从对话里的出稿记录打开某一版完整稿。
 *
 * == 采用出口的口径 ==
 * * 这一版**就是该阶段的当前稿** ⇒ 给「仅采用这一版 / 采用并继续到下一阶段」；
 * * **历史稿** ⇒ 只读（平台的采用语义是「采用当前阶段最新草稿」，
 *   让用户从一个历史气泡里锁稿会绕过「当前稿」这道口径）。
 *
 * ⚠️ 2026-12-16 修正：原先一律 `canAdopt=false`，导致看**当前稿**时
 * 「仅采用这一版」是灰的 —— 而它锁的就是当前稿，本该可点。
 */
async function openReviewArtifact(stageId: string, artifactId: number) {
  const stage = overview.value?.stages?.find((row) => row.stage === stageId);
  review.stageId = stageId;
  review.stageName = stage?.name ?? stageId;
  review.contentText = "正在载入完整稿…";
  review.documentText = "";
  review.payload = null;
  // 明确修订的是哪一版。历史稿也允许编辑修订（平台端点按 artifact_id 精准落稿，
  // 新建副本+采用，不覆盖源稿）—— 这是「回溯查看后改这一版」的入口。
  review.artifactId = artifactId;
  review.canEdit = true;
  review.nextStageId = "";
  review.nextStageName = "";
  review.canAdopt = false;
  review.visible = true;
  try {
    const { data } = await axios.get<ApiEnvelope<{ artifact?: { content?: Record<string, unknown> } }>>(
      "/api/filmBridge/workbench/stageArtifact",
      { params: { project_id: projectId.value, stage: stageId, artifact_id: artifactId } },
    );
    const content = data.data?.artifact?.content;
    review.contentText = stageContentText(content) || "本稿暂无正文。";
    const doc = content?.document;
    review.documentText = typeof doc === "string" ? doc : "";
    // S09：三轮复核面板要拿**这一版**的结构化正文。
    review.payload = content && typeof content === "object"
      ? (content as Record<string, unknown>)
      : null;
  } catch (err) {
    review.contentText = `完整稿载入失败：${describeApiError(err)}`;
  }
  // ⚠️ **这一版是不是「当前稿」** ⇒ 给采用出口（2026-12-16 修正）。
  //    只有**历史稿**才只读（平台语义：采用对象是「当前阶段最新草稿」）。
  //
  //    ⚠️ 2026-12-21 修正：**不能用 `latest_draft.artifact_id` 判断**。
  //    `latest_draft` 的定义是「**未被当前锁指向**的最新产物」
  //    ⇒ 一旦某版已被采用（成为 current），它**永远不在** `latest_draft` 里
  //    ⇒ 打开当前稿时这个判断恒为 false ⇒ 「仅采用这一版」恒灰
  //    （注释里说的那处修正其实从来没生效过）。
  //    正确口径：**当前锁指向的那一版**（`current_artifact_id`）或
  //    **最新未采用草稿**（`latest_draft.artifact_id`）都可以采用。
  const target = overview.value?.stages?.find((row) => row.stage === stageId);
  const isCurrent = target?.current_artifact_id === artifactId;
  const isLatestDraft = target?.latest_draft?.artifact_id === artifactId;
  if (isCurrent || isLatestDraft) {
    review.canAdopt = contentReady.value;
    review.nextStageId = nextStage.value?.stage ?? "";
    review.nextStageName = nextStage.value?.name ?? "";
  }
}

/**
 * 三轮复核面板的**编译完成**事件。
 *
 * == 为什么把引导指令推进对话流（洋子口径）==
 * 洋子的「正式提示词」不是平台暗箱编译，而是**把一段引导指令交给对话 agent 执行**，
 * agent 再产出 ``yoko-shots`` 与完整新稿。我方复刻同一段指令，
 * 并让它**出现在对话流里**（用户可见、可追溯、可继续追问）。
 *
 * 同时**刷新**弹窗正文（编译只改提示词字段）。
 */
async function onCinedanceCompiled(payload?: CinedanceCompiledPayload) {
  // ⚠️ 刷新失败**不能**挡住「把引导指令推进对话流」⇒ 各自独立。
  try {
    await reloadStageContent();
  } catch {
    // 刷新失败只影响弹窗里正文的即时更新，不影响编译结果与引导指令。
  }
  const guidance = String(payload?.guidance || "");
  if (!guidance) return;
  const stageId = review.stageId;
  pushMessage({ role: "user", text: guidance, stage: stageId });
  pushMessage({
    role: "ai",
    text: `已按所选模型规则编译正式视频提示词：${payload?.unitCount ?? 0} 个生成单元 · `
      + `${payload?.shotCount ?? 0} 条逐镜提示词；`
      + `关联 ${payload?.assetCount ?? 0} 个 07 图像资产`
      + `（六段·多参考 ${payload?.referenceUnitCount ?? 0} 个 / 三段·文生 ${payload?.textUnitCount ?? 0} 个）；`
      + `已另存 09 完整新稿 ${payload?.versionId || ""}。`
      + "不自动采用、不提交视频生成 —— 请在审阅窗口核对每条提示词与参考图后再决定。",
    stage: stageId,
  });
}

/**
 * 对白超载裁决：把作者的选择变成给对话 agent 的指令，推进对话流。
 *
 * == 洋子口径 ==
 * 容量不足时**先报告冲突、让作者裁决**，禁止静默改镜头、禁止加快语速硬塞。
 * 三个动作分别对应洋子的「延长场次 / 调整表达（拆镜）/ 授权精简台词」，
 * 共同纪律：**只改这一个单元，保留镜头 ID 与全部台词，另存新稿，不自动采用、不自动生成。**
 */
function onCinedanceResolveDialogue(payload: {
  unitId: string;
  action: "extend" | "split" | "trim";
  chars?: number;
  availableSec?: number;
  budget?: number[];
  note?: string;
}) {
  const unitId = payload.unitId || "该单元";
  const chars = payload.chars ?? 0;
  const budget = payload.budget?.length ? payload.budget.join("–") : "";
  const problem = `单元 ${unitId} 的对白装不下（${payload.note || `${chars} 字超出可用时长`}）`;
  const keep = "保留镜头 ID、顺序、全部台词与表演节拍，不加快语速，不静默删改台词；"
    + "只调整这一个单元，其它单元与已编译提示词直接复用；另存 09 完整新稿，不自动采用、不提交视频生成。";
  const actions = {
    extend: `请延长该单元所属场次/镜头的可用时长，以装下 ${chars} 字为准`
      + (budget ? `（该时长下的自然剧情对白建议为 ${budget} 字）` : "")
      + "，并同步更新 04 预算、05 初估与 09 逐镜终估里对应的秒数。",
    split: `请按语义、标点与换气点把该单元拆成前后两镜（各自带自己的台词与动作节拍），`
      + "总时长按需延长；保留原镜头 ID 并给新镜顺延编号，台词一字不改。",
    trim: `请在该单元的标点、换气点与语义转折处精简台词到 ${budget || "可用时长对应的建议字数"} 字以内`
      + "（不得机械按字符数截断，保留关键信息与表演节拍）。",
  };
  const action = actions[payload.action] ?? actions.extend;
  const stageId = review.stageId;
  pushMessage({ role: "user", text: `${problem}。${action}${keep}`, stage: stageId });
  pushMessage({
    role: "ai",
    text: `已把「${payload.action === "extend" ? "延长时长" : payload.action === "split" ? "按语义拆镜" : "授权精简台词"}」`
      + `的裁决放进对话框（${unitId}）—— 修改后按 09 规则另存新稿，旧稿与已编译提示词保留。`,
    stage: stageId,
  });
}

/**
 * 三轮复核面板编译完提示词后刷新弹窗里的正文。
 * 编译只改**提示词字段**（`video_prompt` / `compiled_prompts`）⇒ 正文与结构化
 * payload 都要重新取，否则弹窗里还显示编译前的旧提示词。
 */
async function reloadStageContent() {
  await store.loadStageContent();
  if (review.stageId !== currentStageId.value) return;
  review.contentText = contentText.value;
  review.documentText = contentDocument.value;
  review.payload = contentPayload.value;
}

/**
 * 审阅窗口「保存并采用」——人工修订完整交付稿。
 *
 * == 为什么新建 Artifact 而不是原地改 ==
 * 平台 `workbench/revise` 复制源 payload 只替换 document，落一条新稿再锁稿
 * ⇒ 原稿自动进 `workbench/versions`，可「切回此版」；下游按 upstream_revised 标脏。
 * 这里只发请求 + 刷新右栏成果文档，不自行推算任何状态。
 */
async function saveRevision(document: string) {
  if (!projectId.value || !review.artifactId) throw new Error("缺少项目或稿件标识，无法修订");
  const { data } = await axios.post<ApiEnvelope<{
    new_artifact_id: number;
    revision: number;
    stale_downstream: string[];
    revised_fields?: string[];
    semantic_notes?: string[];
  }>>("/api/filmBridge/workbench/revise", {
    project_id: projectId.value,
    stage: review.stageId,
    artifact_id: review.artifactId,
    document,
    operator: "本人",
    approved_by: "本人",
  });
  // 刷新左栏阶段状态 / 右栏成果文档 / 当前阶段正文。
  await loadOverview();
  await loadAgentState();
  if (review.stageId === currentStageId.value) await loadStageContent();
  stageDocsRef.value?.refresh(review.stageId);
  const stale = data.data?.stale_downstream?.length
    ? `；下游 ${data.data.stale_downstream.join("、")} 已标脏` : "";
  const synced = data.data?.revised_fields?.length
    ? `；结构化字段已随正文更新：${data.data.revised_fields.join("；")}` : "";
  const notes = data.data?.semantic_notes?.length
    ? `；注意：${data.data.semantic_notes.join("；")}` : "";
  controlNote.value = `已保存并采用修订稿（artifact ${data.data?.new_artifact_id || "—"}）${synced}${stale}${notes}`;
  // 修订后的正文回填审阅窗口，避免关闭后用户以为没保存。
  review.documentText = document;
  review.contentText = document;
  review.artifactId = data.data?.new_artifact_id || review.artifactId;
  // 修订稿也要在**对话栏留一张卡片**（带 artifact_id ⇒ 可「打开完整稿」）。
  // 否则这一版只进了「历史版本」，用户在对话里看到的仍是修订前的稿
  // ⇒ 以为「保存了但内容没变」。
  const stageRow = overview.value?.stages?.find((s) => s.stage === review.stageId);
  const newArtifactId = data.data?.new_artifact_id;
  if (newArtifactId) {
    pushMessage({
      role: "ai",
      artifact_id: newArtifactId,
      artifactTitle: draftArtifactTitle(stageRow?.name || review.stageId, newArtifactId),
      text: `${review.stageId} ${stageRow?.name || ""} 已按人工修订保存并采用（artifact ${newArtifactId}）。`
        + (synced ? synced.replace(/^；/, "；") : "")
        + (notes ? notes.replace(/^；/, "；") : "")
        + "这一版已锁稿，完整稿已回填到审阅窗口。",
      stage: review.stageId,
    });
  }
}

/**
 * 「采用本稿到画布」——S07 同步资产节点；S09 同步 07 资产 + 09 镜头（洋子同款：
 * 「采用并将07资产和09镜头放到画布」）。
 *
 * == S07 链路 ==
 * ① 取这一阶段的产物 payload（当前阶段直接用 store 已取好的 `stageArtifact`，
 *    别的阶段再按同一端点取一次）⇒ ② 取 `asset_manifest.entries`
 * ⇒ ③ 找到工作区里的画布文件 ⇒ ④ 合并节点 ⇒ ⑤ 写回画布 JSON。
 *
 * == S09 链路 ==
 * ① 取 S09 payload ⇒ ② 先幂等合并 07 资产节点（资产节点是镜头参考图连线的锚点）
 * ⇒ ③ `readShotCanvasItems` 提取已编译镜头 ⇒ ④ `mergeShotsIntoCanvas` 幂等合并
 * 镜头节点 + 参考图连线 ⇒ ⑤ 写回画布 JSON。
 *
 * == 先「采用」再同步（洋子同款口径）==
 * 按钮名叫「采用并…放到画布」，那就必须先走采用（锁稿，弹确认框由人批准）；
 * 用户取消采用 ⇒ 不同步。采用成功后**重新从接口读已采用稿**（不能用弹窗里打开的旧缓存），
 * 再把「已采用稿」同步到画布，最后广播重载事件让已打开的画布立即刷新。
 */
async function publishStageAssetsToCanvas() {
  const stage = review.stageId || currentStageId.value;
  if (!projectId.value) {
    ElMessage.error("缺少项目标识，无法取资产清单。");
    return;
  }
  try {
    const stageRow = overview.value?.stages?.find(row => row.stage === stage);
    if (stageRow) {
      const adopted = await adoptStage(stageRow, review.artifactId || undefined);
      if (!adopted) {
        ElMessage.info("未确认采用，本次未放到画布。");
        return;
      }
    }
    const content = await loadStagePayload(stage, true);
    if (stage === "S09") {
      await publishS09ShotsToCanvas(content);
      return;
    }
    const entries = readStageAssetEntries(content);
    if (!entries.length) {
      ElMessage.warning("这份稿没有可上画布的资产，请先核对资产清单。");
      return;
    }
    const directory = workspaceStore.project?.directory;
    if (!directory) throw new Error("工作区还没有打开项目目录，请先在画布工作区里选中一个目录。");
    const files = useWorkspaceFiles(directory);
    const canvases = await readCanvasFiles(files);
    if (!canvases.length) throw new Error("工作区里还没有画布文件，请先在画布里新建一个画布。");
    // 多个画布时取路径排序后的第一个（根目录下的画布优先）。
    const sorted = [...canvases].sort((left, right) => left.id.localeCompare(right.id));
    const canvas = sorted.find(item => !item.id.includes("/")) ?? sorted[0];
    const merged = mergeAssetsIntoCanvas(canvas.data.nodes as CanvasAssetNode[], entries);
    await files.writeJson(canvas.id, { ...canvas.data, nodes: merged.nodes });
    // 画布已打开时不监听磁盘变化 ⇒ 广播通知它重载，否则界面看不到且自动保存会覆盖本次写入。
    window.dispatchEvent(new CustomEvent("toonflow:reload-canvas", { detail: { path: canvas.id } }));
    const placed = merged.created + merged.updated;
    ElMessage.success(`已放到画布 · ${placed} 项资产。可以逐张修改提示词或生成图片。`);
    controlNote.value = `S07 资产已同步到画布 ${canvas.name}（新建 ${merged.created} · 更新 ${merged.updated}）`;
  } catch (err) {
    // axios 的错误要带机器码；本地抛出的 Error 直接把话原样说出来。
    const reason = axios.isAxiosError(err) ? describeApiError(err) : err instanceof Error ? err.message : "未知错误";
    ElMessage.error(`放到画布失败：${reason}`);
  }
}

/**
 * S09：把 07 已采用资产 + 09 已编译镜头同步到画布（洋子「采用并将07资产和09镜头
 * 放到画布」的复刻）。资产节点先行（镜头参考图连线按 assetId 找资产节点），
 * 镜头节点网格排在已有内容下方；全程幂等，重复同步不产生重复节点/边。
 */
async function publishS09ShotsToCanvas(content: Record<string, unknown> | null) {
  const items = readShotCanvasItems(content);
  if (!items.length) {
    ElMessage.warning("当前采用稿没有可上画布的 09 镜头，请先在第 3 轮编译正式提示词。");
    return;
  }
  const directory = workspaceStore.project?.directory;
  if (!directory) throw new Error("工作区还没有打开项目目录，请先在画布工作区里选中一个目录。");
  const files = useWorkspaceFiles(directory);
  const canvases = await readCanvasFiles(files);
  if (!canvases.length) throw new Error("工作区里还没有画布文件，请先在画布里新建一个画布。");
  // 多个画布时取路径排序后的第一个（根目录下的画布优先）。
  const sorted = [...canvases].sort((left, right) => left.id.localeCompare(right.id));
  const canvas = sorted.find(item => !item.id.includes("/")) ?? sorted[0];
  // ① 07 资产节点先行（幂等；资产清单在 **S07 采用稿**里，S09 payload 没有
  //    asset_manifest —— 从这里取会拿到 0 项，导致提示里的资产数失真）。
  const s07Content = await loadStagePayload("S07");
  const entries = readStageAssetEntries(s07Content);
  const assetMerged = mergeAssetsIntoCanvas(canvas.data.nodes as CanvasAssetNode[], entries);
  // ② 镜头节点 + 参考图连线（幂等）。
  const shotMerged = mergeShotsIntoCanvas(
    assetMerged.nodes,
    (canvas.data.edges ?? []) as CanvasEdge[],
    items,
  );
  await files.writeJson(canvas.id, { ...canvas.data, nodes: shotMerged.nodes, edges: shotMerged.edges });
  // 同上：通知已打开的画布立即从磁盘重载，用户无需手动刷新页面就能看到分组与镜头节点。
  window.dispatchEvent(new CustomEvent("toonflow:reload-canvas", { detail: { path: canvas.id } }));
  ElMessage.success(
    `已放到画布 · ${assetMerged.created + assetMerged.updated} 项资产、${shotMerged.created + shotMerged.updated} 条镜头。可以逐卡修改提示词和参考图。`,
  );
  controlNote.value = `S09 镜头已同步到画布 ${canvas.name}（镜头新建 ${shotMerged.created} · 更新 ${shotMerged.updated} · 参考图连线 ${shotMerged.linked}）`;
}

/**
 * 取某一阶段的产物 payload。
 * 当前阶段用 store 里已经取好的 `stageArtifact`（不重复请求），
 * 别的阶段按同一端点取一次；已采用的稿优先，没有则退回最新草稿（与 store 同口径）。
 */
async function loadStagePayload(stage: string, forceReload = false): Promise<Record<string, unknown> | null> {
  if (!stage) return null;
  if (!forceReload && stage === currentStageId.value && stageArtifact.value) {
    const artifact = stageArtifact.value;
    return artifact.current?.content ?? artifact.latest_draft?.content ?? null;
  }
  const { data } = await axios.get<ApiEnvelope<{ current: StageArtifact | null; latest_draft: StageArtifact | null }>>(
    "/api/filmBridge/workbench/stageArtifact",
    { params: { project_id: projectId.value, stage } },
  );
  return data.data?.current?.content ?? data.data?.latest_draft?.content ?? null;
}

/**
 * 历史版本（Y3）：稿的历史版本不丢 —— 这是手册唯一要求的持久化。
 *
 * ⚠️ 平台响应是 `{project_id, stage, versions: [...]}`（**对象**），
 * 不是裸数组 ⇒ 不能直接 `data.data` 当数组用。
 */
async function openVersions(stage: string) {
  versionsFor.value = stage;
  versionsNote.value = "";
  compareIds.value = [];
  compareOpen.value = false;
  try {
    const { data } = await axios.get<ApiEnvelope<{ project_id: string; stage: string; versions: VersionRow[] }>>(
      "/api/filmBridge/workbench/versions",
      { params: { project_id: projectId.value, stage } },
    );
    versions.value = data.data.versions ?? [];
  } catch (err) {
    versions.value = [];
    versionsNote.value = describeApiError(err);
  }
}

function toggleCompare(lockId: number) {
  const ids = compareIds.value;
  const next = ids.includes(lockId) ? ids.filter(id => id !== lockId) : [...ids, lockId].slice(-2);
  compareIds.value = next;
  compareOpen.value = next.length === 2;
}

/** 把任意 JSON 摊平成「路径 → 值」，用于版本对比。 */
function flattenValue(value: unknown, path: string, out: Map<string, string>) {
  if (value === null || value === undefined) {
    out.set(path, String(value ?? ""));
    return;
  }
  if (Array.isArray(value)) {
    value.forEach((item, index) => flattenValue(item, `${path}[${index}]`, out));
    return;
  }
  if (typeof value === "object") {
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      flattenValue(item, path ? `${path}.${key}` : key, out);
    }
    return;
  }
  out.set(path, String(value));
}

function versionLabel(row: VersionRow | undefined): string {
  if (!row) return "—";
  return `r${row.revision}（${row.operator}）`;
}

const compareLeft = computed(() => versions.value.find(v => v.lock_id === compareIds.value[0]));
const compareRight = computed(() => versions.value.find(v => v.lock_id === compareIds.value[1]));
const compareLeftLabel = computed(() => versionLabel(compareLeft.value));
const compareRightLabel = computed(() => versionLabel(compareRight.value));
const compareLabel = computed(() => `${compareLeftLabel.value} vs ${compareRightLabel.value}`);

const compareRows = computed<CompareRow[]>(() => {
  const left = new Map<string, string>();
  const right = new Map<string, string>();
  flattenValue(compareLeft.value?.content ?? {}, "", left);
  flattenValue(compareRight.value?.content ?? {}, "", right);
  const paths = new Set([...left.keys(), ...right.keys()]);
  return [...paths].sort().map(path => {
    const l = left.get(path) ?? "";
    const r = right.get(path) ?? "";
    return { path, left: l, right: r, changed: l !== r };
  });
});

const compareDiffCount = computed(() => compareRows.value.filter(row => row.changed).length);

/**
 * 切回历史版本（P3-02 `restore_stage`）：创建**新 head**、旧 Artifact **不覆盖**、
 * 清除该阶段 stale。平台端点入参是 `{project_id, stage, source_lock_id, operator}`。
 *
 * ⚠️ 口径核对（2026-12-12 实测）：平台要 `stage` + `source_lock_id`，
 * 传 `lock_id` 会被 fail-closed 挡成 400 `stage_missing`。
 */
async function restoreVersion(lockId: number, stage: string) {
  if (!projectId.value || !stage) return;
  busyControl.value = "restore";
  controlNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ new_lock_id: number; restored_from_lock_id: number }>>(
      "/api/filmBridge/workbench/restore",
      { project_id: projectId.value, stage, source_lock_id: lockId, operator: "本人" },
    );
    controlNote.value = `已回到此版 · 新锁 ${data.data.new_lock_id}`;
    await loadOverview();
    await loadStageContent();
  } catch (err) {
    controlNote.value = describeApiError(err);
  } finally {
    busyControl.value = "";
  }
}

/**
 * 左栏「可返回修改」（C13）：已采用阶段可切回**修改**。
 *
 * 原作每个已采用阶段都带「可返回修改」⇒ 本实现把**该阶段的当前锁**切回
 * （`source_lock_id` = 当前锁）⇒ 平台会创建新 head、**旧稿不覆盖**
 * （手册「历史版本防丢保护」），随后该阶段进入可重出稿状态。
 */
async function reopenStage(stage: StageRow) {
  if (!stage.has_current_artifact) return;
  // 找该阶段的当前锁：版本列表里 `is_current` 的那条。
  // ⚠️ 平台响应是 `{project_id, stage, versions: [...]}`（**对象**），不是裸数组。
  try {
    const { data } = await axios.get<ApiEnvelope<{ project_id: string; stage: string; versions: VersionRow[] }>>(
      "/api/filmBridge/workbench/versions",
      { params: { project_id: projectId.value, stage: stage.stage } },
    );
    const rows = data.data.versions ?? [];
    const current = rows.find(row => row.is_current) ?? rows[0];
    if (!current) {
      controlNote.value = `${stage.stage} 没有可切回的版本`;
      return;
    }
    await restoreVersion(current.lock_id, stage.stage);
    controlNote.value = `${stage.stage} ${stage.name} 已进入可修改状态（旧稿已保留在历史版本）`;
    await selectStage(stage.stage);
  } catch (err) {
    controlNote.value = describeApiError(err);
  }
}

/**
 * 「调整创作方式」折叠条的三组选项（2.1）。
 *
 * == 标签来源：只用平台返回的 label，不另写中文映射 ==
 * 平台 `collab.py` 的标签与手册第六章**逐字一致**
 * （beginner →「新手 · 快速出片」、guided →「九阶段 · 引导创作」…）。
 * `GET workbench/collab?mode=<m>&workflow=<w>` 可按需取**任意档位**的快照
 * ⇒ 前端对每个候选档位各取一次 label，**不**硬编码中文，
 * 也**不**在页面维护第二套词表（G-05 的教训）。
 */
const collabLabels = ref<Record<string, string>>({});
const workflowLabels = ref<Record<string, string>>({});

const collabCandidates = ["beginner", "advanced", "expert"];
const workflowCandidates = ["guided", "quick", "free"];

/** 取平台给的档位 / 模式标签（只读，不改项目状态）。 */
async function loadCollabLabels() {
  await refreshCollabLabels();
}

const modeOptions = computed(() =>
  collabCandidates.map((value) => ({
    value,
    label: collabLabels.value[value] ?? value,
  })),
);

const workflowOptions = computed(() =>
  workflowCandidates.map((value) => ({
    value,
    label: workflowLabels.value[value] ?? value,
  })),
);

/**
 * 切档 / 切模式后**只刷新标签**，**不重取 `overview`**。
 *
 * == 为什么 ==
 * §3.1 的口径是「切换**不重取** overview（避免误显示 stale）」——
 * 切档/切模式**不改稿、不产生 stale**（平台口径），重取只会多一次请求，
 * 且在「切档与切路线叠加」的时序下可能显示**过期**的标脏状态。
 * 折叠条上的档位名直接来自平台刚返回的 `collab` 快照 ⇒ 刷新标签即可。
 */
async function refreshCollabLabels() {
  const pairs: { key: string; mode: string; workflow: string }[] = [];
  for (const mode of collabCandidates) {
    pairs.push({ key: `m:${mode}`, mode, workflow: workflowMode.value || "guided" });
  }
  for (const workflow of workflowCandidates) {
    pairs.push({ key: `w:${workflow}`, mode: collabMode.value || "beginner", workflow });
  }
  await Promise.all(pairs.map(async (pair) => {
    try {
      const { data } = await axios.get<ApiEnvelope<{ collab: { cooperation_label: string; workflow_label: string } }>>(
        "/api/filmBridge/workbench/collab",
        { params: { mode: pair.mode, workflow: pair.workflow } },
      );
      const collab = data.data?.collab;
      if (!collab) return;
      if (pair.key.startsWith("m:")) {
        collabLabels.value = { ...collabLabels.value, [pair.key.slice(2)]: collab.cooperation_label };
      } else {
        workflowLabels.value = { ...workflowLabels.value, [pair.key.slice(2)]: collab.workflow_label };
      }
    } catch {
      // 取不到标签就退化成显示内部键名（不阻断）。
    }
  }));
}

const routeOptions = computed(() =>
  (routeCatalog.value?.routes ?? []).map((route) => ({ id: route.id, label: route.label })),
);

/** 折叠条选中 ⇒ 调既有端点（平台零改动）。切档**不重取** overview（不误显示 stale）。 */
async function onModePick(value: string) {
  collabMode.value = value;
  await applyMode();
}

async function onWorkflowPick(value: string) {
  workflowMode.value = value;
  await applyWorkflow();
}

async function onRoutePick(value: string) {
  routeId.value = value;
  await applyRoute();
}

/**
 * 「作品定位」（批次 B · M3）：影响各阶段的**写法**（A–E）。
 *
 * ⚠️ 与「作品路线」严格区分：路线决定画幅/时长（`route_id`），
 * 定位决定**叙事/工业口径**（`agent_routing.positioning`）。
 */
async function onPositioningPick(value: string) {
  await savePositioning(value);
  controlNote.value = value
    ? `作品定位已设为 ${value}（影响后续各阶段的写法）。`
    : "作品定位已清空（由出稿助手按材料判断）。";
}

/**
 * 「切回原路线」（BUG-05：让切路线**可逆**）。
 *
 * 切回原路线 ⇒ 产物与原路线**重新一致** ⇒ 平台清除 `route_changed` 造成的标脏
 * ⇒ 一次误切不再需要重跑 7 个阶段。
 */
async function onRevertRoute(originRouteId: string) {
  if (!originRouteId || originRouteId === routeId.value) return;
  routeId.value = originRouteId;
  await applyRoute();
}

/**
 * 画布独立窗口（2.7 / C15）。
 *
 * == 状态怎么共享（不另存副本） ==
 * 画布内容落在**工作区文件**里（`saveDocumentNode` / `observeDocumentNode`，
 * 后者带文件观察器）⇒ 两个窗口读写同一份文件；
 * 当前项目经 Pinia 持久化到 **localStorage**（同源跨窗口共享）⇒
 * 新窗口能通过路由守卫并加载**同一个工作目录**。
 * ⇒ 不引入第二份状态，不改画布内核。
 *
 * == 两个踩过的坑（2026-12-18 修）==
 * ① **URL 必须是 hash 路由**：本项目用 `createWebHashHistory()`
 *    （`apps/web/src/router/index.ts`）⇒ 独立窗口要开 `/#/workspace`。
 *    旧写法开 `/workspace` ⇒ 那是**服务端路径**，直接 `Cannot GET /workspace`。
 * ② **不能用 `noopener` / `noreferrer`**：带这两个特性时 `window.open`
 *    **按规范恒返回 null** ⇒ 旧代码把「成功打开」误判成「浏览器拦截」，
 *    于是窗口里报 404、主窗口又弹「无法打开独立窗口」。
 *    ⇒ 改为不带特性打开，随后手动 `opened.opener = null`（等价 noopener 的隔离效果）。
 *
 * == 独立窗口的内容 ==
 * `?standaloneCanvas=1` ⇒ `/workspace` 进入**纯画布模式**（只留画布 + 收回条，
 * 对话与文档面板收起），画布内容仍落**同一份工作区文件** ⇒ 与主窗口实时共享。
 *
 * == 降级 ==
 * 弹窗真的被拦截时（`window.open` 返回 null）**明示**降级为「画布全屏」，
 * 不静默失败（方案 §3.7a）。
 */
function openCanvasWindow() {
  const canvasUrl = `${location.origin}/#/workspace?standaloneCanvas=1`;
  const opened = window.open(canvasUrl, "_blank", "popup,width=1280,height=960");
  if (!opened) {
    ElMessageBox.alert(
      "浏览器拦截了独立窗口。请允许本站弹出窗口，或改用「资产画布全屏」。",
      "无法打开独立窗口",
      { confirmButtonText: "改为画布全屏", type: "warning" },
    ).then(() => {
      canvasFullscreen.value = true;
    }).catch(() => {});
    return;
  }
  // 同源窗口仍断开 opener：新窗口不能反向操纵本页（等价 noopener）。
  opened.opener = null;
  // 保留句柄 ⇒ 顶栏的「收回画布窗口」能把它关掉。
  canvasWindowRef.value = opened;
  canvasWindowOpen.value = true;
  controlNote.value = "已在独立窗口打开画布（同一工作目录，改动实时共享）";
}

/** 收回画布窗口：关掉独立窗口并把焦点交回主窗口。 */
function closeCanvasWindow() {
  const opened = canvasWindowRef.value;
  if (!opened) return;
  try {
    opened.close();
  } catch {
    // 窗口已被用户关掉 —— 按「已收回」处理，不报错。
  }
  canvasWindowRef.value = null;
  canvasWindowOpen.value = false;
  controlNote.value = "已收回画布窗口";
  window.focus();
}

/**
 * 合作档位（collab）：平台侧受控枚举，后端零改动。
 *
 * ⚠️ 字段名以**平台实际响应**为准（2026-12-12 E2E 修 BUG-02）：
 * `workbench/mode` 返回 `{from_mode, to_mode, …, collab:{cooperation_mode, cooperation_label, …}}`
 * ⇒ 档位名在 **`collab.cooperation_label`**，**没有** `mode_label` 字段。
 */
async function applyMode() {
  busyControl.value = "mode";
  controlNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ from_mode: string; to_mode: string; collab: { cooperation_label: string } }>>(
      "/api/filmBridge/workbench/mode",
      { project_id: projectId.value, mode: collabMode.value },
    );
    controlNote.value = `档位已切到 ${data.data.collab.cooperation_label}`;
    // 切档**不改稿**（平台口径）⇒ 不重取 overview（避免误显示过期标脏）。
    // 只更新折叠条上的档位显示（它取自 overview 的 collab 快照）。
    await refreshCollabLabels();
  } catch (err) {
    controlNote.value = describeApiError(err);
  } finally {
    busyControl.value = "";
  }
}

/**
 * 工作模式（workflow）：guided / quick / free。
 *
 * ⚠️ 字段名以**平台实际响应**为准（2026-12-12 E2E 修 BUG-01）：
 * ① 代理层 `workbench/workflow.ts` 的契约字段是 **`workflow`**（**不是** `workflow_mode`）；
 * ② 平台返回的档位名是 **`label`**（**不是** `workflow_label`）。
 */
async function applyWorkflow() {
  busyControl.value = "workflow";
  controlNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ workflow: string; label: string; note?: string }>>(
      "/api/filmBridge/workbench/workflow",
      { project_id: projectId.value, workflow: workflowMode.value },
    );
    controlNote.value = `模式已切到 ${data.data.label}${data.data.note ? "；" + data.data.note : ""}`;
    await refreshCollabLabels();
  } catch (err) {
    controlNote.value = describeApiError(err);
  } finally {
    busyControl.value = "";
  }
}

/**
 * 作品路线：切路线会把下游标脏（已采用稿不覆盖）。
 *
 * == 可逆性（2026-12-12 E2E 修 BUG-05）==
 * 平台侧把「**切回原路线**」识别为一次**还原**：清除 `route_changed` 造成的标脏
 * （产物与原路线重新一致）⇒ 一次误切**不需要**重跑 7 个阶段。
 */
async function applyRoute() {
  busyControl.value = "route";
  controlNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{
      marked_stale: unknown[];
      reverted: boolean;
      cleared_stale: string[];
      route_origin_id: string;
    }>>(
      "/api/filmBridge/workbench/route",
      { project_id: projectId.value, route_id: routeId.value },
    );
    if (data.data.reverted) {
      controlNote.value = data.data.cleared_stale.length
        ? `已切回原路线；清除了 ${data.data.cleared_stale.length} 个因路线变更而标脏的阶段（${data.data.cleared_stale.join(" / ")}），产物与路线重新一致`
        : "已切回原路线；没有需要清除的路线变更标脏";
    } else {
      controlNote.value = `路线已切到 ${routeId.value}；受影响下游 ${data.data.marked_stale.length} 个阶段被标脏（已采用稿未改写，切回原路线可恢复）`;
    }
    await loadOverview();
  } catch (err) {
    controlNote.value = describeApiError(err);
  } finally {
    busyControl.value = "";
  }
}

/**
 * 导入起步材料：导入**不创建锁稿**。
 *
 * ⚠️ 字段名以**平台实际契约**为准（2026-12-12 E2E 修 BUG-03）：
 * ① 代理层 `workbench/import.ts` 要求 **`input_kind`** 与 **`approved_by`**
 *    （**不是** `kind` / `version`）；
 * ② 平台只认三类 `input_kind`：`existing_script` / `existing_asset` / `t1_brief`
 *    ⇒ 旧的「故事大纲 / 设定集」**平台不认**，已换成平台三类。
 */
async function applyImport() {
  busyControl.value = "import";
  controlNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ artifact_id: number; bypassed_stages: string[] }>>(
      "/api/filmBridge/workbench/import",
      {
        project_id: projectId.value,
        input_kind: importKind.value,
        content: importContent.value,
        approved_by: "本人",
        source_version: importVersion.value,
      },
    );
    const bypassed = data.data.bypassed_stages?.length
      ? `（绕过 ${data.data.bypassed_stages.join(" / ")}）`
      : "";
    controlNote.value = `已登记（未采用）· 记录 ${data.data.artifact_id}${bypassed}（不创建锁稿）`;
    importContent.value = "";
    importVersion.value = "";
    await loadOverview();
  } catch (err) {
    controlNote.value = describeApiError(err);
  } finally {
    busyControl.value = "";
  }
}

/** 切换到另一个最近项目（Phase 1 · 1.5）。 */
async function onSwitchProject(nextProjectId: string) {
  const row = projectList.value.find(item => item.project_id === nextProjectId);
  if (!row) return;
  await switchProject(row.project_id, row.workspace_key);
}

// —— 导演风格与色卡（P5-02 / Y10）：清单来自平台 palettes 端点，多选冲突由平台 fail-closed 提示 ——
const palettesCatalog = ref<Array<{ id: string; name: string; version: string; params: Record<string, string> }>>([]);
const selectedPalettes = ref<string[]>([]);
const paletteNote = ref("");
const paletteImportText = ref("");

async function loadPalettes() {
  try {
    const { data } = await axios.get<ApiEnvelope<{ palettes: typeof palettesCatalog.value }>>("/api/filmBridge/palettes/list");
    palettesCatalog.value = data.data.palettes ?? [];
  } catch {
    palettesCatalog.value = [];
  }
}

async function applyPalettes() {
  busyControl.value = "palettes";
  paletteNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ payload: { payload_hash: string } }>>(
      "/api/filmBridge/palettes/select",
      { palette_ids: selectedPalettes.value },
    );
    paletteNote.value = `已应用 ${selectedPalettes.value.length} 张色卡；payload hash=${data.data.payload.payload_hash.slice(0, 12)}…（含版本，可重放）`;
  } catch (err) {
    paletteNote.value = describeApiError(err);
  } finally {
    busyControl.value = "";
  }
}

async function importPalette() {
  busyControl.value = "paletteImport";
  paletteNote.value = "";
  try {
    const { data } = await axios.post<ApiEnvelope<{ imported: boolean; palette: { id: string } }>>(
      "/api/filmBridge/palettes/import",
      { text: paletteImportText.value },
    );
    paletteNote.value = `自定义色卡「${data.data.palette.id}」已导入（只解析不执行，未运行任何代码）`;
    paletteImportText.value = "";
    await loadPalettes();
  } catch (err) {
    paletteNote.value = describeApiError(err);
  } finally {
    busyControl.value = "";
  }
}

// —— 中文日志与密钥打码（P5-11 / Y17）：读工作区审计日志，复制已打码文本 ——
type LogEntry = {
  at: string; tool_label: string; outcome: string; outcome_label: string;
  reason: string; advice: string; args?: Record<string, unknown>;
};
const logsVisible = ref(false);
const logs = ref<LogEntry[]>([]);
const logsWorkspace = ref("e2e_y1_demo");
const logsLoading = ref(false);

async function loadLogs() {
  logsLoading.value = true;
  try {
    const { data } = await axios.get<ApiEnvelope<{ entries: LogEntry[] }>>("/api/agent/logs", {
      params: { workspace: logsWorkspace.value, limit: 50 },
    });
    logs.value = data.data.entries ?? [];
  } catch {
    logs.value = [];
  } finally {
    logsLoading.value = false;
  }
}

function openLogs() {
  logsVisible.value = true;
  void loadLogs();
}

function formatArgs(args: Record<string, unknown>) {
  return JSON.stringify(args, null, 2);
}

async function copyLog(entry: LogEntry) {
  const text = [
    `时间：${entry.at}`,
    `操作：${entry.tool_label} · ${entry.outcome_label}`,
    entry.reason ? `原因：${entry.reason}` : "",
    entry.advice ? `建议：${entry.advice}` : "",
    entry.args ? `参数：${formatArgs(entry.args)}` : "",
  ].filter(Boolean).join("\n");
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // 剪贴板不可用时静默（不伪造成功提示）
  }
}

onMounted(async () => {
  restoreLayout();
  const briefParam = typeof route.query.brief === "string" ? route.query.brief : "";
  if (briefParam) brief.value = briefParam;
  const directoryParam = typeof route.query.directory === "string" ? route.query.directory : "";
  if (directoryParam) {
    // 首页带来的创意与目录：直接登记并加载。
    workspaceKey.value = workspaceKeyForDirectory(directoryParam);
    await registerAndLoad();
    // 工作区 store 与路由保持一致：画布内核按 store 里的目录决定读哪个画布文件，
    // 不同步就会出现「工作台里的画布是别的项目」。
    if (workspaceStore.project?.directory !== directoryParam) {
      await workspaceStore.openProject(directoryParam).catch(() => {});
    }
    await loadProjectList();
    await loadCollabLabels();
    await loadPalettes();
    await Promise.all([loadSkillCatalog(), loadSkillSelection()]);
    // 平台会话状态（作品定位 + 九阶段对齐会话）⇒ 刷新后可恢复讨论。
    await loadAgentState();
    // 创意已由首页提交 ⇒ 新项目进入即在 S01 出稿（对话栏当场就有稿可审）。
    if (briefParam && justRegistered.value) void autoDraftFirstStage();
    return;
  }
  await restoreLastProject();
  await loadProjectList();
  await loadCollabLabels();
  await loadPalettes();
  await Promise.all([loadSkillCatalog(), loadSkillSelection()]);
  await loadAgentState();
});
</script>

<style scoped lang="scss">
.originalWorkbench {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 100%;
  height: auto;
}

.workbenchHeader {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  flex: none;
}

.headerTools {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* ── 画布全屏（C15）────────────────────────────────────────────────── */
.canvasFullscreen {
  position: fixed;
  inset: 0;
  z-index: 20;
  display: flex;
  flex-direction: column;
  background: var(--studio-bg);
}

.fullscreenBar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 14px;
  border-bottom: 1px solid var(--studio-hairline-soft);
  flex: none;
}

.fullscreenActions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  flex: 1;
  min-width: 0;
}

.fullscreenTimeline {
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
  overflow: auto;
  padding: 12px 14px;
}

.fullscreenHint {
  font-size: 12px;
  color: var(--studio-text-tertiary);
}

.fullscreenBody {
  flex: 1;
  min-height: 0;
}

.fullscreenCanvas {
  height: 100%;
}

.readonlyBadge {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.projectBar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  flex: none;
}

.projectLabel {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.projectInput {
  min-width: 260px;
  flex: 1 1 260px;
}

.projectSwitch {
  width: 240px;
}

.projectListError {
  font-size: 12px;
  color: var(--el-color-danger);
}

.projectIdLine {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);

  code {
    font-family: monospace;
  }
}

.errorAlert {
  flex: none;
}

/* ── 三栏容器（几何按 2026-12-12 视觉取证实测）────────────────────────
 * 左栏宽度由**原生 range 把手**驱动（--col-left = 把手值，单位 px）；
 * 右栏同样由**原生 range 把手**驱动（--col-right），交互与左栏镜像
 * （左栏往右拖变宽、右栏往左拖变宽）；中栏吃掉剩余空间并自适应。
 */
.workbenchColumns {
  --col-left: 440px;
  --col-left-ratio: 24.9%;
  --col-right: 380px;
  --col-right-ratio: 21.3%;
  display: grid;
  grid-template-columns: var(--col-left-ratio) 10px minmax(420px, 1fr) 10px var(--col-right-ratio);
  flex: none;
  height: calc(100dvh - 150px);
  min-height: 560px;
  gap: 0;
}

.workbenchColumnsFocused {
  grid-template-columns: 0 0 1fr 0 0;
}

.column {
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}

.columnLeft,
.columnCenter,
.columnRight {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 8px;
  overflow-y: auto;
}

.columnCenter {
  background: var(--el-bg-color);
}

.columnDivider {
  display: flex;
  align-items: stretch;
  justify-content: center;
  min-width: 0;
}

/* 右栏把手与左栏同一套样式（原生 range + 竖向书写模式）。
 * 拖拽方向的镜像由 JS 里的值映射完成（见 rightRangeValue），
 * 这里不覆盖 direction —— 保持与左栏完全一致的视觉与手感。 */

/* 原生 range 作把手：自带键盘可达与屏幕阅读器可读。
   竖向排布（writing-mode）后只在一条缝里露头。 */
.dividerRange {
  writing-mode: vertical-lr;
  direction: rtl;
  width: 10px;
  height: 100%;
  margin: 0;
  appearance: slider-vertical;
  accent-color: var(--el-color-primary);
  cursor: col-resize;
  background: transparent;

  &:focus-visible {
    outline: 2px solid var(--el-color-primary);
    outline-offset: -2px;
  }
}

.columnRestore {
  margin: 0;
  flex: none;
}

/* ── 左栏内的创作设置 ───────────────────────────────────────────────── */
.controlBar,
.importBar,
.paletteBar,
.briefBar {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--ui-radius, 8px);
  background: var(--el-bg-color);
}

.controlBlock {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.controlLabel {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  min-width: 52px;
}

.controlSelect {
  flex: 1 1 140px;
  min-width: 0;
}

.stageSelect {
  width: 92px;
}

.controlInput {
  width: 100%;
}

/* ── 中文日志面板（Y17） ────────────────────────────────────────────── */
.logsPanel { display: flex; flex-direction: column; gap: 10px; }
.logsHint { margin: 0; font-size: 12px; color: var(--el-color-warning); }
.logsToolbar { display: flex; gap: 8px; align-items: center; }
.logsWorkspaceInput { max-width: 240px; }
.logEntry { border: 1px solid var(--el-border-color-lighter); border-radius: 6px; padding: 8px 10px; }
.logHead { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.logTool { font-weight: 600; }
.logOutcome { font-size: 12px; padding: 1px 6px; border-radius: 4px; background: var(--el-fill-color-light); }
.outcome-failed, .outcome-blocked { color: var(--el-color-danger); }
.outcome-ok { color: var(--el-color-success); }
.logTime { margin-left: auto; font-size: 11px; color: var(--el-text-color-secondary); }
.logReason, .logAdvice { margin: 4px 0 0; font-size: 12px; }
.logReason { color: var(--el-color-danger); }
.logAdvice { color: var(--el-text-color-secondary); }
.logArgs { margin: 6px 0 0; font-size: 11px; background: var(--el-fill-color-light); padding: 6px; border-radius: 4px; white-space: pre-wrap; word-break: break-all; }

.controlNote {
  margin: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

/* ── 中栏：当前阶段卡 ───────────────────────────────────────────────── */
.currentStageCard {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--ui-radius, 8px);
  padding: 10px 12px;
  background: var(--el-bg-color);
}

.stageHead {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.stageId {
  font-family: monospace;
  font-weight: 600;
  color: var(--el-color-primary);
}

.stageName {
  font-weight: 600;
}

.tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 999px;
  border: 1px solid var(--el-border-color-lighter);
  color: var(--el-text-color-secondary);

  &.required {
    border-color: var(--el-color-warning-light-5);
    color: var(--el-color-warning);
  }

  &.selected {
    border-color: var(--el-color-success-light-5);
    color: var(--el-color-success);
  }

  &.skippedTag {
    border-color: var(--el-color-info-light-5);
    color: var(--el-color-info);
  }
}

.stageFacts {
  margin: 0 0 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.factRow {
  display: flex;
  gap: 8px;
  font-size: 12px;

  dt {
    min-width: 64px;
    color: var(--el-text-color-secondary);
  }

  dd {
    margin: 0;
    color: var(--el-text-color-primary);
  }
}

.staleRow dd {
  color: var(--el-color-warning);
}

.stageActions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.stageFeedback {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.stageStepNav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex: none;
}

.stageStepHint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

/* ── 历史版本 / 对比 ───────────────────────────────────────────────── */
.versionPanel {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--ui-radius, 8px);
  padding: 10px 12px;
  background: var(--el-bg-color);
}

.versionHead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;

  h3,
  h4 {
    margin: 0;
    font-size: 13px;
  }
}

.versionNote {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--el-color-danger);
}

.compareTable {
  width: 100%;
  border-collapse: collapse;
  margin-top: 8px;
  font-size: 12px;

  th,
  td {
    border: 1px solid var(--el-border-color-lighter);
    padding: 5px 7px;
    text-align: left;
    vertical-align: top;
  }

  th {
    color: var(--el-text-color-secondary);
    font-weight: 600;
  }
}

.comparePanel {
  margin-top: 10px;
  border-top: 1px solid var(--el-border-color-lighter);
  padding-top: 8px;
}

.comparePath {
  font-family: monospace;
  word-break: break-all;
}

.compareValue {
  word-break: break-all;
}

.compareTable tr.changed .compareValue {
  background: var(--el-color-warning-light-9);
}

/* ── 右栏：档位与导入摘要 ─────────────────────────────────────────── */
.metaPanel {
  display: grid;
  gap: 10px;
}

.metaBlock {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--ui-radius, 8px);
  padding: 9px 11px;
  background: var(--el-bg-color);

  h2 {
    margin: 0 0 4px;
    font-size: 13px;
  }

  p {
    margin: 0;
    font-size: 12px;
  }
}

.metaHint {
  color: var(--el-text-color-secondary);
}

@media (max-width: 900px) {
  .workbenchColumns {
    grid-template-columns: 1fr;
  }

  .columnDivider {
    display: none;
  }
}
</style>
