/* SPDX-License-Identifier: GPL-2.0-only */
/* qcom_battmgr holds its request mutex for each lease transaction.
 * Indications only update state and enqueue work under op13_otg_lock.
 */
static bool op13_otg_online(struct qcom_battmgr *b)
{
	return b->service_up && b->op13_otg_auto_notifications_ready &&
	       !b->op13_otg_stopping && !b->op13_otg_poisoned;
}

static void op13_otg_kick(struct qcom_battmgr *b)
{
	lockdep_assert_held(&b->op13_otg_lock);
	if (b->op13_connector && !b->op13_otg_stopping)
		schedule_work(&b->op13_otg_auto_work);
}

static void op13_otg_change(struct qcom_battmgr *b, bool detach)
{
	lockdep_assert_held(&b->op13_otg_lock);
	if (!++b->op13_otg_auto_generation)
		b->op13_otg_poisoned = true;
	if (detach) {
		b->op13_otg_auto_detach_pending = true;
		b->op13_otg_auto_source = false;
	}
	op13_otg_kick(b);
}

/* The ordinary SM8350 replies carry centi-degrees C and hundredths
 * of a percent. Never infer an initial sample from zeroed storage.
 * Caller holds the event lock. The board uses a silicon pack.
 */
static unsigned int op13_otg_limit(struct qcom_battmgr *b)
{
	if (!b->op13_temp_seen || !b->op13_soc_seen ||
	    b->op13_overtemp)
		return 0;
	return b->status.percent <= 1 ? 500 : OP13_OTG_SUPPLY_CURRENT_TARGET;
}

static void op13_otg_battery(struct qcom_battmgr *b, bool temperature, int value)
{
	unsigned int old, limit;

	guard(spinlock_irqsave)(&b->op13_otg_lock);
	old = op13_otg_limit(b);
	if (temperature) {
		b->op13_temp_seen = b->service_up && value >= -4000 && value <= 10000;
		b->op13_overtemp = value > 5400;
		b->status.temperature = b->op13_temp_seen ?
			DIV_ROUND_CLOSEST(value, 10) : -1000;
	} else {
		b->op13_soc_seen = b->service_up && value >= 0 && value <= 10000;
		b->status.percent = b->op13_soc_seen ? value / 100 : -1;
	}
	limit = op13_otg_limit(b);
	if (b->op13_connector && !b->op13_otg_stopping &&
	    b->op13_otg_auto_source && old != limit)
		op13_otg_change(b, !limit);
}

static void op13_otg_roles(void *priv, unsigned long sources)
{
	struct qcom_battmgr *b = priv;
	bool host = sources & BIT(0);

	guard(spinlock_irqsave)(&b->op13_otg_lock);
	if (b->op13_otg_stopping)
		return;
	if (host != b->op13_host_source) {
		b->op13_host_source = host;
		op13_otg_change(b, !host);
	} else if (host) {
		op13_otg_kick(b);
	}
}

static bool op13_otg_auto_notification(struct qcom_battmgr *b,
				       const void *data, size_t len)
{
	unsigned int source;

	if (!b->op13_connector || len != 16 ||
	    !op13_otg_auto_decode(data, len, &source))
		return false;

	guard(spinlock_irqsave)(&b->op13_otg_lock);
	if (b->service_up && !b->op13_otg_stopping && !b->op13_otg_poisoned) {
		/* Re-arming detection can itself elicit another idle 0x51.
		 * Only a new source request makes the next revoke distinct.
		 */
		if (!source && b->op13_otg_fw_detached)
			return true;
		b->op13_otg_fw_detached = !source;
		b->op13_otg_auto_source = source;
		op13_otg_change(b, !source);
	}
	return true;
}

static int op13_active_root(struct usb_device *udev, void *context)
{
	struct device *dev;

	if (udev->parent || !udev->bus || udev->bus->root_hub != udev ||
	    READ_ONCE(udev->state) != USB_STATE_CONFIGURED)
		return 0;
	for (dev = udev->bus->controller; dev; dev = dev->parent)
		if (dev_fwnode(dev) == context)
			return 1;
	return 0;
}

static bool op13_controller_ready(struct fwnode_handle *connector)
{
	struct fwnode_handle *ep, *remote;
	bool ready = false;

	fwnode_graph_for_each_endpoint(connector, ep) {
		remote = fwnode_graph_get_remote_port_parent(ep);
		if (!remote)
			continue;
		if (fwnode_property_present(remote, "usb-role-switch"))
			ready = usb_for_each_dev(remote, op13_active_root) == 1;
		fwnode_handle_put(remote);
		if (ready) {
			fwnode_handle_put(ep);
			break;
		}
	}
	return ready;
}

