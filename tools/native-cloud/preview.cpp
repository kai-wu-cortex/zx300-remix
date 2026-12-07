#include <QGuiApplication>
#include <QQuickView>
#include <QQuickItem>
#include <QQmlEngine>
#include <QQmlContext>
#include <QTimer>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
int main(int argc,char**argv){QGuiApplication app(argc,argv);QQuickView view;view.setSource(QUrl::fromLocalFile(argv[1]));if(view.status()!=QQuickView::Ready)return 2;view.resize(480,800);view.show();auto*root=view.rootObject();root->setProperty("visible",true);if(argc>3)root->setProperty("page",argv[3]);if(argc>4){QFile file(argv[4]);if(!file.open(QIODevice::ReadOnly))return 4;root->setProperty("sessionData",QJsonDocument::fromJson(file.readAll()).object().toVariantMap());}QTimer::singleShot(700,[&](){auto im=view.grabWindow();if(im.isNull())app.exit(3);else{im.save(argv[2]);app.quit();}});return app.exec();}
