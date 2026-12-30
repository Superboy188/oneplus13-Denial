#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Request a fresh power_supply event on resume or local desktop unlock."""
from pathlib import Path
import time

BATTERY = Path("/sys/class/power_supply/qcom-battmgr-bat/uevent")
LOGIN = "org.freedesktop.login1"
ROOT = "/org/freedesktop/login1"
SESSION = LOGIN + ".Session"
PROPERTIES = "org.freedesktop.DBus.Properties"


def refresh(uevent=BATTERY):
    # Change is the standard uevent action. Never write a battery property.
    uevent.write_text("change\n")


def reason_for_signal(path, signal, args, active_session):
    if signal == "PrepareForSleep" and path == ROOT and args == (False,):
        return "resume"
    if (signal == "PropertiesChanged" and path.startswith(ROOT + "/session/")
            and args[0] == SESSION and args[1].get("LockedHint") is False
            and path == active_session()):
        return "unlock"
    return None


def main():
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    loop = GLib.MainLoop()
    last = -1.0
    retry = None

    def active_session():
        # Ignore remote logins and inactive sessions.
        value = bus.call_sync(LOGIN, ROOT + "/seat/seat0", PROPERTIES, "Get",
                              GLib.Variant("(ss)", (LOGIN + ".Seat", "ActiveSession")),
                              GLib.VariantType.new("(v)"), Gio.DBusCallFlags.NONE, 1000, None)
        return value.unpack()[0][1]

    def send(reason, retrying=False):
        nonlocal last, retry
        retry = None
        now = time.clock_gettime(time.CLOCK_BOOTTIME)
        if now - last < 0.5:
            return GLib.SOURCE_REMOVE
        try:
            refresh()
        except OSError as exc:
            print(f"Battery refresh failed on {reason}: {exc}", flush=True)
            if not retrying:
                retry = GLib.timeout_add(1000, send, reason, True)
        else:
            last = now
            print(f"Battery change requested on {reason}", flush=True)
        return GLib.SOURCE_REMOVE

    def changed(connection, sender, path, interface, signal, params):
        nonlocal retry
        try:
            reason = reason_for_signal(path, signal, params.unpack(), active_session)
        except GLib.Error as exc:
            print(f"Cannot identify active session: {exc}", flush=True)
            return
        if reason or signal == "PrepareForSleep":
            if retry is not None:
                GLib.source_remove(retry)
                retry = None
            if reason:
                send(reason)

    bus.signal_subscribe(LOGIN, LOGIN + ".Manager", "PrepareForSleep", ROOT,
                         None, Gio.DBusSignalFlags.NONE, changed)
    bus.signal_subscribe(LOGIN, PROPERTIES, "PropertiesChanged", None,
                         SESSION, Gio.DBusSignalFlags.NONE, changed)
    loop.run()


if __name__ == "__main__":
    main()
