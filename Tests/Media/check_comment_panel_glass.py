#!/usr/bin/env python3
"""Static source contracts and portable height-policy tests for comment glass."""
from pathlib import Path
import gc, os, re, subprocess, tempfile, unittest, weakref

R = Path(__file__).resolve().parents[2]
F = R / 'Sources/Features'
X = (R/'DYYY.xm').read_text()
M = (R/'Makefile').read_text()
G = (F/'DYYYCommentGlass.m').read_text()
H = (F/'DYYYCommentGlass.h').read_text()
META = (F/'DYYYCommentMetadataGlass.m').read_text()
MX = (F/'DYYYCommentMetadataGlass.h').read_text()
C = (F/'DYYYFullscreenCoordinator.m').read_text()

def hook(name):
    blocks = re.findall(r'(?ms)^%hook '+name+r'\s*$(.*?)^%end\s*$', X)
    assert len(blocks) == 1, name
    return blocks[0]

class Panel(unittest.TestCase):
    def test_precise_lifecycle_and_no_tree_scans(self):
        self.assertNotIn('%hook AWEBaseListViewController', X)
        self.assertNotIn('DYYYCommentGlassLayout(self)', X)
        self.assertIn('Install(innerClass, "comment.glass.inner.layout", "viewDidLayoutSubviews"', G)
        self.assertIn('DYYYCommentGlassInstall();', X)
        for forbidden in ('nextResponder', 'visibleCells', 'childViewControllers',
                          'isDescendantOfView:', 'FindBodyView', 'subviews',
                          'valueForKey:', 'clearBackgroundRecursively'):
            self.assertNotIn(forbidden, G)
        self.assertNotIn('contentView.subviews', META)
        self.assertNotIn('DYYYCommentGlass', hook('UIView'))
        outer = hook('AWECommentContainerViewController')
        layout = outer[outer.index('- (void)viewDidLayoutSubviews'):]
        self.assertNotIn('DYYYCommentGlassRefresh(self)', layout)
        self.assertIn('DYYYCommentGlassRefresh(self)', outer[:outer.index('- (void)viewDidDisappear:')])

    def test_direct_bindings_and_runtime_guards(self):
        for token in ('itemViewControllerForTabContentViewController:atIndex:',
                      'setupCollectionView:', 'customLayoutCollectionView:',
                      'sectionControllerForSection:', 'selectedIndex', 'contentScrollView',
                      'objc_getAssociatedObject(list, &listStateKey)',
                      'cell.superview != s.list', '((UIView *)candidate).superview != s.root',
                      'CaptureSection(PrepareInner(inner), section)',
                      'ReadObject(section, @selector(tabContentViewController))'):
            self.assertIn(token, G)
        self.assertNotIn('ReadObjectIvar', G)
        self.assertNotIn('class_getInstanceVariable', G)
        # 除空态标签外，只允许精确持有者的原生放大、缩小按钮。
        self.assertCountEqual(re.findall(r'object_getIvar\(([^)]+)\)', G),
                              ['cell, emptyLabelIvar', 'holder, holderMagnifyIvar', 'holder, holderShrinkIvar',
                               'buttons, holderMagnifyIvar', 'buttons, holderShrinkIvar'])
        self.assertIn('object_getIvar(cell, emptyLabelIvar)', _body('static UILabel *EmptyLabelForCell'))
        self.assertNotIn('itemViewControllerAtIndex:', G)
        self.assertNotIn('selectedViewController', G)
        self.assertNotIn('Owner(', G)
        self.assertIn('selected == index', G)
        self.assertIn('"@32@0:8@16q24"', G)
        self.assertIn('"@24@0:8q16"', G)
        self.assertIn('"d24@0:8@16"', G)

    def test_callback_orig_and_registration_scope(self):
        item = G[G.index('static id SectionItemController'):G.index('static double SectionHeight')]
        self.assertEqual(item.count('origSectionItemController)('), 1)
        self.assertIn('selected == index', item)
        self.assertIn('pendingListCollection', item)
        self.assertIn('objc_setAssociatedObject(result, &listControllerStateKey, s', item)
        setup = G[G.index('static void ListSetupCollection'):G.index('static void CellLayout')]
        self.assertEqual(setup.count('origListSetup)('), 1)
        self.assertEqual(setup.count('origListCustomLayout)('), 1)
        for name, original in (('InnerLayout', 'origInnerLayout'), ('InnerCustomLayoutCollection', 'origInnerCustom'),
                               ('CellLayout', 'origCellLayout'),
                               ('CellReuse', 'origCellReuse'), ('PanelButtonLayout', 'origButtonLayout')):
            body = G[G.index('static void '+name):]
            body = body[:body.index('\n}')+2]
            self.assertEqual(body.count(original+')('), 1, name)
        custom = G[G.index('static void InnerCustomLayoutCollection'):G.index('static void InnerSectionCreated')]
        self.assertEqual(custom.count('origInnerCustom)('), 1)
        self.assertLess(custom.index('origInnerCustom)('), custom.index('CaptureShell(PrepareInner(inner), collection)'))
        self.assertIn('Install(innerClass, "comment.glass.inner.custom", "customLayoutCollectionView:"', G)
        self.assertIn('for (UICollectionViewCell *cell in s.cells.allObjects)', G)
        self.assertIn('only the plugin\'s own registration table', G)

    def test_metadata_hook_and_exact_color_scope(self):
        label = hook('AWECommentSwiftBizUI_CommentInteractionBaseLabel')
        setter = label[label.index('- (void)setText:'):label.index('- (void)setFrame:')]
        self.assertEqual(setter.count('%orig(text)'), 1)
        self.assertLess(setter.index('%orig(text)'), setter.index('DYYYCommentMetadataObserveLabel'))
        self.assertIn('DYYYCommentMetadataObserveLabel(UILabel *label)', META)
        self.assertIn('label.superview == cell.contentView', META)
        self.assertIn('cell.contentView != contentView', META)
        self.assertIn('DYYYCommentMetadataColorsEqual(label.backgroundColor, nativePanelColor', META)
        self.assertIn('entry.captured', META)
        self.assertNotIn('contentView.subviews', META)
        self.assertNotIn('attributedText', META)
        self.assertNotIn('label.frame', META)
        self.assertEqual(META.count('FOUNDATION_EXPORT'), 0)
        self.assertIn('DYYYCommentGlassPanelColorForCell', H)
        self.assertIn('DYYYCommentMetadataObserveLabel', MX)

    def test_panel_and_fullscreen_restore_without_player_geometry(self):
        for token in ('DYYYEnableCommentBlur', 'DYYYEnableFullScreen', 'safeAreaInsets.top',
                      'CommentPanelMagnifyButton', 'CommentPanelShrinkButton',
                      'DYYYCommentGlassSectionHeight', 'AWECommentFullScreenContainerViewController',
                      'DYYYCommentGlassOwnsExpansion'):
            self.assertIn(token, G+C)
        section_height = G[G.index('static double SectionHeight'):G.index('static void ListSetupCollection')]
        self.assertEqual(section_height.count('origSectionHeight)('), 1)
        self.assertIn('section != s.expansionSectionController', section_height)
        self.assertIn('s.bodyCell.bounds.size.height', G)
        self.assertIn('body.superview != s.shell', G)
        expand = G[G.index('static BOOL Expand'):G.index('void DYYYCommentGlassEnd')]
        self.assertNotIn('player.frame =', expand)
        self.assertNotIn('player.transform =', expand)
        self.assertIn('s.root.frame = frame', G)
        for forbidden in ('currentVideoFrameImage', 'getVideoScreenShot', 'snapshotView',
                          'renderInContext', 'drawViewHierarchy', 'pushViewController',
                          'setViewControllers:', 'dispatch_after', 'NSTimer', 'visibleCells'):
            self.assertNotIn(forbidden, G)
        self.assertIn('DYYYCommentGlassEnd(self);', hook('AWECommentContainerViewController'))
        self.assertIn('DYYYCommentGlassListLayout(collectionView)', hook('AWEListKitMagicCollectionView'))
        self.assertIn('inset.bottom = commentOffset;', hook('AWEListKitMagicCollectionView'))

    def test_inline_reflow_refreshes_bound_comment_list(self):
        self.assertIn('listHolderClass = NSClassFromString(@"AWECommentPanelListSwiftImpl.CommentViewHolder")', G)
        self.assertIn('listHolderClass && buttonReady', _body('void DYYYCommentGlassInstall'))
        flow = _body('static BOOL Reflow(')
        binding = _body('static BOOL ReflowListIsCurrent')
        self.assertIn('@selector(viewHolder)', binding)
        for token in ('@selector(view)', '@selector(updateLayout)',
                      '"v16@0:8"', 'ReadObject(holder, @selector(view)) == listRoot',
                      '[list.collectionViewLayout invalidateLayout]', '[listRoot layoutIfNeeded]'):
            self.assertIn(token, flow)
        for token in ('Attached(s)', 'SameMedia(s)', 's.listController == controller',
                      's.list == list', 'controller.viewIfLoaded == root', 'list.superview == root',
                      'root.window == s.window', 'list.window == s.window', 'OwnList(s, list)'):
            self.assertIn(token, binding)
        # 每个会产生回调的阶段都需要重新确认列表身份，不能靠总次数证明。
        stages = ['[s.root layoutIfNeeded]', '[s.shell layoutIfNeeded]', '[tabs layoutIfNeeded]',
                  '[s.expansionItemCell layoutIfNeeded]', '[listRoot layoutIfNeeded]',
                  'objc_msgSend)(holder, @selector(updateLayout))',
                  'objc_msgSend)(controller, @selector(customLayoutCollectionView:), list)',
                  '[list.collectionViewLayout invalidateLayout]', '[list layoutIfNeeded]']
        points = [flow.index(x) for x in stages] + [len(flow)]
        self.assertEqual(points, sorted(points))
        for start, end in zip(points, points[1:]):
            self.assertIn('ReflowListIsCurrent(s, controller, list, listRoot, holder)', flow[start:end])
        self.assertLess(flow.index('if (!ReflowListIsCurrent(s, controller, list, listRoot, holder)) return NO;'),
                        flow.index('s.root.frame = frame;'))
        self.assertLess(flow.index('[listRoot layoutIfNeeded]'), flow.index('@selector(updateLayout)'))
        self.assertNotIn('[s.list layoutIfNeeded]', flow)
        self.assertNotIn('isDescendantOfView:', flow)
        self.assertNotRegex(flow, r'\blist\.(?:frame|bounds|contentOffset)\s*=')
        expand = G[G.index('static BOOL Expand'):G.index('void DYYYCommentGlassEnd')]
        self.assertIn('!OwnList(s, s.list)', expand)
        self.assertIn('!CaptureExpansionBinding(s)', expand)
        self.assertIn('Collapse(s)', expand)

    def test_inline_reflow_uses_expansion_snapshot_on_rollback(self):
        own = _body('BOOL DYYYCommentGlassOwnsExpansion')
        binding = _body('static BOOL ExpansionBindingIsCurrent(DYYYPanelGlass *s) {')
        expand = _body('static BOOL Expand')
        collapse = _body('static BOOL Collapse')
        reflow = _body('static BOOL ReflowListIsCurrent')
        self.assertIn('ExpansionBindingIsCurrent(s)', own)
        for token in ('s.expansionWindow == s.window', 's.expansionShell == s.shell',
                      's.expansionList == s.list', 's.expansionListController == s.listController',
                      'SelectedListIsCurrent(s)', 's.expansionPageContext == s.pageContext', 'CommentPage(s.inner)',
                      'CommentPage(s.expansionListController)',
                      '@selector(currentPageContext)', 'currentInnerPage == s.expansionPageContext',
                      'currentListPage == s.expansionPageContext',
                      'currentOuterPage == s.expansionPageContext', 'SelectedListIsCurrent(s)'):
            self.assertIn(token, binding)
        class PageGate:
            def __init__(self):
                self.captured = self.plugin = self.inner = self.list = self.outer = 'A'
            def valid(self):
                return len({self.captured, self.plugin, self.inner, self.list, self.outer}) == 1
        gate = PageGate()
        self.assertTrue(gate.valid())
        gate.outer = 'B'
        self.assertFalse(gate.valid())
        self.assertIn('ExpansionBindingIsCurrent(s)', reflow)
        self.assertEqual(expand.count('CaptureExpansionBinding(s)'), 1)
        self.assertLess(expand.index('CaptureExpansionBinding(s)'), expand.index('Reflow(s, s.target, s.heightHolder)'))
        self.assertEqual(collapse.count('ClearExpansionBinding(s)'), 1)
        self.assertLess(collapse.index('Reflow(s, s.folded, returnedHolder)'), collapse.index('ClearExpansionBinding(s)'))

    def test_inline_reflow_preserves_player_and_exact_binding(self):
        flow = G[G.index('static BOOL Reflow('):G.index('static BOOL Collapse')]
        self.assertNotIn('s.player.frame', flow)
        self.assertNotIn('s.player.transform', flow)
        self.assertNotIn('s.root.superview.subviews', flow)
        self.assertIn('SameSectionBinding(s)', _body('static BOOL OwnList'))
        self.assertIn('CommentPanelMagnifyButton', G)
        self.assertIn('CommentPanelShrinkButton', G)

    def test_actual_gesture_does_not_swallow_failed_expansion(self):
        tap = _body('static BOOL HandlePanelTap')
        entry = _body('static void PanelTap')
        install = _body('void DYYYCommentGlassInstall')
        for key in ('CommentInteractionBaseViewTapGestureAction', 'CommentInteractionBaseViewTapGesture',
                    'ResolvePanelControls()', '"tapActionWithGes:", v24', '(IMP)PanelTap, &origTapAction'):
            self.assertIn(key, install)
        for gone in ('enterFullScreen', 'exitFullScreen', 'origEnter', 'origExit', 'origSectionConfigCell'):
            self.assertNotIn(gone, G)
        for key in ('NSThread.isMainThread', 'object_getClass(gesture) != tapGestureClass',
                    'gesture.delegate != action', 'UIGestureRecognizerStateRecognized', 'gesture.view',
                    'button.superview', '&rootStateKey', 'ForHolder(holder) != s', 's.busy',
                    'button != shrink', 'button != grow', 'if (Expand(s)) return YES;', 'Collapse(s)'):
            self.assertIn(key, tap)
        self.assertIn('if (HandlePanelTap(action, gesture)) return;', entry)
        self.assertEqual(entry.count('origTapAction)(action, cmd, gesture)'), 1)
        self.assertNotIn('origTapAction', tap)
        controls = _body('static BOOL ResolvePanelControls')
        for key in ('class_copyIvarList(holderClass', '"fullScreenBtn"', '"fullScreenLeaveBtn"',
                    'DYYYSwiftObjectIvarCompatible(holderClass, grow, UIButton.class)',
                    'DYYYSwiftObjectIvarCompatible(holderClass, shrink, UIButton.class)'):
            self.assertIn(key, controls)
        self.assertNotIn('CFBundleVersion', controls)
        self.assertNotIn('accessibilityIdentifier', _body('static void PanelButtonLayout'))

    def test_reopen_selection_is_a_transaction_not_a_persistent_resize_permission(self):
        capture = _body('static BOOL CaptureExpansionBinding')
        live = _body('static BOOL SelectedListIsCurrent')
        for key in ('@selector(itemView)', 'cell.contentView', 'body.contentView', '@selector(tabContentView)',
                    'indexPathForCell:cell', 'SectionForBody(s.shell, body)', 'SamePageBinding(s,',
                    's.expansionListRoot = root', 's.expansionItemCell = cell'):
            self.assertIn(key, capture)
        for key in ('sectionControllerForSection:', 'shell.dataSource', 'indexPathForCell:body',
                    '"@24@0:8q16"'):
            self.assertIn(key, _body('static id SectionForBody'))
        for key in ('s.expansionTabIndex', 'selectedIndex', 'currentIndex', 's.expansionListController',
                    'itemViewControllerDictionary', 'objectForKey:@(selected)', 'cell.superview == tabs',
                    'body.superview == s.expansionShell', 'cell.contentView', 'tab.viewIfLoaded'):
            self.assertIn(key, live)
        self.assertNotRegex(capture, r's\.(?:hasTabIndex|sectionController|tabController|tabIndex)\s*=(?!=)')
        self.assertIn('ExpansionBindingIsCurrent(s)', _body('static double SectionHeight'))
        self.assertIn('SelectedListIsCurrent(s)', _body('static BOOL ExpansionBindingIsCurrent(DYYYPanelGlass *s) {'))

    def test_preloaded_sibling_cannot_inherit_resize_or_displace_active_list(self):
        capture = _body('static void CaptureListCollection')
        for condition in ('owner.listController != controller', 'SameSectionBinding(owner)',
                          'owner.expansionListController != controller', 'owner.expansionList != list'):
            self.assertLess(capture.index(condition), capture.index('link.controller = controller;'))
        layout = _body('BOOL DYYYCommentGlassListLayout')
        self.assertLess(layout.index('if (s.expansionActive) return NO;'),
                        layout.index('return SameSectionBinding(s);'))

    def test_restore_requires_actual_rows_and_live_binding(self):
        live = _body('static BOOL SelectedListIsCurrent')
        self.assertIn('SectionForBody(s.expansionShell, body) != section', live)
        self.assertIn('path.item != selected', live)
        collapse = _body('static BOOL Collapse')
        self.assertIn('restored = Reflow(s, s.folded, returnedHolder)', collapse)
        self.assertIn('SameRect([s.list convertRect:s.list.bounds toView:s.root], s.foldedRows)', collapse)
        self.assertIn('return Collapse(s);', _body('static BOOL HandlePanelTap'))
        self.assertIn('return restored;', collapse)

    def test_bound_height_inputs_before_first_layout_and_before_restore(self):
        flow = _body('static BOOL Reflow(')
        expand = _body('static BOOL Expand(')
        collapse = _body('static BOOL Collapse(')
        begin = _body('static BOOL BeginListHeights(')
        end = _body('static id ReleaseListHeights(')
        for old in ('SyncItemHeight', 'ownsListHeight', 'DYYYGlassSyncHeight'):
            self.assertNotIn(old, G)
        self.assertNotRegex(G, r'\b(?:listRoot|list|cell|player|host)\.(?:frame|bounds|contentOffset|transform)\s*=(?!=)')
        self.assertIn('!InlineRowsMatch(s)', expand)
        self.assertIn('DYYYCommentGlassRowsFit(', _body('static BOOL InlineRowsMatch'))
        self.assertIn('SameRect(listRoot.frame, s.expansionListHost.bounds)', flow)
        self.assertLess(expand.index('BeginListHeights(s)'), expand.index('s.expanded = YES'))
        self.assertLess(expand.index('s.expanded = YES'), expand.index('Reflow(s, s.target, s.heightHolder)'))
        self.assertLess(collapse.index('ReleaseListHeights(s)'), collapse.index('s.expanded = NO'))
        self.assertLess(collapse.index('s.expanded = NO'), collapse.index('Reflow(s, s.folded, returnedHolder)'))
        for token in ('HeightInputsAvailable()', 'ReflowListIsCurrent(', 'DYYYCommentGlassPlanHeights(',
                      'isCommentVCFullScreen', 'isCommentPanelInputViewFullscreen', 's.activeList != list'):
            self.assertLess(begin.index(token), begin.index('ChangeListHeights('))
        for token in ('SameHeightPanel(s)', 's.expansionListController', 's.expansionListRoot',
                      'list.superview != root', 's.expansionPageContext', '@selector(viewHolder)) != holder',
                      '@selector(view)) != root', 'DYYYCommentGlassReturnHeights('):
            self.assertIn(token, end)
        self.assertNotIn('list.window != s.window', end)

    def test_height_metadata_must_agree_with_objc_layout(self):
        gate = _body('static BOOL HeightInputsAvailable(')
        for token in ('DYYYSwiftReflectedIvarOffset(listHolderClass, "viewHeight", "CoreGraphics.CGFloat", nil)',
                      'DYYYSwiftReflectedIvarOffset(listClass, "collectionViewHeight", "CoreGraphics.CGFloat", nil)'):
            self.assertIn(token, gate)
        self.assertNotIn('CFBundleVersion', gate)
        helper = (R/'Sources/Core/DYYYSwiftIvarType.h').read_text()
        for token in ('class_copyIvarList', 'ivar_getOffset', 'class_getInstanceSize', '_Alignof(CGFloat)',
                      'recursiveChildOffset', 'recursiveChildMetadata', 'info.isStrong', 'info.isVar',
                      'strcmp(info.name, key)', 'info.freeName(info.name)',
                      '!memcmp(actualType.data, expectedScalarType'):
            self.assertIn(token, helper)
        self.assertIn('"CoreGraphics.CGFloat"', gate)

    def test_search_copy_only_after_inline_acceptance(self):
        exp = _body('static BOOL Expand(')
        self.assertLess(exp.index('CaptureSearchCopy(s)'), exp.index('BeginListHeights(s)'))
        self.assertLess(exp.index('!InlineRowsMatch(s)'), exp.index('HideSearchCopy(s)'))
        self.assertLess(exp.index('s.ownsButtons = YES'), exp.index('HideSearchCopy(s)'))
        collapse = _body('static BOOL Collapse(')
        self.assertLess(collapse.index('ReleaseSearchCopy(s)'), collapse.index('ClearExpansionBinding(s)'))
        code = G[G.index('static char searchLeaseKey'):G.index('static BOOL Collapse(')]
        for token in ('discoverEntranceView', 'AWEAlphaTapGesture', 'hitTest:', 'copy.superview != base',
                      'copy == home', 'tap.view != copy', 'copy.hidden = YES', 'copy.hidden = NO',
                      'objc_getAssociatedObject(copy, &searchLeaseKey) != lease'):
            self.assertIn(token, code)
        self.assertNotRegex(code, r'(home|top)\.hidden\s*=|\.alpha\s*=|@"搜索"')

    def test_native_top_rebound_during_inline_expansion_is_restored(self):
        own = _body('BOOL DYYYCommentGlassOwnsExpansion')
        self.assertIn('SameRect(s.root.frame, s.target)', own)
        layout = _body('void DYYYCommentGlassLayout')
        self.assertIn('if (s.expanded && !MaintainExpansion(s)) {', layout)
        self.assertNotIn('Reflow(', layout)
        self.assertLess(layout.index('Collapse(s)'), layout.index('EnsurePanelEffect('))
        inner = _body('static void InnerLayout')
        self.assertLess(inner.index('origInnerLayout)(inner, cmd)'), inner.index('DYYYCommentGlassLayout(inner)'))
        guard = _body('static BOOL CanRestoreTop')
        for token in ('CanMoveInlinePanel(s)', 'OwnsExpandedButtons(s)', 'ReflowListIsCurrent(',
                      's.player.viewIfLoaded.window != s.window', 's.activeList != s.list',
                      'current.root == applied.root && current.rows == applied.rows',
                      's.expansionTabs.dragging', 's.expansionTabs.decelerating', '!InlineRowsMatch(s)'):
            self.assertIn(token, guard)
        self.assertNotRegex(guard, r's\.list\.(?:dragging|decelerating)')
        for token in ('SamePanel(s)', 's.hostBounds', 's.root.transform', 's.host.transform',
                      'isCommentVCFullScreen', 'isCommentPanelInputViewFullscreen', 'transitionCoordinator'):
            self.assertIn(token, _body('static BOOL CanMoveInlinePanel'))
        collapse = _body('static BOOL Collapse')
        self.assertIn('if (returnedHolder && (position == DYYYGlassPanelFrameTarget', collapse)
        self.assertIn('position == DYYYGlassPanelFrameFoldedTop', collapse)
        self.assertIn('s.magnify.hidden = NO; s.shrink.hidden = YES;', collapse)
        self.assertNotIn('listRoot.frame =', G)

    def test_reflow_guards_same_holder_through_collapse(self):
        release = _body('static id ReleaseListHeights(')
        self.assertLess(release.index('id holder = s.heightHolder;'), release.index('s.heightHolder = nil;'))
        self.assertLess(release.index('ChangeListHeights('), release.index('return owned ? holder : nil;'))
        collapse = _body('static BOOL Collapse(')
        self.assertIn('id returnedHolder = ReleaseListHeights(s);', collapse)
        self.assertIn('Reflow(s, s.folded, returnedHolder)', collapse)
        live = _body('static BOOL ReflowListIsCurrent(')
        self.assertNotIn('!s.expanded', live)
        self.assertIn('holder && ReadObject(controller, @selector(viewHolder)) == holder', live)
        flow = _body('static BOOL Reflow(')
        self.assertNotIn('id holder = ReadObject(', flow)
        self.assertIn('Reflow(s, s.target, s.heightHolder)', _body('static BOOL Expand('))

    def test_panel_only_recovery_does_not_require_old_list_ownership(self):
        collapse = _body('static BOOL Collapse(')
        self.assertIn('if (CanMoveInlinePanel(s)) {', collapse)
        self.assertIn('if (returnedHolder && (position == DYYYGlassPanelFrameTarget', collapse)
        self.assertIn('if (!restored && position == DYYYGlassPanelFrameTarget', collapse)
        fallback = collapse.split('if (!restored && position == DYYYGlassPanelFrameTarget', 1)[1].split('s.root.frame = s.folded;', 1)
        self.assertEqual(len(fallback), 2)
        self.assertIn('(returnedHolder || OwnsExpandedButtons(s))', fallback[0])
        self.assertIn('CanMoveInlinePanel(s)', fallback[0])
        self.assertIn('PanelPosition(s) == DYYYGlassPanelFrameTarget', fallback[0])
        self.assertNotIn('Reflow(', fallback[1])

    def test_execute_maintenance_branch(self):
        # Run the production decision and frame classifier, not a parallel Python model.
        # Use C fields for ObjC properties and stand-ins for the identity/window checks.
        maintain = _body('static BOOL MaintainExpansion(')
        self.assertNotIn('Reflow(', maintain)
        self.assertNotIn('BeginListHeights(', maintain)
        self.assertEqual(maintain.count('s.root.frame = s.target;'), 1)
        bodies = _body('static DYYYCommentGlassPanelFrameAction PanelPosition(') + '\n' + maintain
        bodies = bodies.replace('s.root.frame = s.target;', 'writeTop(s);').replace('s.', 's->')
        src = r'''#include <assert.h>
#include "DYYYCommentGlassPolicy.h"
#define YES 1
#define NO 0
typedef int BOOL;
typedef struct { struct {double x,y;} origin; struct {double width,height;} size; } CGRect;
typedef struct {
    struct {CGRect frame;} root; struct {CGRect bounds;} host;
    CGRect target, folded, hostBounds;
    int inner,outer,busy,valid,owns,checks,writes,after;
} DYYYPanelGlass;
#define SameRect(a,b) ((a).size.height == (b).size.height)
#define DYYYCommentGlassOwnsExpansion(i,o) (s->owns && s->root.frame.origin.y == s->target.origin.y)
static BOOL CanRestoreTop(DYYYPanelGlass *s) { assert(s->busy); s->checks++; return s->valid; }
static void writeTop(DYYYPanelGlass *s) {
    assert(s->busy && s->valid && s->checks==1); s->writes++;
    if(s->after!=1) s->root.frame=s->target;
    if(s->after==2) s->valid=0;
    if(s->after==3) s->owns=0;
}
''' + bodies + r'''
int main(void) {
    DYYYPanelGlass p={.valid=1,.owns=1,.target={{0,59},{393,793}},.folded={{0,272.64},{393,579.36}}};
    p.root.frame=p.target;
    for(int i=0;i<32;i++) assert(MaintainExpansion(&p));
    assert(!p.writes && !p.checks && !p.busy);
    p.root.frame.origin.y=p.folded.origin.y;
    assert(MaintainExpansion(&p)); assert(p.writes==1 && p.checks==2 && !p.busy);
    assert(MaintainExpansion(&p)); assert(p.writes==1 && p.checks==2);
    p.owns=0; assert(!MaintainExpansion(&p)); assert(p.writes==1);
    p.owns=1; p.root.frame.origin.y=180;
    assert(!MaintainExpansion(&p)); assert(p.writes==1 && p.checks==2);
    for(int i=0;i<=3;i++) {
        p.valid=i!=0; p.after=i; p.writes=p.checks=0; p.owns=1; p.root.frame.origin.y=p.folded.origin.y;
        assert(!MaintainExpansion(&p)); assert(!p.busy && p.writes==(i!=0));
    }
    return 0;
}'''
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d)/'rebound')
            subprocess.run([os.environ.get('CC','cc'),'-std=c11','-x','c','-I',str(F),'-','-o',path,'-lm'],
                           input=src,text=True,check=True)
            subprocess.run([path],check=True)

    def test_policy_and_build_registration(self):
        for unit in ('DYYYCommentGlass.m', 'DYYYCommentMetadataGlass.m',
                     'DYYYCommentReplyGlass.m'):
            self.assertEqual(M.count('Sources/Features/'+unit), 1)
        code = '''#include "DYYYCommentGlassPolicy.h"
#include <assert.h>
int main(void){
#define H DYYYCommentGlassSectionHeight
assert(H(539.36,539.36,753)==753);
assert(H(753,539.36,753)==753);
assert(H(88,539.36,753)==88);
assert(H(438,438,438)==438);
assert(H(438,438,420)==438);
assert(H(438,438,NAN)==438);
assert(H(438,INFINITY,760)==438);
assert(H(0,0,760)==0);
assert(H(533.3333,533.34,726)==726);
assert(H(645,645,785)==785);
assert(H(521,523,753)==521);
assert(isnan(H(NAN,500,600)));
#define Q DYYYCommentGlassPanelFrame
assert(Q(0,59,393,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameTarget);
assert(Q(0,272.64,393,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameFoldedTop);
assert(Q(0,272.64,393,579.36,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,272.64,392,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(1,272.64,393,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,280,393,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,NAN,393,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,272.64+1e-10,393,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameFoldedTop);
assert(Q(.333,272.64,393,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,272.64,393.333,793,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,272.64,393,792.667,0,272.64,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,272.64,393,793,0,272.307,0,59,393,793)==DYYYGlassPanelFrameReject);
assert(Q(0,272.64,393,793,0,272.64,0,INFINITY,393,793)==DYYYGlassPanelFrameReject);
#define F DYYYCommentGlassRowsFit
#define P DYYYCommentGlassPlanHeights
#define R DYYYCommentGlassReturnHeights
DYYYListHeightChange change;
DYYYListHeights native = {539.36,479.36};
assert(P(native,539.36,753,479.36,&change));
assert(!P(native,539.36,539.36,479.36,&change));
assert(!P(native,539.36,753,439.36,&change));
assert(!P(native,540.36,753,479.36,&change));
assert(!P(native,539.36,NAN,479.36,&change));
assert(!P(((DYYYListHeights){NAN,479.36}),539.36,753,479.36,&change));
assert(!P(((DYYYListHeights){539.36,INFINITY}),539.36,753,479.36,&change));
assert(!P(change.applied,539.36,753,479.36,&change));
// Repeated native holder/custom callbacks independently consume the two inputs.
for (int mask=0;mask<4;mask++) {
    double root=0, rows=0;
    for(int n=0;n<3;n++) {
        root=(mask&1)?change.applied.root:native.root;
        rows=(mask&2)?change.applied.rows:native.rows;
        int accept=fabs(root-753)<.5 && F(539.36,753,479.36,rows,60,793-40-rows);
        assert(accept==(mask==3));
    }
}
DYYYListHeights current = R(change, change.applied);
assert(current.root==native.root && current.rows==native.rows);
current=R(change,((DYYYListHeights){change.applied.root,411}));
assert(current.root==native.root && current.rows==411);
current=R(change,((DYYYListHeights){752.99,change.applied.rows}));
assert(current.root==752.99 && current.rows==native.rows);
assert(P(((DYYYListHeights){501,420}),501,701,420,&change));
assert(change.applied.root==701 && change.applied.rows==620);
assert(F(539.36,753,479.36,693,60,60));
assert(F(539.36,753,539.36,753,0,0));
assert(F(501,701,420,620,81,81));
assert(!F(539.36,753,479.36,479.36,60,273.64));
assert(!F(539.36,753,479.36,753,60,0));
assert(!F(539.36,753,479.36,693,60,0));
assert(!F(539.36,753,479.36,NAN,60,60));
assert(!F(539.36,753,479.36,693,60,INFINITY));
return 0;}'''
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp)/'policy')
            subprocess.run([os.environ.get('CC','cc'),'-std=c11','-x','c','-I',str(F),'-','-o',path,'-lm'],
                           input=code,text=True,check=True)
            subprocess.run([path],check=True)

