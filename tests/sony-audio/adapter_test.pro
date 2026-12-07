QT = core network
CONFIG += console c++11
CONFIG -= app_bundle
CONFIG -= release
CONFIG += debug
TARGET = sony-audio-adapter-test
INCLUDEPATH += ../../bridge/sony-audio
SOURCES += adapter_test.cpp ../../bridge/sony-audio/sony_audio_adapter.cpp
HEADERS += ../../bridge/sony-audio/sony_audio_adapter.h
QMAKE_CXXFLAGS += -Wall -Wextra -Werror

SOURCES += ../../bridge/sony-audio/sony_audio_endpoint.cpp
HEADERS += ../../bridge/sony-audio/sony_audio_endpoint.h
