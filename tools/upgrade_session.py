"""Non-secret session handoff for ADB-assisted, verified native upgrades.

The caller owns the device binding, idle/USB checks, backups and RXR1 verification.
Never copy a private file or serialize the launcher's full status response.
"""
import time

CONTROL = "/system/vendor/rockbox-zx300/network/networkctl.sh"
MODES = ("wired", "balanced", "sony-bluetooth", "pan-bluetooth")
# Only file presence crosses USB. A saved jar does not imply a valid login.
INVENTORY = """
d=/data/rockbox-zx300
for f in cloud-account/cookies.txt network/phone network/headphone network/keys.tlv; do
    if test -f "$d/$f" && test ! -L "$d/$f" && test -s "$d/$f"; then echo 1; else echo 0; fi
done
"""
SUSPEND = f'''test ! -e /tmp/zx300-wiliwili/active
test ! -e /tmp/zx300-launch-session
test ! -e /tmp/zx300-sony-dispatch.lock
test -d /tmp/zx300-pan-r22/lock
test "$($B cat /tmp/zx300-pan-r22/status)" = connected
$B sh {CONTROL} suspend >/dev/null 2>&1'''
RESTORE = f"""if $B sh {CONTROL} restore >/dev/null 2>&1; then echo accepted; else echo deferred; fi"""


def _busy(status):
    return (any(status.get(k) for k in ("busy", "outputSwitching", "audioReconnecting"))
            or status["player"]["running"] or (status.get("batch") or {}).get("running"))


def preferences(shell, status):
    flags = shell(INVENTORY).split()
    if len(flags) != 4 or set(flags) - {"0", "1"} or status["audioOutput"] not in MODES:
        raise RuntimeError("Invalid session inventory")
    return dict(zip(("jar", "phone", "headphone", "bonds"), (x == "1" for x in flags)),
                mode=status["audioOutput"], auto=status.get("autoConnect") is True)


def snapshot(shell, status):
    """Call only after the existing device, storage, audio and app guards."""
    saved = preferences(shell, status)
    online = status["network"] == "connected"
    if (_busy(status) or status["network"] not in ("", "disconnected", "connected")
            or online != status["panOwned"]):
        raise RuntimeError("Session not idle or network in transition")
    if online and not (saved["auto"] and saved["phone"] and saved["bonds"]
                       and saved["mode"] != "sony-bluetooth"
                       and (saved["mode"] != "pan-bluetooth" or saved["headphone"])):
        raise RuntimeError("Cannot restore this connection automatically")
    return dict(preferences=saved, online=online)


def suspend(shell, status, before):
    """Pause a live PAN without clearing autoconnect. Never stop user playback."""
    if status["active"] or snapshot(shell, status) != before:
        raise RuntimeError("Session changed during preparation")
    if before["online"]:
        shell(SUSPEND)


def verify_paused(shell, status, before):
    """Recheck before staging and activation, in addition to normal idle checks."""
    if status["active"] or snapshot(shell, status) != dict(before, online=False):
        raise RuntimeError("Account or network preferences changed before activation")


def links(status):
    owned = status.get("panOwned") is True
    return dict(hotspot=owned and status["network"] == "connected",
                headset=owned and status["audioOutput"] == "pan-bluetooth"
                and status.get("panAudioStatus") in ("ready", "streaming"))


def restore_verified(shell, read_status, before, proof, *, samples=20, sleep=time.sleep):
    """Best effort after confirmed RXR1. Do not retry installation or modify prefs."""
    if (proof.get("status") != "verified" or proof.get("receipt") != "RXR1 verified"
            or proof.get("confirmed") is not True or proof.get("system") != "ro"
            or shell("cat /proc/sys/kernel/random/boot_id") != proof["boot"]):
        raise RuntimeError("No verified handoff for current boot")
    status = read_status()
    same = preferences(shell, status) == before["preferences"]
    def report(action):
        return dict(action=action, preferencesRetained=same, **links(status))
    if not same:
        return report("preferences-changed")
    if not before["online"]:
        return report("no-previous-pan")
    if status["panOwned"] or status["active"] or _busy(status) or status["network"] not in ("", "disconnected"):
        return report("already-managed")
    if shell(RESTORE) != "accepted":
        return report("deferred")
    for _ in range(samples):
        sleep(1)
        status = read_status()
        if status["audioOutput"] != before["preferences"]["mode"] or not status.get("autoConnect"):
            same = False
            return report("preferences-changed")
        actual = links(status)
        if actual["hotspot"] and (status["audioOutput"] != "pan-bluetooth" or actual["headset"]):
            return report("connected")
        if not status["panOwned"] or status["active"] or _busy(status):
            break
    return report("unconfirmed")
