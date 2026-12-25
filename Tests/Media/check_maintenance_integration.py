#!/usr/bin/env python3
"""维护集成结构检查，不替代 macOS 原生断言或真机测试。"""
from pathlib import Path
import re
r=Path(__file__).resolve().parents[2]
def check(ok,reason):
 print(('PASS' if ok else 'FAIL')+' maintenance wiring: '+reason)
 if not ok: raise SystemExit(1)
make=(r/'Makefile').read_text(); manager=(r/'Sources/Media/DYYYManager.m').read_text()
xm=(r/'DYYY.xm').read_text(); panel=(r/'DYYYLongPressPanel.xm').read_text()
like=(r/'Sources/Features/DYYYLikeLongPressSave.m').read_text()
check('pendingAlbumDescription' not in manager,'不再保存跨入口单例作品说明')
check('setAlbumDescriptionContextWithAwemeModel:' not in xm+panel,'作品菜单使用显式说明参数')
check('DYYYLikeSave.LivePhoto' in like and like.count('DYYYLikeSaveStandaloneLiveItems(model)')==2,'点赞与旧菜单共用新版实况资源构造')
photo=like.split('static void DYYYLikeSaveMediaFiles(',1)[1].split('@interface DYYYLikeGallerySaveJob',1)[0]
submission=photo.split('performChanges:^{',1)[1].split('} completionHandler:',1)[0]
check(re.fullmatch(r'\s*DYYYDownloadPerformIfActive\(state, \^\{.*\}\);\s*',submission,re.S) is not None
      and all(x in submission for x in ('creationRequestForAsset','addResourceWithType:PHAssetResourceTypePhoto','addResourceWithType:PHAssetResourceTypePairedVideo'))
      and like.count('creationRequestForAsset')==1,'点赞静图与实况的真实 PhotoKit 创建均在取消闸门内')
check('self.lifecycleState = DYYYDownloadCreateState();' in like
      and 'DYYYLikeSaveMediaFiles(imageURL, nil, creationDate, self.lifecycleState,' in like
      and 'DYYYLikeSaveMediaFiles(photo, video, creationDate, self.lifecycleState,' in like
      and re.search(r'if \(!DYYYDownloadCancelState\(job\.lifecycleState\)\) return;\s*job\.cancelled = YES;\s*\[job\.task cancel\];',like)
      and 'DYYYDownloadFinishState(self.lifecycleState);' in like,'点赞图集启动、两个保存入口、取消和终态共享任务状态')
check(re.search(r'if \(!DYYYDownloadStateIsActive\(state\)\) \{\s*completion\(DYYYLikeSaveError\(.+?\)\);\s*return;',
                photo.split('} completionHandler:',1)[1],re.S) is not None,'取消后的空 PhotoKit 事务不作为成功')
check('DYYYLikeStartGallerySave(snapshot, nil)' in like,'保留点赞图片原动作不嵌作品说明')
endpoint=like.split('static NSString *DYYYLikeSaveInterfaceEndpoint(void)',1)[1].split('static UIAction *DYYYLikeSaveInterfaceVideoAction',1)[0]
api_action=like.split('static UIAction *DYYYLikeSaveInterfaceVideoAction',1)[1].split('static NSArray<UIMenuElement *> *DYYYLikeSaveMenuItems',1)[0]
like_menu=like.split('static NSArray<UIMenuElement *> *DYYYLikeSaveMenuItems',1)[1].split('@interface DYYYLikeSaveButtonState',1)[0]
check('objectForKey:@"DYYYInterfaceDownload"' in endpoint and all(x in endpoint for x in
      ('NSString.class','whitespaceAndNewlineCharacterSet','url.host.length','@"http"','@"https"'))
      and all(x not in like for x in ('DYYYLongPressApiDownload','DYYYDoubleInterfaceDownload')),
      '点赞视频复用原解析接口配置，不依赖其他菜单开关')
check(re.search(r'BOOL canSaveViaInterface = video && awemeType != 68 && !images\.count && !standaloneLive\.count &&\s*'
                r'!\(\[model respondsToSelector:@selector\(isLivePhoto\)\] && model\.isLivePhoto\) && DYYYLikeSaveInterfaceEndpoint\(\);',like_menu)
      and like_menu.count('if (canSaveViaInterface) [items addObject:DYYYLikeSaveInterfaceVideoAction(model, description)]')==1
      and like_menu.index('[items addObject:saveVideo]') < like_menu.index('if (canSaveViaInterface)') < like_menu.index('DYYYLikeSaveCoverItems'),
      '接口仅用于普通视频，是与直链原画质并列的独立选项')
api_setup, api_tap=api_action.split('handler:',1)
check('DYYYLikeSaveObject(model, @"shareURL")' in api_setup and '接口保存视频' in api_setup and 'model' not in api_tap
      and 'if (!gDYYYLikeSaveEnabled) return;' in api_tap and 'if (!shareLink.length)' in api_tap
      and 'NSString *endpoint = DYYYLikeSaveInterfaceEndpoint();' in api_tap and 'if (!endpoint)' in api_tap
      and api_tap.count('[DYYYManager parseAndDownloadVideoWithShareLink:shareLink apiKey:endpoint albumDescription:albumDescription]')==1
      and like.count('parseAndDownloadVideoWithShareLink:')==1,
      '点击后才使用当前接口，把菜单所对应作品的分享链接和说明交给原解析器')
check('state.cachedHasInterface == gDYYYLikeSaveHasInterface' in like and 'state.cachedHasInterface = gDYYYLikeSaveHasInterface;' in like
      and 'refreshVisibleButtons || interfaceAvailabilityChanged' in like and 'elementWithUncachedProvider:provider' in like,
      '接口填入或清空可刷新 iOS 14 缓存菜单，较新系统保留动态菜单')
check('dyyy_containsHDRMetadataInObject' not in xm and 'DYYYAwemeRawVideoHasHDRMetadata(arg1)' in xm,'原始 HDR 检查限定当前视频结构')
check('AWEFeedRefreshFooter' not in xm,'删除未安装的 footer 死构造器，没有另加 Hook')
check(all(symbol not in xm for symbol in ('kDYYYAsyncFramePendingKey','kDYYYAsyncFrameTimeKey',
                                          'kDYYYRotationRetryKey','kDYYYSearchHitKey','kDYYYOrigTransformKey'))
      and 'DYYY 卡死探针（v750）' not in xm
      and 'DYYYIsHomePlayInteraction(' not in xm and 'DYYYViewUnderfills(' not in xm,
      '删除未使用的静态键、旧尺寸探测和失效的布局辅助函数')
# 检查实际页面与几何守卫，不以历史注释代替实现。
geometry = (r/'Sources/Features/DYYYFullscreenCoordinator.m').read_text()
def layout_body(signature):
    return geometry.split(signature, 1)[1].split('\n}', 1)[0]
