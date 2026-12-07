// SPDX-License-Identifier: GPL-2.0-or-later
#include "sony_audio_adapter.h"
#include "sony_audio_endpoint.h"
#include <QLocalSocket>
#include <QEventLoop>
#include <QTemporaryDir>
#include <QTimer>
#include <QJsonDocument>
#include <QCoreApplication>
#include <cassert>
#include <iostream>
namespace dmpapp {
class LibraryTopViewModel : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool isAvailableDACMode MEMBER dac)
    Q_PROPERTY(bool is_available_bt_receiver MEMBER bt)
public:
    bool dac = true, bt = true; int usbCalls = 0, btCalls = 0;
public slots:
    void OnDacStartDialogAccepted() { usbCalls++; }
    void OnReceiverStartDialogAccepted() { btCalls++; }
};
class OutputSettingViewModel : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool isFunctionDac MEMBER usb)
    Q_PROPERTY(bool is_function_bt_receiver MEMBER bt)
public: bool usb = false, bt = false;
};
class DACViewModel : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool isDacConnect MEMBER connected)
    Q_PROPERTY(QString streamingInfo MEMBER stream)
    Q_PROPERTY(int volume MEMBER volume)
public: bool connected = false; QString stream; int volume = 12;
public slots:
    void OnUpButtonClicked() { volume++; }
    void OnDownButtonClicked() { volume--; }
    void ExitDialogAccepted() {}
};
class BtConnectViewModel : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool bluetoothStatus MEMBER enabled)
public: bool enabled = true; int scans = 0; int selected = -1;
public slots:
    void searchDevice() { scans++; }
    bool selectDevice(int index) { selected = index; return true; }
    bool changeConnectionDevice() { return false; }
};
}
static QJsonObject req(const char *command)
{ QJsonObject r; r["protocol"] = 1; r["command"] = command; return r; }
static QString error(const QJsonObject &r) { return r.value("error").toString(); }
int main(int argc, char **argv)
{
    QCoreApplication application(argc, argv);
    SonyAudioAdapter a;
    auto status = a.request(req("status"));
    assert(status["result"] == "ok");
    assert(status["state"].toObject()["usb_rx"].toObject()["connected"].isNull());
    dmpapp::LibraryTopViewModel library; dmpapp::OutputSettingViewModel output;
    dmpapp::DACViewModel dac; dmpapp::BtConnectViewModel tx;
    assert(a.bind(&library) && a.bind(&output) && a.bind(&dac) && a.bind(&tx));
    assert(error(a.request(req("usb_rx.enter"))) == "audio_ownership_not_released");
    a.setFrontendLease(true, false);
    assert(error(a.request(req("bt_tx.scan"))) == "audio_ownership_not_released");
    a.setFrontendLease(true, true);
    assert(a.request(req("usb_rx.enter"))["result"] == "accepted");
    assert(library.usbCalls == 1);
    // Invocation acceptance must never fabricate Sony's later active state.
    assert(!a.request(req("status"))["state"].toObject()["usb_rx"].toObject()["active"].toBool());
    output.usb = true;
    assert(error(a.request(req("bt_rx.enter"))) == "receiver_already_active");
    output.usb = false; library.bt = false;
    assert(error(a.request(req("bt_rx.enter"))) == "sony_feature_unavailable");
    library.bt = true;
    assert(a.request(req("bt_rx.enter"))["result"] == "accepted" && library.btCalls == 1);
    assert(a.request(req("usb_rx.volume_up"))["result"] == "accepted" && dac.volume == 13);
    assert(a.request(req("bt_tx.scan"))["result"] == "accepted" && tx.scans == 1);
    assert(error(a.request(req("bt_tx.connect_selected"))) == "sony_command_rejected");
    assert(error(a.request(req("system.reboot"))) == "unsupported_command");
    QJsonObject bad = req("bt_tx.select"); bad["value"] = 0.5;
    assert(error(a.request(bad)) == "invalid_device_index" && tx.selected == -1);
    bad["protocol"] = 2;
    assert(error(a.request(bad)) == "protocol_mismatch");
    SonyAudioAdapter b;
    { dmpapp::DACViewModel scoped; assert(b.bind(&scoped)); }
    b.setFrontendLease(true, true);
    assert(error(b.request(req("usb_rx.volume_up"))) == "sony_object_unavailable");
    dmpapp::DACViewModel duplicate;
    assert(!a.bind(&duplicate));
    a.setFrontendLease(false, true);
    assert(error(a.request(req("usb_rx.volume_down"))) == "audio_ownership_not_released");
    QTemporaryDir directory;
    assert(directory.isValid());
    SonyAudioEndpoint endpoint(a);
    assert(endpoint.listen(directory.path() + "/audio.sock"));
    QLocalSocket peer; QEventLoop loop; QTimer timeout;
    timeout.setSingleShot(true);
    QObject::connect(&timeout, &QTimer::timeout, &loop, &QEventLoop::quit);
    QByteArray response;
    QObject::connect(&peer, &QLocalSocket::readyRead, &loop, [&]() {
        response += peer.readAll(); if (response.contains('\n')) loop.quit();
    });
    QObject::connect(&peer, &QLocalSocket::connected, &loop, [&]() {
        peer.write("{\"protocol\":1,\"command\":\"status\"}\n");
    });
    peer.connectToServer(directory.path() + "/audio.sock");
    timeout.start(2000); loop.exec();
    assert(response.endsWith('\n'));
    assert(QJsonDocument::fromJson(response).object()["result"] == "ok");
    std::cout << "Sony adapter: ownership, signatures, capability, asynchronous status, and stale objects passed\n";
}
#include "adapter_test.moc"