def _body(name):
    """Extract one C function body by its exact leading token."""
    start = G.index(name)
    return G[start:G.index('\n}', start) + 2]


def _function_bodies():
    """Index source function bodies without naming newly introduced helpers."""
    pattern = re.compile(r'(?m)^(?:static\s+)?[A-Za-z_]\w*[ \t]*\*?[ \t]*([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{')
    for match in pattern.finditer(G):
        start = match.end() - 1
        depth = 0
        for end in range(start, len(G)):
            if G[end] == '{':
                depth += 1
            elif G[end] == '}':
                depth -= 1
                if depth == 0:
                    yield match.group(1), G[match.start():end + 1]
                    break


def _page_context_helpers():
    return [(name, body) for name, body in _function_bodies()
            if '@selector(pageContext)' in body and
            '@selector(currentPageContext)' in body and '==' in body]


def _uses_page_context(body):
    if '@selector(pageContext)' in body and '@selector(currentPageContext)' in body:
        return '==' in body
    return any(re.search(r'\b' + re.escape(name) + r'\s*\(', body)
               for name, _ in _page_context_helpers())


def _uses_section_guard(body):
    prefix = body[:body.index('return YES')] if 'return YES' in body else body
    if re.search(r'SameSectionBinding\(s\)|sectionController|selectedIndex|tabContentViewController|hasTabIndex', prefix):
        return True
    return any(re.search(r'\b' + re.escape(name) + r'\s*\(', prefix) and
               'sectionController' in helper and
               any(token in helper for token in ('selectedIndex', 'tabContentViewController', 'hasTabIndex'))
               for name, helper in _function_bodies())