scope = layout_body('+ (BOOL)usesFullscreenLayoutForController:')
prepare = layout_body('+ (void)preparePlayer:')
check(all(token in scope for token in ('usesHomeFeedLayoutForController:', 'usesDetailLayoutForController:',
                                       '![self view:cell spansWidthOf:pager]', 'pager.pagingEnabled'))
      and 'if (!CGRectEqualToRect(current, target))' in prepare
      and prepare.index('if (!CGRectEqualToRect(current, target))') < prepare.index('player.frame = target;')
      and 'dispatch_after(' not in prepare, '全屏仅应用于目标页面或全宽分页容器；几何改变才更新播放器')

# 两种样式入口和三类播放器均须保留本类的原生调用，不可跨类复用原实现。
def hook_method(owner, prefix):
    block = re.search(r'(?ms)^%hook ' + re.escape(owner) + r'\s*$(.*?)^%end\b', xm)
    if not block or prefix not in block[1]:
        return ''
    return block[1].split(prefix, 1)[1].split('\n}', 1)[0]

style = xm.split('static BOOL DYYYResolveModernPanelStyle(', 1)[1].split('\n}', 1)[0]
check('if (blur != dark) return NO;' in style and 'dark || [DYYYUtils isDarkMode]' in style,
      '面板样式：不同步的旧开关回退，双关跟随系统明暗')
for owner in ('AWELongPressPanelABSettings', 'AWEModernLongPressPanelUIConfig'):
    method = hook_method(owner, '+ (NSUInteger)modernLongPressPanelStyleMode {')
    check(re.fullmatch(r'\s*NSUInteger style;\s*if \(DYYYResolveModernPanelStyle\(&style\)\) return style;\s*return %orig;\s*', method),
          owner + ' 的面板样式始终有返回值')
for owner in ('AWEAwemePlayVideoViewController', 'AWEDPlayerFeedPlayerViewController', 'AWEDPlayerViewController_Merge'):
    method = hook_method(owner, '- (void)prepareForDisplay {')
    check(re.fullmatch(r'\s*%orig;\s*DYYYPreparePlaybackSpeedForDisplay\(self\);\s*', method),
          owner + ' 在原生准备后仅恢复一次倍速')
for kind in ('Element', 'FollowController', 'FollowPromptController'):
    method = hook_method('AWEPlayInteractionUserAvatar' + kind, '- (void)onFollowViewClicked:')
    check(method.count('%orig') == 2 and method.count('DYYYShowFeedFollowConfirm(') == 1
          and re.search(r'if \(!DYYYGetBool\(@"DYYYFollowTips"\)\)\s*\{\s*%orig;\s*return;\s*\}', method)
          and re.search(r'DYYYShowFeedFollowConfirm\([^;]*\^\{\s*%orig\(nil\);\s*\}\);', method)
          and (kind != 'FollowPromptController' or method.index('DYYYHideFollowPromptView') < method.index('DYYYFollowTips')),
          kind + ' 保留关闭时的原始手势，仅在确认后传空手势')

# 只控制视频右侧头像各自的原生显隐；不靠全局 UIView 或拦截播放/点击。
avatar_checks = (
 ('AWEPlayInteractionUserAvatarElement', 'shouldShowColorRing', 'StoryRing'),
 ('AWEPlayInteractionUserAvatarElement', 'shouldShowAvatarDecoration:(id)model', 'Decoration'),
 ('AWEPlayInteractionUserAvatarStoryController', 'shouldShowColorRing:(id)model', 'StoryRing'),
 ('AWEPlayInteractionUserAvatarDecorationController', 'shouldShowAvatarDecoration:(id)model', 'Decoration'),
)
for cls, signature, kind in avatar_checks:
 hook = re.search(r'(?ms)^%hook '+cls+r'\b(.*?)^%end\b',xm)
 entry = re.search(r'-\s*\(BOOL\)\s*'+re.escape(signature)+r'\s*\{([^}]+)\}',hook.group(1)) if hook else None
 check(entry and re.fullmatch(r'\s*return DYYYAvatarSurroundingHidden\(DYYYAvatarSurrounding'+kind+r'\) \? NO : %orig(?:\(model\))?;\s*', entry.group(1)),
       cls+' '+signature+' 仅受对应分项控制，关闭走原生')

# Aweme 41.5 moved showUnfollowFamiliarView to the Element owner; retain the
# removed view hook only as a separately guarded legacy fallback.
familiar_legacy_name = 'DYYYHideFamiliarLegacy'
familiar_owner_name = 'DYYYHideFamiliarOwner'
familiar_old_class = 'AWEFeedUnfollowFamiliarFollowAndDislikeView'
familiar_owner_class = 'AWEPlayInteractionUnfollowFamiliarElement'
familiar_legacy_group = re.search(
    r'(?ms)^%group '+familiar_legacy_name+r'\s+%hook '+familiar_old_class+r'\b(.*?)^\s*%end\s*^\s*%end\b', xm)
familiar_owner_group = re.search(
    r'(?ms)^%group '+familiar_owner_name+r'\s+%hook '+familiar_owner_class+r'\b(.*?)^\s*%end\s*^\s*%end\b', xm)
familiar_legacy_body = familiar_legacy_group.group(1) if familiar_legacy_group else ''
familiar_owner_body = familiar_owner_group.group(1) if familiar_owner_group else ''
familiar_legacy_method = re.search(
    r'-\s*\(void\)showUnfollowFamiliarView\s*\{([^}]*)\}', familiar_legacy_body)
familiar_owner_method = re.search(
    r'-\s*\(void\)showUnfollowFamiliarView\s*\{([^}]*)\}', familiar_owner_body)
familiar_legacy_outside = xm.replace(familiar_legacy_group.group(0), '', 1) if familiar_legacy_group else xm
check(familiar_legacy_group and familiar_legacy_method
      and familiar_legacy_body.count('- (void)showUnfollowFamiliarView') == 1
      and not re.search(r'(?m)^%hook '+re.escape(familiar_old_class)+r'\b', familiar_legacy_outside)
      and xm.count('- (void)showUnfollowFamiliarView') == 2,
      '旧 view selector 只在独立 legacy group 中保留')
familiar_ctor = re.search(r'(?s)%ctor\s*\{(.*?)(?=\n%ctor\s*\{|\Z)', xm)
familiar_ctor_body = familiar_ctor.group(1) if familiar_ctor else ''
familiar_setup = re.search(
    r'Class familiarLegacyClass = objc_getClass\("'+familiar_old_class+r'"\);(.*?)Class privacyAWENetworkServiceClass =',
    familiar_ctor_body, re.S)
familiar_setup_body = familiar_setup.group(1) if familiar_setup else ''
check(re.search(
          r'if\s*\(\s*familiarLegacyClass\s*&&\s*class_getInstanceMethod\(familiarLegacyClass,\s*'
          r'@selector\(showUnfollowFamiliarView\)\)\s*\)\s*\{\s*%init\('+familiar_legacy_name+r'\);\s*\}',
          familiar_setup_body)
      and xm.count('%init('+familiar_legacy_name+')') == 1,
      'legacy view selector 仅在类与精确实例方法存在时安装')
check(familiar_owner_group and familiar_owner_method
      and familiar_owner_body.count('- (void)showUnfollowFamiliarView') == 1,
      '41.5 Element owner 独立 Hook 精确入口')
