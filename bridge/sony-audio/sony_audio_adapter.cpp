// SPDX-License-Identifier: GPL-2.0-or-later
#include "sony_audio_adapter.h"
#include <QJsonArray>
#include <QAbstractItemModel>
#include <QCryptographicHash>
#include <QJsonDocument>
#include <QMetaMethod>
#include <QMetaProperty>
#include <QThread>
#include <cmath>

static const char *const classes[] = {
    "dmpapp::LibraryTopViewModel", "dmpapp::DACViewModel",
    "dmpapp::BtReceiverViewModel", "dmpapp::BtConnectViewModel",
    "dmpapp::SettingTopViewModel", "dmpapp::OutputSettingViewModel"
};

bool SonyAudioAdapter::bind(QObject *obj)
{
    if (!obj || obj->thread() != QThread::currentThread()) return false;
    for (const char *name : classes) {
        if (qstrcmp(obj->metaObject()->className(), name)) continue;
        // Multiple live view models need a caller-selected active instance.
        // Silently replacing one would send commands to the wrong screen.
        if (objects.value(name) && objects.value(name) != obj) return false;
        objects.insert(name, obj);
        return true;
    }
    return false;
}

void SonyAudioAdapter::setFrontendLease(bool released, bool running)
{
    lease = released && running;
}

QObject *SonyAudioAdapter::object(const char *name) const
{
    QObject *obj = objects.value(QString::fromLatin1(name));
    return obj && obj->thread() == QThread::currentThread() ? obj : nullptr;
}

static QJsonValue property(QObject *obj, const char *name)
{
    if (!obj) return QJsonValue(QJsonValue::Null);
    int index = obj->metaObject()->indexOfProperty(name);
    if (index < 0) return QJsonValue(QJsonValue::Null);
    return QJsonValue::fromVariant(obj->metaObject()->property(index).read(obj));
}

// Return only a bounded, real Qt model snapshot. Unknown QVariant layouts are
// unavailable, rather than guessed offsets into Sony-owned memory.
static QJsonObject devices(QObject *tx)
{
    QJsonObject out;
    if (!tx) return out;
    QObject *raw = tx->property("modelList").value<QObject *>();
    auto *model = qobject_cast<QAbstractItemModel *>(raw);
    if (!model || model->thread() != QThread::currentThread()) return out;
    int count = model->rowCount();
    if (count < 0 || count > 128) return out;
    const auto roles = model->roleNames();
    QJsonArray rows;
    for (int i = 0; i < count; i++) {
        QJsonObject row;
        for (auto role = roles.constBegin(); role != roles.constEnd(); ++role) {
            if (role.value().size() > 128) return QJsonObject();
            QVariant value = model->data(model->index(i, 0), role.key());
            if (value.toString().size() > 1024) return QJsonObject();
            row[QString::fromLatin1(role.value())] = QJsonValue::fromVariant(value);
        }
        rows.append(row);
    }
    out["rows"] = rows;
    out["revision"] = QString::fromLatin1(QCryptographicHash::hash(
        QJsonDocument(rows).toJson(QJsonDocument::Compact), QCryptographicHash::Sha256).toHex());
    return out;
}

QJsonObject SonyAudioAdapter::snapshot() const
{
    QObject *library = object(classes[0]), *dac = object(classes[1]);
    QObject *rx = object(classes[2]), *tx = object(classes[3]);
    QObject *settings = object(classes[4]), *output = object(classes[5]);
    QJsonObject usbRx;
    usbRx["available"] = property(library, "isAvailableDACMode");
    usbRx["active"] = property(output, "isFunctionDac");
    usbRx["connected"] = property(dac, "isDacConnect");
    usbRx["stream"] = property(dac, "streamingInfo");
    usbRx["volume"] = property(dac, "volume");
    QJsonObject btRx;
    btRx["available"] = property(library, "is_available_bt_receiver");
    btRx["active"] = property(output, "is_function_bt_receiver");
    btRx["device"] = property(rx, "connected_device_name");
    btRx["codec"] = property(rx, "connection_codec_name");
    btRx["message"] = property(rx, "main_message");
    btRx["primary_label"] = property(rx, "main_button_title");
    btRx["busy"] = property(rx, "is_show_progress");
    // An unknown enum is retained as a raw value, never guessed as connected.
    btRx["sony_state"] = property(rx, "state_type");
    QJsonObject btTx;
    btTx["enabled"] = property(tx, "bluetoothStatus");
    btTx["message"] = property(settings, "btStatusInfo");
    btTx["connected"] = QJsonValue(QJsonValue::Null);
    btTx["device_list_available"] = property(tx, "validPairedList");
    btTx["devices"] = devices(tx);
    QJsonObject usbTx;
    usbTx["connected"] = property(settings, "is_usb_audio_connect");
    usbTx["routing"] = "sony_automatic";
    usbTx["streaming"] = QJsonValue(QJsonValue::Null);
    QJsonObject state;
    state["usb_rx"] = usbRx; state["usb_tx"] = usbTx;
    state["bt_rx"] = btRx; state["bt_tx"] = btTx;
    state["frontend_lease"] = lease;
    return state;
}

