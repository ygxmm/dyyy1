#!/usr/bin/env python3
"""原生播放器几何保留的结构回归；不替代 macOS 原生断言或 UIKit 真机验收。"""
from pathlib import Path
import re
import os
import tempfile
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

def check(condition, reason):
    print(('PASS' if condition else 'FAIL') + ' fullscreen frame: ' + reason)
    if not condition:
        raise SystemExit(1)

geometry = (ROOT / 'Sources/Features/DYYYFullscreenGeometry.m').read_text()
coordinator = (ROOT / 'Sources/Features/DYYYFullscreenCoordinator.m').read_text()
xm = (ROOT / 'DYYY.xm').read_text()
make = (ROOT / 'Makefile').read_text()
def method(name):
    tail = coordinator.split(name, 1)[1]
    return tail.split('\n+ (', 1)[0]

target = method('+ (CGRect)targetForPlayer:')
closed = re.search(r'if \(!activeComment\) \{(.*?)\n    \}', target, re.S)
check(closed is not None and 'return native;' in closed.group(1),
      '无评论时在选比例和面板计算前原样返回原生 frame')
check('stableFullscreenPlayerFrame' not in coordinator + geometry and
      not re.search(r'native\.(?:origin|size)\s*(?:\.[xy]|\.width|\.height)?\s*=', target) and
      'guide.size.height' not in target and 'player.superview.bounds' not in target,
      '删除宿主强制归零、横屏交互层改高和竖屏 MAX 扩高')
check(closed.end() < target.index('getPlayerVideoSize') and
      'normalFrameForPlayer:player state:state' in target and 'panelInWindow:window viewport:viewport' in target,
      '磨砂冻结与普通评论避让独立保留，普通播放不读媒体比例')
sync = method('+ (UIViewController *)synchronizePlayer:')
check(all(key in sync for key in ('state.playerOwner != owner', 'state.playerContent != content',
      'state.playerCell != cell', 'state.playerSuperview != player.superview', 'state.playerWindow != player.window')) and
      all(key in sync for key in ('state.hasNativeFrame = NO', 'state.adjusted = NO',
      'state.hasNormalWindowFrame = NO', 'state.normalRenderSize = CGSizeZero')),
      '作品、控制器、cell、父视图和窗口变化均使原生缓存失效')
check('itemID.length' in sync and 'CGAffineTransformIsIdentity(player.transform)' in sync and
      'state.playerModel != model' in sync and '!sameItem' in sync and '!state.playerCanCache' in target,
      '未知作品或非恒等变换不接管，model 与 itemID 一并校验')
prepare = method('+ (void)preparePlayer:')
setter = method('+ (CGRect)frameForPlayer:')
check('CGRect current = player.frame;' in prepare and 'nativePlayerFrameForLayout:current' in prepare and
      'canRestore' in prepare and 'awaitingNativeFrame' in prepare and 'native:state.nativeFrame' not in prepare,
      '布局以实际 frame 为准，旧作品结果必须等待当前作品原生 setter')
check('state.lastAppliedFrame = target;' in setter and 'state.adjusted = !CGRectEqualToRect(target, frame);' in setter and
      setter.index('synchronizePlayer:player state:state') < setter.index('state.nativeFrame = frame'),
      '唯一 setter 同步身份并记录本模块目标，恢复仍需精确匹配当前实际值')
check('adjusted && CGRectEqualToRect(current, lastApplied) && [self isUsablePlayerFrame:native] ? native : current' in geometry and
      'isfinite(frame.origin.x)' in geometry,
      '恢复必须精确匹配自身结果且保存几何有效')
check('awaiting || adjusted' in geometry and 'return awaiting ||' not in geometry and
      'normalFrameForPlayer:player state:state' in prepare and 'isUsablePlayerFrame:savedNative' in prepare,
      '失效后等待可信原生输入或实际几何更新，转换无效不回退旧局部坐标')
check('normalFrameForPlayer:player state:state' in prepare and '@finally' in prepare and 'state.applying = NO;' in prepare,
      '关闭评论恢复同页基准，异常路径也解除重入闸')
check('CGRect target = parent.bounds;' in method('+ (void)layoutPlayerContainer:'),
      '全屏外部承载区仍铺满，未删除背景和底栏能力')
check('DYYYFullscreenGeometry.m' in make and xm.count('%hook TTPlayerView') == 1 and
      xm.count('- (void)setFrame:(CGRect)frame {\n    %orig([DYYYFullscreenCoordinator frameForPlayer:self proposed:frame]);') == 1,
      '替换现有唯一 TTPlayerView frame 入口，无叠加 Hook')
