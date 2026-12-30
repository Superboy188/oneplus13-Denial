// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
struct qmi_response_type_v01 { unsigned short result, error; };
/* TYPES */

#define SZ_64K 65536
#define QMI_RESULT_SUCCESS_V01 0
#define kzalloc(n, flags) calloc(1, n)
#define kfree free
#define IS_ERR(f) ((f) == NULL)
#define PTR_ERR(f) (-ENOENT)
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (a) : (b))
#define msecs_to_jiffies(ms) 100
struct firmware { size_t size; u8 data[SZ_64K]; };
struct ath12k_base { struct { int handle; } qmi; };
struct qmi_txn { struct qmi_wlanfw_qdss_download_resp_msg_v01 *reply; };
static struct firmware image;
static int released, cancelled, fault;
static u32 sent, packets;
static int qmi_wlanfw_qdss_download_resp_msg_v01_ei;
static int qmi_wlanfw_qdss_download_req_msg_v01_ei;

static const struct firmware *ath12k_core_firmware_request(struct ath12k_base *ab, const char *name)
{
    assert(ab && !strcmp(name, "qdss.cfg"));
    return fault == ENOENT ? NULL : &image;
}

static void release_firmware(const struct firmware *fw)
{
    assert(fw == &image && !released++);
}

static int qmi_txn_init(int *handle, struct qmi_txn *txn, int ei,
                        struct qmi_wlanfw_qdss_download_resp_msg_v01 *reply)
{
    assert(handle && !ei);
    txn->reply = reply;
    return fault == EBUSY ? -EBUSY : 0;
}

static int qmi_send_request(int *handle, void *dest, struct qmi_txn *txn, int id,
                            int limit, int ei, struct qmi_wlanfw_qdss_download_req_msg_v01 *r)
{
    assert(handle && !dest && txn->reply && id == 0x44 && limit == 6167 && !ei);
    assert(r->data_valid && r->seg_id_valid && r->total_size_valid && r->end_valid);
    assert(r->total_size == image.size - sent && r->seg_id == packets);
    assert(r->data_len == (r->total_size > 6144 ? 6144 : r->total_size));
    assert(r->end == (sent + r->data_len == image.size));
    assert(!memcmp(r->data, image.data + sent, r->data_len));
    if (fault == EIO && packets == 1)
        return -EIO;
    sent += r->data_len;
    packets++;
    return 0;
}

static void qmi_txn_cancel(struct qmi_txn *txn)
{
    assert(txn->reply && !cancelled++);
}

static int qmi_txn_wait(struct qmi_txn *txn, int timeout)
{
    assert(timeout > 0);
    txn->reply->resp.result = fault == EREMOTEIO;
    return fault == ETIMEDOUT ? -ETIMEDOUT : 0;
}

/* TRANSFER */

static void run(size_t size, int error, u32 count)
{
    struct ath12k_base ab = {};
    image.size = size;
    released = cancelled = sent = packets = 0;
    fault = error;
    assert(ath12k_qmi_wcn7860_qdss(&ab) == -error);
    assert(released == (error != ENOENT) && cancelled == (error == EIO));
    assert(packets == count && (error || sent == size));
}

int main(void)
{
    for (u32 i = 0; i < SZ_64K; i++)
        image.data[i] = (i * 17 + i / 256) & 255;
    run(0, EINVAL, 0);
    run(SZ_64K + 1, EINVAL, 0);
    run(6144, 0, 1);
    run(6245, 0, 2);
    run(SZ_64K, 0, 11);
    run(6245, ENOENT, 0);
    run(6245, EBUSY, 0);
    run(6245, EIO, 1);
    run(6245, ETIMEDOUT, 1);
    run(6245, EREMOTEIO, 1);
}
