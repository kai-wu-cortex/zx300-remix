// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <QJsonObject>
#include <QObject>
#include <QPointer>
#include <QHash>

// Runs inside the Sony application on its Qt thread. Objects are borrowed from
// that application, never constructed from guessed C++ layouts. This adapter
// neither opens a PCM device nor changes USB sysfs or Bluetooth configuration.
class SonyAudioAdapter {
public:
    bool bind(QObject *object);
    void setFrontendLease(bool localPcmReleased, bool sonyServicesRunning);
    QJsonObject request(const QJsonObject &request);
private:
    QHash<QString, QPointer<QObject>> objects;
    bool lease = false;
    QObject *object(const char *name) const;
    QJsonObject snapshot() const;
    QJsonObject fail(const char *error) const;
};