stack_hooks = re.findall(r'^%hook AWEElementStackView\s*$(.*?)^%end\s*$', xm, re.M | re.S)
stack_hook = stack_hooks[0] if len(stack_hooks) == 1 else ''
stack_layouts = re.findall(r'^- \(void\)layoutSubviews\s*\{', stack_hook, re.M)
stack_layout_match = re.search(
    r'^- \(void\)layoutSubviews\s*\{(.*?)^\}\s*(?=^- \(NSArray<__kindof UIView \*> \*\)arrangedSubviews)',
    stack_hook, re.M | re.S)
stack_layout = stack_layout_match.group(1) if stack_layout_match else ''
check(len(stack_hooks) == 1 and len(stack_layouts) == 1 and stack_layout_match is not None,
      'AWEElementStackView 仅保留一个 layoutSubviews Hook')
right_stack_match = re.search(r'if \(isRightStack\) \{(.*?)^        \}', stack_layout, re.M | re.S)
right_stack = right_stack_match.group(1) if right_stack_match else ''
check('BOOL isRightStack = ([label isEqualToString:@"right"] || hasAvatar);' in stack_layout and
      'NSClassFromString(@"AWEPlayInteractionUserAvatarView")' in stack_layout and
      'if (!isRightStack) {' in stack_layout and
      'AWEPlayInteractionUserAvatarOptElementElement' in stack_layout and
      'elementClassName' in stack_layout,
      '右栈识别保留 label、avatar 与 element class fallback')
arranged_subviews_match = re.search(
    r'^- \(NSArray<__kindof UIView \*> \*\)arrangedSubviews\s*\{(.*?)^\}',
    stack_hook, re.M | re.S)
arranged_subviews = arranged_subviews_match.group(1) if arranged_subviews_match else ''
check(arranged_subviews_match is not None and
      'NSArray *originalSubviews = %orig;' in arranged_subviews and
      'return originalSubviews;' in arranged_subviews,
      'arrangedSubviews 继续 %orig 返回原生排列顺序')
scale_start = right_stack.find('if (scale > 0 && isfinite(scale)) {')
scale_end = -1
if scale_start >= 0:
    scale_open = right_stack.find('{', scale_start)
    depth = 0
    for index in range(scale_open, len(right_stack)):
        if right_stack[index] == '{':
            depth += 1
        elif right_stack[index] == '}':
            depth -= 1
            if depth == 0:
                scale_end = index
                break
check(scale_start >= 0 and scale_end >= 0 and
      'DYYYElementScale' in right_stack and
      'self.transform = CGAffineTransformIdentity;' in right_stack and
      'CGFloat scale = scaleValue.length > 0 ? [scaleValue floatValue] : 1.0;' in right_stack and
      'if (scale > 0 && isfinite(scale))' in right_stack and
      'ty += (viewHeight - viewHeight * scale) / 2;' in right_stack and
      'CGFloat right_tx = (frameWidth - frameWidth * scale) / 2;' in right_stack and
      'CGFloat right_ty = ty;' in right_stack and
      'CGPointMake(0, -5.0)' in right_stack and
      '[superview convertPoint:CGPointZero fromView:window]' in right_stack and
      '[superview convertPoint:CGPointMake(0, -5.0) fromView:window]' in right_stack and
      'right_ty += offsetInSuperview.y - originInSuperview.y;' in right_stack and
      'self.transform = CGAffineTransformMake(scale, 0, 0, scale, right_tx, right_ty);' in right_stack,
      '保留用户缩放值并以窗口坐标重算右栏上移 5pt')
check('CGAffineTransformTranslate' not in right_stack and
      not re.search(r'(?<![\\w])-60(?:\\.0)?\\b', right_stack) and
      'CGAffineTransformTranslate(self.transform, 0, -60.0)' not in xm,
      '右栈不再包含固定 -60 平移')
native_interaction = method('+ (BOOL)layoutNativeInteraction:')
home_interaction = method('+ (DYYYFullscreenInteractionLayoutResult)layoutInteraction:')
check('activeBottomBar' in native_interaction and
      'bottomBarRect:bar followingView:view controller:controller' in native_interaction and
      'CGRectGetMinY([parent convertRect:barRect fromView:view.window])' in native_interaction and
      'CGFloat height = MIN(CGRectGetMaxY(parent.bounds), bottom) - frame.origin.y;' in native_interaction and
      'frame.size.height = height; view.frame = frame;' in native_interaction and
      '[self tabBars].allObjects' in home_interaction and
      '[self bottomBarRect:tabBar followingView:view controller:controller]' in home_interaction and
      '[DYYYFullscreenGeometry unoccludedViewport:guide top:CGRectGetMinY(guide) panel:tabRect gap:0]' in home_interaction and
      'target = [parent convertRect:guide fromView:view.window];' in home_interaction,
      '互动根视图由协调器按实际底栏几何自动定位')
