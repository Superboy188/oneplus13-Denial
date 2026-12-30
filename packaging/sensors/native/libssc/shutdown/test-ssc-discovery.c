// SPDX-License-Identifier: GPL-3.0-or-later
/* Compile with libssc 0.4.4 sources. Only the QMI send is simulated.
 * Use a private context to ensure callbacks aren't dispatched globally.
 *
 * From the patched libssc source root, after generating protobuf C files
 * in $gen and libssc-version-private.h in $headers, run
 *
 * cc -Isrc -I"$gen" -I"$headers" /path/to/test-ssc-discovery.c \
 *    src/libssc-common.c src/libssc-client.c "$gen"/ssc-*.pb-c.c \
 *    $(pkg-config --cflags --libs qmi-glib qrtr-glib gio-unix-2.0 libprotobuf-c) \
 *    -lm -o test-ssc-discovery
 * timeout 10 ./test-ssc-discovery
 */
#include <time.h>
#include <libssc-client-private.h>
#define ssc_client_send queue_request
static void queue_request (SSCClient *, guint64, guint64, guint32, GArray *,
                           GCancellable *, GAsyncReadyCallback, gpointer);
#include "libssc-sensor.c"
#undef ssc_client_send

static GQueue requests = G_QUEUE_INIT;
static void
queue_request (SSCClient *client, guint64 hi, guint64 lo, guint32 id, GArray *buf,
               GCancellable *c, GAsyncReadyCallback cb, gpointer data)
{
	g_queue_push_tail (&requests, g_task_new (client, c, cb, data));
}

static void
drain (GMainContext *context)
{
	while (g_main_context_iteration (context, FALSE))
		;
}

static void
ack (GMainContext *context, gboolean ok)
{
	g_autoptr (GTask) send = g_queue_pop_head (&requests);

	g_assert_nonnull (send);
	if (ok)
		g_task_return_boolean (send, TRUE);
	else
		g_task_return_new_error (send, G_IO_ERROR, G_IO_ERROR_FAILED, "Transport failed");
	drain (context);
}

static void
suid (SSCClient *client, const gchar *name, gboolean present)
{
	SscSuidResponse response = SSC_SUID_RESPONSE__INIT;
	SscUid uid = SSC_UID__INIT;
	SscUid *uids[] = { &uid };
	g_autoptr (GArray) bytes = g_array_new (FALSE, FALSE, 1);

	uid.high = 1;
	uid.low = 2;
	response.data_type = (char *) name;
	response.n_uid = present ? 1 : 0;
	response.uid = uids;
	g_array_set_size (bytes, ssc_suid_response__get_packed_size (&response));
	ssc_suid_response__pack (&response, (guint8 *) bytes->data);
	g_signal_emit_by_name (client, "report", SSC_MSG_RESPONSE_SUID,
	                       SSC_SENSOR_UID_SUID_HIGH, SSC_SENSOR_UID_SUID_LOW, bytes);
}

static gboolean
cancel (gpointer data)
{
	g_cancellable_cancel (data);
	return G_SOURCE_REMOVE;
}

static void
completed (GObject *source, GAsyncResult *res, gpointer data)
{
	SyncContext *sync = data;

	g_assert_null (sync->result);
	ssc_common_callback_sync_context (source, res, data);
}

enum scenario { CANCEL_WAIT, STOP_AFTER_SEND, CANCEL_NO_REPORT, RETRY_SUCCESS,
                TRANSPORT_FAILURE, ATTRIBUTE_FAILURE, RETRY_LIMIT, INITIAL_SUCCESS,
                WAIT_FOR_RETRY, ABSENT_SENSOR };