check(re.search(
          r'Class familiarOwnerClass = objc_getClass\("'+familiar_owner_class+r'"\);\s*'
          r'if\s*\(\s*familiarOwnerClass\s*&&\s*class_getInstanceMethod\(familiarOwnerClass,\s*'
          r'@selector\(showUnfollowFamiliarView\)\)\s*\)\s*\{\s*%init\('+familiar_owner_name+r'\);\s*\}',
          familiar_ctor_body)
      and xm.count('%init('+familiar_owner_name+')') == 1,
      'Element owner 仅在类与精确实例方法存在时安装')
familiar_owner_behavior = re.search(
    r'-\s*\(void\)showUnfollowFamiliarView\s*\{\s*if\s*\(DYYYGetBool\(@"DYYYHideFamiliar"\)\)\s*'
    r'\{\s*return;\s*\}\s*%orig;\s*\}', familiar_owner_body)
familiar_legacy_behavior = re.search(
    r'-\s*\(void\)showUnfollowFamiliarView\s*\{\s*if\s*\(DYYYGetBool\(@"DYYYHideFamiliar"\)\)\s*'
    r'\{\s*self\.hidden = YES;\s*return;\s*\}\s*%orig;\s*\}', familiar_legacy_body)
check(familiar_owner_behavior and familiar_legacy_behavior,
      'HideFamiliar 开启时 owner 先返回，关闭时原生执行；legacy 行为不变')
familiar_nav = re.search(r'(?ms)^%hook AWEFamiliarNavView\b(.*?)^\s*%end\b', xm)
check(familiar_nav and re.search(
          r'-\s*\(void\)layoutSubviews\s*\{\s*if\s*\(DYYYGetBool\(@"DYYYHideFamiliar"\)\)\s*'
          r'\{\s*self\.hidden = YES;\s*\}\s*%orig;\s*\}', familiar_nav.group(1)),
      'AWEFamiliarNavView 原有隐藏路由保持不变')
settings=(r/'DYYYSettings.xm').read_text()
fallback=(r/'Sources/Settings/DYYYSettingViewController.m').read_text()
keys=('DYYYHideAvatarStoryRingKey','DYYYHideAvatarDecorationKey')
check(all(key in settings and key in fallback for key in keys) and '隐藏头像周边' not in settings,
      '主设置和备用设置均展示两项并移除旧总开关')
check('DYYYApplyAvatarSurroundingSettingsForOwner' not in xm and 'DYYYShouldForceAvatarSurroundingViewHidden' not in xm
      and '@"DYYYHideAvatarSurrounding"' not in xm and '@"DYYYHideAvatarLive"' in settings,
      '旧周边视图兜底已移除，直播提示设置仍独立')

check('DYYYNowPlayingPrivacy.m' in make and 'DYYYNowPlayingPolicy.m' in make and
      'AVKit MediaPlayer' in make and 'media.now-playing-privacy' in (r/'Sources/Hooking/DYYYHookManager.m').read_text(),
      '统一Now Playing策略在loader-safe阶段安装并链接系统会话框架')
check('DYYYApplyNowPlayingPrivacySettingChange' in settings and 'DYYYApplyNowPlayingPrivacySettingChange' in fallback and
      (r/'Sources/Features/DYYYNowPlayingPrivacy.h').is_file() and (r/'Sources/Features/DYYYNowPlayingPolicy.h').is_file(),
      '主/备用开关持久化后都通知同一运行时状态机')
check('DYYY_DISABLE_FEED_NOW_PLAYING_INFO_KEY' in (r/'Sources/Settings/DYYYSettingsBackupValidation.m').read_text() and
      'DYYYApplyNowPlayingPrivacySettingChange' in settings and
      'DYYYApplyFeedNowPlayingSettingChange' not in xm and
      'MRMediaRemoteSetCanBeNowPlayingApplication' not in xm,
      '备份采用严格布尔值；旧全局清空与源对象早退入口已移除')
check('MPNowPlayingSession' in (r/'Sources/Features/DYYYNowPlayingPrivacy.m').read_text() and
      'AVPlayerViewController' in (r/'Sources/Features/DYYYNowPlayingPrivacy.m').read_text() and
      'MPNowPlayingInfoCenter' in (r/'Sources/Features/DYYYNowPlayingPrivacy.m').read_text() and
      'class_getInstanceMethod(cls, NSSelectorFromString(selectorName))' in (r/'Sources/Features/DYYYNowPlayingPrivacy.m').read_text() and
      'MRMediaRemoteSetCanBeNowPlayingApplication' not in (r/'Sources/Features/DYYYNowPlayingPrivacy.m').read_text(),
      '运行时校验新版会话入口，屏蔽应用私有资格全局副作用')

check('DYYYRunNowPlayingPolicyTests' in (r/'Tests/Media/DYYYLikeMediaTests.m').read_text() and
      'DYYYNowPlayingPolicyTests.m' in (r/'Tests/Media/run_media_tests.sh').read_text(),
      '策略切换/原生恢复合成断言确实进入CI执行')

for helper in ('Sources/Core/DYYYABConfigValidation.m','Sources/Settings/DYYYSettingsBackupValidation.m'):
    check(make.count(helper)==1 and (r/helper).is_file(),helper+' 仅加入编译一次')
# 只扫描参与编译的 Logos 文件；注释/字符串不参与语法识别。
def lexical_mask(text, mask_strings=True):
    chars=list(text); i=0; state='code'; quote=''
    def blank(pos):
        if chars[pos] not in '\r\n': chars[pos]=' '
    while i < len(text):
        c=text[i]
        if state=='code':
            if text.startswith('//',i): blank(i); blank(i+1); state='line'; i+=2; continue
            if text.startswith('/*',i): blank(i); blank(i+1); state='block'; i+=2; continue
            if c in ('"',"'"):
                quote=c
                if mask_strings: blank(i)
                state='literal'; i+=1; continue
        elif state=='line':
            if c in '\r\n': state='code'
            else: blank(i)
        elif state=='block':
            if text.startswith('*/',i): blank(i); blank(i+1); state='code'; i+=2; continue
            blank(i)
        else:
            if c=='\\':
                if mask_strings: blank(i)
                i+=1
                if i < len(text):
                    if mask_strings: blank(i)
                    i+=1
                continue
            if c==quote:
                if mask_strings: blank(i)
                state='code'
            elif mask_strings: blank(i)
        i+=1
    return ''.join(chars)

def matching_delimiter(code, start, left, right, limit):
    depth=0
    for pos in range(start,limit):
        if code[pos]==left: depth+=1
        elif code[pos]==right:
            depth-=1
            if depth==0: return pos
    return -1

