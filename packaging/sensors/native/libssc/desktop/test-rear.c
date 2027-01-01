// SPDX-License-Identifier: GPL-3.0-or-later
/* Test the real decoder with a #30 SSC measurement. No QRTR access. */
#include "libssc-sensor-light.c"
int main(void)
{
    static const guint8 frame[] = {
        0x0a,0x28,0x17,0x29,0x4b,0x45,0,0,0,0x40,0,0,0,0x41,0,0,0x10,0x41,
        0,0,0x88,0x41,0,0,0x90,0x41,0xc4,0xc3,0xd3,0x42,0x09,0x76,0xdc,0x3e,
        0x9d,0x17,0xd8,0x3e,0x33,0x33,0xf3,0x40,0x10,3
    };
    SscLightResponse *m = ssc_light_response__unpack(NULL, sizeof(frame), frame);
    gfloat value;
    g_assert_nonnull(m);
    g_assert_true(light_level(m, TRUE, &value));
    g_assert_cmpfloat(value, ==, 7.6f);
    g_print("rgb_rear: CCT %.2f, lux %.2f\n", m->intensity[0], value);
    m->accuracy = 0;
    g_assert_false(light_level(m, TRUE, &value));
    m->accuracy = 3;
    m->n_intensity = 9;
    g_assert_false(light_level(m, TRUE, &value));
    m->n_intensity = 16;
    g_assert_false(light_level(m, TRUE, &value));
    m->n_intensity = 10;
    const float invalid[] = {NAN, INFINITY, -1};
    for (unsigned i = 0; i < G_N_ELEMENTS(invalid); i++) {
        m->intensity[9] = invalid[i];
        g_assert_false(light_level(m, TRUE, &value));
    }
    m->intensity[9] = 0;
    g_assert_true(light_level(m, TRUE, &value));
    g_assert_cmpfloat(value, ==, 0);
    m->n_intensity = 1;
    m->intensity[0] = 123.0f;
    g_assert_true(light_level(m, FALSE, &value));
    g_assert_cmpfloat(value, ==, 123.0f);
    ssc_light_response__free_unpacked(m, NULL);
    return 0;
}
