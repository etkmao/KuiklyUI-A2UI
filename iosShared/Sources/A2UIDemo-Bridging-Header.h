//
//  A2UIDemo-Bridging-Header.h
//  A2UIDemoApp
//
//  Bridging header to expose Kuikly iOS Render ObjC APIs to Swift.
//

#ifndef A2UIDemo_Bridging_Header_h
#define A2UIDemo_Bridging_Header_h

#if __has_include(<KuiklyIOSRender/KuiklyRenderLayerProtocol.h>)
#import <KuiklyIOSRender/KuiklyRenderLayerProtocol.h>
#import <KuiklyIOSRender/KuiklyRenderLayerHandler.h>
#import <KuiklyIOSRender/KuiklyContextParam.h>
#import <KuiklyIOSRender/KuiklyRenderThreadManager.h>
#import <KuiklyIOSRender/KuiklyRenderBridge.h>
#import <KuiklyIOSRender/KuiklyRenderViewControllerBaseDelegator.h>
#elif __has_include(<OpenKuiklyIOSRender/KuiklyRenderLayerProtocol.h>)
#import <OpenKuiklyIOSRender/KuiklyRenderLayerProtocol.h>
#import <OpenKuiklyIOSRender/KuiklyRenderLayerHandler.h>
#import <OpenKuiklyIOSRender/KuiklyContextParam.h>
#import <OpenKuiklyIOSRender/KuiklyRenderThreadManager.h>
#import <OpenKuiklyIOSRender/KuiklyRenderBridge.h>
#import <OpenKuiklyIOSRender/KuiklyRenderViewControllerBaseDelegator.h>
#else
#import "KuiklyRenderLayerProtocol.h"
#import "KuiklyRenderLayerHandler.h"
#import "KuiklyContextParam.h"
#import "KuiklyRenderThreadManager.h"
#import "KuiklyRenderBridge.h"
#import "KuiklyRenderViewControllerBaseDelegator.h"
#endif

#if __has_include(<KuiklyA2UIIOSRender/A2UIRenderHelper.h>)
#import <KuiklyA2UIIOSRender/A2UIRenderHelper.h>
#elif __has_include(<OpenKuiklyA2UIIOSRender/A2UIRenderHelper.h>)
#import <OpenKuiklyA2UIIOSRender/A2UIRenderHelper.h>
#else
#import "A2UIRenderHelper.h"
#endif

#endif /* A2UIDemo_Bridging_Header_h */