def parse_logos_methods(text):
    code=lexical_mask(text); methods=[]; errors=[]
    hook_re=re.compile(r'(?m)^[ \t]*%hook\s+([A-Za-z_]\w*)\b')
    method_re=re.compile(r'(?m)^[ \t]*(?:%new(?:[ \t]*\([^)\n]*\))?[ \t]+)?([+-])[ \t]*(?=\()')
    for hook in hook_re.finditer(code):
        end_match=re.search(r'(?m)^[ \t]*%end\b',code[hook.end():])
        if not end_match:
            errors.append('%hook '+hook.group(1)+' has no %end'); continue
        end=hook.end()+end_match.start(); cursor=hook.end(); owner=hook.group(1)
        while cursor < end:
            found=method_re.search(code,cursor,end)
            if not found: break
            sign=found.start(1); pos=sign+1
            while pos < end and code[pos].isspace(): pos+=1
            if pos >= end or code[pos]!='(':
                errors.append(owner+' has an unreadable return type'); cursor=sign+1; continue
            return_end=matching_delimiter(code,pos,'(',')',end)
            if return_end < 0:
                errors.append(owner+' has an unterminated return type'); break
            header_start=return_end+1; depth=0; body=-1
            for at in range(header_start,end):
                ch=code[at]
                if ch=='(': depth+=1
                elif ch==')': depth-=1
                elif depth==0 and ch=='{': body=at; break
                elif depth==0 and ch==';': break
            if body < 0:
                errors.append(owner+' has a method without a body'); cursor=sign+1; continue
            header=code[header_start:body].strip()
            labels=re.findall(r'\b([A-Za-z_]\w*)\s*:',header)
            if labels: selector=''.join(label+':' for label in labels)
            else:
                name=re.match(r'([A-Za-z_]\w*)\b',header)
                if not name:
                    errors.append(owner+' has an unreadable selector'); cursor=sign+1; continue
                selector=name.group(1)
            body_end=matching_delimiter(code,body,'{','}',end)
            if body_end < 0:
                errors.append(owner+' '+selector+' has an unterminated body'); break
            markers=list(re.finditer(r'%new\b',code[cursor:sign]))
            if len(markers)>1: errors.append(owner+' '+selector+' has multiple %new directives')
            methods.append((owner,code[sign],selector,bool(markers)))
            cursor=body_end+1
        if re.search(r'%new\b',code[cursor:end]): errors.append(owner+' has an unattached %new directive')
    return methods,errors

# 小型内存回归固定多层返回类型、完整 selector、注释/字符串及同行 %new 语法。
logos_parser_fixture=r'''%hook ScannerFixture
%property (nonatomic, strong) id ignoredProperty;
- (BOOL (^)(void))
    blockResult {
    NSString *text = @"// not a comment /* %new - (void) fake { } */";
}
// - (void)lineCommentFake { }
/* - (void)blockCommentFake { } */
- (void)plainMethod { }
%new - (NSURL *)inlineNewMethod { }
%new
+ (void)first:(id)value second:(NSInteger)count { }
%end
'''
fixture_methods,fixture_errors=parse_logos_methods(logos_parser_fixture)
fixture_shapes={(kind,selector,is_new) for _,kind,selector,is_new in fixture_methods}
check(not fixture_errors and fixture_shapes=={
      ('-', 'blockResult', False),('-', 'plainMethod', False),
      ('-', 'inlineNewMethod', True),('+', 'first:second:', True)}
      and len(fixture_methods)==4 and sum(item[3] for item in fixture_methods)==2,
      '内存语法样例完整识别 block 返回、selector 与同行 %new')

comment_header_alias='AWECommentPanelHeaderSwiftImpl_CommentPanelHeaderSectionController'
comment_header_names=('AWECommentPanelHeaderSwiftImpl.CommentPanelHeaderSectionController',
                      '_TtC30AWECommentPanelHeaderSwiftImpl40CommentPanelHeaderSectionController')
comment_header_expected={'sizeForItemAtIndex:model:collectionViewSize:',
                         'currentHeight','configCell:index:model:'}
def section_controller_runtime_selectors(source):
    literals=lexical_mask(source,False); code=lexical_mask(source)
    resolver=re.search(r'\bClass\s+([A-Za-z_]\w*)\s*=\s*DYYYResolveSwiftClass\s*\(\s*@"'+
        re.escape(comment_header_names[0])+r'"\s*,\s*@"'+re.escape(comment_header_names[1])+r'"\s*\)',literals)
    if not resolver: return set()
    calls=re.finditer(r'\bDYYYInstallInstanceIMPHook\s*\(\s*'+re.escape(resolver.group(1))+
                      r'\s*,\s*@selector\(\s*([^)]*?)\s*\)',code,re.S)
    return {re.sub(r'\s+','',call.group(1)) for call in calls}
def all_instance_hook_selectors(source):
    code=lexical_mask(source)
    calls=re.finditer(r'\bDYYYInstallInstanceIMPHook\s*\(\s*[^,()]+\s*,\s*@selector\(\s*([^)]*?)\s*\)',code,re.S)
    return {re.sub(r'\s+','',call.group(1)) for call in calls}
def section_controller_duplicates(logos_methods,installer_source):
    primary={selector for owner,kind,selector,_ in logos_methods
             if owner==comment_header_alias and kind=='-'}
    return primary & section_controller_runtime_selectors(installer_source)

# 合成源只驻留内存：保留同 Swift module/mangled name 的两种安装器写法。
comment_header_fixture=r'''%group HeaderFixture
%hook AWECommentPanelHeaderSwiftImpl_CommentPanelHeaderSectionController
- (CGSize)sizeForItemAtIndex:(NSInteger)index model:(id)model collectionViewSize:(CGSize)size { }
- (double)currentHeight { }
- (void)configCell:(id)cell index:(NSInteger)index model:(id)model { }
%end
%end
'''
comment_runtime_fixture=r'''Class sectionControllerClass = DYYYResolveSwiftClass(
    @"AWECommentPanelHeaderSwiftImpl.CommentPanelHeaderSectionController",
    @"_TtC30AWECommentPanelHeaderSwiftImpl40CommentPanelHeaderSectionController");
DYYYInstallInstanceIMPHook(sectionControllerClass, @selector(sizeForItemAtIndex:model:collectionViewSize:), 0, 0);
DYYYInstallInstanceIMPHook(sectionControllerClass, @selector(currentHeight), 0, 0);
DYYYInstallInstanceIMPHook(sectionControllerClass, @selector(configCell:index:model:), 0, 0);
'''
fixture_header_methods,fixture_header_errors=parse_logos_methods(comment_header_fixture)
check(not fixture_header_errors and section_controller_duplicates(fixture_header_methods,comment_runtime_fixture)==comment_header_expected
      and not section_controller_duplicates(fixture_header_methods,'Class sectionControllerClass = Nil;'),
      '内存 Swift 别名反例可检出三项跨 Logos/运行时重复')

sources=re.search(r'DYYY_FILES\s*=\s*(.*?)\nDYYY_CFLAGS',make,re.S).group(1).replace('\\','').split()
logos_methods=[]; parse_errors=[]
for file in sources:
    if not file.endswith(('.xm','.x')): continue
    found,errors=parse_logos_methods((r/file).read_text())
    logos_methods.extend((owner,kind,selector,is_new,file) for owner,kind,selector,is_new in found)
    parse_errors.extend(file+': '+error for error in errors)
seen={}; duplicates=[]
for owner,kind,selector,is_new,file in logos_methods:
    key=(owner,kind,selector)
    if key in seen: duplicates.append((key,seen[key],file))
    seen[key]=file
