// SPDX-License-Identifier: GPL-2.0-only
/* One-shot helper. Never hand the Android mount or its file descriptors to RPC. */
#define _GNU_SOURCE
#include <err.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/fs.h>
#include <linux/capability.h>
#include <sys/syscall.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <linux/magic.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

static const char *const allow[] = {
#include "registry.inc"
};

static int directory(int parent, const char *name)
{
	int fd = openat(parent, name, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW);
	if (fd < 0)
		err(1, "open directory %s", name);
	return fd;
}

/* Only flat, singly-linked text. Reject escapes as well as literal identifiers.
 * No directory scan, aliases, wildcards or fallback to a public calibration. */
static int copy_one(int src, int dst, const char *name, int optional)
{
	static char data[65537];
	struct stat st;
	int in, out;
	ssize_t n;

	in = openat(src, name, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
	if (in < 0 && errno == ENOENT && optional)
		return 0;
	if (in < 0 || fstat(in, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 ||
	    st.st_size < 0 || st.st_size >= (off_t)sizeof(data))
		errx(1, "invalid registry file %s", name);
	n = read(in, data, sizeof(data));
	if (n != st.st_size || close(in))
		errx(1, "registry read failed");
	data[n] = 0;
	if (memchr(data, 0, n) || strchr(data, '\\') || strcasestr(data, "serial") ||
	    strcasestr(data, "imei") || strcasestr(data, "uuid") || strcasestr(data, "imsi")) {
		/* An unsafe optional group is absent from both the view and index. */
		if (optional)
			return -1;
		errx(1, "rejected private or binary entry %s", name);
	}
	out = openat(dst, name, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0400);
	if (out < 0 || write(out, data, n) != n || close(out))
		errx(1, "tmpfs staging failed");
	return 1;
}

static int compare_name(const void *key, const void *entry)
{
	return strcmp(key, *(const char *const *)entry);
}

/* The factory list contains private names. Emit only known, staged entries
 * in factory order. Never serve the raw list, even to the DSP. */
static void filter_index(int meta, int dst, int files)
{
	struct stat st;
	char *line = NULL;
	size_t capacity = 0;
	ssize_t length;
	int fd = openat(meta, "parsed_file_list.csv", O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
	if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 ||
	    st.st_size <= 0 || st.st_size > 65536)
		errx(1, "invalid registry index");
	FILE *src = fdopen(fd, "r");
	int out = openat(dst, "parsed_file_list.csv", O_CREAT | O_EXCL | O_WRONLY, 0400);
	if (!src || out < 0)
		err(1, "open index");
	while ((length = getline(&line, &capacity, src)) > 0) {
		if (memchr(line, 0, length))
			errx(1, "binary index");
		while (length && (line[length - 1] == '\n' || line[length - 1] == '\r'))
			line[--length] = 0;
		const char *const *entry = bsearch(line, allow, sizeof(allow) / sizeof(*allow),
						  sizeof(*allow), compare_name);
		if (entry && !fstatat(files, *entry, &st, AT_SYMLINK_NOFOLLOW) &&
		    S_ISREG(st.st_mode) && dprintf(out, "%s\n", *entry) < 0)
			err(1, "stage index");
	}
	free(line);
	if (!feof(src) || ferror(src) || fclose(src) || close(out))
		errx(1, "registry index I/O failed");
}

static void stage(int root)
{
	int sensors = directory(root, "sensors");
	int meta = directory(sensors, "registry");
	int groups = directory(meta, "registry");
	int dst, files, count = 0, rejected = 0;

	if (mkdir("sensors", 0700) || mkdir("sensors/registry", 0700))
		err(1, "new staging directory required");
	dst = directory(AT_FDCWD, "sensors");
	files = directory(dst, "registry");
	copy_one(meta, dst, "sns_reg_version", 0);
	for (size_t i = 0; i < sizeof(allow) / sizeof(*allow); i++) {
		const char *name = allow[i];
		int optional = strncmp(name, "alsps_", 6) && strncmp(name, "cct_rear_", 9) &&
			strcmp(name, "DIR") && strcmp(name, "bmi26x_0_platform.accel.fac_cal.bias") &&
			strcmp(name, "bmi26x_0_platform.gyro.fac_cal.bias");
		int result = copy_one(groups, files, name, optional);
		count += result > 0;
		rejected += result < 0;
	}
	if (rejected)
		warnx("excluded %d unsafe optional registry groups", rejected);
	filter_index(meta, dst, files);
	close(files);
	close(dst);
	close(groups);
	close(meta);
	close(sensors);
	printf("SSC registry groups %d\n", count);
}

#ifndef OFFLINE_TEST
#define PERSIST "/dev/disk/by-partlabel/persist"
#define FLAGS (MS_RDONLY | MS_NODEV | MS_NOSUID | MS_NOEXEC)
#ifndef CONFIG_ROOT
#define CONFIG_ROOT "/usr/share/hexagonrpc/dodge"
#endif

#define PRIVATE "/usr/lib/oneplus13-ssc"
#define RUNTIME "/run/oneplus13-ssc"
#define ADSP "/dev/fastrpc-adsp-secure"

/* A fresh mount exists only for the lifetime of this process tree. */
static void serve(void)
{
	struct stat st;
	struct __user_cap_header_struct header = { .version = _LINUX_CAPABILITY_VERSION_3 };
	struct __user_cap_data_struct empty[_LINUX_CAPABILITY_U32S_3] = {0};
	const char *notify = getenv("NOTIFY_SOCKET");
	char *notify_env = NULL;
	char *env[] = { "LD_LIBRARY_PATH=" PRIVATE, NULL, NULL };

	if (notify) {
		if (asprintf(&notify_env, "NOTIFY_SOCKET=%s", notify) < 0)
			err(1, "notification environment");
		env[1] = notify_env;
	}

	if (lstat(ADSP, &st) || !S_ISCHR(st.st_mode) || st.st_uid || st.st_gid ||
	    (st.st_mode & 0777) != 0600)
		errx(1, "private FastRPC device required");
	if (mount(NULL, RUNTIME, NULL, MS_REMOUNT | FLAGS, NULL) ||
	    chdir("/") || close_range(3, ~0U, 0) || setgroups(0, NULL) ||
	    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
		err(1, "seal SSC runtime");
	for (int cap = 0; ; cap++) {
		if (prctl(PR_CAPBSET_DROP, cap, 0, 0, 0) == 0)
			continue;
		if (errno == EINVAL)
			break;
		err(1, "drop capability");
	}
	/* Clear inheritable capabilities as well as the bounding set. */
	if (syscall(SYS_capset, &header, empty))
		err(1, "disable root privileges");
	execle(PRIVATE "/hexagonrpcd", "hexagonrpcd", "-s", "-d", "adsp",
	       "-f", ADSP, "-R", RUNTIME, (char *)NULL, env);
	err(1, "execute private hexagonrpcd");
}

int main(int argc, char **argv)
{
	struct statfs fs;
	struct stat st;
	char model[128] = {0};
	int ro = 0, dev, root;
	char source[64];
	int fd;

	if (argc != 2 || strcmp(argv[1], "--serve"))
		errx(1, "usage: prepare --serve");
	if (setrlimit(RLIMIT_CORE, &(struct rlimit){0, 0}))
		err(1, "disable core dumps");
	fd = open("/proc/device-tree/model", O_RDONLY | O_CLOEXEC);

	umask(077);
	if (fd < 0 || read(fd, model, sizeof(model) - 1) <= 0 || close(fd) ||
	    strcmp(model, "Qualcomm Technologies, Inc. Sun MTP,dodge"))
		errx(1, "unexpected board");
	if (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_PRIVATE | MS_REC, NULL))
		err(1, "private mount namespace");
	if (mount("tmpfs", RUNTIME, "tmpfs", MS_NODEV | MS_NOSUID | MS_NOEXEC,
		  "mode=0700,noswap") || chdir(RUNTIME))
		err(1, "private tmpfs");
	if (statfs(".", &fs) || fs.f_type != TMPFS_MAGIC || stat(".", &st) ||
	    st.st_uid || st.st_gid || (st.st_mode & 0777) != 0700)
		errx(1, "private root tmpfs directory required");
	dev = open(PERSIST, O_RDONLY | O_CLOEXEC);
	if (dev < 0 || fstat(dev, &st) || !S_ISBLK(st.st_mode) ||
	    ioctl(dev, BLKROGET, &ro) || ro != 1)
		errx(1, "read-only persist block device required");
	/* Mount the same device we checked even if the label link changes. */
	snprintf(source, sizeof(source), "/proc/self/fd/%d", dev);
	if (mkdir("source", 0700) || mount(source, "source", "ext4", FLAGS, "noload"))
		err(1, "private read-only mount");
	root = directory(AT_FDCWD, "source");
	struct stat mounted;
	if (fstat(root, &mounted) || mounted.st_dev != st.st_rdev ||
	    fstatfs(root, &fs) || (fs.f_flags & FLAGS) != FLAGS)
		errx(1, "unexpected mount");
	close(dev);
	stage(root);
	close(root);
	if (umount("source") || rmdir("source"))
		err(1, "unmount persist");
	if (symlink(CONFIG_ROOT "/socinfo", "socinfo") ||
	    symlink(CONFIG_ROOT "/sensors/config", "sensors/config") ||
	    symlink(CONFIG_ROOT "/sensors/odm-config", "sensors/odm-config") ||
	    symlink(CONFIG_ROOT "/sensors/sns_reg.conf", "sensors/sns_reg.conf"))
		err(1, "configuration links");
	serve();
	return 0;
}
#endif
