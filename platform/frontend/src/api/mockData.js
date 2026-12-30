/**
 * mock 验收数据（阶段 1 迁移自单 HTML 工作台的 MOCK_DATA，字段与取值逐项保持一致）。
 *
 * 阶段 0 基线差异登记：原 MOCK_DATA 的 artifacts 缺 type_label / type_desc，
 * 导致 mock 模式回落显示工程名（contents/comments）且没有「?」说明入口——
 * 与真实链路呈现不一致。本文件在导出时统一补齐这两个字段（口径取自后端
 * node_labels.ARTIFACT_TYPES），使 mock 与真实链路一致，且不改动任何业务 API。
 */

const RAW_MOCK_DATA = {
  inbox:{"待审核":[],"待修复":[{"kind":"待修复","run_id":2,"node_key":"N3","reason_code":"interval_24h",
    "reason_text":"与上次任务（T1-W1-02）同日，间隔 <24h（本周已用 1/3 次）","cooldown_remaining_sec":0,
    "updated_at":"2026-11-02T15:00:00+08:00"}],"可复跑":[],"阶段Gate":[],"total":1},
  runs:[{"id":2,"stage":"P0","status":"RUNNING","current_node":"N3",
    "params":{"platform":"douyin","mode":"detail","task_id":"T3-W45-01"},
    "created_at":"2026-11-02T12:30:00+08:00","updated_at":"2026-11-02T15:00:00+08:00",
    "artifacts":[],
    "nodes":[
      {"id":21,"node_key":"N0","status":"DONE","attended":false,"progress":{},
       "biz":{"name":"台账预填登记","stage":"P0","desc":"跑之前先登记这次采集","step":"③",
              "summary":"已完成","detail_url":"/api/tasks/21"}},
      {"id":22,"node_key":"N3","status":"BLOCKED","attended":true,"progress":{},
       "reason_code":"interval_24h","reason_text":"与上次任务同日，间隔 <24h（本周已用 1/3 次）",
       "biz":{"name":"爆款评论深挖","stage":"P1","desc":"对单条爆款拉全部评论","step":"",
              "summary":"interval_24h：与上次任务同日，间隔 <24h","detail_url":"/api/tasks/22"}},
      {"id":23,"node_key":"N4","status":"PENDING","attended":false,"progress":{},
       "biz":{"name":"产物登记入库","stage":"P0","desc":"把采集到的文件登记为可追溯的产物","step":"⑪",
              "summary":"待执行","detail_url":"/api/tasks/23"}}]},
   {"id":1,"stage":"P0","status":"DONE","current_node":"N4",
    "params":{"platform":"douyin","mode":"search","task_id":"T1-W45-01"},
    "created_at":"2026-11-02T12:37:00+08:00","updated_at":"2026-11-02T12:46:00+08:00",
    "artifacts":[
      {"id":1,"type":"contents","filename":"search_contents_2026-11-02.jsonl",
       "path":"Skills/mediacrawler/data/douyin/jsonl/search_contents_2026-11-02.jsonl",
       "line_count":67,"size_bytes":204800,"exists":true,
       "download_url":"/api/artifacts/1/download","status":"ok"},
      {"id":2,"type":"comments","filename":"search_comments_2026-11-02.jsonl",
       "path":"Skills/mediacrawler/data/douyin/jsonl/search_comments_2026-11-02.jsonl",
       "line_count":640,"size_bytes":655360,"exists":true,
       "download_url":"/api/artifacts/2/download","status":"ok"}],
    "nodes":[
      {"id":11,"node_key":"N0","status":"DONE","attended":false,"progress":{},
       "biz":{"name":"台账预填登记","stage":"P0","desc":"跑之前先登记这次采集","step":"③","summary":"已完成","detail_url":"/api/tasks/11"}},
      {"id":12,"node_key":"N3","status":"DONE","attended":true,
       "artifacts":[
         {"id":1,"type":"contents","filename":"search_contents_2026-11-02.jsonl",
          "path":"Skills/mediacrawler/data/douyin/jsonl/search_contents_2026-11-02.jsonl",
          "line_count":67,"size_bytes":204800,"exists":true,
          "download_url":"/api/artifacts/1/download","status":"ok"},
         {"id":2,"type":"comments","filename":"search_comments_2026-11-02.jsonl",
          "path":"Skills/mediacrawler/data/douyin/jsonl/search_comments_2026-11-02.jsonl",
          "line_count":640,"size_bytes":655360,"exists":true,
          "download_url":"/api/artifacts/2/download","status":"ok"}],
       "progress":{"plan":[{"cmd":"uv run main.py --platform dy ..."}],"preflight":[{"cmd":"python scripts/lib/start_debug_browser.py --check"}],
                   "hint":"半托管：请在自己终端按顺序执行（先 preflight 再采集）；完成后 POST collect 收产物"},
       "biz":{"name":"关键词扫榜采集","stage":"P0","desc":"按关键词批量捞内容与评论","step":"④",
              "summary":"已生成 1 条采集命令（另有 1 步前置）","detail_url":"/api/tasks/12"}},
      {"id":13,"node_key":"N4","status":"DONE","attended":false,"progress":{},
       "biz":{"name":"产物登记入库","stage":"P0","desc":"把采集到的文件登记为可追溯的产物","step":"⑪","summary":"已完成","detail_url":"/api/tasks/13"}}]}],
  browser:{"state":"cdp_error","cdp_ok":false,"login_ok":null,"browser":null,"douyin_page":null,
    "detail":"9222 无监听",
    "fix_command":"chrome --remote-debugging-port=9222 --user-data-dir=\"C:\\AI\\chrome-debug\""},
  preflight:{ok:false,blocking:true,code:"browser_down",text:"调试浏览器不可用（9222 无监听）",
    login_state:"unknown",persisted:false,
    steps:[{"n":1,"title":"启动调试浏览器","cmd":"chrome --remote-debugging-port=9222 --user-data-dir=\"C:\\AI\\chrome-debug\"",
            "hint":"在独立终端执行（不要关闭窗口）；启动后登录态会持久化，下次免扫码"},
           {"n":2,"title":"扫码登录抖音精选页","cmd":"","hint":"用小号扫码（主力号永不登录采集端）"},
           {"n":3,"title":"重新探测","cmd":"python scripts/lib/start_debug_browser.py --check","hint":"确认三态变为 ok / 登录态就绪"}]},
  taskTemplates:{tasks:[
    {key:"T1",name:"关键词扫榜",desc:"按关键词批量找内容——摸清赛道里谁在做、什么题材跑得好",
     platform:"douyin",mode:"search",status:"ready",status_text:"已实测可用",stage:"P0",
     quota:{platform:"douyin",weekly_used:1,weekly_max:3,remaining:2,reset_at:"2026-11-09T00:00:00+08:00"}},
    {key:"T2",name:"对标账号全量",desc:"把对标账号近 90 天作品全量拉下来——补粉丝数与更新频次",
     platform:"douyin",mode:"creator",status:"pending",status_text:"业务已实测·接入中",stage:"P1",
     biz_tested:{runs:2,items:402},
     status_detail:"业务已实测 2 次（scripts 侧，共 402 条）· 平台变体随 M2/M3 适配器接入后开放",
     quota:{platform:"douyin",weekly_used:1,weekly_max:3,remaining:2,reset_at:"2026-11-09T00:00:00+08:00"}},
    {key:"T3",name:"爆款评论深挖",desc:"对单条爆款拉全部评论——挖痛点原声与付费意向",
     platform:"douyin",mode:"detail",status:"ready",status_text:"已实测可用",stage:"P1",
     quota:{platform:"douyin",weekly_used:1,weekly_max:3,remaining:2,reset_at:"2026-11-09T00:00:00+08:00"}},
    {key:"T4",name:"图文长尾试探",desc:"小红书图文赛道试探——3 词起步，风控不过则降级人工抽样",
     platform:"xhs",mode:"search",status:"pending",status_text:"业务已实测·接入中",stage:"P1",
     biz_tested:{runs:1,items:60},
     status_detail:"业务已实测 1 次（scripts 侧，共 60 条）· 平台变体随 M2/M3 适配器接入后开放",
     quota:{platform:"xhs",weekly_used:1,weekly_max:3,remaining:2,reset_at:"2026-11-09T00:00:00+08:00"}}]},
  stageProgress:{source:"live",generated_at:"2026-11-05T12:00:00+08:00",stages:[
    {stage:"P0",name:"准备",status:"DONE",fact:"对标池 234/30 ✅ · T1 search 累计 335 条 ✅"},
    {stage:"P1",name:"对标",status:"IN_PROGRESS",fact:"A-1 creator 补采 2 轮/402 作品 ✅ · A-2 xhs 首轮 60 条 ✅ · A-5 批次报告 5 份（最新 P1-batch-1104，290 条）· 结论 4 条"},
    {stage:"P2",name:"定位",status:"PENDING",fact:"—"},
    {stage:"P3",name:"起量",status:"PENDING",fact:"—"},
    {stage:"P4",name:"迭代",status:"PENDING",fact:"—"},
    {stage:"P5",name:"转化",status:"PENDING",fact:"—"},
    {stage:"P6",name:"收口",status:"PENDING",fact:"—"}]},
  reviewReports:{readonly:true,note:"只读回看 · 三档决议流 M2（B-2/B-3）接入",reports:[
    {batch:"P1-batch-1104",n_contents:290,n_comments:2810,hit_count:95,potential_count:35,
     generated_at:"2026-11-04T22:09:47",mode:"llm",model:"MiniMax-M3.1-Flash-Preview",findings_count:4}]},
  analyzeStatus:{running:false,phase:"done",batch:"T1-W45-01",mode:"llm",
    model:"MiniMax-M3.1-Flash-Preview",elapsed_sec:31,findings_count:4,
    headline:"头部效果已跑出来，值得继续验证改编方向",
    validation:{verified:4,unverified:0,error:0},
    report_url:"/api/review/reports/T1-W45-01/download",error:""},
  labels:{nodes:{}},
  // 阶段 2：批次报告**详情**的 mock（结构与后端 /api/review/reports/{batch} 一致）。
  // 数值口径与真实批次同构（含时效性字段），便于 mock 模式下也验证页内预览。
  reportDetail:{batch:"T1-W45-01",ok:true,readonly:true,
    meta:{generated_at:"2026-11-07T10:00:00",mode:"llm",
          model:"MiniMax-M3.1-Flash-Preview",fallback_reason:""},
    stats:{n_contents:248,n_comments:1864,date_from:"2021-01-07",date_to:"2026-11-05",
      date_missing:0,date_span_days:2128,date_year_span:5,
      year_dist:{"2021":4,"2022":6,"2023":8,"2024":11,"2025":33,"2026":186},
      n_recent_90d:128,n_older_90d:120,older_ratio:0.4839,stale_mix:true,
      hit_count:91,potential_count:20,like_min:0,like_max:2241962,
      like_median:33984,hit_line:101952},
    stage1:{contents:{what:"这是 AI 短剧、角色剪辑和剧情解析相关内容，248 条中近 90 天有 128 条。",
        good_fields:"标题能看剧情方向，点赞收藏评论能比较受欢迎程度。",
        bad_fields:"单看点赞容易误判，平均热度会被最高约 224 万的爆款拉高。",
        can_answer:"能找出哪种角色设定、剧情钩子和标题更受欢迎。",
        cannot_answer:"看不出每条视频的播放量、完播率、付费情况。"},
      comments:{what:"共 1864 条评论，覆盖 121 条内容。",
        good_fields:"评论文字能看观众情绪和具体需求。",
        bad_fields:"缺少评论与具体视频的对应、评论时间及作者信息。",
        can_answer:"能看出观众最喜欢角色气质、剧情冲突。",
        cannot_answer:"看不出全部观众的真实占比、不同内容下的评论转化。"}},
    stage2:{headline:"头部效果已跑出来，值得继续验证改编方向",
      findings:[{title:"热度还在上升",
        plain:"2026 年内容明显多于此前几年，最近 90 天内容也占多数。",
        evidence:["按年分布=2025年33条、2026年186条","n_recent_90d=128","n_older_90d=120"],
        action:"继续做，优先拆近 90 天内容",
        finding:"热度还在上升：2026 年内容明显多于此前几年。",
        status:"verified",status_detail:"3/3 条证据回查通过"},
       {title:"头部视频拉高整体表现",
        plain:"有 91 条视频达到爆款线，但同批中间水平只有 3.4 万赞。",
        evidence:["hit_count=91","like_median=33984"],
        action:"复刻高赞视频的选题和开头",
        finding:"头部视频拉高整体表现：少数爆款贡献了很强的关注。",
        status:"verified",status_detail:"2/2 条证据回查通过"}],
      risks:["搜索结果里有多条重复内容，且点赞数略有变化；若当成不同视频会高估爆款数量。"],
      next_steps:["先整理重复内容，只保留每条视频最新表现"]},
    validation:{verified:2,unverified:0,error:0},
    freshness:{date_from:"2021-01-07",date_to:"2026-11-05",date_missing:0,
      date_span_days:2128,date_year_span:5,
      years:[{year:"2021",count:4,ratio:0.0161},{year:"2022",count:6,ratio:0.0242},
             {year:"2023",count:8,ratio:0.0323},{year:"2024",count:11,ratio:0.0444},
             {year:"2025",count:33,ratio:0.1331},{year:"2026",count:186,ratio:0.75}],
      n_recent_90d:128,n_older_90d:120,older_ratio:0.4839,stale_mix:true,
      warning:"跨了 5 个年、近 90 天只有 128 条，其余 120 条是更早的内容（占 48%）。关键词搜索会带出老爆款，这批数据不能直接当「当下热度」用——判题材是否还在涨，得只看近 90 天那部分。",
      note:""},
    downloads:[{key:"report",label:"分析报告（.md）",filename:"review_request.md",
        url:"/api/review/reports/T1-W45-01/download?file=review_request.md",available:true},
      {key:"findings",label:"结构化结果",filename:"findings.json",
        url:"/api/review/reports/T1-W45-01/download?file=findings.json",available:true},
      {key:"stats",label:"统计明细",filename:"stats.json",
        url:"/api/review/reports/T1-W45-01/download?file=stats.json",available:true}]},
  // R26：N5 派生交付物弹层（结构与 GET /api/runs/{id}/n5/derive 一致）
  n5Derive:{available:true,batch:"T1-W45-01",reason_code:"",readonly:true,
    files:[
      {key:"derived",label:"派生指标表",type:"derived",
       desc:"逐条作品的 21 列派生指标：爆款倍数、互动构成比、状态标记与分组归属。",
       filename:"T1-W45-01_n5_derived.csv",exists:true,size_bytes:8641,rows:23,
       columns:["aweme_id","title","hit_multiple","状态_爆款"],
       download_url:"/api/runs/1/n5/derive-download?file=derived",
       rows_url:"/api/runs/1/n5/derive-rows?file=derived"},
      {key:"candidates",label:"候选清单",type:"candidates",
       desc:"按派生指标排序的可深挖条目，每条带状态标记、入选依据与分组归属。",
       filename:"T1-W45-01_n5_candidates.csv",exists:true,size_bytes:9235,rows:22,
       columns:["状态标记","入选依据","aweme_id","title","like_count","hit_multiple","分组","aweme_url"],
       download_url:"/api/runs/1/n5/derive-download?file=candidates",
       rows_url:"/api/runs/1/n5/derive-rows?file=candidates"},
      {key:"summary",label:"派生汇总口径",type:"derived_summary",
       desc:"口径说明、审计三段式、集合级指标、时间窗、候选状态分布与校验。",
       filename:"T1-W45-01_n5_derived_summary.json",exists:true,size_bytes:3040,rows:null,
       columns:[],
       download_url:"/api/runs/1/n5/derive-download?file=summary",rows_url:""}],
    summary:{},
    scope:{"样本范围":"与 N4.5 报告同源：clean.clean() 去重 + filter_analysis_scope() 排除词剔除",
           "爆款线":"11,916 赞（中位数×3）"},
    audit:{"原始行数":{contents:27,comments:248}},
    metrics:{"样本数":23,"点赞中位数":3972,"爆款线":11916,"爆款条数":9,"潜力条数":1,
             "工具价值型条数":16,"高互动争议型条数":9,"最高点赞":397438,"创作者数":17},
    time_window:{date_from:"2026-10-07",date_to:"2026-11-10"},
    candidate_stats:{"候选条数":22,"按状态分布":{"待深挖·报告点名":8,"待深挖·爆款":6,
        "待深挖·潜力":0,"参考·工具价值":6,"参考·高互动争议":0,"参考·噪声分组":2}},
    checks:{"G-2 数字可复算":"全部派生列由 kept 样本的原始字段现算，可逐列复算",
            "G-3 作品真实":"候选清单的 aweme_id 全部来自 kept 样本，无外部 ID"},
    // 候选表的列：含 aweme_url（CSV 原始行自带，N5 弹层的「作品链接」列渲染它）
    candidate_columns:["状态标记","入选依据","aweme_id","title","like_count","hit_multiple","分组","aweme_url"],
    candidates:[
      {"状态标记":"待深挖·报告点名","入选依据":"报告结论点名；点赞 397,438 ≥ 爆款线 11,916",
       aweme_id:"7694187934047636736",title:"傲娇马尔福大小姐想让我告白？",
       like_count:"397438",hit_multiple:"100.0599","分组":"核心AI短剧与连续叙事",
       aweme_url:"https://www.douyin.com/video/7694187934047636736"},
      {"状态标记":"待深挖·爆款","入选依据":"点赞 207,310 ≥ 爆款线 11,916",
       aweme_id:"7700418080699336043",title:"马尔芙小姐PART4预告",
       like_count:"207310",hit_multiple:"52.1928","分组":"核心AI短剧与连续叙事",
       aweme_url:"https://www.douyin.com/video/7700418080699336043"},
      {"状态标记":"参考·工具价值","入选依据":"收藏/赞 16.4% ≥ 15%（工具价值型）",
       aweme_id:"7702189225970787802",title:"舞会前的马尔芙大小姐",
       like_count:"8811",hit_multiple:"2.2183","分组":"核心AI短剧与连续叙事",
       aweme_url:"https://www.douyin.com/video/7702189225970787802"}],
    download_url_prefix:"/api/runs/1/n5/derive-download?file="},
  n5Rows:{run_id:1,file:"candidates",total:3,matched:3,offset:0,limit:20,readonly:true,
    reason_code:"",
    columns:["状态标记","入选依据","aweme_id","title","like_count","hit_multiple","分组","aweme_url"],
    rows:[
      {"状态标记":"待深挖·报告点名","入选依据":"报告结论点名；点赞 397,438 ≥ 爆款线 11,916",
       aweme_id:"7694187934047636736",title:"傲娇马尔福大小姐想让我告白？",
       like_count:"397438",hit_multiple:"100.0599","分组":"核心AI短剧与连续叙事"},
      {"状态标记":"待深挖·爆款","入选依据":"点赞 207,310 ≥ 爆款线 11,916",
       aweme_id:"7700418080699336043",title:"马尔芙小姐PART4预告",
       like_count:"207310",hit_multiple:"52.1928","分组":"核心AI短剧与连续叙事"},
      {"状态标记":"参考·工具价值","入选依据":"收藏/赞 16.4% ≥ 15%（工具价值型）",
       aweme_id:"7702189225970787802",title:"舞会前的马尔芙大小姐",
       like_count:"8811",hit_multiple:"2.2183","分组":"核心AI短剧与连续叙事"}]}
}

