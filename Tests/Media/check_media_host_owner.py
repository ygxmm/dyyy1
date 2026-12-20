#!/usr/bin/env python3
"""局部合同：详情视频承载只在可靠父/窗口绑定下提交可撤销几何。"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
HEADER = (ROOT / 'Sources/Features/DYYYFullscreenCoordinator.h').read_text()
SOURCE = (ROOT / 'Sources/Features/DYYYFullscreenCoordinator.m').read_text()
XM = (ROOT / 'DYYY.xm').read_text()

def check(ok, label):
    print(('PASS' if ok else 'FAIL') + ' media host owner: ' + label)
    if not ok:
        raise SystemExit(1)

def method(text, signature):
    start = text.find(signature)
    if start < 0:
        return ''
    end = re.search(r'\n\+ \(', text[start + 1:])
    return text[start:] if not end else text[start:start + 1 + end.start()]

api = method(SOURCE, '+ (void)layoutDetailVideoContainer:')
layout = method(SOURCE, '+ (void)layoutPlayerContainer:')
apply = method(SOURCE, '+ (void)applyMediaHost:')
check('+ (void)layoutDetailVideoContainer:(UIViewController *)controller;' in HEADER and
      'isDetailVideoContainerController:controller' in api and
      'layoutPlayerContainer:controller' in api,
      '公开详情入口限制在真实详情视频控制器')
check('controller.viewIfLoaded' in SOURCE and 'controller.view;' not in SOURCE and
      'layoutPlayerContainer:controller' in api,
      '入口不触发懒加载并复用唯一宿主布局路径')
check('CGRect target = parent.bounds;' in layout and
      'applyMediaHost:host controller:controller' in layout and 'target:target' in layout,
      '既有入口及 contentView 共用父 bounds 提交核心')
check('isDetailVideoContainerController:controller' in layout and
      'controller.viewIfLoaded' in layout and 'controller.view;' not in layout,
      '无 contentView 的详情页仅处理已加载根视图')
check(all(name in apply for name in ('mediaHostParent', 'mediaHostController', 'mediaHostWindow',
      'mediaHostParentBounds', 'yieldedMediaHostParent', 'yieldedMediaHostController',
      'yieldedMediaHostWindow', 'yieldedMediaHostFrame')),
      '写入归属记录实际父视图窗口控制器和尺寸')
check('host.transform' in apply and 'parent.transform' in apply and
      'CGRectIsInfinite(target)' in apply and 'isfinite(target.size.width)' in apply and
      'windowSize.width' in apply and 'windowSize.height' in apply,
      '非恒等变换及异常父尺寸拒绝接管')
check('CGRectEqualToRect(current, state.fullscreenHostFrame)' in apply and
      'host.frame = restore' in apply and 'state.yieldedMediaHostFrame = frame' in SOURCE and
      'yieldedMediaHostFrame' in apply,
      '仅精确自有 frame 同物理绑定可恢复，原生新写让权')
check('DYYYEnableCommentBlur' not in apply and 'hasComment' not in apply and
      'targetForPlayer:' in SOURCE and 'playerHasComment:' in SOURCE,
      '评论避让仍只走原播放器内部路径')
check('heightForDetailRow:' not in HEADER + SOURCE and
      'reconcileDetailPaging:' not in HEADER + SOURCE,
      '删除无调用的详情分页接口')
legacy_video_write = re.search(
    r'if \(\[cn containsString:@"Merge"\]\s*\|\|\s*\[cn containsString:@"PlayVideoViewController"\]\).*?'
    r'cv\.frame = CGRectMake\(0, 0, w, h\);.*?cv\.clipsToBounds = NO;',
    XM, re.S)
check(legacy_video_write is None and XM.count('layoutDetailVideoContainer:child') == 1,
      '旧版详情直接按屏幕高改视频子视图的第二写者已移除')
keeps = method(SOURCE, '+ (BOOL)keepsMediaHostFullscreen:')
check(keeps.index('!state.mediaHost') < keeps.index('view.superview') and
      'isDescendantOfView:view' in layout and '!enabled && !state.mediaHost' in apply,
      '未接管视图不额外读取父链，换绑的 content 与关态不新建记录')
for key in ('boundsForMediaHost:', 'centerForMediaHost:', 'frameForInteractionView:'):
    setter = method(SOURCE, {'boundsForMediaHost:': '+ (CGRect)', 'centerForMediaHost:': '+ (CGPoint)',
                             'frameForInteractionView:': '+ (CGRect)'}[key] + key)
    check('keepsMediaHostFullscreen' in setter and 'yieldMediaHost:' not in setter and
          'state.nativeHostFrame =' in setter and 'state.fullscreenHostFrame' in setter,
          '原生 ' + key + ' 仅为布局提案，存最新原生基线，不取消已生效全屏')
appeared = method(SOURCE, '+ (void)detailPageDidAppear:')
page = re.search(r'^%hook AWEAwemeDetailTableViewController\s*$(.*?)^%end\s*$', XM, re.M | re.S)
check('+ (void)detailPageDidAppear:(UIViewController *)controller;' in HEADER and appeared and page and
      re.search(r'- \(void\)viewDidAppear:\(BOOL\)animated\s*\{\s*%orig;\s*'
                r'\[DYYYFullscreenCoordinator detailPageDidAppear:self\];\s*\}', page.group(1)) and
      XM.count('detailPageDidAppear:self') == 1,
      '详情首开只在已有页面出现回调的原生实现之后交接一次')
check(all(term in appeared for term in ('isMainThread', 'DYYYEnableFullScreen', 'usesDetailLayoutForController:',
      'currentCell', 'viewController', 'childViewControllers', 'viewIfLoaded', 'hasCommentInWindow:',
      'interactionController', 'isCommentVCShowing', 'isCommentListShowing', 'layoutDetailVideoContainer:child')),
      '只接受同窗当前作品的直接视频子控制器，排除关态和评论')
check('child.viewIfLoaded.window != window' in appeared and
      'containsString:@"Merge"' in appeared and
      'containsString:@"PlayVideoViewController"' in appeared and
      appeared.count('[self layoutDetailVideoContainer:child]') == 1,
      '显示完成后复用现有详情容器入口，不改播放器自身 frame')
check(not any(term in appeared for term in ('UIScreen', '792', '852', '60.0', 'dispatch_',
      'subviews', 'layoutIfNeeded', 'setNeedsLayout', 'TTPlayerView', 'applyMediaHost:',
      'setFrame:', '.frame =', '.bounds =', '.center =', 'clipsToBounds =')),
      '出现回调不写尺寸、不重排分页、不扫视图树')
print('media host owner checks: 18 passed')
