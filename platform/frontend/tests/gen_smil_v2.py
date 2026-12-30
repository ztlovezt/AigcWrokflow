#!/usr/bin/env python3
"""gen_smil_v2.py —— 用真实批次产物生成导读图 v2 的四类图元并过 validate_svg.py。

用途：阶段 F 验收——图元必须由**真实落盘数据**驱动，且输出符合 SMIL 规范
（自包含、无限循环、唯一 ID、纯 SMIL 无脚本）。

用法：
    python tests/gen_smil_v2.py [--batch T1-20261106-马尔芙2-v2llm]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parent
ROOT = FRONTEND.parent.parent
REVIEW = ROOT / "output" / "review"
VALIDATOR = ROOT / "smil-svg-infographic" / "scripts" / "validate_svg.py"
OUT = ROOT / "output" / "smil_v2"

NODE_SNIPPET = r"""
const fs = require('fs')
const path = require('path')
const mod = require(path.join(process.argv[2], 'src/utils/smilGraphic.js'))
const detail = JSON.parse(fs.readFileSync(process.argv[3], 'utf-8'))
const out = process.argv[4]
fs.mkdirSync(out, { recursive: true })
const items = [
  ['quality', mod.buildQualityBadgeGraphic(detail)],
  ['groups', mod.buildGroupCardGraphic(detail)],
  ['ratio', mod.buildRatioGraphic(detail)],
  ['finding', mod.buildFindingGraphic(detail)],
]
let n = 0
for (const [name, r] of items) {
  if (!r.svg) { console.log(`SKIP ${name}: ${(r.warnings || []).join('; ')}`); continue }
  fs.writeFileSync(path.join(out, `${name}.svg`), r.svg, 'utf-8')
  console.log(`WROTE ${name}.svg (${r.svg.length} bytes) warnings=${JSON.stringify(r.warnings)}`)
  n += 1
}
console.log(`TOTAL ${n}`)
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", default="T1-20261106-马尔芙2-v2llm")
    ap.add_argument("--node", default="node")
    args = ap.parse_args()

    src = REVIEW / args.batch / "findings.json"
    if not src.is_file():
        print(f"找不到批次产物：{src}")
        return 1
    detail = json.loads(src.read_text(encoding="utf-8"))

    OUT.mkdir(parents=True, exist_ok=True)
    # 详情端点形态：findings.json 的顶层字段即详情字段
    detail.setdefault("batch", args.batch)

    snippet = HERE / "_gen_smil_v2_runner.cjs"
    snippet.write_text(NODE_SNIPPET, encoding="utf-8")
    try:
        r = subprocess.run(
            [args.node, str(snippet), str(FRONTEND), str(src), str(OUT)],
            capture_output=True, text=True, cwd=str(FRONTEND))
        print(r.stdout.strip())
        if r.returncode != 0:
            print(r.stderr.strip())
            return r.returncode
    finally:
        snippet.unlink(missing_ok=True)

    svgs = sorted(OUT.glob("*.svg"))
    if not svgs:
        print("没有生成任何 SVG")
        return 1
    print("\n=== validate_svg.py 校验 ===")
    failed = 0
    for svg in svgs:
        p = subprocess.run([sys.executable, str(VALIDATOR), str(svg)],
                           capture_output=True, text=True)
        status = "PASS" if p.returncode == 0 else "FAIL"
        if p.returncode != 0:
            failed += 1
        print(f"[{status}] {svg.name}")
        if p.stdout.strip():
            print(p.stdout.strip())
        if p.stderr.strip():
            print(p.stderr.strip())
    print(f"\n合计 {len(svgs)} 个 SVG，失败 {failed} 个")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