check(not parse_errors and not duplicates,
      '实际编译 Logos selector 完整解析且无重复（%d 项，%d 个 %%new）'%(len(logos_methods),sum(item[3] for item in logos_methods))+
      ((' parse='+str(parse_errors)) if parse_errors else '')+((' duplicate='+str(duplicates)) if duplicates else ''))

comment_header_code=lexical_mask(xm)
comment_header_literals=lexical_mask(xm,False)
comment_header_methods,comment_header_parse_errors=parse_logos_methods(xm)
comment_header_logos={selector for owner,kind,selector,_ in comment_header_methods
                      if owner==comment_header_alias and kind=='-'}
comment_header_source=(r/'Sources/Features/DYYYHideTemplateCollectionHooks.m').read_text()
comment_header_runtime=section_controller_runtime_selectors(comment_header_source)
comment_header_mapping=(
    re.search(r'Class\s+commentHeaderSectionControllerClass\s*=\s*NSClassFromString\(@"'+re.escape(comment_header_names[0])+r'"\)',comment_header_literals)
    and re.search(r'objc_getClass\("'+re.escape(comment_header_names[1])+r'"\)',comment_header_literals)
    and re.search(r'%init\s*\(\s*CommentPanelHeaderVerifiedCollapseGroup\s*,\s*'+re.escape(comment_header_alias)+r'\s*=\s*commentHeaderSectionControllerClass\s*\)',comment_header_literals))
check(not comment_header_parse_errors and comment_header_expected<=comment_header_logos and comment_header_mapping
      and not (comment_header_expected & comment_header_runtime)
      and not (comment_header_expected & all_instance_hook_selectors(comment_header_source)),
      '同一 Swift 标头 alias 保留三个主 Logos Hook，模板运行时安装器不重复注册')

plus_sticker_group = re.search(
    r'(?ms)^%group DYYYHidePlusButtonStickerOverlay\s+%hook AWENormalModeTabBarPlusButton\b(.*?)^\s*%end\s*^\s*%end\b', xm)
plus_bubble_group = re.search(
    r'(?ms)^%group DYYYHidePlusButtonBubbleEligibility\s+%hook AWENormalModeTabBarPlusButton\b(.*?)^\s*%end\s*^\s*%end\b', xm)
plus_setup = re.search(
    r'(?s)Class plusButtonOverlayClass = objc_getClass\("AWENormalModeTabBarPlusButton"\);(.*?)Class specialPlusManagerClass =', xm)
plus_sticker_body = plus_sticker_group.group(1) if plus_sticker_group else ''
plus_bubble_body = plus_bubble_group.group(1) if plus_bubble_group else ''
plus_setup_body = plus_setup.group(1) if plus_setup else ''
check(plus_bubble_group and plus_bubble_body.count('- (BOOL)couldShowPlusBubble') == 1
      and 'couldShowPlusBubble' not in plus_sticker_body
      and re.search(r'if\s*\(\s*plusButtonOverlayClass\s*&&\s*class_getInstanceMethod\(plusButtonOverlayClass,\s*@selector\(couldShowPlusBubble\)\)\s*\)\s*\{\s*%init\(DYYYHidePlusButtonBubbleEligibility\);\s*\}', plus_setup_body),
      'legacy couldShowPlusBubble 独立分组且仅在类与 selector 存在时安装')
remaining_plus_methods = (
    '- (void)addStickerImageViewAnimationView',
    '- (BOOL)canShowSpecialPlusBigAnimation',
    '- (void)begainShowPlusAddImage',
    '- (void)__showBubbleWithCustomView:',
)
def plus_method_region(signature, next_signature=None):
    start = plus_sticker_body.find(signature)
    if start < 0:
        return ''
    end = plus_sticker_body.find(next_signature, start + len(signature)) if next_signature else -1
    return plus_sticker_body[start:end if end >= 0 else len(plus_sticker_body)]

plus_method_regions = [
    plus_method_region(method, remaining_plus_methods[index + 1] if index + 1 < len(remaining_plus_methods) else None)
    for index, method in enumerate(remaining_plus_methods)
]
check(plus_sticker_group and all(method in plus_sticker_body for method in remaining_plus_methods)
      and all(region
              and re.search(r'if\s*\(DYYYGetBool\(@"DYYYHidePlusButton"\)\)', region)
              and '%orig' in region
              for region in plus_method_regions)
      and re.search(r'if\s*\(plusButtonOverlayClass && class_getInstanceMethod\(plusButtonOverlayClass, @selector\(addStickerImageViewAnimationView\)\)\)\s*\{\s*%init\(DYYYHidePlusButtonStickerOverlay\);\s*\}', plus_setup_body),
      '四个仍适用的 Plus blocker 各自保留开关门控、%orig 与原安装入口')
base_plus_group = re.search(r'(?ms)^%hook AWENormalModeTabBarPlusButton\s+(.*?)^\s*%end\b', xm)
base_plus_body = base_plus_group.group(1) if base_plus_group else ''
check(base_plus_group
      and all(selector in base_plus_body for selector in ('- (void)setHidden:', '- (void)didMoveToWindow', '- (void)layoutSubviews'))
      and base_plus_body.count('DYYYHidePlusButtonOverlays(self)') == 3
      and 'BOOL hidePlus = DYYYGetBool(@"DYYYHidePlusButton")' in base_plus_body
      and 'self.window && DYYYGetBool(@"DYYYHidePlusButton")' in base_plus_body
      and 'DYYYGetBoolCached(@"DYYYHidePlusButton")' in base_plus_body
      and '%orig(hidePlus ? YES : hidden)' in base_plus_body,
      'Plus 按钮 hidden/window/layout 三个主隐藏恢复入口保持')
comment_hook = re.search(r'(?ms)^%hook AWEPlayInteractionViewController\b(.*?)^\s*%end\b', xm)
legacy_setter_group = re.search(
    r'(?ms)^%group DYYYCommentVCShowingLegacySetter\s+%hook AWEPlayInteractionViewController\b(.*?)^\s*%end\s*^\s*%end\b', xm)
comment_hook_body = comment_hook.group(1) if comment_hook else ''
legacy_setter_body = legacy_setter_group.group(1) if legacy_setter_group else ''
legacy_setter_signature = '- (void)setIsCommentVCShowing:(BOOL)showing'
legacy_setter_method = re.search(re.escape(legacy_setter_signature) + r'\s*\{([^}]*)\}', legacy_setter_body)
first_ctor = re.search(r'(?s)%ctor\s*\{(.*?)(?=\n%ctor\s*\{|\Z)', xm)
first_ctor_body = first_ctor.group(1) if first_ctor else ''

# The pre-41.5 recommendation controller API is preserved only as an all-or-nothing legacy group.
recommend_legacy_name = 'DYYYHideRecommendAppDownloadLegacy'
recommend_legacy_class = 'AWEPlayInteractionMusicAiRefactorListenFeedController'
recommend_legacy_methods = (
    '- (BOOL)shouldShowAddFeedMusicView',
    '- (void)showFeedMusicViewIfNeeded',
    '- (void)setAddFeedMusicView:(UIView *)view',
    '- (void)updateAddFeedMusicViewLayoutWithShowSpeedControl:(BOOL)showSpeedControl',
)
recommend_legacy_group = re.search(
    r'(?ms)^%group '+recommend_legacy_name+r'\s+%hook '+recommend_legacy_class+r'\b(.*?)^\s*%end\s*^\s*%end\b', xm)