QJsonObject SonyAudioAdapter::fail(const char *error) const
{
    QJsonObject out;
    out["protocol"] = 1; out["result"] = "error"; out["error"] = error;
    out["state"] = snapshot();
    return out;
}

struct Action {
    const char *name, *className, *method, *argument, *resultType;
};
static const Action actions[] = {
    {"usb_rx.enter", classes[0], "OnDacStartDialogAccepted", nullptr, "void"},
    {"usb_rx.leave", classes[1], "ExitDialogAccepted", nullptr, "void"},
    {"usb_rx.volume_up", classes[1], "OnUpButtonClicked", nullptr, "void"},
    {"usb_rx.volume_down", classes[1], "OnDownButtonClicked", nullptr, "void"},
    {"bt_rx.enter", classes[0], "OnReceiverStartDialogAccepted", nullptr, "void"},
    {"bt_rx.primary", classes[2], "OnClickedMainButton", nullptr, "void"},
    {"bt_rx.back", classes[2], "OnClickedBackButton", nullptr, "void"},
    {"bt_rx.accept_dialog", classes[2], "OnDialogAccepted", nullptr, "void"},
    {"bt_tx.scan", classes[3], "searchDevice", nullptr, "void"},
    {"bt_tx.stop_scan", classes[3], "searchDeviceStop", nullptr, "void"},
    {"bt_tx.select", classes[3], "selectDevice", "int", "bool"},
    {"bt_tx.connect_selected", classes[3], "changeConnectionDevice", nullptr, "bool"},
    {"bt_tx.disconnect", classes[3], "disconnectDevice", nullptr, "bool"},
    {"bt_tx.cancel", classes[3], "connectCancel", nullptr, "bool"},
    {"bt_tx.confirm_pairing", classes[3], "setNumericComparison", "bool", "bool"}
};

QJsonObject SonyAudioAdapter::request(const QJsonObject &req)
{
    if (req.value("protocol").toInt(-1) != 1) return fail("protocol_mismatch");
    QString command = req.value("command").toString();
    if (command == "status") {
        QJsonObject out; out["protocol"] = 1; out["result"] = "ok";
        out["state"] = snapshot(); return out;
    }
    const Action *action = nullptr;
    for (const auto &item : actions) if (command == item.name) action = &item;
    if (!action) return fail("unsupported_command");
    // Set only by the launcher integration, never by an untrusted request.
    if (!lease) return fail("audio_ownership_not_released");
    QObject *obj = object(action->className);
    if (!obj) return fail("sony_object_unavailable");
    if (command.endsWith(".enter")) {
        const char *feature = command == "usb_rx.enter" ? "isAvailableDACMode" : "is_available_bt_receiver";
        if (!property(obj, feature).isBool() || !property(obj, feature).toBool())
            return fail("sony_feature_unavailable");
        // Switching across active receivers requires the frontend to leave the
        // current mode and wait for Sony's inactive notification first.
        QObject *output = object(classes[5]);
        QJsonValue usb = property(output, "isFunctionDac");
        QJsonValue bt = property(output, "is_function_bt_receiver");
        if (!usb.isBool() || !bt.isBool()) return fail("mode_state_unknown");
        if (usb.toBool() || bt.toBool()) return fail("receiver_already_active");
    }
    QByteArray signature(action->method);
    signature += '('; if (action->argument) signature += action->argument;
    signature += ')';
    int index = obj->metaObject()->indexOfMethod(signature.constData());
    if (index < 0) return fail("sony_signature_mismatch");
    QMetaMethod method = obj->metaObject()->method(index);
    if (method.methodType() == QMetaMethod::Signal) return fail("not_a_command");
    if (qstrcmp(method.typeName(), action->resultType)) return fail("sony_return_type_mismatch");
    bool accepted, sonyAccepted = true;
    QGenericReturnArgument returnValue = !qstrcmp(action->resultType, "bool") ?
        Q_RETURN_ARG(bool, sonyAccepted) : QGenericReturnArgument();
    if (!action->argument) {
        accepted = method.invoke(obj, Qt::DirectConnection, returnValue);
    } else if (!qstrcmp(action->argument, "int")) {
        QJsonValue v = req.value("value"); double n = v.toDouble(-1);
        if (!v.isDouble() || !std::isfinite(n) || n < 0 || n > 1023 || std::floor(n) != n)
            return fail("invalid_device_index");
        QJsonObject list = devices(obj);
        if (!list.contains("rows")) return fail("device_list_unavailable");
        if (req.value("list_revision") != list.value("revision"))
            return fail("device_list_changed");
        if (n >= list.value("rows").toArray().size()) return fail("invalid_device_index");
        int value = int(n);
        accepted = method.invoke(obj, Qt::DirectConnection, returnValue, Q_ARG(int, value));
    } else {
        if (!req.value("value").isBool()) return fail("invalid_boolean");
        bool value = req.value("value").toBool();
        accepted = method.invoke(obj, Qt::DirectConnection, returnValue, Q_ARG(bool, value));
    }
    if (!accepted) return fail("sony_invoke_failed");
    if (!sonyAccepted) return fail("sony_command_rejected");
    QJsonObject out;
    out["protocol"] = 1; out["result"] = "accepted";
    out["command"] = command; out["state"] = snapshot();
    return out;
}
