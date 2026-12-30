// SPDX-License-Identifier: GPL-2.0-only
/* Compile-only study. Not registered, does not enable power. */
#include <linux/module.h>
#include <linux/property.h>
#include <linux/usb.h>
#include <linux/usb/role.h>
#include <linux/usb/typec.h>
#include "ucsi.h"

static int active_root(struct usb_device *udev, void *context)
{
	struct device *dev;

	if (udev->parent || !udev->bus || udev->bus->root_hub != udev ||
	    udev->state != USB_STATE_CONFIGURED)
		return 0;
	for (dev = udev->bus->controller; dev; dev = dev->parent)
		if (dev_fwnode(dev) == context)
			return 1;
	return 0;
}

/* Take the role snapshot separately from USB enumeration. The caller must
 * recheck attachment generation after dropping the connector lock.
 */
static bool __used source_snapshot(struct ucsi_connector *con)
{
	lockdep_assert_held(&con->lock);
	return con->partner && UCSI_CONSTAT(con, CONNECTED) &&
	       UCSI_CONSTAT(con, PWR_DIR) == TYPEC_SOURCE &&
	       typec_get_data_role(con->port) == TYPEC_HOST &&
	       usb_role_switch_get_role(con->usb_role_sw) == USB_ROLE_HOST;
}

static bool __used controller_ready(struct fwnode_handle *connector)
{
	struct fwnode_handle *ep, *remote;
	bool ready = false;

	fwnode_graph_for_each_endpoint(connector, ep) {
		remote = fwnode_graph_get_remote_port_parent(ep);
		if (!remote)
			continue;
		if (fwnode_property_present(remote, "usb-role-switch"))
			ready = usb_for_each_dev(remote, active_root) == 1;
		fwnode_handle_put(remote);
		if (ready) {
			fwnode_handle_put(ep);
			break;
		}
	}
	return ready;
}
MODULE_LICENSE("GPL");