static void
run (gconstpointer mode)
{
	enum scenario scenario = GPOINTER_TO_INT (mode);
	g_autoptr (GMainContext) context = g_main_context_new ();
	g_autoptr (GCancellable) c = g_cancellable_new ();
	g_autoptr (SSCClient) client = g_object_new (SSC_TYPE_CLIENT, NULL);
	g_autoptr (SSCSensor) sensor = g_object_new (SSC_TYPE_SENSOR,
	                                           SSC_SENSOR_DATA_TYPE, "test",
	                                           SSC_SENSOR_CLIENT, client, NULL);
	SSCSensorPrivate *priv = ssc_sensor_get_instance_private (sensor);
	g_autoptr (GError) error = NULL;
	SyncContext sync;
	GTask *task;
	gulong handler;
	gboolean success;
	gint64 before;
	gpointer weak;

	g_main_context_push_thread_default (context);
	ssc_common_init_sync_context (&sync);
	task = g_task_new (sensor, c, completed, &sync);
	weak = task;
	g_object_add_weak_pointer (G_OBJECT (task), &weak);
	listen_for_report (sensor, task);
	handler = ((ReportReceivedContext *) g_task_get_task_data (task))->report_id;
	wait_for_sensor_service (sensor, task);
	if (scenario == RETRY_LIMIT)
		priv->service_retries = MAX_RETRIES - 1;
	if (scenario != INITIAL_SUCCESS && scenario != CANCEL_NO_REPORT &&
	    scenario != TRANSPORT_FAILURE) {
		suid (client, "other", FALSE);
		g_assert_null (((ReportReceivedContext *) g_task_get_task_data (task))->retry);
		before = g_get_monotonic_time ();
		suid (client, "registry", FALSE);
		g_assert_cmpint (g_get_monotonic_time () - before, <, G_USEC_PER_SEC / 2);
		if (scenario != RETRY_LIMIT) {
			suid (client, "registry", FALSE);
			g_assert_cmpuint (priv->service_retries, ==, 1);
		}
	}
	switch (scenario) {
	case CANCEL_WAIT:
	case STOP_AFTER_SEND:
	case CANCEL_NO_REPORT: {
		g_autoptr (GSource) trigger = g_timeout_source_new (80);
		clock_t cpu = clock ();
		if (scenario != STOP_AFTER_SEND)
			ack (context, TRUE);
		g_source_set_callback (trigger, cancel, c, NULL);
		g_source_attach (trigger, context);
		before = g_get_monotonic_time ();
		ssc_common_wait_sync_context (&sync);
		g_print ("wait_us=%" G_GINT64_FORMAT " cpu_us=%.0f\n",
		         g_get_monotonic_time () - before, (clock () - cpu) * 1.e6 / CLOCKS_PER_SEC);
		g_assert_cmpint (g_get_monotonic_time () - before, <, G_USEC_PER_SEC / 2);
		break;
	}
	case WAIT_FOR_RETRY:
		ack (context, TRUE);
		while (g_queue_is_empty (&requests))
			g_main_context_iteration (context, TRUE);
		g_assert_cmpuint (requests.length, ==, 1);
		G_GNUC_FALLTHROUGH;
	case RETRY_SUCCESS:
	case INITIAL_SUCCESS:
	case ATTRIBUTE_FAILURE:
	case ABSENT_SENSOR: {
		g_autoptr (GArray) empty = g_array_new (FALSE, FALSE, 1);
		suid (client, "registry", TRUE);
		g_assert_cmpuint (requests.length, ==, 2);
		suid (client, "test", scenario != ABSENT_SENSOR);
		if (scenario == ABSENT_SENSOR)
			break;
		g_assert_cmpuint (requests.length, ==, 3);
		if (scenario == ATTRIBUTE_FAILURE) {
			ack (context, TRUE);
			ack (context, TRUE);
			ack (context, FALSE);
			break;
		}
		g_signal_emit_by_name (client, "report", SSC_MSG_RESPONSE_GET_ATTRIBUTES,
		                       (guint64) 1, (guint64) 2, empty);
		break;
	}
	case TRANSPORT_FAILURE:
		ack (context, FALSE);
		break;
	case RETRY_LIMIT:
		break;
	}
	ssc_common_wait_sync_context (&sync);
	success = g_task_propagate_boolean (G_TASK (sync.result), &error);
	g_assert_false (g_signal_handler_is_connected (client, handler));
	switch (scenario) {
	case STOP_AFTER_SEND:
	case CANCEL_WAIT:
	case CANCEL_NO_REPORT:
		g_assert_error (error, G_IO_ERROR, G_IO_ERROR_CANCELLED);
		break;
	case TRANSPORT_FAILURE:
	case ATTRIBUTE_FAILURE:
		g_assert_error (error, G_IO_ERROR, G_IO_ERROR_FAILED);
		break;
	case RETRY_LIMIT:
		g_assert_error (error, ssc_sensor_error_quark (), SSC_SENSOR_ERROR_NO_SERVICE);
		break;
	default:
		g_assert_no_error (error);
		g_assert_cmpint (success, ==, scenario != ABSENT_SENSOR);
	}
	ssc_common_clear_sync_context (&sync);
	while (!g_queue_is_empty (&requests))
		ack (context, FALSE);
	g_cancellable_cancel (c);
	suid (client, "registry", FALSE);
	drain (context);
	g_assert_null (weak);
	g_assert_true (g_queue_is_empty (&requests));
	g_main_context_pop_thread_default (context);
}

