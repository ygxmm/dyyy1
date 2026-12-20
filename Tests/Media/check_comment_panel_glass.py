#!/usr/bin/env python3
"""Static source contracts and portable height-policy tests for comment glass."""
from pathlib import Path
import os, re, subprocess, tempfile, unittest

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
                      'configCell:index:model:', 'selectedIndex', 'contentScrollView',
                      'objc_getAssociatedObject(list, &listStateKey)',
                      'cell.superview != s.list', '((UIView *)candidate).superview != s.root',
                      'CaptureSection(PrepareInner(inner), section)',
                      'ReadObject(section, @selector(tabContentViewController))'):
            self.assertIn(token, G)
        self.assertNotIn('ReadObjectIvar', G)
        self.assertNotIn('class_getInstanceVariable', G)
        self.assertNotIn('object_getIvar', G)
        self.assertNotIn('itemViewControllerAtIndex:', G)
        self.assertNotIn('selectedViewController', G)
        self.assertNotIn('Owner(', G)
        self.assertIn('selected == index', G)
        self.assertIn('"@32@0:8@16q24"', G)
        self.assertIn('"v40@0:8@16q24@32"', G)
        self.assertIn('"d24@0:8@16"', G)

    def test_callback_orig_and_registration_scope(self):
        item = G[G.index('static id SectionItemController'):G.index('static void SectionConfigCell')]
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
        self.assertIn('section != s.sectionController', section_height)
        self.assertIn('s.bodyCell.bounds.size.height', G)
        self.assertIn('s.bodyCell.superview != s.shell', G)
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
return 0;}'''
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp)/'policy')
            subprocess.run([os.environ.get('CC','cc'),'-std=c11','-x','c','-I',str(F),'-','-o',path,'-lm'],
                           input=code,text=True,check=True)
            subprocess.run([path],check=True)

if __name__=='__main__': unittest.main()