recommend_legacy_body = recommend_legacy_group.group(1) if recommend_legacy_group else ''
recommend_legacy_outside = xm.replace(recommend_legacy_group.group(0), '', 1) if recommend_legacy_group else xm
recommend_setup_start = first_ctor_body.find('Class recommendMusicLegacyClass')
recommend_setup_end = first_ctor_body.find('Class privacyAWENetworkServiceClass', recommend_setup_start)
recommend_setup = first_ctor_body[recommend_setup_start:recommend_setup_end] if recommend_setup_start >= 0 and recommend_setup_end >= 0 else ''
recommend_init = re.search(r'if\s*\((.*?)\)\s*\{\s*%init\('+recommend_legacy_name+r'\);\s*\}', recommend_setup, re.S)
recommend_condition = recommend_init.group(1) if recommend_init else ''
check(recommend_legacy_group and all(method in recommend_legacy_body for method in recommend_legacy_methods)
      and all(x not in recommend_legacy_outside for x in recommend_legacy_methods)
      and xm.count('%init('+recommend_legacy_name+')') == 1,
      '旧推荐下载四个 selector 仅留在独立 legacy 组')
check('recommendMusicLegacyClass = objc_getClass("'+recommend_legacy_class+'")' in recommend_setup
      and 'recommendMusicLegacyClass &&' in recommend_condition
      and all('class_getInstanceMethod(recommendMusicLegacyClass, @selector('+selector+'))' in recommend_condition
              for selector in ('shouldShowAddFeedMusicView','showFeedMusicViewIfNeeded','setAddFeedMusicView:',
                               'updateAddFeedMusicViewLayoutWithShowSpeedControl:')),
      '旧推荐 legacy 组要求类及全部旧方法同时存在')
recommend_method_bodies = [
    re.search(re.escape(method)+r'\s*\{(.*?)(?=^\s*[-+]\s*\(|\Z)', recommend_legacy_body, re.S | re.M)
    for method in recommend_legacy_methods
]
check(all(method_body and 'DYYYGetBool(@"DYYYHideRecommendAppDownload")' in method_body.group(1)
          and '%orig' in method_body.group(1) for method_body in recommend_method_bodies),
      '旧路由开关开闭仍分别阻断与透传')

# 41.5 keeps the music controller but exposes different, semantically broader musicView APIs.
# Do not guess a replacement hook; retain only the known app-diversion and Select routes.
diversion = re.search(r'(?ms)^%hook AWEPlayInteractionDiversionBar\b(.*?)^\s*%end\b', xm)
diversion_element = re.search(r'(?ms)^%hook AWEPlayInteractionNewDiversionBarBottomElement\b(.*?)^\s*%end\b', xm)
select_bar = re.search(r'(?ms)^%hook AWEDouYinSelectUGBottomBarController\b(.*?)^\s*%end\b', xm)
diversion_body = diversion.group(1) if diversion else ''
diversion_element_body = diversion_element.group(1) if diversion_element else ''
select_body = select_bar.group(1) if select_bar else ''
check(diversion and all(selector in diversion_body for selector in ('- (void)layoutSubviews', '- (void)didMoveToWindow'))
      and diversion_element and all(selector in diversion_element_body for selector in
                                    ('- (void)setDiversionBarView:', '- (void)layoutElementView'))
      and select_bar and all(selector in select_body for selector in
                             ('- (BOOL)canShowBottomBarForAweme:', '- (void)updateBottomBarWithAweme:',
                              '- (void)bottomBarAddedToContainer:', '- (void)setAppGuideView:',
                              '- (void)setAppGuideContainer:'))
      and all('DYYYGetBool(@"DYYYHideRecommendAppDownload")' in body
              for body in (diversion_body, diversion_element_body, select_body)),
      '41.5 适用的 DiversionBar 与精选专属路由保留开关门控')
def recommend_hook_method_region(body, signature):
    match = re.search(re.escape(signature)+r'\s*\{(.*?)(?=^\s*[-+]\s*\(|\Z)', body, re.S | re.M)
    return match.group(1) if match else ''
recommend_route_signatures = (
    (diversion_body, '- (void)layoutSubviews'),
    (diversion_body, '- (void)didMoveToWindow'),
    (diversion_element_body, '- (void)setDiversionBarView:(AWEPlayInteractionDiversionBar *)view'),
    (diversion_element_body, '- (void)layoutElementView'),
    (select_body, '- (BOOL)canShowBottomBarForAweme:(id)aweme'),
    (select_body, '- (void)updateBottomBarWithAweme:(id)aweme updateTiming:(long long)updateTiming'),
    (select_body, '- (void)bottomBarAddedToContainer:(id)container'),
    (select_body, '- (void)setAppGuideView:(UIView *)view'),
    (select_body, '- (void)setAppGuideContainer:(UIView *)view'),
)
recommend_route_bodies = [recommend_hook_method_region(body, signature)
                          for body, signature in recommend_route_signatures]
check(all(body and 'DYYYGetBool(@"DYYYHideRecommendAppDownload")' in body and '%orig' in body
          for body in recommend_route_bodies),
      '每个引流/精选入口均保留开关判断与关闭时原调用')
# Pinned to the upstream 41.5 declaration: updateTiming is long long, not BOOL.
select_update_415_header_signature = '- (void)updateBottomBarWithAweme:(id) updateTiming:(long long);'
select_update_415_dump = Path('/var/minis/shared/classdump415/page/classes/AwemeCore/AWEDouYinSelectUGBottomBarController.h')
select_update_415_dump_text = select_update_415_dump.read_text() if select_update_415_dump.is_file() else ''
select_update_source_signature = re.search(
    r'- \(void\)updateBottomBarWithAweme:\(id\)aweme\s+updateTiming:\(long long\)updateTiming\s*\{', select_body)
check(select_update_source_signature and
      (not select_update_415_dump_text or select_update_415_header_signature in select_update_415_dump_text),
      '精选 updateTiming 与 41.5 头文件 long long 签名一致')
generic_ui_view_hook = re.search(r'(?ms)^%hook UIView\b(.*?)^\s*%end\b', xm)
check('setMusicView:' not in xm and 'ensureMusicView' not in xm and 'layoutMusicViewIfNeeded' not in xm
      and generic_ui_view_hook and 'DYYYHideRecommendAppDownload' not in generic_ui_view_hook.group(1),
      '未猜测新 musicView 语义或将推荐开关扩至通用 UIView 清除')
meet_music_legacy = re.search(r'(?ms)^%hook AWEFeedMeetMusicView\b(.*?)^\s*%end\b', xm)
check(meet_music_legacy and '- (void)layoutSubviews' in meet_music_legacy.group(1)
      and '- (void)didMoveToWindow' in meet_music_legacy.group(1),
      '既有 MeetMusicView legacy 路由原样保留，未扩展音乐视图删除')

