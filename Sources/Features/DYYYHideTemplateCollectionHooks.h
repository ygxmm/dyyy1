#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

/// 安装「隐藏视频合集 / 隐藏短剧合集」相关 Runtime Hook。
/// 安装与开关无关；替换函数实时读取设置，关闭时透传原实现。
FOUNDATION_EXPORT void DYYYStartHideTemplateCollectionHooks(void);

/// 判断模型是否为当前设置要求隐藏的视频 / 短剧合集组件。
FOUNDATION_EXPORT BOOL DYYYCommentHeaderIsHiddenCollectionModel(id _Nullable model);

/// 配置前用 NO 仅撤销本模块仍持有的隐藏；原生配置后仅对命中合集的 Cell 传 YES。
FOUNDATION_EXPORT void DYYYApplyCommentHeaderCollectionCell(UIView *cell, BOOL collapsed);

NS_ASSUME_NONNULL_END
