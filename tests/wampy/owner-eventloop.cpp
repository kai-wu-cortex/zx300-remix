
#include "OwnerThreadStart.h"
#include "AlwaysCheck.h"
#include <QCoreApplication>
#include <QPointer>
struct Probe : QObject {
 QObject member;QTimer timer;
 explicit Probe(QObject *app):QObject(app),member(),timer(this) {
  CHECK(thread()==app->thread());CHECK(member.thread()==app->thread());CHECK(timer.thread()==app->thread());
 }
};
struct Submitter : QThread {
 QObject *owner;std::atomic<bool>&once;std::atomic<int>&calls;
 Submitter(QObject*p,std::atomic<bool>&o,std::atomic<int>&c):owner(p),once(o),calls(c){}
 void run() override {
  CHECK(QThread::currentThread()!=owner->thread());
  for(int i=0;i<1000;i++) {
   const bool queued=queueOwnerStart(owner,once,[this](){
    CHECK(QThread::currentThread()==owner->thread());new Probe(owner);++calls;
   });
   CHECK(queued);
  }
 }
};
static void testBody(int argc,char**argv){
 std::atomic<bool> rejected(false);
 const bool nullQueued=queueOwnerStart(nullptr,rejected,[](){});
 CHECK(!nullQueued);CHECK(!rejected.load());
 QCoreApplication app(argc,argv);QObject wrongOwner;
 const bool wrongQueued=queueOwnerStart(&wrongOwner,rejected,[](){});
 CHECK(!wrongQueued);
 const bool emptyQueued=queueOwnerStart(&app,rejected,std::function<void()>());
 CHECK(!emptyQueued);CHECK(!rejected.load());
 std::atomic<bool> once(false);std::atomic<int> calls(0);
 Submitter worker(&app,once,calls);worker.start();
 const bool joined=worker.wait(2000);CHECK(joined);CHECK(!worker.isRunning());CHECK(worker.isFinished());
 CHECK(calls.load()==0);
 QTimer heartbeat;heartbeat.setInterval(1);int ticks=0;
 const auto pulse=QObject::connect(&heartbeat,&QTimer::timeout,&app,[&](){
  if(++ticks==10){
   CHECK(calls.load()==1);
   const bool alreadyQueued=queueOwnerStart(&app,once,[&](){++calls;});CHECK(alreadyQueued);
  }
  if(ticks==20){CHECK(calls.load()==1);app.quit();}
 });CHECK(bool(pulse));
 heartbeat.start();
 QTimer deadline;deadline.setSingleShot(true);
 const auto bound=QObject::connect(&deadline,&QTimer::timeout,&app,[](){CHECK(false);});CHECK(bool(bound));
 deadline.start(3000);
 const int result=app.exec();CHECK(result==0);CHECK(ticks==20);CHECK(calls.load()==1);
 CHECK(!worker.isRunning());
}
int main(int argc,char**argv){
 checkCanary(argc,argv);testBody(argc,argv);
 std::puts("OWNER_ALWAYS_ON_PASS_AFTER_DESTRUCTION");return 0;
}
