/* SPDX-License-Identifier: MIT */
/* Optional systemd notification protocol, without a libsystemd dependency. */
#ifndef HEXAGONRPC_NOTIFY_READY_H
#define HEXAGONRPC_NOTIFY_READY_H
#include <errno.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

static int notify_ready(void)
{
	const char *path = getenv("NOTIFY_SOCKET");
	struct sockaddr_un address = { .sun_family = AF_UNIX };
	static const char message[] = "READY=1\nSTATUS=Read-only SSC listener registered";
	size_t length;
	int fd, saved;
	ssize_t sent;

	if (!path)
		return 0;
	length = strlen(path);
	if (length < 2 || length >= sizeof(address.sun_path) ||
	    (path[0] != '/' && path[0] != '@'))
		return -EINVAL;
	memcpy(address.sun_path, path, length + 1);
	if (path[0] == '@')
		address.sun_path[0] = 0;
	fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
	if (fd < 0)
		return -errno;
	sent = sendto(fd, message, sizeof(message) - 1, MSG_NOSIGNAL,
		      (struct sockaddr *)&address, offsetof(struct sockaddr_un, sun_path) +
		      length + (path[0] == '/'));
	saved = errno;
	close(fd);
	return sent == sizeof(message) - 1 ? 0 : -(sent < 0 ? saved : EIO);
}
#endif