PAGE_CONTEXT_CLASS = 'AWECommentSwiftImpl.CommentPageContext'


class PageContextRebind(unittest.TestCase):
    """Reopening the same work item: no section-item callback, only exact page context."""

    def test_page_context_is_exact_class_weak_identity(self):
        self.assertEqual(G.count('@"%s"' % PAGE_CONTEXT_CLASS), 1,
                         '页面上下文类型必须唯一且精确，不接受父类或通配匹配')
        assign = re.search(r'(\w+) = NSClassFromString\(@"%s"\)' % re.escape(PAGE_CONTEXT_CLASS), G)
        class_token = assign.group(1) if assign else 'NSClassFromString(@"%s")' % PAGE_CONTEXT_CLASS
        self.assertTrue('isKindOfClass:%s' % class_token in G,
                        '使用上下文前必须先按 CommentPageContext 精确判型')
        self.assertTrue(any('@selector(pageContext)' in body for _, body in _function_bodies()),
                        'viewHolder.pageContext 必须由精确 helper 读取')
        self.assertIn('@selector(currentPageContext)', G)
        self.assertIn('CommentPage(s.inner)', G)
        self.assertTrue(re.findall(r'@property\(nonatomic,\s*weak\)\s+[^;]*[Pp]age[Cc]ontext[^;]*;', G),
                        '页面上下文必须是 weak 绑定，页面重建后不得持有旧上下文')

    def test_holder_root_is_checked_against_view_loaded(self):
        holder = _body('static DYYYPanelGlass *ForHolder')
        self.assertIn('@selector(view)', holder)
        self.assertEqual(holder.count('s.root == root'), 1)
        self.assertEqual(holder.count('s.inner.viewIfLoaded == root'), 1)
        for forbidden in ('subviews', 'visibleCells', 'childViewControllers', 'nextResponder'):
            self.assertNotIn(forbidden, holder)

    def test_own_list_accepts_only_exact_context_and_keeps_hard_guards(self):
        own = _body('static BOOL OwnList')
        self.assertIn('list.window != s.window', own)
        self.assertIn('Attached(s)', own)

        self.assertNotIn('!s.sectionController', own,
                         '精确 page context 可绑定没有 section callback 的重开列表')
        self.assertIn('SamePageBinding(s, s.listController, list)', own)
        self.assertIn('CommentPage(controller)', G)
        self.assertIn('@selector(currentPageContext)', G)
        for forbidden in ('subviews', 'visibleCells', 'isDescendantOfView:', 'valueForKey:'):
            self.assertNotIn(forbidden, own)

    def test_expand_keeps_same_section_binding_plus_own_list(self):
        expand = _body('static BOOL Expand')
        self.assertIn('!CaptureExpansionBinding(s)', expand)
        self.assertIn('!DYYYCommentGlassOwnsExpansion(s.inner, s.outer)', expand)
        self.assertIn('SelectedListIsCurrent(s)', _body('static BOOL CaptureExpansionBinding'))
        self.assertIn('SameSectionBinding(s)', _body('static BOOL SelectedListIsCurrent'))
        self.assertGreaterEqual(expand.count('!OwnList(s, s.list)'), 2)
        self.assertNotIn('@selector(currentPageContext)', expand)
        same = _body('static BOOL SameSectionBinding')
        for token in ('&sectionStateKey) != s', 'selected == s.tabIndex', '@selector(tabContentViewController)'):
            self.assertIn(token, same)
        self.assertNotRegex(same, r'ontext')

    def test_list_layout_return_stays_section_only_geometry(self):
        layout = _body('BOOL DYYYCommentGlassListLayout')
        self.assertIn('if (!active)', layout)
        self.assertLess(layout.index('ReconcileList(s, list)'), layout.index('return SameSectionBinding(s)'))
        self.assertIn('ReleaseListPlates(s)', layout)
        self.assertTrue(_uses_section_guard(layout),
                        'return YES only after section guard; page context grants color ownership only')

    def test_capture_list_keeps_candidate_for_both_orders(self):
        capture = _body('static void CaptureListCollection')
        self.assertIn('s.list = list;', capture)
        self.assertIn('objc_setAssociatedObject(list, &listStateKey, s', capture)
        self.assertIn('DYYYCommentReplyGlassSetList(list, active)', capture)
        self.assertIn('OwnList(s, list)', capture)
        self.assertIn('DYYYPanelGlass *previous = objc_getAssociatedObject(list, &listStateKey)', capture)
        self.assertIn('if (OwnList(previous, list)) return;', capture)
        self.assertIn('DetachList(previous);', capture)
        self.assertIn('link.list.window && !link.list.hidden', capture)
        self.assertIn('(link.controller != controller || link.list != list)', capture)
        self.assertLess(capture.index('link.list.window && !link.list.hidden) return;'),
                        capture.index('if (!s) s = link.panel;'))
        self.assertLess(capture.index('if (link.panel && link.controller && link.list &&'),
                        capture.index('if (s.list && s.list != list)'))
        self.assertIn('objc_getAssociatedObject(s.listController, &listControllerStateKey) == s', capture)
        self.assertIn('s.listController != controller', capture)
        self.assertIn('objc_setAssociatedObject(s.listController, &listControllerStateKey, nil', capture)
        self.assertNotIn('s.list = nil', capture)
        self.assertIn('BindPanelPage(s)', _body('void DYYYCommentGlassLayout'))
        self.assertIn('link.controller && link.list', _body('static void BindPanelPage'))
        self.assertIn('SamePageBinding(s, s.listController, list)', _body('static BOOL OwnList'))
        for body in (capture, _body('void DYYYCommentGlassLayout'), _body('static void BindPanelPage')):
            for forbidden in ('subviews', 'visibleCells', 'childViewControllers', 'nextResponder',
                              'valueForKey:', 'isDescendantOfView:'):
                self.assertNotIn(forbidden, body)

    def test_plate_restore_requires_exact_plugin_clear_value(self):
        helper = _body('static BOOL DYYYOwnsClearColor')
        restore = _body('static void ReturnPlate')
        self.assertIn('CGColorEqualToColor', helper)
        self.assertIn('DYYYOwnsClearColor(view.backgroundColor)', restore)
        self.assertNotIn('Clear(view.backgroundColor)', restore)

    def test_same_controller_reopen_does_not_discard_its_collection(self):
        self.assertIn('DYYYCommentPageLink', G)
        self.assertIn('static void BindPanelPage', G)
        self.assertIn('if (link.panel == s) link.panel = nil', _body('void DYYYCommentGlassEnd'))
        self.assertIn('page = CommentPage(s.inner)', _body('static void BindPanelPage'))
        self.assertIn('ReadObject(s.outer, @selector(currentPageContext)) != page', _body('static void BindPanelPage'))
        self.assertEqual(G.count('DYYYInstallRuntimeHook('), 1)

    def test_rebind_adds_no_hook_and_no_new_scan(self):
        keys = re.findall(r'"(comment\.glass\.[a-z.]+)"', G)
        empty = {'comment.glass.empty.layout', 'comment.glass.empty.reuse'}
        self.assertEqual({k for k in keys if '.empty.' in k}, empty)
        self.assertEqual(len(set(keys) - empty), 14)
        self.assertIn('comment.glass.tap', keys)
        self.assertTrue({'comment.glass.enter', 'comment.glass.exit', 'comment.glass.section.cell'}.isdisjoint(keys))
        self.assertEqual(len(set(keys)), len(keys))
        self.assertIn('comment.glass.inner.layout', keys)
        self.assertIn('comment.glass.list.setup', keys)
        self.assertIn('DYYYCommentGlassListLayout(collectionView)', hook('AWEListKitMagicCollectionView'))
        self.assertEqual(X.count('%hook AWEListKitMagicCollectionView'), 1)
        self.assertEqual(X.count('%hook AWECommentContainerViewController'), 1)
        self.assertNotIn('%hook AWECommentPanelContainerSwiftImpl.CommentContainerInnerViewHolder', X)
        self.assertEqual(G.count('DYYYInstallRuntimeHook('), 1)


