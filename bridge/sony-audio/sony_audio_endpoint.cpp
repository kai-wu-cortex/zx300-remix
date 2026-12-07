// SPDX-License-Identifier: GPL-2.0-or-later
#include "sony_audio_endpoint.h"
#include <QLocalSocket>
#include <QJsonDocument>
#include <QJsonParseError>
#include <QTimer>
#include <QFile>

SonyAudioEndpoint::SonyAudioEndpoint(SonyAudioAdapter &a, QObject *parent)
    : QObject(parent), adapter(a), server(this)
{
    server.setMaxPendingConnections(4);
    connect(&server, &QLocalServer::newConnection, this, [this]() {
        while (server.hasPendingConnections()) {
            auto *peer = server.nextPendingConnection();
            peer->setReadBufferSize(4097);
            auto *timer = new QTimer(peer);
            timer->setSingleShot(true);
            connect(timer, &QTimer::timeout, peer, [peer]() { peer->abort(); });
            connect(peer, &QLocalSocket::disconnected, peer, &QObject::deleteLater);
            connect(peer, &QLocalSocket::readyRead, this, [this, peer, timer]() {
                if (peer->property("answered").toBool()) return;
                if (peer->bytesAvailable() > 4096) { peer->abort(); return; }
                if (!peer->canReadLine()) return;
                QByteArray line = peer->readLine(4097);
                QJsonParseError error;
                QJsonDocument parsed = QJsonDocument::fromJson(line, &error);
                QJsonObject result;
                if (error.error != QJsonParseError::NoError || !parsed.isObject()) {
                    result["protocol"] = 1; result["result"] = "error";
                    result["error"] = "invalid_json";
                } else {
                    result = adapter.request(parsed.object());
                }
                peer->setProperty("answered", true);
                peer->write(QJsonDocument(result).toJson(QJsonDocument::Compact) + '\n');
                peer->disconnectFromServer();
                timer->start(1500);
            });
            timer->start(1500);
        }
    });
}

bool SonyAudioEndpoint::listen(const QString &path)
{
    // Caller supplies a private runtime directory. Never unlink another server.
    if (!server.listen(path)) return false;
    if (!QFile::setPermissions(path, QFileDevice::ReadOwner | QFileDevice::WriteOwner)) {
        server.close(); return false;
    }
    return true;
}