progress_slider_hooks = re.findall(r'^%hook AWEFeedProgressSlider\s*$(.*?)^%end\s*$', xm, re.M | re.S)
progress_controller_hooks = re.findall(r'^%hook AWEPlayInteractionProgressController\s*$(.*?)^%end\s*$', xm, re.M | re.S)
progress_core_hooks = re.findall(r'^%hook AWEDProgressCoreContainer\s*$(.*?)^%end\s*$', xm, re.M | re.S)
progress_slider = progress_slider_hooks[0] if len(progress_slider_hooks) == 1 else ''
progress_controller = progress_controller_hooks[0] if len(progress_controller_hooks) == 1 else ''
progress_y_offset = re.search(r'- \(double\)sliderYOffset\s*\{(.*?)\n\}', progress_controller, re.S)
progress_calculation = re.search(
    r'^static double DYYYFullscreenProgressSliderYOffset\(double nativeOffset, int fullScreenEnabled\)\s*\{.*?^\}',
    xm, re.M | re.S)
progress_calculation_body = progress_calculation.group(0) if progress_calculation else ''
check(len(progress_slider_hooks) == 1 and 'updateSliderFrame:' not in progress_slider and
      len(progress_controller_hooks) == 1 and len(progress_core_hooks) == 1 and
      '- (double)sliderYOffset' not in progress_core_hooks[0] and
      progress_y_offset is not None and
      re.fullmatch(r'\s*double nativeOffset = %orig;\s*int fullScreenEnabled = DYYYGetBoolCached\(@"DYYYEnableFullScreen"\);\s*'
                   r'return DYYYFullscreenProgressSliderYOffset\(nativeOffset, fullScreenEnabled\);\s*',
                   progress_y_offset.group(1)) is not None and
      progress_calculation is not None and
      re.fullmatch(r'static double DYYYFullscreenProgressSliderYOffset\(double nativeOffset, int fullScreenEnabled\)\s*\{\s*'
                   r'if \(!fullScreenEnabled\) return nativeOffset;\s*'
                   r'if \(nativeOffset < -0\.5 && nativeOffset > -300\.0\) return nativeOffset \+ 60\.0;\s*'
                   r'return nativeOffset;\s*\}', progress_calculation_body) is not None and
      len(re.findall(r'^- \(double\)sliderYOffset\s*\{', xm, re.M)) == 1 and
      xm.count('DYYYFullscreenProgressSliderYOffset(') == 2 and
      'CGAffineTransformTranslate' not in progress_slider + progress_controller,
      '进度偏移单点决策；滑块不写 frame，关态仅透传原生值')

with tempfile.TemporaryDirectory(prefix='dyyy-offset-') as temp:
    exe = str(Path(temp) / 'offset')
    c = '#include <assert.h>\n#include <math.h>\n' + progress_calculation_body + '''
int main(void) {
    double offsets[] = {-INFINITY, -300.1, -300, -299.999, -150, -60, -0.5001, -0.5, -0.4, 0, 12, INFINITY, NAN};
    for (unsigned i = 0; i < sizeof(offsets)/sizeof(*offsets); ++i) {
        double x = offsets[i];
        double off = DYYYFullscreenProgressSliderYOffset(x, 0);
        double on = DYYYFullscreenProgressSliderYOffset(x, 1);
        if (isnan(x)) { assert(isnan(off) && isnan(on)); continue; }
        assert(off == x);
        assert(on == ((x > -300 && x < -0.5) ? x + 60 : x));
    }
    return 0;
}
'''
    subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-x', 'c', '-', '-o', exe, '-lm'],
                   input=c, text=True, check=True)
    subprocess.run([exe], check=True)
    check(True, '生产进度偏移函数：两开关状态、严格边界及非有限值')
finish = method('+ (void)finishPlayer:')
check(all('!state.playerCanCache' in body for body in (setter, prepare, finish)) and
      all('synchronizePlayer:player state:state' in body for body in (setter, prepare, finish)) and
      setter.index('state.awaitingNativeFrame = NO') < setter.index('state.nativeFrame = frame'),
      'setter、prepare、finish 都先同步并拒绝不可信缓存')