class EmptyCellGlass(unittest.TestCase):
    """空态标签是单元直接子视图，并非普通评论正文。"""
    def test_empty_label_is_the_only_cell_field_exception(self):
        self.assertEqual(G.count('"$__lazy_storage_$_emptyLabel"'), 1)
        install = _body('static void InstallEmptyCell')
        for text in ('@"AWECommentPanelListSwiftImpl.EmptyCell"', 'class_copyIvarList(cls,',
                     'DYYYSwiftObjectIvarCompatible(cls, label, UILabel.class)',
                     '"comment.glass.empty.reuse", "prepareForReuse"',
                     '"comment.glass.empty.layout", "layoutSubviews"'):
            self.assertIn(text, install)
        self.assertNotIn('CFBundleVersion', install)
        self.assertIn('InstallEmptyCell(v16);', _body('void DYYYCommentGlassInstall'))
        self.assertNotIn('emptyReady', _body('void DYYYCommentGlassInstall'))
        label = _body('static UILabel *EmptyLabelForCell')
        for text in ('object_getClass(cell) != emptyCellClass', 'object_getClass(candidate) == UILabel.class',
                     '((UIView *)candidate).superview == cell'):
            self.assertIn(text, label)
        for forbidden in ('平等表达', '友善交流', 'emptyImageView', 'label.text', 'label.frame', 'label.hidden', 'label.alpha', 'label.textColor'):
            self.assertNotIn(forbidden, G)

    def test_empty_layout_after_orig_and_reuse_before_orig(self):
        self.assertEqual(G.count('origEmptyCellLayout)(cell, cmd)'), 1)
        self.assertEqual(G.count('origEmptyCellReuse)(cell, cmd)'), 1)
        layout = _body('static void EmptyCellLayout')
        reuse = _body('static void EmptyCellReuse')
        self.assertLess(layout.index('origEmptyCellLayout)'), layout.index('ObserveCellLayout(cell)'))
        self.assertLess(reuse.index('ForgetCell(cell)'), reuse.index('origEmptyCellReuse)'))
        observe = _body('static void ObserveCellLayout')
        self.assertLess(observe.index('RegisteredCells(list, YES)'), observe.index('ApplyCell(s, cell)'))
        self.assertIn('ApplyCell(s, cell)', _body('static void ReconcileList'))
        for f in (layout, reuse):
            self.assertIn('emptyReady && NSThread.isMainThread', f)
        self.assertIn('ReleaseOwnedCell(s, cell)', _body('static void ForgetCell'))

    def test_only_panel_background_of_active_empty_label(self):
        self.assertIn('static void ApplyEmptyCell(', G)
        apply = dict(_function_bodies())['ApplyCell']
        guard = apply[:apply.index('ApplyEmptyCell(s, cell)')]
        for text in ('OwnList(s, s.list)', 'cell.window != s.window', 'cell.superview != s.list', 'DYYYEnableCommentBlur'):
            self.assertIn(text, guard)
        self.assertNotIn('ClearCellPlate', guard)
        empty = dict(_function_bodies())['ApplyEmptyCell']
        for text in ('EmptyLabelForCell(cell)', 's.activeList', 's.effect.superview', 'PanelColor(s)',
                     'CGColorGetAlpha', 'CGColorEqualToColor', 'TrackCell(s, cell)', 'ClearCellPlate(s, label)'):
            self.assertIn(text, empty)
        for text in ('cell.contentView', 'ClearCellPlate(s, cell)', 'label.opaque', 'label.layer.opaque', 'DYYYEnableFullScreen'):
            self.assertNotIn(text, empty)
        release = _body('static void ReleaseEmptyCellLabel')
        self.assertLess(release.index('EmptyLabelForCell(cell)'), release.index('ReturnCellPlate(s, label)'))
        for name in ('ReleaseOwnedCell', 'SuspendCells'):
            self.assertIn('ReleaseEmptyCellLabel(s, cell)', dict(_function_bodies())[name])

    def test_unencoded_empty_label_field_requires_swift_reflection(self):
        install = _body('static void InstallEmptyCell')
        helper = (R/'Sources/Core/DYYYSwiftIvarType.h').read_text()
        self.assertIn('DYYYSwiftObjectIvarCompatible(cls, label, UILabel.class)', install)
        self.assertIn('DYYYSwiftReflectedIvarOffset(cls, key, NULL, expectedClass)', helper)
        self.assertIn('DYYYSwiftTypeNameMatchesObjectClass(actualType, expectedObjectClass)', helper)
        self.assertIn('identityMatches = type && info.isStrong && info.isVar', helper)
        legacyBuild = '416' + '027'
        self.assertNotIn(legacyBuild, install + helper)


