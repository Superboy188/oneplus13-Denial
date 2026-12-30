// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>

enum { APM_CMD_GET_SPF_STATE = 1, APM_CMD_RSP_GET_SPF_STATE, GPR_BASIC_RSP_RESULT };
struct response { int opcode, status; };
struct gpr_pkt { int opcode; };
struct device { struct { int callback; } svc; };
struct q6apm {
	struct device *gdev;
	struct response result;
	int state, wait;
};
static struct q6apm *g_apm;
static struct gpr_pkt packet;
static int failure, requests;
#define __free(fn)
#define READ_ONCE(x) (x)
#define IS_ERR(p) ((p) == NULL)
#define PTR_ERR(p) (-12)
#define wake_up(w) (++*(w))

static struct gpr_pkt *audioreach_alloc_apm_cmd_pkt(int size, int opcode, int token)
{
	packet.opcode = opcode;
	return failure ? NULL : &packet;
}

static int q6apm_send_cmd_sync(struct q6apm *apm, struct gpr_pkt *pkt, int expected)
{
	requests++;
	assert(pkt->opcode == APM_CMD_GET_SPF_STATE && expected == APM_CMD_RSP_GET_SPF_STATE);
	return apm->result.status ? -1 : 0;
}

/* QUERY */

static void reply(struct q6apm *apm, int opcode, struct response *result)
{
	struct response header = { .opcode = opcode }, *hdr = &header;

	switch (hdr->opcode) {
	/* REPLIES */
	default:
		break;
	}
	break;
	}
}

#include <errno.h>
#include <string.h>
/* ERROR */
#define SNDRV_CTL_ELEM_ID_NAME_MAXLEN 44
#define dev_err(...) errors++
#define dev_dbg(...) debug++
static int errors, debug;

static int log_status(int opcode, int rsp_opcode, struct response *result)
{
	struct response header = { .opcode = opcode }, *hdr = &header;
	int rc;
	/* STATUS */
	return rc;
}

static bool omit_widget(const char *widget, const char *name)
{
	struct control { const char *name; } ctl = { name };
	struct widget {
		const char *name;
		int num_kcontrols;
		struct control *kcontrol_news;
		bool no_wname_in_kcontrol_name;
	} data = { widget, 1, &ctl, false }, *w = &data;
	/* NAMING */
	return w->no_wname_in_kcontrol_name;
}

int main(void)
{
	struct device dev = { 0 };
	struct q6apm apm = { .gdev = &dev, .state = 1 };
	struct response basic = { APM_CMD_GET_SPF_STATE, 0 };
	struct response ready = { 1, 0 };

	assert(!q6apm_is_adsp_ready());
	g_apm = &apm;
	assert(!q6apm_is_adsp_ready() && !requests);
	dev.svc.callback = 1;
	failure = 1;
	assert(!q6apm_is_adsp_ready() && !requests);
	failure = 0;
	reply(&apm, GPR_BASIC_RSP_RESULT, &basic);
	assert(!apm.wait);
	assert(omit_widget("stream0.vol_ctrl0", "MultiMedia1 Playback Volume"));
	assert(!omit_widget("stream0.vol_ctrl0", "MultiMedia1 Playback Volu"));
	for (int opcode = 1; opcode <= 3; opcode++)
		for (int rsp = 0; rsp <= 3; rsp++)
			for (int status = 1; status <= 32; status++) {
				basic.status = status;
				errors = debug = 0;
				assert(log_status(opcode, rsp, &basic) == -EINVAL);
				assert(debug == (opcode == 1 && rsp == 2 && status == 19));
				assert(errors + debug == 1);
			}
	basic.status = 19;
	basic.opcode = GPR_BASIC_RSP_RESULT;
	errors = debug = 0;
	assert(log_status(APM_CMD_GET_SPF_STATE, APM_CMD_RSP_GET_SPF_STATE, &basic) == -EINVAL);
	assert(errors == 1 && !debug);
	basic.opcode = APM_CMD_GET_SPF_STATE;
	reply(&apm, GPR_BASIC_RSP_RESULT, &basic);
	assert(apm.wait == 1 && apm.result.status == 19);
	assert(apm.result.opcode == APM_CMD_GET_SPF_STATE && !q6apm_is_adsp_ready());
	reply(&apm, APM_CMD_RSP_GET_SPF_STATE, &ready);
	assert(apm.wait == 2 && q6apm_is_adsp_ready());
	ready.opcode = 0;
	reply(&apm, APM_CMD_RSP_GET_SPF_STATE, &ready);
	assert(apm.wait == 3 && !q6apm_is_adsp_ready());
	return 0;
}