check('state.playerSuperviewBounds' in sync and 'state.playerCellSize' in sync and
      'canRestore = [DYYYFullscreenGeometry isUsablePlayerFrame:savedNative]' in prepare,
      '同 window 内父区或 cell 改尺寸也使旧恢复失效')
check('%hook TTMetalView' not in xm and 'gDYYYInRotation' not in xm,
      '删除两个空转 Metal 位置钩子和无人读取的旋转闸，不加渲染层位移')
feed = re.search(r'^%hook AWEFeedTableViewController\s*$(.*?)^%end\s*$', xm, re.M | re.S)
check(feed is not None and len(re.findall(r'^%hook AWEFeedTableViewController\s*$', xm, re.M)) == 1,
      '首页控制器维持唯一 Hook 入口')
check(not re.search(r'^%hook AWEFeed(?:Node)?TableView\s*$', xm, re.M) and
      'DYYYStretchPagerTableToSuperview' not in xm and
      'layoutFollowingFeedTable:' not in xm + coordinator and 'DYYYFullscreenFollowTableState' not in coordinator,
      '移除旧首页后置写表高及 41.3 手改关注约束，未重加表级 Hook')
feed_inset = re.search(r'- \(double\)tableViewBottomInsetForAllPlatform\s*\{(.*?)\n\}', feed.group(1), re.S)
check(feed_inset is not None and
      re.fullmatch(r'\s*if \(DYYYGetBoolCached\(@"DYYYEnableFullScreen"\)\) return 0\.0;\s*return %orig;\s*',
                   feed_inset.group(1)) is not None,
      '首页全屏底部预留归零，关闭后返回原生预留')
check(all(selector not in feed.group(1) for selector in (
      'heightForRowAtIndexPath:', 'smartSlidePageSnapCellHeightForIndex:', 'scrollViewDidScroll:',
      'scrollViewWillEndDragging:', 'setContentOffset:', 'setFrame:', '- (void)applyTableViewLayoutForAllPlatform')),
      '首页视口、行高和分页由原生布局计算，不再接管控制器 apply')
comment_hook = re.search(r'^%hook AWECommentContainerViewController\s*$(.*?)^%end\s*$', xm, re.M | re.S)
check(comment_hook is not None and comment_hook.group(1).count('commentController:self visible:YES') == 2 and
      comment_hook.group(1).count('commentController:self visible:NO') == 1 and
      comment_hook.group(1).index('if (skipsPanelLifecycle)') < comment_hook.group(1).index('commentController:self visible:NO'),
      '复用真实评论生命周期，媒体预览不会被当成正式退场')
registration = method('+ (void)commentController:')
panel = method('+ (CGRect)partialPanelForInner:')
match = method('+ (CGRect)panelInWindow:')
check('CommentContainerInnerViewController' in method('+ (CGRect)resolvePanelForComment:') and
      'parent != outer' in panel and 'view.window != window' in panel and
      'visibleRect:view.bounds' in panel and 'ownsMedia:media' in match and
      'removeObjectForKey:outer' in registration and 'pendingComments' not in coordinator,
      '以同窗真实半屏及当前作品为准，不以整个评论容器或定时状态替代')
check('hasCommentForInteractionController:self' in xm and
      'outer.interactionViewController != controller' in method('+ (BOOL)hasCommentForInteractionController:') and
      'isPlayVC && frame.origin.x' not in xm,
      '磨砂只冻结本互动控制器的评论，移除全局吞帧路径')
check(all(field not in coordinator for field in ('hasClosedImageTransform', 'imageAdjusted')),
      '图文状态已从播放器状态完全迁出，旧字段不可保留')
image = method('+ (CGAffineTransform)targetForImageView:')
image_layout = method('+ (void)layoutImageView:')
check(image.index('DYYYEnableFullScreen') < image.index('DYYYEnableCommentBlur') and
      image.index('CGRectIsNull(panel)') < image.index('DYYYEnableCommentBlur') and
      'CGAffineTransformEqualToTransform(current, state.lastAppliedTransform)' in image_layout and
      'state.awaitingNativeTransform' in image_layout,
      '图文非评论状态透传原生变换，复用时不沿用旧图缩放')
bar = method('+ (void)layoutBottomBar:')
check('DYYYRepairTabBarInternalBackground' not in xm and 'restoreBackdrop:' in bar and
      'ownsHidden' in method('+ (void)restoreBackdrop:') and
      'separatorLine' in method('+ (NSArray<UIView *> *)bottomBackgroundViews:'),
      '底栏仅用一个可恢复的背景入口，不改按钮和底栏占位')