class _Obj:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name


class PanelBindingModel:
    """Portable model: one comment list bound weakly under one exact page context."""

    def __init__(self):
        self._context = self._list = self._controller = None
        self._section = self._tab = None
        self.index = None
        self.selected = 0
        self.pending = None

    def bind_context(self, context, page_class):
        if context is None or not isinstance(context, page_class):
            return False
        previous = self._context() if self._context else None
        self._context = weakref.ref(context)
        if previous is not None and previous is not context:
            self._section = self._tab = None
            self.index = None
            self._list = self._controller = None
            self.pending = None
        return True

    def bind_section(self, section, tab, index, selected):
        self._section = weakref.ref(section)
        self._tab = weakref.ref(tab)
        self.index = index
        self.selected = selected

    def bind_list(self, controller, collection):
        if self._controller is not None and self._controller() is not controller:
            self._list = None
        self.pending = (weakref.ref(controller), weakref.ref(collection))
        if self._context is not None and self._context() is not None:
            self._list = weakref.ref(collection)
            self._controller = weakref.ref(controller)
        return self.bound_list()

    def adopt_pending(self):
        if self.pending is not None and self._context is not None and self._context() is not None:
            controller, collection = self.pending
            if controller() is not None and collection() is not None:
                self._controller = controller
                self._list = collection
        return self.bound_list()

    def bound_list(self):
        return self._list() if self._list is not None else None

    def section_bound(self):
        return (self._section is not None and self._section() is not None and
                self._tab is not None and self._tab() is not None and
                self.index is not None and self.index == self.selected)

    def context_bound(self):
        return self._context is not None and self._context() is not None

    def owns_list(self, collection):
        return self.bound_list() is collection and self.context_bound()

    def expand_allowed(self, collection):
        return self.owns_list(collection) and self.section_bound()