/* USB_DEVICE_ADD follows configuration. Loss of a hub during xHCI
 * reconstruction alone must not cut power to an existing source.
 */
static int op13_otg_usb_event(struct notifier_block *nb, unsigned long event, void *data)
{
	struct qcom_battmgr *b = container_of(nb, struct qcom_battmgr, op13_usb_nb);
	struct usb_device *udev = data;

	if (event == USB_DEVICE_ADD && !udev->parent) {
		guard(spinlock_irqsave)(&b->op13_otg_lock);
		if (b->op13_host_source)
			op13_otg_kick(b);
	}
	return NOTIFY_DONE;
}

/* Partner, connection, data and power role come from the locked UCSI
 * snapshot. Check the asynchronous DWC3 role outside the connector lock.
 */
static bool op13_source_snapshot(struct qcom_battmgr *b)
{
	struct usb_role_switch *sw = fwnode_usb_role_switch_get(b->op13_connector);
	bool host;

	if (IS_ERR_OR_NULL(sw))
		return false;
	host = usb_role_switch_get_role(sw) == USB_ROLE_HOST;
	usb_role_switch_put(sw);
	return host;
}

static bool op13_otg_valid(struct qcom_battmgr *b, unsigned int generation)
{
	return op13_otg_online(b) && !b->op13_otg_auto_detach_pending &&
	       b->op13_host_source && b->op13_otg_auto_source && generation &&
	       generation == b->op13_otg_auto_generation;
}

static bool op13_otg_forward_allowed(struct qcom_battmgr *b)
{
	lockdep_assert_held(&b->op13_otg_lock);
	return op13_otg_online(b) && !b->op13_otg_auto_detach_pending &&
	       ktime_get_boottime_ns() < b->op13_otg_supply_deadline &&
	       (!b->op13_otg_auto_starting ||
		op13_otg_valid(b, b->op13_otg_auto_start_generation));
}

static bool op13_otg_can_send(void *context)
{
	struct qcom_battmgr *b = context;

	guard(spinlock_irqsave)(&b->op13_otg_lock);
	return op13_otg_forward_allowed(b);
}

static int op13_otg_native_expired(void *context)
{
	return !op13_otg_can_send(context);
}

static void op13_otg_restore_locked(struct qcom_battmgr *b)
{
	struct op13_otg_supply_io io = op13_otg_supply_io(b);

	lockdep_assert_held(&b->lock);
	if (op13_otg_supply_restore(&b->op13_otg_supply_lease, &io))
		dev_err_once(b->dev, "OTG restoration unconfirmed, locked until reboot\n");
	op13_otg_awake_release(b);
}

/* Do not reuse a request that failed admission or lost its role. Preserve
 * any new request received during the transaction for the queued worker.
 */
static void op13_otg_abort(struct qcom_battmgr *b, unsigned int generation)
{
	scoped_guard(spinlock_irqsave, &b->op13_otg_lock)
		if (generation == b->op13_otg_auto_generation)
			b->op13_otg_auto_source = false;
	op13_otg_restore_locked(b);
}

/* Transaction budget only. No periodic work or active-session timer. */
static void op13_otg_deadline(struct qcom_battmgr *b)
{
	b->op13_otg_supply_deadline = ktime_get_boottime_ns() +
		(u64)OP13_OTG_AUTO_WATCHDOG_SECONDS * NSEC_PER_SEC;
}

