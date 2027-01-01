/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <errno.h>
typedef uint8_t u8;
#define DP_RECEIVER_CAP_SIZE 16
#define DRM_ERROR(...) ((void)0)
#define DRM_DEBUG_DP(...) ((void)0)
#define drm_dbg_dp(...) ((void)0)
#define guard(x) __attribute__((unused)) void *dummy_guard =
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
struct platform_device {int dev;};
struct drm_dp_desc {int dummy;};
struct drm_connector {int dummy;};
enum drm_connector_status {connector_status_disconnected,connector_status_connected};
struct drm_bridge {int dummy;};
struct msm_dp {struct platform_device *pdev;int connector_type;};
struct msm_dp_bridge {struct msm_dp *msm_dp_display;};
struct link {int sink_count;};
struct msm_dp_display_private {struct msm_dp msm_dp_display; int plugged_lock; struct link *link;void *aux;bool plugged;};
static struct msm_dp_bridge bridge_ctx;
#define to_dp_bridge(x) ((void)(x), &bridge_ctx)
static int refs,pm_error,phy_error,caps_error,desc_error,phy_calls,exits;
static bool link_connected=true;
static int pm_runtime_resume_and_get(int *dev) {(void)dev;if(pm_error)return pm_error;refs++;return 0;}
static void pm_runtime_put_sync(int *dev) {(void)dev;refs--;assert(refs>=0);}
static void msm_dp_aux_enable_xfers(void *aux,bool b) {(void)aux;(void)b;}
static int msm_dp_display_host_phy_init(struct msm_dp_display_private *dp) {(void)dp;phy_calls++;return phy_error?phy_error:1;}
static void msm_dp_display_host_phy_exit(struct msm_dp_display_private *dp) {(void)dp;exits++;}
static int msm_dp_display_process_hpd_high(struct msm_dp_display_private *dp) {(void)dp;return 0;}
static int msm_dp_aux_is_link_connected(void *aux) {(void)aux;return link_connected;}
static int drm_dp_read_dpcd_caps(void *aux,u8 *data) {(void)aux;(void)data;return caps_error;}
static bool drm_dp_is_branch(u8 *data) {(void)data;return false;}
static int drm_dp_read_desc(void *aux,struct drm_dp_desc *d,bool branch) {(void)aux;(void)d;(void)branch;return desc_error;}
static bool drm_dp_read_sink_count_cap(struct drm_connector *c,u8 *data,struct drm_dp_desc *d) {(void)c;(void)data;(void)d;return false;}
static int drm_dp_read_sink_count(void *aux) {(void)aux;return 1;}
/* ACTUAL_FUNCTIONS */
int main(void) {
 struct platform_device dev={0};struct link link={.sink_count=1};struct msm_dp_display_private dp={.msm_dp_display={.pdev=&dev},.link=&link};struct drm_bridge bridge;struct drm_connector connector;
 bridge_ctx.msm_dp_display=&dp.msm_dp_display;
 assert(msm_dp_bridge_detect(&bridge,&connector)==connector_status_connected);assert(refs==1 && dp.plugged);
 for(int i=0;i<100;i++){assert(msm_dp_bridge_detect(&bridge,&connector)==connector_status_connected);assert(!msm_dp_hpd_plug_handle(&dp));assert(refs==1);}
 caps_error=-EIO;assert(msm_dp_bridge_detect(&bridge,&connector)==connector_status_disconnected);assert(!dp.plugged && refs==0);caps_error=0;
 link_connected=false;assert(msm_dp_bridge_detect(&bridge,&connector)==connector_status_disconnected);assert(refs==0);link_connected=true;
 phy_error=-EIO;assert(msm_dp_hpd_plug_handle(&dp)==-EIO);assert(refs==0);assert(msm_dp_bridge_detect(&bridge,&connector)==connector_status_disconnected);assert(refs==0);phy_error=0;
 pm_error=-EIO;int before=phy_calls;assert(msm_dp_hpd_plug_handle(&dp)==-EIO);assert(msm_dp_bridge_detect(&bridge,&connector)==connector_status_disconnected);assert(phy_calls==before && refs==0);pm_error=0;
 assert(!msm_dp_hpd_plug_handle(&dp));assert(refs==1);desc_error=-EIO;assert(msm_dp_bridge_detect(&bridge,&connector)==connector_status_disconnected);assert(refs==0);
 assert(exits>0);puts("PASS actual DP OOB PM: 100 detects/HPDs, unplug, AUX/PHY/PM errors, no leaked reference");
}
