#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

/// 安装「隐藏音乐按钮」Runtime Hook。
/// 覆盖经典音乐封面、ListenFeed、StyleOne/StyleTwo、SingleSongMusicStyle「拍同款」音乐位，
/// 以及默认静音场景下的「取消静音」锚点（`AFDCancelMuteAwemeView`）。
/// 安装与开关无关；替换函数实时读取设置，关闭时透传原实现。
FOUNDATION_EXPORT void DYYYStartHideMusicButtonHooks(void);

/// 在既有 AWEElementStackView.layoutSubviews 的原实现前调用；只处理播放页 vertical/right 栈。
/// 不删除、过滤或重排 arrangedSubviews，由 UIStackView 根据整行 hidden 原生收缩。
FOUNDATION_EXPORT void DYYYUpdateRightInteractionReflow(UIView *stackView);

/// 既有 AWEFeedVideoButton 隐藏入口的窄接线。YES 表示已由本模块处理当前已知 right 行，
/// 调用方不得再 removeFromSuperview；NO 保留原兼容路径。hide 只代表整项，不用于 Hide*Label。
FOUNDATION_EXPORT BOOL DYYYApplyRightInteractionButtonHidden(UIView *button, BOOL hide);

/// 只从既有 UIView.setHidden: Hook 入口通知外部写入；不作显隐决策，不新增 Hook。
/// 无持有对象时原子快退；模块自己的同步写入会被排除，用于撤销旧 hidden 所有权。
FOUNDATION_EXPORT void DYYYRightInteractionObserveHiddenWrite(UIView *view);

NS_ASSUME_NONNULL_END