check('![DYYYFullscreenCoordinator isInsideNearbyPage:self] &&' in xm and
      'if (occupied <= 0.5) occupied = 60.0;' not in xm and 'BOOL useFullHeight' not in xm,
      'nearby 排除条件保持原分支，未改回布局后猜底栏占位')
detail_list = re.search(r'^%hook AWEDetailFeedListContainer\s*$(.*?)^%end\s*$', xm, re.M | re.S)
check(detail_list is not None and not any(s in detail_list.group(1) for s in
      ('contentOffsetYForCellAtIndex:', 'indexForContentOffsetY:')),
      '移除 41.2 详情列表中不存在的两个旧分页选择器')
def compact(body):
    return re.sub(r'\s+', ' ', body).strip()

classifier = method('+ (BOOL)isHomeFeedSource:')
lookup = method('+ (NSString *)contentSourceForController:')
check(compact(classifier.split('{', 1)[1]) ==
      'return [source isEqualToString:@"homepage_hot"] || [source isEqualToString:@"homepage_follow"] || (includeNearby && [source isEqualToString:@"homepage_fresh"]); }' and
      compact(method('+ (BOOL)usesHomeFeedLayoutForController:').split('{', 1)[1]) ==
      'return [self isHomeFeedSource:[self contentSourceForController:controller] includeNearby:NO]; }' and
      'if (refer.length > 0) return refer;' in lookup,
      '来源分类只允许推荐、关注，开启视口参数后才包括同城')
check(compact(method('+ (BOOL)usesRecommendedLayoutForController:').split('{', 1)[1]) ==
      'return [[self contentSourceForController:controller] isEqualToString:@"homepage_hot"]; }',
      '推荐专属早退仍仅限 homepage_hot')
header = (ROOT / 'Sources/Features/DYYYFullscreenCoordinator.h').read_text()
check('+ (DYYYFullscreenInteractionLayoutResult)layoutInteraction:' in header and
      '![self view:view spansWidthOf:parent]) return DYYYFullscreenInteractionLayoutNotHandled;' in home_interaction and
      'if ([self isImageContentController:controller]) return DYYYFullscreenInteractionLayoutImage;' in home_interaction and
      'target.size.height = MAX(0, CGRectGetMaxY(parent.bounds) - target.origin.y);' in home_interaction and
      home_interaction.rstrip().endswith('return DYYYFullscreenInteractionLayoutVideo;\n}'),
      '协调器明确区分视频、图文与不具备布局条件，视频无底栏时仍按父范围处理')
interaction_hook = re.search(r'^%hook AWEPlayInteractionViewController\s*$(.*?)^%end\s*$', xm, re.M | re.S)
interaction_hook_bodies = re.findall(r'(?ms)^%hook AWEPlayInteractionViewController\s*(.*?)^%end\s*$', xm)
interaction_layout_hook_count = sum(len(re.findall(r'-\s*\(void\)\s*viewDidLayoutSubviews\s*\{', body))
                                   for body in interaction_hook_bodies)
interaction_layout = (re.search(r'-\s*\(void\)\s*viewDidLayoutSubviews\s*\{(.*?)^\}',
                                interaction_hook.group(1), re.M | re.S)
                      if interaction_hook else None)
interaction_layout_body = interaction_layout.group(1) if interaction_layout else ''
check(interaction_hook is not None and interaction_layout_hook_count == 1 and interaction_layout is not None,
      'AWEPlayInteractionViewController 保留唯一 viewDidLayoutSubviews 入口')
layout_call = '[DYYYFullscreenCoordinator layoutInteraction:self];'
fallback = method('+ (BOOL)layoutFallbackInteraction:')
flow = compact(interaction_layout_body)
steps = ['isInsideNearbyPage:self', 'layoutNativeInteraction:self', 'if (!DYYYGetBoolCached(@"DYYYEnableFullScreen")) return;',
         'if ([DYYYFullscreenCoordinator usesHomeFeedLayoutForController:self]) {', layout_call,
         'if (result == DYYYFullscreenInteractionLayoutNotHandled) return;',
         'if (result == DYYYFullscreenInteractionLayoutVideo) {',
         'if ([DYYYFullscreenCoordinator usesRecommendedLayoutForController:self]) return;',
         'needsFallback = NO;', 'else if ([DYYYFullscreenCoordinator hasCommentInWindow:self.viewIfLoaded.window]) { return;',
         'if (needsFallback && ![DYYYFullscreenCoordinator layoutFallbackInteraction:self]) return;',
         'DYYYRequestAIParseRefresh(self);', 'DYYYEnsureFloatSpeedButton(self);']
