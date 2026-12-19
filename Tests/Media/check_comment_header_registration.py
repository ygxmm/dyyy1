#!/usr/bin/env python3
"""评论标题合集隐藏 Runtime helper 的源码合同检查。"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
header = (ROOT / "Sources/Features/DYYYHideTemplateCollectionHooks.h").read_text()
runtime = (ROOT / "Sources/Features/DYYYHideTemplateCollectionHooks.m").read_text()
logos = (ROOT / "DYYY.xm").read_text()


def check(ok, message):
    print(("PASS" if ok else "FAIL") + " comment header: " + message)
    if not ok:
        raise SystemExit(1)


exports = [line.strip() for line in re.findall(r"^FOUNDATION_EXPORT\s+[^;]+;\s*$", header, re.M)]
check(len(exports) == 3 and
      "FOUNDATION_EXPORT BOOL DYYYCommentHeaderIsHiddenCollectionModel(id _Nullable model);" in exports and
      "FOUNDATION_EXPORT void DYYYApplyCommentHeaderCollectionCell(UIView *cell, BOOL collapsed);" in exports,
      "仅增加约定的模型匹配与 Cell 应用接口")

model_match = runtime.split("BOOL DYYYCommentHeaderIsHiddenCollectionModel(", 1)[1].split("\n}\n", 1)[0]
check("[model valueForKey:@\"component\"]" in model_match and
      "DYYYObjectLooksLikeCommentHeaderCollectionComponent(component)" in model_match and
      "BizMediumComponent" in runtime and "BizTemplateComponent" in runtime and
      "BizPlayletComponent" in runtime and
      "DYYYHideTemplateVideoEnabled()" in runtime and "DYYYHideTemplatePlayletEnabled()" in runtime,
      "模型判断沿用原组件类型及双偏好门控")

forbidden_runtime = (
    "CommentPanelHeaderSectionController", "DYYYCommentHeaderSectionSizeForItem",
    "DYYYCommentHeaderSectionCurrentHeight", "DYYYCommentHeaderSectionConfigCell",
    "gOrigCommentHeaderSectionSizeForItem", "gOrigCommentHeaderSectionCurrentHeight",
    "gOrigCommentHeaderSectionConfigCell", "@selector(sizeForItemAtIndex:model:collectionViewSize:)",
    "@selector(currentHeight)", "@selector(configCell:index:model:)"
)
check(not any(token in runtime for token in forbidden_runtime),
      "Runtime 文件不再手工注册或替换三项 section selector")

hook_name = "AWECommentPanelHeaderSwiftImpl_CommentPanelHeaderSectionController"
hooks = re.findall(r"^%hook " + re.escape(hook_name) + r"\s*$", logos, re.M)
section = re.search(r"^%hook " + re.escape(hook_name) + r"\s*$(.*?)^%end\s*$", logos, re.M | re.S)
section_body = section.group(1) if section else ""
check(len(hooks) == 1 and all(section_body.count(signature) == 1 for signature in (
    "- (CGSize)sizeForItemAtIndex:", "- (double)currentHeight",
    "- (void)configCell:(id)cell"
)), "section 三项实现只保留单一 Logos 注册路径")

apply_cell = runtime.split("void DYYYApplyCommentHeaderCollectionCell(", 1)[1].split("\n}\n", 1)[0]
check("cell.hidden = YES;" in apply_cell and
      "if (cell.hidden == YES)" in apply_cell and
      "cell.hidden = originalHidden.boolValue;" in apply_cell and
      "objc_setAssociatedObject(cell," in apply_cell and
      not any(token in apply_cell for token in (
          ".subviews", ".frame", ".alpha", "userInteractionEnabled", "NSMapTable")),
      "Cell helper 仅可逆管理自身 hidden，不递归改写子树几何")
check('!DYYYHideTemplateCollectionCommentHeaderEnabled()' in model_match and
      model_match.index('!DYYYHideTemplateCollectionCommentHeaderEnabled()') < model_match.index('valueForKey:'),
      '关态在任何模型反射前短路')
check('if (cell.hidden) return;' in apply_cell and
      apply_cell.index('if (cell.hidden) return;') < apply_cell.index('@NO, OBJC_ASSOCIATION_RETAIN_NONATOMIC)') <
      apply_cell.index("cell.hidden = YES;") and
      "objc_setAssociatedObject(cell,\n                                 &kDYYYCommentHeaderCollectionCellCollapseStateKey,\n                                 nil" in apply_cell,
      "撤销仅释放仍持有的值并清除复用状态")
