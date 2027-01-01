// SPDX-License-Identifier: GPL-3.0-only
/* Run against the actual proxy sources with a matrix queried from hwdb. */
#include "orientation.h"
#include "accel-mount-matrix.h"

int main(int argc, char **argv)
{
    AccelVec3 *matrix = NULL;
    AccelScale scale;
    struct { AccelVec3 raw; OrientationUp expected; } samples[] = {
        {{0.134, 9.357, 2.964}, ORIENTATION_NORMAL}, /* #30 upright */
        {{0, -9.81, 0}, ORIENTATION_BOTTOM_UP},
        {{9.81, 0, 0}, ORIENTATION_RIGHT_UP},
        {{-9.81, 0, 0}, ORIENTATION_LEFT_UP},
    };
    g_assert_cmpint(argc, ==, 2);
    g_assert_true(parse_mount_matrix(argv[1], &matrix));
    set_accel_scale(&scale, 1.0);
    for (unsigned i = 0; i < G_N_ELEMENTS(samples); i++) {
        AccelVec3 v = samples[i].raw;
        g_assert_true(apply_mount_matrix(matrix, &v));
        OrientationUp o = orientation_calc(ORIENTATION_UNDEFINED, v.x, v.y, v.z, scale);
        g_assert_cmpint(o, ==, samples[i].expected);
        g_print("%s\n", orientation_to_string(o));
    }
    AccelVec3 flat = {0, 0, 9.81};
    g_assert_true(apply_mount_matrix(matrix, &flat));
    g_assert_cmpint(tilt_calc(TILT_UNDEFINED, flat.x, flat.y, flat.z, scale), ==, FACE_UP);
    g_free(matrix);
    return 0;
}
