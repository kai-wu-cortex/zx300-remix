#ifndef ZX300_NATIVE_INSTALLER_STATE_H
#define ZX300_NATIVE_INSTALLER_STATE_H

/* Host transport exit and USB disappearance never prove device completion.
 * Restore persisted RX_WAITING before accepting any UI input after restart. */
typedef enum {
    RX_IDLE, RX_READY, RX_STAGING, RX_ARMING, RX_WAITING, RX_DONE, RX_FAILED
} rx_state;

typedef enum {
    RX_PACKAGE_AND_DEVICE_OK, RX_CLICK_INSTALL, RX_STAGED_VERIFIED,
    RX_REQUEST_PERSISTED, RX_USB_GONE, RX_TRANSPORT_EXITED, RX_TIMEOUT,
    RX_FOREIGN_RECEIPT, RX_VERIFIED_RECEIPT, RX_DEVICE_FAILED, RX_DEVICE_CHANGED
} rx_event;

typedef enum {
    RX_REFUSE, RX_ENABLE_INSTALL, RX_STAGE, RX_PERSIST_REQUEST, RX_TRIGGER_ONCE,
    RX_WAIT, RX_SHOW_SUCCESS, RX_SHOW_FAILURE
} rx_action;

static rx_action rx_step(rx_state *state, rx_event event)
{
    if (event == RX_DEVICE_FAILED || event == RX_DEVICE_CHANGED) {
        if (*state == RX_DONE || *state == RX_FAILED) return RX_REFUSE;
        *state = RX_FAILED;
        return RX_SHOW_FAILURE;
    }
    switch (*state) {
    case RX_IDLE:
        if (event == RX_PACKAGE_AND_DEVICE_OK) {
            *state = RX_READY; return RX_ENABLE_INSTALL;
        }
        break;
    case RX_READY:
        if (event == RX_PACKAGE_AND_DEVICE_OK) return RX_ENABLE_INSTALL;
        if (event == RX_CLICK_INSTALL) {
            *state = RX_STAGING; return RX_STAGE;
        }
        break;
    case RX_STAGING:
        if (event == RX_STAGED_VERIFIED) {
            *state = RX_ARMING; return RX_PERSIST_REQUEST;
        }
        break;
    case RX_ARMING:
        if (event == RX_REQUEST_PERSISTED) {
            *state = RX_WAITING; return RX_TRIGGER_ONCE;
        }
        break;
    case RX_WAITING:
        if (event == RX_VERIFIED_RECEIPT) {
            *state = RX_DONE; return RX_SHOW_SUCCESS;
        }
        if (event == RX_USB_GONE || event == RX_TRANSPORT_EXITED || event == RX_TIMEOUT)
            return RX_WAIT;
        break;
    case RX_DONE:
    case RX_FAILED:
        break;
    }
    return RX_REFUSE;
}
#endif