const MOCK_ARTIFACT_TYPES = {
  contents: {
    name: '视频内容表',
    desc: '每条视频一行：标题、作者、点赞/收藏/评论数、发布时间、来源关键词。N4.5 分析的「有什么视频、哪些是爆款」全靠它。',
  },
  comments: {
    name: '评论数据表',
    desc: '每条评论一行：评论原文、点赞数、所属视频 ID、子评论数。N4.5 分析的「观众在说什么、有没有明确需求」全靠它。',
  },
  derived: {
    name: '派生指标表',
    desc: '逐条作品的 21 列派生指标：爆款倍数、互动构成比、状态标记与分组归属（N5 产出）。',
  },
  candidates: {
    name: '候选清单',
    desc: '按派生指标排序的可深挖条目，每条带状态标记、入选依据与分组归属（N5 产出）。',
  },
  derived_summary: {
    name: '派生汇总口径',
    desc: '口径说明、审计三段式、集合级指标、时间窗、候选状态分布与校验（N5 产出）。',
  },
  brief: { name: '生成输入契约', desc: '把选题与镜头语言结构化，作为视频生成的输入（N7 产出）。' },
  raw: { name: '原始文件', desc: '未经结构化的原始落盘文件。' },
  asset: { name: '素材资产', desc: '可供后续剪辑使用的素材文件。' },
}