static void op13_otg_auto_worker(struct work_struct *work)
{
	struct qcom_battmgr *b = container_of(work, struct qcom_battmgr,
					     op13_otg_auto_work);
	struct op13_otg_supply_lease *lease = &b->op13_otg_supply_lease;
	struct op13_otg_supply_io io = op13_otg_supply_io(b);
	unsigned int generation, limit, actual;
	bool restore, online, source, active;
	int ret;

	guard(mutex)(&b->lock);
	io.expired = op13_otg_native_expired;
	scoped_guard(spinlock_irqsave, &b->op13_otg_lock) {
		online = op13_otg_online(b);
		restore = b->op13_otg_auto_detach_pending || !online;
		b->op13_otg_auto_detach_pending = false;
	}
	if (restore) {
		op13_otg_restore_locked(b);
		/* Restoration may have delivered another detach. Its pending
		 * work owns the next arm, including the baseline checks.
		 */
		guard(spinlock_irqsave)(&b->op13_otg_lock);
		if (b->op13_otg_auto_detach_pending || !op13_otg_online(b))
			return;
	}
	if (!online || !b->op13_connector)
		return;

	if (lease->state == OP13_OTG_SUPPLY_IDLE || lease->state == OP13_OTG_SUPPLY_RESTORED) {
		op13_otg_deadline(b);
		ret = op13_otg_auto_arm(lease, &io);
		if (ret) {
			/* A detach during the initial GETs can cancel arm before
			 * any SET. Allow the next attachment to check both zeros
			 * again, without reopening a poisoned or dirty lease.
			 */
			scoped_guard(spinlock_irqsave, &b->op13_otg_lock) {
				if (lease->state == OP13_OTG_SUPPLY_REFUSED &&
				    b->op13_otg_auto_detach_pending && op13_otg_online(b))
					lease->state = OP13_OTG_SUPPLY_IDLE;
			}
			op13_otg_restore_locked(b);
			return;
		}
	}
	active = lease->state == OP13_OTG_SUPPLY_ACTIVE;
	if (!active && lease->state != OP13_OTG_SUPPLY_ARMED)
		return;

	scoped_guard(spinlock_irqsave, &b->op13_otg_lock) {
		generation = b->op13_otg_auto_generation;
		limit = op13_otg_limit(b);
		source = op13_otg_valid(b, generation);
	}
	if (!limit || !source || !op13_source_snapshot(b)) {
		if (active)
			op13_otg_abort(b, generation);
		return;
	}

	/* Never raise a live limit. A new attachment may negotiate again. */
	if (active && limit >= b->op13_source_ma)
		return;
	if (!active) {
		if (!op13_controller_ready(b->op13_connector) || !op13_source_snapshot(b))
			return;
	}
	scoped_guard(spinlock_irqsave, &b->op13_otg_lock) {
		if (!op13_otg_valid(b, generation))
			return;
		b->op13_otg_auto_start_generation = generation;
		b->op13_otg_auto_starting = true;
	}
	op13_otg_deadline(b);
	if (active) {
		ret = io.set(b, 64, limit) || io.get(b, 64, &actual) ||
		      actual != limit || io.expired(b);
	} else {
		__pm_stay_awake(b->op13_otg_wakeup);
		b->op13_otg_awake = true;
		ret = op13_otg_supply_start_limit(lease, &io, limit);
	}
	scoped_guard(spinlock_irqsave, &b->op13_otg_lock) {
		b->op13_otg_auto_starting = false;
		source = op13_otg_valid(b, generation);
	}
	if (ret || !source)
		op13_otg_abort(b, generation);
	else
		b->op13_source_ma = limit;
}

static void op13_otg_stop(struct qcom_battmgr *b)
{
	scoped_guard(spinlock_irqsave, &b->op13_otg_lock)
		WRITE_ONCE(b->op13_otg_stopping, true);

	cancel_work_sync(&b->enable_work);
	cancel_work_sync(&b->op13_otg_auto_work);
	guard(mutex)(&b->lock);
	op13_otg_restore_locked(b);
}

static void op13_otg_auto_remove(void *data)
{
	struct qcom_battmgr *b = data;

	op13_otg_stop(b);
	if (b->op13_connector)
		usb_unregister_notify(&b->op13_usb_nb);
	fwnode_handle_put(b->op13_connector);
}

static int op13_otg_native_init(struct qcom_battmgr *b)
{
	if (!oneplus13_otg_auto || !b->op13_gauge || !op13_otg_machine())
		return 0;
	if (IS_MODULE(CONFIG_BATTERY_QCOM_BATTMGR) || !b->op13_otg_wakeup ||
	    atomic_cmpxchg(&op13_otg_boot_used, 0, 1))
		return -EBUSY;

	device_for_each_child_node_scoped(b->dev, child) {
		u32 port;

		if (!fwnode_device_is_compatible(child, "usb-c-connector") ||
		    fwnode_property_read_u32(child, "reg", &port) || port)
			continue;
		b->op13_connector = fwnode_handle_get(child);
		b->op13_usb_nb.notifier_call = op13_otg_usb_event;
		usb_register_notify(&b->op13_usb_nb);
		pmic_glink_client_set_role_cb(b->client, op13_otg_roles);
		return 0;
	}
	return -ENODEV;
}