check(comment_hook and legacy_setter_group and legacy_setter_signature not in comment_hook_body
      and xm.count(legacy_setter_signature) == 1
      and legacy_setter_group.group(0).count(legacy_setter_signature) == 1,
      '评论状态旧 setter 已从默认交互层移入唯一独立组')
check(legacy_setter_method and re.fullmatch(
          r'\s*%orig\(showing\);\s*DYYYApplyAvatarFollowPromptSettingsWithRetry\(self\);\s*',
          legacy_setter_method.group(1))
      and re.search(
          r'Class\s+commentShowingClass\s*=\s*objc_getClass\("AWEPlayInteractionViewController"\);\s*'
          r'if\s*\(\s*commentShowingClass\s*&&\s*class_getInstanceMethod\(commentShowingClass,\s*'
          r'@selector\(setIsCommentVCShowing:\)\)\s*\)\s*\{\s*'
          r'%init\(DYYYCommentVCShowingLegacySetter\);\s*\}', first_ctor_body)
      and xm.count('%init(DYYYCommentVCShowingLegacySetter)') == 1,
      '旧 setter 保留原调用顺序且仅在类与 selector 存在时安装')
comment_state_header = (r/'Sources/Core/AwemeHeaders.h').read_text()
comment_state_properties = re.findall(
    r'@property\s*\(([^)]*)\)\s*BOOL\s+isCommentVCShowing\s*;', comment_state_header)
check(len(comment_state_properties) == 1 and 'readonly' in [item.strip() for item in comment_state_properties[0].split(',')]
      and 'readwrite' not in [item.strip() for item in comment_state_properties[0].split(',')],
      '41.5 评论状态本地声明仅含只读 getter')
check(re.search(
          r'-\s*\(void\)performCommentAction\s*\{\s*%orig;\s*'
          r'DYYYApplyAvatarFollowPromptSettingsWithRetry\(self\);\s*\}', comment_hook_body)
      and 'dyyyCommentViewVisible = strongSelf.isCommentVCShowing;' in xm
      and 'BOOL showing = fnVC(ic, NSSelectorFromString(@"isCommentVCShowing"));' in xm,
      'performCommentAction 刷新与现有 getter 读取保持')
comment_state_setter_access = re.compile(r'\bisCommentVCShowing\s*=|\]\s*setIsCommentVCShowing\s*:')
comment_state_setter_accesses = [
    source for source in sources
    if source.endswith(('.xm', '.x', '.m', '.mm', '.cc', '.cpp', '.c'))
    and comment_state_setter_access.search((r/source).read_text())
]
check(not comment_state_setter_accesses,
      '编译源码无评论状态 setter 调用或属性写入'+(' '+str(comment_state_setter_accesses) if comment_state_setter_accesses else ''))

# Older methods remain declared in the checked-in compatibility header even when
# the upstream 41.5 dump omits them; exact runtime guards control legacy installation.
privacy_legacy_specs = (
    ('DYYYAWENetworkServiceLegacyRequestWithMethod', 'AWENetworkService',
     '+ (id)requestWithURLString:(NSString *)URLString params:(id)params method:(id)method completion:(id)completion',
     'requestWithURLString:params:method:completion:', 'class'),
    ('DYYYAWENetworkServiceLegacyPostHeaderField', 'AWENetworkService',
     '+ (id)postWithURLString:(NSString *)URLString params:(id)params headerField:(id)headerField completion:(id)completion',
     'postWithURLString:params:headerField:completion:', 'class'),
    ('DYYYAWENetworkServiceLegacyGetHeaderField', 'AWENetworkService',
     '+ (id)getWithURLString:(NSString *)URLString params:(id)params headerField:(id)headerField completion:(id)completion',
     'getWithURLString:params:headerField:completion:', 'class'),
    ('DYYYTTNetworkManagerPrivacyLegacy', 'TTNetworkManager',
     '- (id)requestForJSONWithURL:(NSString *)url',
     'requestForJSONWithURL:params:method:needCommonParams:headerField:requestSerializer:responseSerializer:autoResume:callback:', 'instance'),
    ('DYYYTTNetworkManagerPrivacyLegacy', 'TTNetworkManager',
     '- (id)requestForJSONWithResponse:(NSString *)url',
     'requestForJSONWithResponse:params:method:needCommonParams:headerField:requestSerializer:responseSerializer:autoResume:callback:', 'instance'),
    ('DYYYTTNetworkManagerPrivacyLegacy', 'TTNetworkManager',
     '- (id)requestForBinaryWithResponse:(NSString *)url',
     'requestForBinaryWithResponse:params:method:needCommonParams:headerField:callback:', 'instance'),
)
for group_name, class_name, method_signature, selector_name, method_kind in privacy_legacy_specs:
    group_match = re.search(
        r'(?ms)^%group '+re.escape(group_name)+r'\s+%hook '+re.escape(class_name)+r'\b(.*?)^\s*%end\s*^\s*%end\b', xm)
    group_body = group_match.group(1) if group_match else ''
    runtime_guard = 'class_getClassMethod' if method_kind == 'class' else 'class_getInstanceMethod'
    class_var = 'privacyAWENetworkServiceClass' if class_name == 'AWENetworkService' else 'privacyTTNetworkManagerClass'
    init_guard = re.search(
        r'if\s*\(\s*'+re.escape(class_var)+r'\s*&&(?:(?!\)\s*\{).)*'
        + runtime_guard + r'\(\s*'+re.escape(class_var)+r'\s*,\s*@selector\('+re.escape(selector_name)+r'\)\)'
        + r'(?:(?!\)\s*\{).)*\)\s*\{\s*%init\('+re.escape(group_name)+r'\);\s*\}', first_ctor_body, re.S)
    check(group_match and method_signature in group_body and xm.count(method_signature) == 1
          and init_guard and 'DYYYTryBlockPrivacyNetworkRequest(' in group_body and '%orig' in group_body,
          selector_name+' 仅在精确方法存在时安装 legacy hook')

network_base = re.search(r'(?ms)^%hook AWENetworkService\s+(.*?)^\s*%end\b', xm)
network_base_body = network_base.group(1) if network_base else ''

def route_method_body(body, signature):
    start = body.find(signature)
    if start < 0:
        return ''
    tail = body[start:]
    next_method = re.search(r'(?m)^\s*[+-]\s*\(', tail[len(signature):])
    return tail[:len(signature)+next_method.start()] if next_method else tail

common_network_methods = (
    '+ (id)postWithURLString:(NSString *)URLString params:(id)params completion:(id)completion',
    '+ (id)getWithURLString:(NSString *)URLString params:(id)params completion:(id)completion',
)
common_route_bodies = [route_method_body(network_base_body, signature) for signature in common_network_methods]
check(network_base and all(common_route_bodies)
      and all('DYYYTryBlockPrivacyNetworkRequest(URLString, completion)' in body and '%orig' in body
              for body in common_route_bodies),
      '仍支持的 AWENetworkService common post/get 路由保持默认行为')

