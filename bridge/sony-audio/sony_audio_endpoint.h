// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "sony_audio_adapter.h"
#include <QLocalServer>

// Construct on the original application's Qt thread, after binding its models.
// One bounded JSON line per connection. The endpoint cannot grant an audio lease.
class SonyAudioEndpoint : public QObject {
public:
    explicit SonyAudioEndpoint(SonyAudioAdapter &adapter, QObject *parent = nullptr);
    bool listen(const QString &path);
    QString errorString() const { return server.errorString(); }
private:
    SonyAudioAdapter &adapter;
    QLocalServer server;
};