check(all(flow.count(x) == 1 for x in steps) and xm.count(layout_call) == 1 and
      [flow.index(x) for x in steps] == sorted(flow.index(x) for x in steps),
      '保留原生优先、同城排除、推荐早退、关注刷新和图文评论保护')
check('self.view.frame =' not in flow and 'homeFeedVideoLayoutApplied' not in flow and
      'isImageContentController:self' not in flow and 'BOOL needsFallback = YES;' in flow and
      'CGFloat occupied = [self bottomOccupiedHeightForView:view];' in fallback and
      'if (occupied <= 0.5) occupied = 49.0 + view.window.safeAreaInsets.bottom;' in fallback and
      fallback.count('view.frame = frame;') == 1 and '[self rememberInteractionGuide:controller];' in fallback,
      '窗口宽度由协调器判定；只有后备路径在无法取得真实占位时使用安全区')
check('DYYYHideVideoAIParseBar(self.view);' not in flow and 'DYYYHideVideoAIParseBar(live);' in xm,
      'AI 刷新仍在原布局分支结束后合并处理')

layout_hooks = re.findall(r'^%hook AWEFeedLayoutContainer\s*$(.*?)^%end\s*$', xm, re.M | re.S)
check(len(layout_hooks) == 1, '41.3 原生 Feed 布局模块仅有一个入口')
layout_inset = layout_hooks[0]
disabled = 'if (!DYYYGetBoolCached(@"DYYYEnableFullScreen")) return %orig;'
check(re.findall(r'^[-+]\s*\([^)]*\)\s*(\w+)', layout_inset, re.M) == ['tableViewBottomInsetForAllPlatform'] and
      disabled in layout_inset and layout_inset.index(disabled) < layout_inset.index('@selector(hostAbility)') and
      layout_inset.count('return 0.0;') == 1 and
      re.search(r'return %orig;\s*}\s*$', layout_inset) is not None,
      '模块预留只在全屏开启时才查来源，关闭及未匹配仍走原生')
inset_gate = re.search(
    r'if\s*\(\s*\[DYYYFullscreenCoordinator\s+isHomeFeedSource:source\s+includeNearby:YES\]\s*\)\s*return 0\.0;',
    layout_inset)
check(inset_gate is not None and
      '[DYYYFullscreenCoordinator isHomeFeedSource:source includeNearby:YES]' in layout_inset and
      not any(source in layout_inset for source in ('homepage_hot', 'homepage_follow', 'homepage_fresh')),
      '视口统一纳入 hot/follow/fresh，来源实现不重复分叉')
check('source = [(AWEFeedTableViewController *)host referString];' in layout_inset and
      'source.length == 0 && [self respondsToSelector:@selector(pageInfo)]' in layout_inset and
      'source = page.referString;' in layout_inset and
      layout_inset.index('host referString') < layout_inset.index('source.length == 0') < layout_inset.index('source = page.referString;') < inset_gate.start() and
      not any(x in layout_inset for x in ('tableView]', 'setFrame', 'setNeedsLayout', 'Constraint', 'layoutInteraction', 'layoutBottomBar')),
      '以绑定宿主为准，未绑定才用页面配置，不写列表/互动/底栏几何')
runner = (ROOT / 'Tests/Media/run_media_tests.sh').read_text()
detail_table = re.search(r'^%hook AWEAwemeDetailTableView\s*$(.*?)^%end\s*$', xm, re.M | re.S)
check(detail_table is not None and len(re.findall(r'^%hook AWEAwemeDetailTableView\s*$', xm, re.M)) == 1 and
      detail_table.group(1).count('- (void)setContentInset:(UIEdgeInsets)contentInset') == 1 and
      'contentInset.bottom = 0;' in detail_table.group(1) and
      detail_table.group(1).index('DYYYEnableFullScreen') < detail_table.group(1).index('%orig(contentInset);') and
      detail_table.group(1).count('- (void)setFrame:(CGRect)frame') == 1 and
      detail_table.group(1).count('- (void)layoutSubviews') == 1,
      '详情表唯一 setter 在全屏清掉残留 bottom inset，关闭时原样传递')
