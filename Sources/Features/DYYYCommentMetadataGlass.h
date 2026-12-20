#import <UIKit/UIKit.h>

// nativePanelColor 为 nil 时与 Release 等价。标签仅由精确 setText 回调登记。
FOUNDATION_EXPORT void DYYYCommentMetadataObserveLabel(UILabel *label);
FOUNDATION_EXPORT void DYYYCommentMetadataApply(UICollectionViewCell *cell, UIColor *nativePanelColor);
FOUNDATION_EXPORT void DYYYCommentMetadataRelease(UICollectionViewCell *cell);
FOUNDATION_EXPORT void DYYYCommentMetadataSuspend(UICollectionViewCell *cell);
