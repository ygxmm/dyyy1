#pragma once
#import <UIKit/UIKit.h>

FOUNDATION_EXPORT void DYYYCommentGlassInstall(void);
FOUNDATION_EXPORT void DYYYCommentGlassLayout(UIViewController *inner);
FOUNDATION_EXPORT void DYYYCommentGlassRefresh(UIViewController *outer);
FOUNDATION_EXPORT void DYYYCommentGlassEnd(UIViewController *outer);
FOUNDATION_EXPORT BOOL DYYYCommentGlassListLayout(UICollectionView *list);
FOUNDATION_EXPORT BOOL DYYYCommentGlassOwnsExpansion(UIViewController *inner, UIViewController *outer);
FOUNDATION_EXPORT UIColor *DYYYCommentGlassPanelColorForCell(UICollectionViewCell *cell);