comment_bar = re.search(r'^%hook AWECommentInputBackgroundView\s*$(.*?)^%end\s*$', xm, re.M | re.S)
hide_helper = re.search(r'static void DYYYSetCommentInputSubviewsHidden\(.*?\n\}', xm, re.S)
comment_backdrop_match = re.search(r'static BOOL DYYYCommentInputMatchesDarkReserve\(.*?\n\}', xm, re.S)
reserve_sibling = re.search(r'static BOOL DYYYIsCommentInputDarkReserveSibling\(.*?\n\}', xm, re.S)
registry_helper = re.search(r'static void DYYYRegisterCommentInputBar\(.*?\n\}', xm, re.S)

# The bar remains registered during the existing hide/restore pass; its parent owns
# only a weak table, so this bookkeeping cannot keep reused comment views alive.
registry_weak = bool(re.search(r'NSHashTable(?:\s*<[^>]+>)?\s*\*?\s*\w+\s*=.*?weakObjectsHashTable', xm, re.S) or
                     ('NSHashTable' in xm and 'NSPointerFunctionsWeakMemory' in xm))
registry_associated = ('objc_setAssociatedObject' in xm and 'objc_getAssociatedObject' in xm and
                       bool(re.search(r'objc_(?:set|get)AssociatedObject\s*\(\s*(?:bar\.superview|candidate\.superview|parent\w*|\w*superview\w*|\w*owner\w*)', xm, re.I)))
registration_direct = hide_helper is not None and bool(re.search(r'addObject\s*:\s*bar\b', hide_helper.group(0)))
registration_calls = (re.findall(r'\b(DYYY\w+)\s*\([^)]*\bbar\b[^)]*\)', hide_helper.group(0))
                      if hide_helper else [])
registration_via_helper = any(re.search(r'\b' + re.escape(name) + r'\s*\([^)]*\)\s*\{.*?addObject\s*:\s*bar\b', xm, re.S)
                              for name in registration_calls)
check(comment_bar is not None and len(re.findall(r'^%hook AWECommentInputBackgroundView\s*$', xm, re.M)) == 1 and
      comment_bar.group(1).count('- (void)layoutSubviews') == 1 and
      'removeFromSuperview' not in comment_bar.group(1) and
      'DYYYSetCommentInputSubviewsHidden(self, DYYYGetBool(@"DYYYHideComment"));' in comment_bar.group(1) and
      'DYYYRegisterCommentInputBar(self);' in comment_bar.group(1) and
      comment_bar.group(1).index('DYYYRegisterCommentInputBar(self);') < comment_bar.group(1).index('%orig;') and
      'self.transform = newTransform;' in comment_bar.group(1) and
      registry_helper is not None and '[NSThread isMainThread]' in registry_helper.group(0) and
      'bar.superview' in registry_helper.group(0) and 'weakObjectsHashTable' in registry_helper.group(0) and
      'objc_setAssociatedObject(parent, &kDYYYCommentInputDarkReserveBarsKey, bars, OBJC_ASSOCIATION_RETAIN_NONATOMIC)' in registry_helper.group(0) and
      'if (![bars containsObject:bar]) [bars addObject:bar];' in registry_helper.group(0) and
      hide_helper is not None and 'DYYYRegisterCommentInputBar(bar);' in hide_helper.group(0) and
      'OBJC_ASSOCIATION_RETAIN_NONATOMIC' in hide_helper.group(0) and
      'NSMutableOrderedSet<UIView *> *targets' in hide_helper.group(0) and
      'for (UIView *sibling in bar.superview.subviews)' in hide_helper.group(0) and
      'DYYYCommentInputMatchesDarkReserve(sibling, bar, NO)' in hide_helper.group(0) and
      comment_backdrop_match is not None and 'candidate.superview != bar.superview' in comment_backdrop_match.group(0) and
      'fabs(candidateFrame.origin.y - barFrame.origin.y) > 0.5' in comment_backdrop_match.group(0) and
      'white < 0.25' in comment_backdrop_match.group(0) and
      'subview.hidden = [state[@"hidden"] boolValue];' in hide_helper.group(0),
      '隐藏底栏评论还接管41.3同尺寸深色兄弟背景并可恢复')

view_hook = re.search(r'^%hook UIView\s*$(.*?)^%end\s*$', xm, re.M | re.S)
preunhide_path = (re.search(r'if\s*\(\s*!hidden\s*&&\s*DYYYIsCommentInputDarkReserveSibling\(self\)\s*\)\s*\{\s*%orig\(YES\);\s*return;\s*\}',
                           view_hook.group(1)) if view_hook else None)
association_getters = re.findall(
    r'static\s+([^;{}]+?)\b(DYYY\w+)\s*\([^;{}]*\)\s*\{(.*?)\n\}', xm, re.S)
association_getter_names = [name for return_type, name, body in association_getters
                             if 'objc_getAssociatedObject' in body and
                             ('NSHashTable' in return_type or 'NSHashTable' in body)]