static void
on_change (gconstpointer data)
{
	g_autoptr (GCancellable) c = g_cancellable_new ();
	g_autoptr (SSCClient) client = g_object_new (SSC_TYPE_CLIENT, NULL);
	g_autoptr (SSCSensor) sensor = g_object_new (SSC_TYPE_SENSOR,
	                                           SSC_SENSOR_DATA_TYPE, "test",
	                                           SSC_SENSOR_CLIENT, client, NULL);
	SSCSensorPrivate *priv = ssc_sensor_get_instance_private (sensor);
	g_autoptr (GError) error = NULL;
	g_autoptr (GArray) bytes = g_array_new (FALSE, FALSE, 1);
	GMainContext *context = g_main_context_default ();
	SyncContext sync;

	priv->available = TRUE;
	priv->service_available = TRUE;
	priv->stream_type = SSC_STREAM_TYPE_ON_CHANGE;
	priv->uid_high = 1;
	priv->uid_low = 2;
	ssc_common_init_sync_context (&sync);
	ssc_sensor_open (sensor, c, completed, &sync);
	g_assert_cmpuint (requests.length, ==, 1);
	ack (context, TRUE);
	g_assert_null (sync.result);
	if (GPOINTER_TO_INT (data))
		g_cancellable_cancel (c);
	else
		g_signal_emit_by_name (client, "report", SSC_MSG_REPORT_MEASUREMENT,
		                       (guint64) 1, (guint64) 2, bytes);
	ssc_common_wait_sync_context (&sync);
	if (GPOINTER_TO_INT (data)) {
		g_assert_false (ssc_sensor_open_finish (sensor, sync.result, &error));
		g_assert_error (error, G_IO_ERROR, G_IO_ERROR_CANCELLED);
	} else {
		g_assert_true (ssc_sensor_open_finish (sensor, sync.result, &error));
		g_assert_no_error (error);
	}
	g_signal_emit_by_name (client, "report", SSC_MSG_REPORT_MEASUREMENT,
	                       (guint64) 1, (guint64) 2, bytes);
	drain (context);
	ssc_common_clear_sync_context (&sync);
}

typedef struct {
	GMutex mutex;
	GCond cond;
	gboolean ready;
	gboolean dispatch;
} OtherOwner;

static gpointer
other_owner (gpointer data)
{
	OtherOwner *owner = data;
	GMainContext *context = g_main_context_default ();

	g_assert_true (g_main_context_acquire (context));
	g_mutex_lock (&owner->mutex);
	owner->ready = TRUE;
	g_cond_signal (&owner->cond);
	g_mutex_unlock (&owner->mutex);
	g_usleep (20000);
	if (owner->dispatch)
		g_main_context_iteration (context, TRUE);
	g_main_context_release (context);
	return NULL;
}

static void
cross_thread (gconstpointer data)
{
	SyncContext sync;
	OtherOwner owner = { 0 };
	GThread *thread;
	g_autoptr (GTask) task = NULL;

	owner.dispatch = GPOINTER_TO_INT (data);
	g_mutex_init (&owner.mutex);
	g_cond_init (&owner.cond);
	g_mutex_lock (&owner.mutex);
	thread = g_thread_new ("other-owner", other_owner, &owner);
	while (!owner.ready)
		g_cond_wait (&owner.cond, &owner.mutex);
	g_mutex_unlock (&owner.mutex);
	ssc_common_init_sync_context (&sync);
	task = g_task_new (NULL, NULL, completed, &sync);
	g_task_return_boolean (task, TRUE);
	ssc_common_wait_sync_context (&sync);
	g_assert_true (g_task_propagate_boolean (G_TASK (sync.result), NULL));
	ssc_common_clear_sync_context (&sync);
	g_thread_join (thread);
	g_mutex_clear (&owner.mutex);
	g_cond_clear (&owner.cond);
}

int
main (int argc, char **argv)
{
	g_test_init (&argc, &argv, NULL);
#define CHECK(name) g_test_add_data_func ("/libssc/" #name, GINT_TO_POINTER (name), run)
	CHECK (CANCEL_WAIT);
	CHECK (STOP_AFTER_SEND);
	CHECK (CANCEL_NO_REPORT);
	CHECK (RETRY_SUCCESS);
	CHECK (TRANSPORT_FAILURE);
	CHECK (ATTRIBUTE_FAILURE);
	CHECK (RETRY_LIMIT);
	CHECK (INITIAL_SUCCESS);
	CHECK (WAIT_FOR_RETRY);
	CHECK (ABSENT_SENSOR);
	g_test_add_data_func ("/libssc/shared-dispatch", GINT_TO_POINTER (TRUE), cross_thread);
	g_test_add_data_func ("/libssc/shared-release", GINT_TO_POINTER (FALSE), cross_thread);
	g_test_add_data_func ("/libssc/cancel-on-change", GINT_TO_POINTER (TRUE), on_change);
	g_test_add_data_func ("/libssc/first-on-change", GINT_TO_POINTER (FALSE), on_change);
	return g_test_run ();
}
