// SPDX-License-Identifier: GPL-3.0-or-later
/* Use the patched proxy, including its actual GLib sources and D-Bus payloads.
 * Substitute only the transport, availability schedule and signal sink. */
#include <gio/gio.h>
#include <gudev/gudev.h>
static guint announcements;
static gboolean emit (GDBusConnection *c, const gchar *dest, const gchar *path,
                      const gchar *iface, const gchar *signal, GVariant *args, GError **err)
{
        g_autoptr(GVariant) msg = g_variant_ref_sink (args);
        g_assert_cmpstr (signal, ==, "PropertiesChanged");
        if (!dest) {
                g_autoptr(GVariant) props = g_variant_get_child_value (msg, 1);
                g_assert_cmpuint (g_variant_n_children (props), ==, 1);
                announcements++;
        }
        return TRUE;
}
#define g_dbus_connection_emit_signal emit
#define g_udev_device_get_sysfs_path(d) "/sys/mock/fastrpc"
#define main proxy_main
#include "iio-sensor-proxy.c"
#undef main

static SensorData *ctx;
static guint attempts[NUM_SENSOR_TYPES], ready[NUM_SENSOR_TYPES], closed, starts;
static enum { NORMAL, EXPIRE, REMOVE, STOP } action;

static void close_mock (SensorDevice *sensor) { closed++; g_free (sensor); }
static void poll_mock (SensorDevice *sensor, gboolean on) { if (on) starts++; }
static void due (guint id)
{
        GSource *source = g_main_context_find_source_by_id (NULL, id);
        g_assert_nonnull (source);
        g_source_set_ready_time (source, 0);
        g_assert_true (g_main_context_iteration (NULL, FALSE));
}

static SensorDevice *probe (GUdevDevice *device, GCancellable *cancel, DriverType type)
{
        attempts[type]++;
        if (action == EXPIRE) {
                due (ctx->probe_timeout);
                g_assert_true (g_cancellable_is_cancelled (cancel));
        } else if (action == REMOVE)
                sensor_changes (NULL, "remove", device, ctx);
        else if (action == STOP) {
                termination_signal_handler (ctx);
                g_assert_true (g_cancellable_is_cancelled (cancel));
        }
        if (attempts[type] < ready[type])
                return NULL;
        return g_new0 (SensorDevice, 1);
}

#define MOCK(name, which) static SensorDevice *name (GUdevDevice *d, GCancellable *c) \
        { return probe (d, c, which); }
MOCK (accel, DRIVER_TYPE_ACCEL)
MOCK (proximity, DRIVER_TYPE_PROXIMITY)
MOCK (compass, DRIVER_TYPE_COMPASS)
MOCK (light, DRIVER_TYPE_LIGHT)

static void candidate (DriverType type, guint round)
{
        ctx->pending[type] = g_object_new (G_TYPE_OBJECT, NULL);
        ready[type] = round;
}

static void run (gconstpointer arg)
{
        const char *scenario = arg;
        ctx = g_new0 (SensorData, 1);
        ctx->loop = g_main_loop_new (NULL, TRUE);
        ctx->connection = g_object_new (G_TYPE_OBJECT, NULL);
        ctx->discovery = g_cancellable_new ();
        for (guint i = 0; i < NUM_SENSOR_TYPES; i++) {
                attempts[i] = ready[i] = 0;
                ctx->clients[i] = g_hash_table_new (g_str_hash, g_str_equal);
                ctx->sensor_startup_dbus_invocations_delayed[i] = g_ptr_array_new ();
        }
        action = NORMAL;
        closed = starts = announcements = 0;
        if (g_str_equal (scenario, "staggered")) {
                candidate (DRIVER_TYPE_ACCEL, 2);
                candidate (DRIVER_TYPE_PROXIMITY, 3);
                candidate (DRIVER_TYPE_COMPASS, 6);
                candidate (DRIVER_TYPE_LIGHT, 99);
                start_probes (ctx);
                for (guint i = 0; i < 6; i++) {
                        due (ctx->probe_retry);
                        g_assert_true (g_main_loop_is_running (ctx->loop));
                        g_assert_cmpuint (announcements, ==, (i >= 1) + (i >= 2) + (i >= 5));
                }
                g_assert_cmpuint (attempts[DRIVER_TYPE_ACCEL], ==, 2);
                g_assert_cmpuint (attempts[DRIVER_TYPE_PROXIMITY], ==, 3);
                g_assert_cmpuint (attempts[DRIVER_TYPE_LIGHT], ==, 6);
                g_assert_cmpuint (starts, ==, 0);
        } else if (g_str_equal (scenario, "absent")) {
                candidate (DRIVER_TYPE_ACCEL, 99);
                start_probes (ctx);
                for (guint i = 0; i < 6; i++) due (ctx->probe_retry);
                g_assert_false (g_main_loop_is_running (ctx->loop));
                g_assert_cmpuint (announcements, ==, 0);
        } else if (g_str_equal (scenario, "untagged")) {
                start_probes (ctx);
                g_assert_null (ctx->probe_cancel);
        } else if (g_str_equal (scenario, "claim")) {
                candidate (DRIVER_TYPE_ACCEL, 1);
                g_hash_table_insert (ctx->clients[DRIVER_TYPE_ACCEL], ":1.1", GUINT_TO_POINTER (1));
                start_probes (ctx);
                due (ctx->probe_retry);
                g_assert_cmpuint (starts, ==, 1);
                g_assert_cmpuint (announcements, ==, 0);
                client_release (ctx, ":1.1", DRIVER_TYPE_ACCEL);
                g_assert_cmpuint (announcements, ==, 1);
        } else {
                candidate (DRIVER_TYPE_ACCEL, 1);
                action = g_str_equal (scenario, "expire") ? EXPIRE :
                         g_str_equal (scenario, "remove") ? REMOVE : STOP;
                start_probes (ctx);
                due (ctx->probe_retry);
                g_assert_cmpuint (closed, ==, 1);
                g_assert_cmpuint (announcements, ==, 0);
                g_assert_false (g_main_loop_is_running (ctx->loop));
                g_assert_cmpint (g_cancellable_is_cancelled (ctx->discovery), ==, action == STOP);
        }
        g_assert_cmpuint (ctx->probe_retry, ==, 0);
        g_assert_cmpuint (ctx->probe_timeout, ==, 0);
        g_assert_null (ctx->probe_cancel);
        free_sensor_data (ctx);
}

int main (int argc, char **argv)
{
        const char *cases[] = { "staggered", "absent", "untagged", "claim", "expire", "remove", "stop" };
        g_test_init (&argc, &argv, NULL);
        ssc_accel.probe = accel;
        ssc_proximity.probe = proximity;
        ssc_compass.probe = compass;
        ssc_light.probe = light;
        for (guint i = 0; i < G_N_ELEMENTS (drivers); i++) {
                SensorDriver *d = (SensorDriver *)drivers[i];
                if (d->probe) {
                        d->close = close_mock;
                        d->set_polling = poll_mock;
                }
        }
        for (guint i = 0; i < G_N_ELEMENTS (cases); i++) {
                g_autofree char *name = g_strconcat ("/ssc/coldplug/", cases[i], NULL);
                g_test_add_data_func (name, cases[i], run);
        }
        return g_test_run ();
}
