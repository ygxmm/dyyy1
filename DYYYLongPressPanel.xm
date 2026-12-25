#import "AwemeHeaders.h"
#import "DYYYBottomAlertView.h"
#import "DYYYConfirmCloseView.h"
#import "DYYYCustomInputView.h"
#import "DYYYFilterSettingsView.h"
#import "DYYYKeywordListView.h"
#import "DYYYManager.h"
#import "DYYYLikeLongPressSave.h"
#import "DYYYToast.h"
#import "DYYYUtils.h"

// MARK: - 过滤用户标识

// 优先读“昵称|标识”，兼容旧记录的连字符分隔。
static NSString *DYYYLongPressFilterUserTokenFromStoredEntry(NSString *entry) {
    NSString *token = [entry stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    NSRange canonicalSeparatorRange = [token rangeOfString:@"|" options:NSBackwardsSearch];
    if (canonicalSeparatorRange.location != NSNotFound) {
        token = NSMaxRange(canonicalSeparatorRange) < token.length
                    ? [[token substringFromIndex:NSMaxRange(canonicalSeparatorRange)]
                          stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]]
                    : @"";
    } else {
        NSRange legacySeparatorRange = [token rangeOfString:@"-" options:NSBackwardsSearch];
        if (legacySeparatorRange.location != NSNotFound) {
            token = NSMaxRange(legacySeparatorRange) < token.length
                        ? [[token substringFromIndex:NSMaxRange(legacySeparatorRange)]
                              stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]]
                        : @"";
        }
    }
    return token;
}