class ReopenBindingModelTests(unittest.TestCase):
    """Focused ordering scenarios; UIKit execution is not simulated."""

    def setUp(self):
        self.page_class = type('CommentPageContext', (), {})
        self.context = self.page_class()
        self.list_a = _Obj('list-a')
        self.controller_a = _Obj('controller-a')
        self.model = PanelBindingModel()

    def test_list_callback_before_context_is_adopted_on_layout(self):
        self.assertIsNone(self.model.bind_list(self.controller_a, self.list_a))
        self.model.bind_context(self.context, self.page_class)
        self.assertIs(self.model.adopt_pending(), self.list_a)
        self.assertTrue(self.model.owns_list(self.list_a))
        self.assertFalse(self.model.expand_allowed(self.list_a))

    def test_context_before_list_binds_immediately(self):
        self.model.bind_context(self.context, self.page_class)
        self.assertIs(self.model.bind_list(self.controller_a, self.list_a), self.list_a)
        self.assertTrue(self.model.owns_list(self.list_a))
        self.assertFalse(self.model.expand_allowed(self.list_a))

    def test_both_orders_converge_on_one_weak_pair(self):
        early = PanelBindingModel()
        late = PanelBindingModel()
        early.bind_list(self.controller_a, self.list_a)
        early.bind_context(self.context, self.page_class)
        late.bind_context(self.context, self.page_class)
        late.bind_list(self.controller_a, self.list_a)
        self.assertIs(early.adopt_pending(), late.adopt_pending())
        self.assertIs(early.bound_list(), late.bound_list())
        self.assertTrue(early.owns_list(self.list_a) and late.owns_list(self.list_a))

    def test_repeat_same_controller_keeps_existing_list(self):
        self.model.bind_context(self.context, self.page_class)
        self.model.bind_list(self.controller_a, self.list_a)
        self.model.bind_list(self.controller_a, self.list_a)
        self.assertIs(self.model.bound_list(), self.list_a)
        self.assertTrue(self.model.owns_list(self.list_a))

    def test_binding_holds_list_weakly(self):
        self.model.bind_context(self.context, self.page_class)
        self.model.bind_list(self.controller_a, self.list_a)
        released = weakref.ref(self.list_a)
        del self.list_a
        gc.collect()
        self.assertIsNone(released())
        self.assertIsNone(self.model.bound_list())

    def test_other_context_drops_previous_list_before_rebind(self):
        self.model.bind_context(self.context, self.page_class)
        self.model.bind_list(self.controller_a, self.list_a)
        self.model.bind_context(self.page_class(), self.page_class)
        self.assertIsNone(self.model.bound_list())
        self.assertFalse(self.model.owns_list(self.list_a))

    def test_expand_still_needs_section_even_with_exact_context(self):
        section, tab = _Obj('section'), _Obj('tab')
        self.model.bind_context(self.context, self.page_class)
        self.model.bind_list(self.controller_a, self.list_a)
        self.assertFalse(self.model.expand_allowed(self.list_a))
        self.model.bind_section(section, tab, 0, 0)
        self.assertTrue(self.model.owns_list(self.list_a))
        self.assertTrue(self.model.expand_allowed(self.list_a))


if __name__=='__main__': unittest.main()