header_network_methods = (
    ('DYYYAWENetworkServiceHeadersPost',
     '+ (id)postWithURLString:(NSString *)URLString params:(id)params headers:(id)headers completion:(id)completion',
     'postWithURLString:params:headers:completion:'),
    ('DYYYAWENetworkServiceHeadersGet',
     '+ (id)getWithURLString:(NSString *)URLString params:(id)params headers:(id)headers completion:(id)completion',
     'getWithURLString:params:headers:completion:'),
    ('DYYYAWENetworkServiceHeadersTimeoutGet',
     '+ (id)getWithURLString:(NSString *)URLString params:(id)params headers:(id)headers timeout:(double)timeout completion:(id)completion',
     'getWithURLString:params:headers:timeout:completion:'),
)
for group_name, method_signature, selector_name in header_network_methods:
    group_match = re.search(
        r'(?ms)^%group '+re.escape(group_name)+r'\s+%hook AWENetworkService\b(.*?)^\s*%end\s*^\s*%end\b', xm)
    group_body = group_match.group(1) if group_match else ''
    init_guard = re.search(
        r'if\s*\(\s*privacyAWENetworkServiceClass\s*&&\s*class_getClassMethod\(\s*'
        r'privacyAWENetworkServiceClass\s*,\s*@selector\('+re.escape(selector_name)+r'\)\)\s*\)\s*'
        r'\{\s*%init\('+re.escape(group_name)+r'\);\s*\}', first_ctor_body)
    check(group_match and method_signature in group_body
          and 'DYYYTryBlockPrivacyNetworkRequest(URLString, completion)' in group_body and '%orig' in group_body
          and init_guard and xm.count(method_signature) == 1,
          selector_name+' 41.5 headers 路由存在且按类方法运行时门控')

network_header = (r/'Sources/Core/AwemeHeaders.h').read_text()
check(all(method in network_header for method in (
          '+ (id)postWithURLString:(NSString *)URLString params:(id)params headers:(id)headers completion:(id)completion;',
          '+ (id)getWithURLString:(NSString *)URLString params:(id)params headers:(id)headers completion:(id)completion;'))
      and all(selector in network_header for selector in (
          'requestWithURLString:(NSString *)URLString params:(id)params method:(id)method completion:(id)completion;',
          'postWithURLString:(NSString *)URLString params:(id)params headerField:(id)headerField completion:(id)completion;',
          'getWithURLString:(NSString *)URLString params:(id)params headerField:(id)headerField completion:(id)completion;',
          'requestForJSONWithURL:(NSString *)url',
          'requestForJSONWithResponse:(NSString *)url',
          'requestForBinaryWithResponse:(NSString *)url')),
      'AwemeHeaders 保留 headers 路由与显式 legacy 编译期签名')

manager_group = re.search(
    r'(?ms)^%group DYYYTTNetworkManagerPrivacyLegacy\s+%hook TTNetworkManager\b(.*?)^\s*%end\s*^\s*%end\b', xm)
manager_body = manager_group.group(1) if manager_group else ''
manager_specs = tuple(spec for spec in privacy_legacy_specs if spec[1] == 'TTNetworkManager')
manager_selectors = tuple(spec[3] for spec in manager_specs)
manager_setup_start = first_ctor_body.find('Class privacyTTNetworkManagerClass')
manager_setup_end = first_ctor_body.find('Class plusButtonOverlayClass', manager_setup_start)
manager_setup = first_ctor_body[manager_setup_start:manager_setup_end] if manager_setup_start >= 0 and manager_setup_end >= 0 else ''
manager_if = manager_setup.find('if (')
manager_condition_end = manager_setup.find('{', manager_if)
manager_condition = manager_setup[manager_if:manager_condition_end] if manager_if >= 0 and manager_condition_end >= 0 else ''
manager_guard = ('privacyTTNetworkManagerClass = objc_getClass("TTNetworkManager")' in manager_setup
                 and 'privacyTTNetworkManagerClass &&' in manager_condition
                 and all(re.search(r'class_getInstanceMethod\(privacyTTNetworkManagerClass,\s*@selector\('+re.escape(selector)+r'\)\)', manager_condition)
                         for selector in manager_selectors)
                 and '%init(DYYYTTNetworkManagerPrivacyLegacy);' in manager_setup)
manager_methods = ('- (id)requestForJSONWithURL:', '- (id)requestForJSONWithResponse:', '- (id)requestForBinaryWithResponse:')
check(manager_group and all(method in manager_body for method in manager_methods)
      and manager_guard and xm.count('%init(DYYYTTNetworkManagerPrivacyLegacy)') == 1,
      '旧 TTNetworkManager 三方法仅在类与全部实例方法存在时安装')

privacy_lower_guard = re.search(
    r'static BOOL DYYYShouldSkipPrivacyRecordTaskStart\(id task\)\s*\{(.*?)^\}', xm, re.S | re.M)
def privacy_hook_body(class_name):
    match = re.search(r'(?ms)^%hook '+re.escape(class_name)+r'\b(.*?)^\s*%end\b', xm)
    return match.group(1) if match else ''
privacy_task_hooks = {name: privacy_hook_body(name) for name in
                      ('TTHttpTask','TTHttpTaskChromium','TTConcurrentHttpTask','NSURLSessionTask')}
privacy_session_hook = privacy_hook_body('NSURLSession')
check(privacy_lower_guard and 'isTaskMarkedForBlocking:task' in privacy_lower_guard.group(1)
      and 'shouldBlockRequestObject:task' in privacy_lower_guard.group(1)
      and 'cancelTaskIfPossible:task' in privacy_lower_guard.group(1)
      and '- (void)resume' in privacy_task_hooks['TTHttpTask']
      and 'DYYYShouldSkipPrivacyRecordTaskStart(self)' in privacy_task_hooks['TTHttpTask']
      and all(selector in privacy_task_hooks['TTHttpTaskChromium'] for selector in
              ('- (void)runRequestFiltersAndStart', '- (void)resume'))
      and privacy_task_hooks['TTHttpTaskChromium'].count('DYYYShouldSkipPrivacyRecordTaskStart(self)') == 2
      and '- (void)resume' in privacy_task_hooks['TTConcurrentHttpTask']
      and 'DYYYShouldSkipPrivacyRecordTaskStart(self)' in privacy_task_hooks['TTConcurrentHttpTask']
      and '- (void)resume' in privacy_task_hooks['NSURLSessionTask']
      and 'DYYYShouldSkipPrivacyRecordTaskStart(self)' in privacy_task_hooks['NSURLSessionTask']
      and 'markTaskForBlockingIfNeeded:task requestObject:url' in privacy_session_hook
      and 'markTaskForBlockingIfNeeded:task requestObject:request' in privacy_session_hook
      and 'shouldBlockURLString:URLString' in xm
      and 'invokeCancelledCompletionIfPossible:completion' in xm,
      'URL 匹配、取消回调及 TT/NSURLSession 下层防护保留')
check('requestWithNetworkProvider:' not in xm and 'requestConfigBlock:' not in xm,
      '未猜测 provider/config-block 网络入口')
print('Maintenance structural checks passed; native tests and device verification are separate.')