static BOOL DYYYLongPressFilterUserEntryMatchesAuthor(NSString *entry, AWEUserModel *author) {
    NSString *storedToken = DYYYLongPressFilterUserTokenFromStoredEntry(entry);
    if (storedToken.length == 0 || !author) {
        return NO;
    }

    NSString *userID = [author.userID stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (userID.length > 0 &&
        ([storedToken isEqualToString:userID] ||
         [storedToken isEqualToString:[@"uid:" stringByAppendingString:userID]])) {
        return YES;
    }

    NSString *shortID = [author.shortID stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    return shortID.length > 0 &&
           ([storedToken isEqualToString:shortID] ||
            [storedToken isEqualToString:[@"short:" stringByAppendingString:shortID]]);
}

static NSString *DYYYLongPressFilterUserStoredEntry(AWEUserModel *author) {
    if (!author) {
        return nil;
    }

    NSString *nickname = author.nickname.length > 0 ? author.nickname : @"未知用户";
    NSString *userID = [author.userID stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (userID.length > 0) {
        return [NSString stringWithFormat:@"%@|uid:%@", nickname, userID];
    }

    NSString *shortID = [author.shortID stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
    if (shortID.length > 0) {
        return [NSString stringWithFormat:@"%@|short:%@", nickname, shortID];
    }

    return nil;
}

static NSString *DYYYLongPressFilterUserDisplayID(AWEUserModel *author) {
    if (author.userID.length > 0) {
        return author.userID;
    }
    return author.shortID ?: @"";
}

// MARK: - 当前图片和过滤弹窗

// 图集页码从 1 开始，越界时回退到首图。
static AWEImageAlbumImageModel *DYYYLongPressCurrentAlbumImage(AWEAwemeModel *model) {
    NSInteger index = model.currentImageIndex;
    NSArray<AWEImageAlbumImageModel *> *images = model.albumImages;
    if (index > 0 && (NSUInteger)index <= images.count) return images[(NSUInteger)index - 1];
    return images.firstObject;
}

static void DYYYLongPressDismissPanelThen(void (^action)(void)) {
    void (^work)(void) = ^{
      if (action) {
          action();
      }
    };
    AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
    if (panelManager && [panelManager respondsToSelector:@selector(dismissWithAnimation:completion:)]) {
        [panelManager dismissWithAnimation:YES completion:work];
        return;
    }
    work();
}

static void DYYYLongPressShowFilterUserList(NSArray *userArray) {
    DYYYKeywordListView *keywordListView = [[DYYYKeywordListView alloc] initWithTitle:@"过滤用户列表" keywords:userArray];
    keywordListView.addItemTitle = @"添加用户UID";
    keywordListView.editItemTitle = @"编辑用户";
    keywordListView.inputPlaceholder = @"请输入用户UID";
    keywordListView.onConfirm = ^(NSArray *users) {
      NSString *userString = [users componentsJoinedByString:@","];
      [[NSUserDefaults standardUserDefaults] setObject:userString forKey:@"DYYYFilterUsers"];
      [DYYYUtils showToast:@"过滤用户列表已更新"];
    };
    [keywordListView show];
}

static void DYYYLongPressPresentFilterUserAlert(AWEUserModel *author) {
    NSString *nickname = author.nickname ?: @"未知用户";
    NSString *displayID = DYYYLongPressFilterUserDisplayID(author);
    NSString *currentUserFilter = DYYYLongPressFilterUserStoredEntry(author);
    if (currentUserFilter.length == 0) {
        [DYYYUtils showToast:@"无法获取该用户的有效ID"];
        return;
    }

    NSString *savedUsers = [[NSUserDefaults standardUserDefaults] objectForKey:@"DYYYFilterUsers"] ?: @"";
    NSArray *userArray = [savedUsers length] > 0 ? [savedUsers componentsSeparatedByString:@","] : @[];
    BOOL userExists = NO;
    for (NSString *userInfo in userArray) {
        if (DYYYLongPressFilterUserEntryMatchesAuthor(userInfo, author)) {
            userExists = YES;
            break;
        }
    }
    NSString *actionButtonText = userExists ? @"取消过滤" : @"添加过滤";
    [DYYYBottomAlertView showAlertWithTitle:@"过滤用户视频"
        message:[NSString stringWithFormat:@"用户: %@ (ID: %@)", nickname, displayID]
        avatarURL:nil
        cancelButtonText:@"管理过滤列表"
        confirmButtonText:actionButtonText
        cancelAction:^{
          DYYYLongPressShowFilterUserList(userArray);
        }
        closeAction:nil
        confirmAction:^{
          NSMutableArray *updatedUsers = [NSMutableArray arrayWithArray:userArray];
          if (userExists) {
              NSMutableArray *toRemove = [NSMutableArray array];
              for (NSString *userInfo in updatedUsers) {
                  if (DYYYLongPressFilterUserEntryMatchesAuthor(userInfo, author)) {
                      [toRemove addObject:userInfo];
                  }
              }
              [updatedUsers removeObjectsInArray:toRemove];
              [DYYYUtils showToast:@"已从过滤列表中移除此用户"];
          } else {
              [updatedUsers addObject:currentUserFilter];
              [DYYYUtils showToast:@"已添加此用户到过滤列表"];
          }
          NSString *updatedUserString = [updatedUsers componentsJoinedByString:@","];
          [[NSUserDefaults standardUserDefaults] setObject:updatedUserString forKey:@"DYYYFilterUsers"];
        }];
}

static void DYYYLongPressPresentFilterKeywordPanel(NSString *descText, NSString *propName) {
    DYYYFilterSettingsView *filterView = [[DYYYFilterSettingsView alloc] initWithTitle:@"过滤关键词调整" text:descText propName:propName];
    filterView.onConfirm = ^(NSString *selectedText) {
      if (selectedText.length > 0) {
          NSString *currentKeywords = [[NSUserDefaults standardUserDefaults] objectForKey:@"DYYYFilterKeywords"] ?: @"";
          NSString *newKeywords;
          if (currentKeywords.length > 0) {
              newKeywords = [NSString stringWithFormat:@"%@,%@", currentKeywords, selectedText];
          } else {
              newKeywords = selectedText;
          }
          [[NSUserDefaults standardUserDefaults] setObject:newKeywords forKey:@"DYYYFilterKeywords"];
          [DYYYUtils showToast:[NSString stringWithFormat:@"已添加过滤词: %@", selectedText]];
      }
    };
    filterView.onKeywordFilterTap = ^{
      NSString *savedKeywords = [[NSUserDefaults standardUserDefaults] objectForKey:@"DYYYFilterKeywords"] ?: @"";
      NSArray *keywordArray = [savedKeywords length] > 0 ? [savedKeywords componentsSeparatedByString:@","] : @[];
      DYYYKeywordListView *keywordListView = [[DYYYKeywordListView alloc] initWithTitle:@"设置过滤关键词" keywords:keywordArray];
      keywordListView.onConfirm = ^(NSArray *keywords) {
        NSString *keywordString = [keywords componentsJoinedByString:@","];
        [[NSUserDefaults standardUserDefaults] setObject:keywordString forKey:@"DYYYFilterKeywords"];
        [DYYYUtils showToast:@"过滤关键词已更新"];
      };
      [keywordListView show];
    };
    [filterView show];
}

// MARK: - 原生菜单筛选

// 精简模式直接舍弃原分组。仅新版面板复制 isModern，经典面板保留原生默认值。
static NSArray *DYYYLongPressFilterOriginalGroups(NSArray *originalArray, BOOL simplifyPanel, BOOL modern) {
    if (simplifyPanel) {
        originalArray = @[];
    } else {
        NSString *hidePanelItems = DYYYGetString(@"DYYYHidePanelItems");
        NSMutableSet<NSString *> *hideItemsLowerSet = [NSMutableSet set];

        if (hidePanelItems && hidePanelItems.length > 0) {
            NSString *normalizedItems = [hidePanelItems stringByReplacingOccurrencesOfString:@"，" withString:@","];
            NSArray *items = [normalizedItems componentsSeparatedByString:@","];
            for (NSString *item in items) {
                NSString *trimmedItem = [item stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                if (trimmedItem.length > 0) {
                    [hideItemsLowerSet addObject:[trimmedItem lowercaseString]];
                }
            }
        }

        if (hideItemsLowerSet.count > 0) {
            NSMutableArray *modifiedOriginalGroups = [NSMutableArray array];

            for (id group in originalArray) {
                if ([group isKindOfClass:%c(AWELongPressPanelViewGroupModel)]) {
                    AWELongPressPanelViewGroupModel *groupModel = (AWELongPressPanelViewGroupModel *)group;
                    NSMutableArray *filteredGroupArr = [NSMutableArray array];

                    for (id item in groupModel.groupArr) {
                        if ([item isKindOfClass:%c(AWELongPressPanelBaseViewModel)]) {
                            AWELongPressPanelBaseViewModel *viewModel = (AWELongPressPanelBaseViewModel *)item;
                            NSString *descString = viewModel.describeString;

                            BOOL shouldHide = NO;
                            if (descString && descString.length > 0) {
                                NSString *descLower = [descString lowercaseString];

                                // 先匹配完整标题，再检查标题和隐藏词是否互相包含。
                                if ([hideItemsLowerSet containsObject:descLower]) {
                                    shouldHide = YES;
                                } else {
                                    for (NSString *hideItemLower in hideItemsLowerSet) {
                                        if ([descLower containsString:hideItemLower] || [hideItemLower containsString:descLower]) {
                                            shouldHide = YES;
                                            break;
                                        }
                                    }
                                }
                            }

                            if (!shouldHide) {
                                [filteredGroupArr addObject:item];
                            }
                        } else {
                            [filteredGroupArr addObject:item];
                        }
                    }

                    if (filteredGroupArr.count > 0) {
                        AWELongPressPanelViewGroupModel *filteredGroup = [[%c(AWELongPressPanelViewGroupModel) alloc] init];
                        filteredGroup.groupType = groupModel.groupType;
                        if (modern) filteredGroup.isModern = groupModel.isModern;
                        filteredGroup.groupArr = filteredGroupArr;
                        [modifiedOriginalGroups addObject:filteredGroup];
                    }
                } else {
                    [modifiedOriginalGroups addObject:group];
                }
            }
            originalArray = modifiedOriginalGroups;
        }
    }
    return originalArray;
}

// MARK: - 两种面板共用的菜单项

struct DYYYLongPressMenuOptions {
    BOOL enableSaveVideo;
    BOOL enableSaveCover;
    BOOL enableSaveAudio;
    BOOL enableSaveCurrentImage;
    BOOL enableSaveAllImages;
    BOOL enableCopyText;
    BOOL enableCopyLink;
    BOOL enableApiDownload;
    BOOL enableFilterUser;
    BOOL enableFilterKeyword;
    BOOL enableTimerClose;
    BOOL enableCreateVideo;
    BOOL hasAnyFeatureEnabled;
};

static DYYYLongPressMenuOptions DYYYLongPressReadMenuOptions(void) {
    DYYYLongPressMenuOptions options = {};
    options.enableSaveVideo = DYYYGetBool(@"DYYYLongPressSaveVideo");
    options.enableSaveCover = DYYYGetBool(@"DYYYLongPressSaveCover");
    options.enableSaveAudio = DYYYGetBool(@"DYYYLongPressSaveAudio");
    options.enableSaveCurrentImage = DYYYGetBool(@"DYYYLongPressSaveCurrentImage");
    options.enableSaveAllImages = DYYYGetBool(@"DYYYLongPressSaveAllImages");
    options.enableCopyText = DYYYGetBool(@"DYYYLongPressCopyText");
    options.enableCopyLink = DYYYGetBool(@"DYYYLongPressCopyLink");
    options.enableApiDownload = DYYYGetBool(@"DYYYLongPressApiDownload");
    options.enableFilterUser = DYYYGetBool(@"DYYYLongPressFilterUser");
    options.enableFilterKeyword = DYYYGetBool(@"DYYYLongPressFilterTitle");
    options.enableTimerClose = DYYYGetBool(@"DYYYLongPressTimerClose");
    options.enableCreateVideo = DYYYGetBool(@"DYYYLongPressCreateVideo");

    options.hasAnyFeatureEnabled =
        options.enableSaveVideo || options.enableSaveCover || options.enableSaveAudio ||
        options.enableSaveCurrentImage || options.enableSaveAllImages || options.enableCopyText ||
        options.enableCopyLink || options.enableApiDownload || options.enableFilterUser ||
        options.enableFilterKeyword || options.enableTimerClose || options.enableCreateVideo;
    return options;
}

// 显式传入 decltype(self)，保留两种控制器的类型和 ARC 限定。动作触发时再读作品，不缓存模型。
template <typename Controller>
static void DYYYLongPressAppendMenuItems(Controller self, NSMutableArray *viewModels, const DYYYLongPressMenuOptions &options) {
    BOOL isNewLivePhoto = (self.awemeModel.video && self.awemeModel.animatedImageVideoInfo != nil);

    // 普通视频和新版实况共用保存开关，按作品类型显示其一。
    if (options.enableSaveVideo && self.awemeModel.awemeType != 68 && !isNewLivePhoto) {
        AWELongPressPanelBaseViewModel *downloadViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        downloadViewModel.awemeModel = self.awemeModel;
        downloadViewModel.actionType = 666;
        downloadViewModel.duxIconName = @"ic_boxarrowdownhigh_outlined";
        downloadViewModel.describeString = @"保存视频";
        downloadViewModel.action = ^{
          DYYYSaveMenuMedia(self.awemeModel, DYYYMenuMediaSaveVideo);
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:downloadViewModel];
    }

    if (options.enableSaveVideo && self.awemeModel.awemeType != 68 && isNewLivePhoto) {
        AWELongPressPanelBaseViewModel *livePhotoViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        livePhotoViewModel.awemeModel = self.awemeModel;
        livePhotoViewModel.actionType = 679;
        livePhotoViewModel.duxIconName = @"ic_boxarrowdownhigh_outlined";
        livePhotoViewModel.describeString = @"保存实况";
        livePhotoViewModel.action = ^{
          DYYYSaveMenuMedia(self.awemeModel, DYYYMenuMediaSaveCurrent);
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:livePhotoViewModel];
    }

    // 图集按当前页区分静图与实况。
    if (options.enableSaveCurrentImage && self.awemeModel.awemeType == 68 && self.awemeModel.albumImages.count > 0) {
        AWELongPressPanelBaseViewModel *imageViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        imageViewModel.awemeModel = self.awemeModel;
        imageViewModel.actionType = 669;
        imageViewModel.duxIconName = @"ic_boxarrowdownhigh_outlined";

        if (self.awemeModel.albumImages.count == 1) {
            imageViewModel.describeString = @"保存图片";
        } else {
            imageViewModel.describeString = @"保存当前图片";
        }

        AWEImageAlbumImageModel *currimge = DYYYLongPressCurrentAlbumImage(self.awemeModel);
        if (currimge.clipVideo != nil || self.awemeModel.isLivePhoto) {
            if (self.awemeModel.albumImages.count == 1) {
                imageViewModel.describeString = @"保存实况";
            } else {
                imageViewModel.describeString = @"保存当前实况";
            }
        }
        imageViewModel.action = ^{
          DYYYSaveMenuMedia(self.awemeModel, DYYYMenuMediaSaveCurrent);
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:imageViewModel];
    }

    if (options.enableSaveAllImages && self.awemeModel.awemeType == 68 && self.awemeModel.albumImages.count > 1) {
        AWELongPressPanelBaseViewModel *allImagesViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        allImagesViewModel.awemeModel = self.awemeModel;
        allImagesViewModel.actionType = 670;
        allImagesViewModel.duxIconName = @"ic_boxarrowdownhigh_outlined";
        allImagesViewModel.describeString = @"保存所有图片";
        // 图集中任一页带视频时，整组按钮标为“保存所有实况”。
        BOOL hasLivePhoto = NO;
        for (AWEImageAlbumImageModel *imageModel in self.awemeModel.albumImages) {
            if (imageModel.clipVideo != nil) {
                hasLivePhoto = YES;
                break;
            }
        }
        if (hasLivePhoto) {
            allImagesViewModel.describeString = @"保存所有实况";
        }
        allImagesViewModel.action = ^{
          DYYYSaveMenuMedia(self.awemeModel, DYYYMenuMediaSaveAll);
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:allImagesViewModel];
    }

    // 接口保存还需要已配置的解析地址。
    NSString *apiKey = [[NSUserDefaults standardUserDefaults] objectForKey:@"DYYYInterfaceDownload"];
    if (options.enableApiDownload && apiKey.length > 0) {
        AWELongPressPanelBaseViewModel *apiDownload = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        apiDownload.awemeModel = self.awemeModel;
        apiDownload.actionType = 673;
        apiDownload.duxIconName = @"ic_cloudarrowdown_outlined_20";
        apiDownload.describeString = @"接口保存";
        apiDownload.action = ^{
          NSString *shareLink = [self.awemeModel valueForKey:@"shareURL"];
          if (shareLink.length == 0) {
              [DYYYUtils showToast:@"无法获取分享链接"];
              return;
          }
          [DYYYManager parseAndDownloadVideoWithShareLink:shareLink apiKey:apiKey
                                       albumDescription:[DYYYManager albumDescriptionForAwemeModel:self.awemeModel]];
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:apiDownload];
    }

    if (options.enableSaveCover && self.awemeModel.awemeType != 68) {
        AWELongPressPanelBaseViewModel *coverViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        coverViewModel.awemeModel = self.awemeModel;
        coverViewModel.actionType = 667;
        coverViewModel.duxIconName = @"ic_boxarrowdownhigh_outlined";
        coverViewModel.describeString = @"保存封面";
        coverViewModel.action = ^{
          DYYYSaveMenuMedia(self.awemeModel, DYYYMenuMediaSaveCover);
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:coverViewModel];
    }

    if (options.enableSaveAudio) {
        AWELongPressPanelBaseViewModel *audioViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        audioViewModel.awemeModel = self.awemeModel;
        audioViewModel.actionType = 668;
        audioViewModel.duxIconName = @"ic_boxarrowdownhigh_outlined";
        audioViewModel.describeString = @"保存音频";
        audioViewModel.action = ^{
          AWEAwemeModel *awemeModel = self.awemeModel;
          AWEMusicModel *musicModel = awemeModel.music;
          if (musicModel && musicModel.playURL && musicModel.playURL.originURLList.count > 0) {
              NSURL *url = [NSURL URLWithString:musicModel.playURL.originURLList.firstObject];
              [DYYYManager downloadMedia:url mediaType:MediaTypeAudio audio:nil
                       albumDescription:[DYYYManager albumDescriptionForAwemeModel:awemeModel] completion:nil];
          }
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:audioViewModel];
    }

    // 制作视频沿用图集原始顺序。
    if (options.enableCreateVideo && self.awemeModel.awemeType == 68) {
        AWELongPressPanelBaseViewModel *createVideoViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        createVideoViewModel.awemeModel = self.awemeModel;
        createVideoViewModel.actionType = 677;
        createVideoViewModel.duxIconName = @"ic_videosearch_outlined_20";
        createVideoViewModel.describeString = @"制作视频";
        createVideoViewModel.action = ^{
          AWEAwemeModel *awemeModel = self.awemeModel;

          [DYYYManager createVideoFromAlbumImages:awemeModel.albumImages music:awemeModel.music];

          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:createVideoViewModel];
    }

    if (options.enableCopyText) {
        AWELongPressPanelBaseViewModel *copyText = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        copyText.awemeModel = self.awemeModel;
        copyText.actionType = 671;
        copyText.duxIconName = @"ic_xiaoxihuazhonghua_outlined";
        copyText.describeString = @"复制文案";
        copyText.action = ^{
          NSString *descText = [self.awemeModel valueForKey:@"descriptionString"];
          [[UIPasteboard generalPasteboard] setString:descText];
          [DYYYToast showSuccessToastWithMessage:@"文案已复制"];
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:copyText];
    }

    if (options.enableCopyLink) {
        AWELongPressPanelBaseViewModel *copyShareLink = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        copyShareLink.awemeModel = self.awemeModel;
        copyShareLink.actionType = 672;
        copyShareLink.duxIconName = @"ic_share_outlined";
        copyShareLink.describeString = @"复制链接";
        copyShareLink.action = ^{
          NSString *shareLink = [self.awemeModel valueForKey:@"shareURL"];
          NSString *cleanedURL = cleanShareURL(shareLink);
          [[UIPasteboard generalPasteboard] setString:cleanedURL];
          [DYYYToast showSuccessToastWithMessage:@"分享链接已复制"];
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
        };
        [viewModels addObject:copyShareLink];
    }

    // 先取要过滤的内容，收起长按面板后再显示设置。
    if (options.enableFilterUser) {
        AWELongPressPanelBaseViewModel *filterKeywords = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        filterKeywords.awemeModel = self.awemeModel;
        filterKeywords.actionType = 674;
        filterKeywords.duxIconName = @"ic_userban_outlined_20";
        filterKeywords.describeString = @"过滤用户";
        filterKeywords.action = ^{
          AWEUserModel *author = self.awemeModel.author;
          DYYYLongPressDismissPanelThen(^{
            DYYYLongPressPresentFilterUserAlert(author);
          });
        };
        [viewModels addObject:filterKeywords];
    }

    if (options.enableFilterKeyword) {
        AWELongPressPanelBaseViewModel *filterKeywords = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        filterKeywords.awemeModel = self.awemeModel;
        filterKeywords.actionType = 675;
        filterKeywords.duxIconName = @"ic_funnel_outlined_20";
        filterKeywords.describeString = @"过滤文案";
        filterKeywords.action = ^{
          NSString *descText = [self.awemeModel valueForKey:@"descriptionString"];
          NSString *propName = nil;
          if (self.awemeModel.propGuideV2) {
              propName = self.awemeModel.propGuideV2.propName;
          }
          DYYYLongPressDismissPanelThen(^{
            DYYYLongPressPresentFilterKeywordPanel(descText, propName);
          });
        };
        [viewModels addObject:filterKeywords];
    }

    if (options.enableTimerClose) {
        AWELongPressPanelBaseViewModel *timerCloseViewModel = [[%c(AWELongPressPanelBaseViewModel) alloc] init];
        timerCloseViewModel.awemeModel = self.awemeModel;
        timerCloseViewModel.actionType = 676;
        timerCloseViewModel.duxIconName = @"ic_c_alarm_outlined";
        // 显示时决定按钮标题，点击时重新判断任务是否仍有效。
        NSNumber *shutdownTime = [[NSUserDefaults standardUserDefaults] objectForKey:@"DYYYTimerShutdownTime"];
        BOOL hasActiveTimer = shutdownTime != nil && [shutdownTime doubleValue] > [[NSDate date] timeIntervalSince1970];
        timerCloseViewModel.describeString = hasActiveTimer ? @"取消定时" : @"定时关闭";
        timerCloseViewModel.action = ^{
          AWELongPressPanelManager *panelManager = [%c(AWELongPressPanelManager) shareInstance];
          [panelManager dismissWithAnimation:YES completion:nil];
          NSNumber *shutdownTime = [[NSUserDefaults standardUserDefaults] objectForKey:@"DYYYTimerShutdownTime"];
          BOOL hasActiveTimer = shutdownTime != nil && [shutdownTime doubleValue] > [[NSDate date] timeIntervalSince1970];
          if (hasActiveTimer) {
              [[NSUserDefaults standardUserDefaults] removeObjectForKey:@"DYYYTimerShutdownTime"];
              [DYYYUtils showToast:@"已取消定时关闭任务"];
              return;
          }
          NSInteger defaultMinutes = [[NSUserDefaults standardUserDefaults] integerForKey:@"DYYYTimerCloseMinutes"];
          if (defaultMinutes <= 0) {
              defaultMinutes = 5;
          }
          NSString *defaultText = [NSString stringWithFormat:@"%ld", (long)defaultMinutes];
          DYYYCustomInputView *inputView = [[DYYYCustomInputView alloc] initWithTitle:@"设置定时关闭时间" defaultText:defaultText placeholder:@"请输入关闭时间(单位:分钟)"];
          inputView.onConfirm = ^(NSString *inputText) {
            NSInteger minutes = [inputText integerValue];
            if (minutes <= 0) {
                minutes = 5;
            }
            [[NSUserDefaults standardUserDefaults] setInteger:minutes forKey:@"DYYYTimerCloseMinutes"];
            NSInteger seconds = minutes * 60;
            NSTimeInterval shutdownTimeValue = [[NSDate date] timeIntervalSince1970] + seconds;
            [[NSUserDefaults standardUserDefaults] setObject:@(shutdownTimeValue) forKey:@"DYYYTimerShutdownTime"];
            [DYYYUtils showToast:[NSString stringWithFormat:@"抖音将在%ld分钟后关闭...", (long)minutes]];
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(seconds * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
              NSNumber *currentShutdownTime = [[NSUserDefaults standardUserDefaults] objectForKey:@"DYYYTimerShutdownTime"];
              if (currentShutdownTime != nil && [currentShutdownTime doubleValue] <= [[NSDate date] timeIntervalSince1970]) {
                  [[NSUserDefaults standardUserDefaults] removeObjectForKey:@"DYYYTimerShutdownTime"];
                  // 到时只提示确认，不直接退出。
                  DYYYConfirmCloseView *confirmView = [[DYYYConfirmCloseView alloc] initWithTitle:@"定时关闭" message:@"定时关闭时间已到，是否关闭抖音？"];
                  [confirmView show];
              }
            });
          };
          [inputView show];
        };
        [viewModels addObject:timerCloseViewModel];
    }
}

// MARK: - 新版长按面板

%hook AWELongPressPanelViewGroupModel
%property(nonatomic, assign) BOOL isDYYYCustomGroup;
%end

%hook AWEModernLongPressPanelTableViewController
- (NSArray *)dataArray {
    BOOL simplifyPanel = DYYYGetBool(@"DYYYSimplifyLongPressPanel");

    NSArray *originalArray = %orig;
    if (!originalArray) {
        originalArray = @[];
    }

    originalArray = DYYYLongPressFilterOriginalGroups(originalArray, simplifyPanel, YES);

    DYYYLongPressMenuOptions options = DYYYLongPressReadMenuOptions();
    if (!options.hasAnyFeatureEnabled) {
        return originalArray;
    }

    NSMutableArray *viewModels = [NSMutableArray array];
    DYYYLongPressAppendMenuItems<decltype(self)>(self, viewModels, options);

    // 新版最多分两行，自定义组排在原分组前。
    NSMutableArray *customGroups = [NSMutableArray array];
    NSInteger totalButtons = viewModels.count;

    NSInteger firstRowCount = 0;
    NSInteger secondRowCount = 0;

    if (totalButtons <= 2) {
        firstRowCount = totalButtons;
    } else if (totalButtons <= 4) {
        firstRowCount = totalButtons / 2;
        secondRowCount = totalButtons - firstRowCount;
    } else if (totalButtons <= 5) {
        firstRowCount = 3;
        secondRowCount = totalButtons - firstRowCount;
    } else if (totalButtons <= 8) {
        firstRowCount = 4;
        secondRowCount = totalButtons - firstRowCount;
    } else {
        firstRowCount = 5;
        secondRowCount = totalButtons - firstRowCount;
    }

    if (firstRowCount > 0) {
        NSArray<AWELongPressPanelBaseViewModel *> *firstRowButtons = [viewModels subarrayWithRange:NSMakeRange(0, firstRowCount)];
        AWELongPressPanelViewGroupModel *firstRowGroup = [[%c(AWELongPressPanelViewGroupModel) alloc] init];
        firstRowGroup.isDYYYCustomGroup = YES;
        firstRowGroup.groupType = (firstRowCount <= 3) ? 11 : 12;
        firstRowGroup.isModern = YES;
        firstRowGroup.groupArr = firstRowButtons;
        [customGroups addObject:firstRowGroup];
    }

    if (secondRowCount > 0) {
        NSArray<AWELongPressPanelBaseViewModel *> *secondRowButtons = [viewModels subarrayWithRange:NSMakeRange(firstRowCount, secondRowCount)];
        AWELongPressPanelViewGroupModel *secondRowGroup = [[%c(AWELongPressPanelViewGroupModel) alloc] init];
        secondRowGroup.isDYYYCustomGroup = YES;
        secondRowGroup.groupType = (secondRowCount <= 3) ? 11 : 12;
        secondRowGroup.isModern = YES;
        secondRowGroup.groupArr = secondRowButtons;
        [customGroups addObject:secondRowGroup];
    }

    return [customGroups arrayByAddingObjectsFromArray:originalArray];
}
%end

// 横向设置行均分宽度，原生分组沿用默认尺寸。
%hook AWEModernLongPressHorizontalSettingCell
- (CGSize)collectionView:(UICollectionView *)collectionView layout:(UICollectionViewLayout *)layout sizeForItemAtIndexPath:(NSIndexPath *)indexPath {
    if (self.longPressViewGroupModel && [self.longPressViewGroupModel isDYYYCustomGroup]) {
        if (self.dataArray && indexPath.item < self.dataArray.count) {
            CGFloat totalWidth = collectionView.bounds.size.width;
            NSInteger itemCount = self.dataArray.count;
            CGFloat itemWidth = totalWidth / itemCount;
            return CGSizeMake(itemWidth, 73);
        }
        return CGSizeMake(73, 73);
    }
    return %orig;
}
%end

// 交互行先扣除按钮间距，再均分剩余宽度。
%hook AWEModernLongPressInteractiveCell
- (CGSize)collectionView:(UICollectionView *)collectionView layout:(UICollectionViewLayout *)layout sizeForItemAtIndexPath:(NSIndexPath *)indexPath {
    if (self.longPressViewGroupModel && [self.longPressViewGroupModel isDYYYCustomGroup]) {
        if (self.dataArray && indexPath.item < self.dataArray.count) {
            NSInteger itemCount = self.dataArray.count;
            CGFloat totalWidth = collectionView.bounds.size.width - 12 * (itemCount - 1);
            CGFloat itemWidth = totalWidth / itemCount;
            return CGSizeMake(itemWidth, 73);
        }
        return CGSizeMake(73, 73);
    }
    return %orig;
}
%end

// MARK: - 经典长按面板

%hook AWELongPressPanelTableViewController
- (NSArray *)dataArray {
    NSArray *originalArray = %orig;
    if (!originalArray) {
        originalArray = @[];
    }
    // 仅经典面板在作者昵称缺失时保留原始数据源。
    if (!self.awemeModel.author.nickname) {
        return originalArray;
    }

    BOOL simplifyPanel = DYYYGetBool(@"DYYYSimplifyLongPressPanel");

    originalArray = DYYYLongPressFilterOriginalGroups(originalArray, simplifyPanel, NO);

    DYYYLongPressMenuOptions options = DYYYLongPressReadMenuOptions();
    if (!options.hasAnyFeatureEnabled) {
        return originalArray;
    }

    // 经典面板先创建单个分组，再填入菜单项。
    AWELongPressPanelViewGroupModel *newGroupModel = [[%c(AWELongPressPanelViewGroupModel) alloc] init];
    newGroupModel.groupType = 0;
    NSMutableArray *viewModels = [NSMutableArray array];
    DYYYLongPressAppendMenuItems<decltype(self)>(self, viewModels, options);

    newGroupModel.groupArr = viewModels;

    // 即使没有适用的菜单项，也保留首位自定义组。
    if (originalArray.count > 0) {
        NSMutableArray *resultArray = [originalArray mutableCopy];
        [resultArray insertObject:newGroupModel atIndex:0];
        return [resultArray copy];
    } else {
        return @[ newGroupModel ];
    }
}
%end

// MARK: - 评论分享栏

%hook AWEIMCommentShareUserHorizontalCollectionViewCell

- (void)layoutSubviews {
    %orig;

    if ([[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentShareToFriends"]) {
        self.hidden = YES;
    } else {
        self.hidden = NO;
    }
}

%end

%hook AWEIMCommentShareUserHorizontalSectionController

- (CGSize)sizeForItemAtIndex:(NSInteger)index model:(id)model collectionViewSize:(CGSize)size {
    if ([[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentShareToFriends"]) {
        return CGSizeZero;
    }
    return %orig;
}

- (void)configCell:(id)cell index:(NSInteger)index model:(id)model {
    if ([[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentShareToFriends"]) {
        return;
    }
    %orig;
}

%end

%ctor {

    if ([[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYUserAgreementAccepted"]) {
        %init;
    }

}

// MARK: - 评论长按菜单过滤

%group DYYYFilterSetterGroup

%hook HOOK_TARGET_OWNER_CLASS

- (void)setModelsArray:(id)arg1 {
    if (![arg1 isKindOfClass:[NSArray class]]) {
        %orig(arg1);
        return;
    }

    NSArray *inputArray = (NSArray *)arg1;
    NSMutableArray *filteredArray = nil;

    for (id item in inputArray) {
        NSString *className = NSStringFromClass([item class]);

        BOOL shouldFilter = ([className isEqualToString:@"AWECommentIMSwiftImpl.CommentLongPressPanelForwardElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressDaily"]) ||

                            ([className isEqualToString:@"AWECommentLongPressPanelSwiftImpl.CommentLongPressPanelFavoriteCommentElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressFavorite"]) ||

                            ([className isEqualToString:@"AWECommentLongPressPanelSwiftImpl.CommentLongPressPanelCopyElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressCopy"]) ||

                            ([className isEqualToString:@"AWECommentLongPressPanelSwiftImpl.CommentLongPressPanelSaveImageElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressSaveImage"]) ||

                            ([className isEqualToString:@"AWECommentLongPressPanelSwiftImpl.CommentLongPressPanelReportElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressReport"]) ||

                            ([className isEqualToString:@"AWECommentStudioSwiftImpl.CommentLongPressPanelVideoReplyElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressVideoReply"]) ||

                            ([className isEqualToString:@"AWECommentSearchSwiftImpl.CommentLongPressPanelPictureSearchElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressPictureSearch"]) ||

                            ([className isEqualToString:@"AWECommentSearchSwiftImpl.CommentLongPressPanelSearchElement"] &&
                             [[NSUserDefaults standardUserDefaults] boolForKey:@"DYYYHideCommentLongPressSearch"]);

        if (shouldFilter) {
            if (!filteredArray) {
                filteredArray = [NSMutableArray arrayWithCapacity:inputArray.count];
                for (id keepItem in inputArray) {
                    if (keepItem == item)
                        break;
                    [filteredArray addObject:keepItem];
                }
            }
            continue;
        }

        if (filteredArray) {
            [filteredArray addObject:item];
        }
    }

    if (filteredArray) {
        %orig([filteredArray copy]);
    } else {
        %orig(arg1);
    }
}

%end
%end

%ctor {

    // 评论菜单单独注册，仅在宿主类存在时启用。
    Class ownerClass = objc_getClass("AWECommentLongPressPanelSwiftImpl.CommentLongPressPanelNormalSectionViewModel");
    if (ownerClass) {
        %init(DYYYFilterSetterGroup, HOOK_TARGET_OWNER_CLASS = ownerClass);
    }

}