/** mock 模式下「哪个 Run 已有 N5 交付物」——与真实链路的 RunSerializer.n5 同构。 */
const RUN_N5 = {
  "T1-W45-01": {available:true, batch:"T1-W45-01", files:3,
                sample_count:23, candidate_count:22, hit_count:9, readonly:true},
}
const EMPTY_N5 = {available:false, batch:"", files:0, sample_count:null,
                  candidate_count:null, hit_count:null, readonly:true}

function withArtifactTypes(list) {
  return (list || []).map((a) => {
    const t = MOCK_ARTIFACT_TYPES[a.type] || { name: a.type || '附件', desc: '' }
    return { ...a, type_label: a.type_label || t.name, type_desc: a.type_desc || t.desc }
  })
}

/** 深拷贝并补齐 artifacts 的中文名与说明（Run 级与节点级都处理）。 */
function normalize(data) {
  const out = { ...data }
  if (Array.isArray(out.runs)) {
    out.runs = out.runs.map((r) => ({
      ...r,
      artifacts: withArtifactTypes(r.artifacts),
      nodes: (r.nodes || []).map((n) => ({ ...n, artifacts: withArtifactTypes(n.artifacts) })),
      n5: r.n5 || RUN_N5[r.params?.task_id] || {...EMPTY_N5},
    }))
  }
  return out
}

export const MOCK_DATA = normalize(RAW_MOCK_DATA)