predicate_queries_association = (reserve_sibling is not None and
    ('objc_getAssociatedObject' in reserve_sibling.group(0) or
     any(re.search(r'\b' + re.escape(name) + r'\s*\(', reserve_sibling.group(0))
         for name in association_getter_names)))
predicate_loops_registry = (reserve_sibling is not None and
    bool(re.search(r'\bfor\s*\(\s*UIView\s*\*\s*bar\s+in\s+bars\s*\)', reserve_sibling.group(0))))
check(view_hook is not None and len(re.findall(r'^%hook UIView\s*$', xm, re.M)) == 1 and
      view_hook.group(1).count('- (void)setHidden:(BOOL)hidden') == 1 and
      preunhide_path is not None and
      view_hook.group(1).index('DYYYIsCommentInputDarkReserveSibling(self)') < view_hook.group(1).index('DYYYViewHideGate()') and
      '%orig(YES);' in preunhide_path.group(0),
      'UIView 仅有一个 setHidden hook，预解隐藏保护先于通用隐藏闸门')
check(reserve_sibling is not None and 'DYYYGetBoolCached(@"DYYYHideComment")' in reserve_sibling.group(0) and
      reserve_sibling.group(0).index('DYYYGetBoolCached(@"DYYYHideComment")') < reserve_sibling.group(0).index('[NSThread isMainThread]') and
      'isMainThread' in reserve_sibling.group(0) and
      re.search(r'!\s*candidate\b|\bcandidate\s*(?:==|!=)\s*nil|\bnil\s*(?:==|!=)\s*candidate\b', reserve_sibling.group(0)) and
      re.search(r'candidate\.class\s*!=\s*UIView\.class', reserve_sibling.group(0)),
      '热路径要求主线程、非空 UIView 候选及缓存 HideComment 开关')
check(registry_weak and registry_associated and
      (registration_direct or registration_via_helper),
      '父视图关联弱 NSHashTable，评论隐藏 helper 注册 bar')
check(predicate_queries_association and predicate_loops_registry and
      not re.search(r'\bfor\s*\([^)]*\bin\s*(?:candidate\.superview|parent|superview)\.subviews\s*\)', reserve_sibling.group(0)),
      '热路径只枚举父视图关联的注册栏，不扫描 parent.subviews')
check('DYYYCommentInputMatchesDarkReserve(candidate, bar, YES)' in reserve_sibling.group(0) and
      comment_backdrop_match is not None and 'allowPreUnhideState' in comment_backdrop_match.group(0) and
      re.search(r'candidate\.opaque|opaque', comment_backdrop_match.group(0)) and
      'candidate.superview != bar.superview' in comment_backdrop_match.group(0) and
      'fabs(candidateFrame.origin.y - barFrame.origin.y) > 0.5' in comment_backdrop_match.group(0) and
      'white < 0.25' in comment_backdrop_match.group(0),
      '预解隐藏仍复用同父、同框、opaque 且暗色的严格背景 matcher')
check('DYYYFullscreenGeometryTests.m' in runner and 'DYYYFullscreenGeometry.m' in runner and
      'check_fullscreen_frame_stability.py' in runner,
      '集成结构与原生 geometry 断言都加入现有 CI runner')
gradient_hooks = re.findall(r'^%hook AWEGradientView\s*$(.*?)^%end\s*$', xm, re.M | re.S)
check(len(gradient_hooks) == 1 and re.fullmatch(
    r'\s*- \(void\)layoutSubviews\s*\{\s*'
    r'if \(DYYYGetBool\(@"DYYYHideGradient"\)\)\s*\{\s*'
    r'UIView \*parent = self\.superview;\s*if \([^{}]+\)\s*\{\s*'
    r'self\.hidden = YES;\s*return;\s*\}\s*\}\s*%orig;\s*\}\s*',
    gradient_hooks[0], re.S) is not None and all(token in gradient_hooks[0] for token in (
        '@"暂停，按钮"', '@"播放，按钮"', '@"“切换视角，按钮"',
        '%c(AWEStoryProgressContainerView)')),
    '只对现有匹配遮罩提前返回，其他渐变及关闭态继续执行原生布局')
# 沿用已接入 runner 的结构脚本，不修改 CI runner；子测试关闭 pycache 写入。
subprocess.run([sys.executable, '-B', str(ROOT / 'Tests/Media/check_right_stack_reflow.py')], check=True)
print('Fullscreen frame structural checks passed; native and device tests remain separate.')
