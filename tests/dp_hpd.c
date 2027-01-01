/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <errno.h>
typedef uint8_t u8;
#define BIT(x) (1U << (x))
#define DP_PIN_ASSIGN_F 5
#define DP_STATUS_ENABLED 1
#define DP_STATUS_HPD_STATE 2
#define DP_STATUS_IRQ_HPD 4
#define DP_CONF_SET_PIN_ASSIGN(x) ((x) << 8)
#define TYPEC_MODAL_STATE(x) (x)
#define USB_TYPEC_DP_SID 0xff01
#define USB_TYPEC_TBT_SID 0x8087
#define MUX_CTRL_STATE_NO_CONN 0
#define MUX_CTRL_STATE_USB3_ONLY 1
#define MUX_CTRL_STATE_TUNNELING 4
#define ALTMODE_PAN_ACK 0x11
#define dev_err(...) ((void)0)
struct work_struct { int unused; };
struct typec_displayport_data { unsigned status, conf; };
struct mux_state { void *alt, *data; unsigned mode; };
struct bridge { int dev; };
struct pmic_glink_altmode { int dev; };
struct pmic_glink_altmode_port {
 struct work_struct work; struct pmic_glink_altmode *altmode;
 struct bridge *bridge; int typec_switch, typec_mux, typec_retimer, dp_alt;
 struct mux_state state, retimer_state;
 unsigned orientation, index, svid, mux_ctrl, mode;
 bool hpd_state, hpd_irq, hpd_connected;
};
#define work_to_altmode_port(w) ((struct pmic_glink_altmode_port *)((char *)(w) - offsetof(struct pmic_glink_altmode_port, work)))
enum drm_connector_status {connector_status_disconnected,connector_status_connected};
static int mux_error, retimer_error, switch_error, notifications, last_hpd, acks, mux_calls;
static unsigned seen_conf, seen_status;
static int typec_mux_set(int mux, struct mux_state *state) {
 (void)mux;struct typec_displayport_data *d=state->data;seen_conf=d->conf;seen_status=d->status;mux_calls++;return mux_error;
}
static int typec_retimer_set(int mux, struct mux_state *state) {(void)mux;(void)state;return retimer_error;}
static int typec_switch_set(int sw, unsigned orientation) {(void)sw;(void)orientation;return switch_error;}
static void drm_aux_hpd_bridge_notify(int *dev, enum drm_connector_status status) {(void)dev;notifications++;last_hpd=status;}
static void pmic_glink_altmode_request(struct pmic_glink_altmode *a,int cmd,unsigned index) {(void)a;(void)index;assert(cmd==ALTMODE_PAN_ACK);acks++;}
#define pmic_glink_altmode_safe(...) ((void)0)
#define pmic_glink_altmode_enable_tbt(...) ((void)0)
#define pmic_glink_altmode_enable_usb4(...) ((void)0)
#define pmic_glink_altmode_enable_usb(...) ((void)0)
/* ACTUAL_FUNCTIONS */
int main(void) {
 struct pmic_glink_altmode a={0};struct bridge bridge={0};struct pmic_glink_altmode_port p={.altmode=&a,.bridge=&bridge};
 for(unsigned i=0;i<=DP_PIN_ASSIGN_F;i++) {assert(!pmic_glink_altmode_enable_dp(&a,&p,i,true,true));assert(seen_conf==((1U<<i)<<8));assert(seen_status==7);}
 int calls=mux_calls;assert(pmic_glink_altmode_enable_dp(&a,&p,6,true,false)==-EINVAL);assert(mux_calls==calls);
 mux_error=-EIO;assert(pmic_glink_altmode_enable_dp(&a,&p,2,true,false)==-EIO);mux_error=0;
 retimer_error=-EIO;assert(pmic_glink_altmode_enable_dp(&a,&p,2,true,false)==-EIO);retimer_error=0;
 for(unsigned route=0;route<6;route++) {
  p.svid=USB_TYPEC_DP_SID;p.hpd_state=true;p.mux_ctrl=2;p.mode=2;
  int before=notifications;pmic_glink_altmode_worker(&p.work);assert(p.hpd_connected && last_hpd==1 && notifications==before+1);
  p.svid=route==4?USB_TYPEC_TBT_SID:0;p.mux_ctrl=route;
  pmic_glink_altmode_worker(&p.work);assert(!p.hpd_connected && last_hpd==0 && notifications==before+2);
  pmic_glink_altmode_worker(&p.work);assert(notifications==before+2);
 }
 p.svid=USB_TYPEC_DP_SID;p.mux_ctrl=2;p.hpd_state=true;int before=notifications;
 mux_error=-EIO;pmic_glink_altmode_worker(&p.work);assert(notifications==before);mux_error=0;
 switch_error=-EIO;pmic_glink_altmode_worker(&p.work);assert(notifications==before);
 p.hpd_connected=true;p.hpd_state=false;pmic_glink_altmode_worker(&p.work);assert(!p.hpd_connected && last_hpd==0);
 p.hpd_connected=true;p.svid=0;pmic_glink_altmode_worker(&p.work);assert(!p.hpd_connected && last_hpd==0);
 assert(acks==22);puts("PASS actual DP HPD: pin bitmask, route errors, every exit, duplicate disconnect, ACK");
}
