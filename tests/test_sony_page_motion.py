"""Exercise the generated script or a trusted local --bundle in a Qt scene."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Use the reported Y distance and a representative 96 ms native duration.
# The old bridge redirected the target and imposed round(90 + 0.35 * 373.1357) = 221 ms.
SCENE = """
import QtQuick 2.3
import QtTest 1.0
Item {
 id:scene;width:480;height:800
 // Record the state on the next animation tick. Polling with tryCompare
 // alone misses the short neighbour flash between reset and the old timer.
 Timer {
  id:firstFrame;interval:1;property int count:-1
  onTriggered:count=grid.invalidations
 }
 Item {id:swipeItem;Item {id:viewport;width:480;height:542;Item {
  id:grid;width:480;height:800
  property real baseX:-480
  property real baseY:-542
  property int writes:0
  property int invalidations:0
  property var cache:({"fixture":secondary})
  // Model the old render endpoint independently from the logical x/y.
  transform:Translate {id:lag}
  Rectangle {anchors.fill:parent;color:"#ac0e08"}
  Rectangle {x:viewport.width;y:viewport.height;width:viewport.width;height:viewport.height;color:"#179744"}
  onScaleChanged:if(scale===1)invalidations++
  onXChanged:writes++
  onYChanged:writes++
  Item {property Item item:page
   Item {
    id:page;x:viewport.width;y:viewport.height
    property int invalidations:0
    onScaleChanged:if(scale===1)invalidations++
    property bool is_activated:true
    property int currently_playing_time:0
    property int total_playback_time:60000
    function initializeSpeAnaView(){}
   }
  }
  Item {property Item item:home
   Item {
    id:home;x:0;y:viewport.height
    property var icon_list:[]
    property int pageindex:0
    signal setpageindex(int index)
    property int invalidations:0
    onScaleChanged:if(scale===1)invalidations++
   }
  }
  Item {property Item item:secondary
   Item {
    id:secondary;objectName:"fixture";x:0;y:viewport.height;z:2
    property real zoom:1
    scale:zoom
   }
  }
 }}}
 Item {
  Item {id:touch;objectName:"SwipeGrid";property bool pressed:false;property int swipeDirection:0;signal finishedAnimation()}
  XAnimator {id:ax;target:grid;from:-480;to:0;duration:123}
  YAnimator {id:ay;target:grid;from:-373.1357098;to:0;duration:96}
 }
 function deliver(){
  var tag="fixture",viewstyle=null,launchUrl="",wiliUrl="";
  /* inject */
 }
 TestCase {
  name:"NativePageMotion";when:windowShown
  function checkStock(){
   compare(ay.duration,96,"Y target: "+ay.target.objectName+", X target: "+ax.target.objectName);
   compare(ax.duration,123);
   compare(ay.target,grid);compare(ax.target,grid);
   compare(grid.writes,0);
  }
  function test_native_animators(){
   compare(scene.deliver(),"ZX300_CLOUD_READY_fixture");
   var motion=findChild(scene,"ZX300SonyScrollMotion");
   verify(!!motion);compare(motion.pageGrid,grid);compare(motion.touchGrid,touch);
   wait(40);checkStock();
   grid.height++;touch.finishedAnimation();wait(40);checkStock();
   ay.start();wait(30);ay.stop();wait(50);
   grid.writes=0;touch.finishedAnimation();wait(50);checkStock();
   compare(grid.invalidations,0,"unknown grid must be left alone");

   // Sony maintains a three-by-three grid. The native animation ends on
   // a neighbour, then the logical grid is re-centred in the same event.
   grid.width=3*viewport.width;grid.height=3*viewport.height;
   grid.x=grid.baseX;grid.y=grid.baseY;grid.writes=0;
   wait(70);compare(grid.invalidations,0,"no repair on creation or resize");
   for(var i=0;i<4;i++){
    if(i<2)grid.x=i*2*grid.baseX;else grid.y=(i-2)*2*grid.baseY;
    touch.finishedAnimation();
    grid.x=grid.baseX;grid.y=grid.baseY;grid.writes=0;
    compare(grid.invalidations,i,"must wait until native finish handler returns");
    firstFrame.restart();
    tryCompare(grid,"invalidations",i+1,500);
    compare(firstFrame.count,i+1,"the opposite neighbour must not linger on the grid");
    compare(grid.x,grid.baseX);compare(grid.y,grid.baseY);compare(grid.scale,1);
    checkStock();
   }
   touch.finishedAnimation();touch.pressed=true;touch.pressed=false;
   wait(80);compare(grid.invalidations,4,"new touch cancels stale repair");
   touch.swipeDirection=1;touch.finishedAnimation();wait(80);touch.swipeDirection=0;
   compare(grid.invalidations,4,"leave an active swipe alone");
   page.is_activated=false;touch.finishedAnimation();wait(80);page.is_activated=true;
   compare(grid.invalidations,4,"leave non-player screens alone");
   page.x=0;touch.finishedAnimation();wait(80);page.x=viewport.width;
   compare(grid.invalidations,4,"adjacent players must not trigger a repair");
   grid.x=-240;touch.finishedAnimation();wait(80);
   compare(grid.x,-240);compare(grid.invalidations,4,"never reposition an unsettled grid");
   grid.x=grid.baseX;grid.writes=0;touch.finishedAnimation();touch.finishedAnimation();
   tryCompare(grid,"invalidations",5,500);
   wait(100);compare(grid.invalidations,5,"coalesce completions, no idle writes");
   var provider=findChild(scene,"ZX300SonyAnalyzerEntry");
   var host=provider.nativeApp;
   host.openAnalyzer(provider);touch.finishedAnimation();wait(80);
   verify(host.analysisOpen);compare(grid.invalidations,5,"leave covered player alone");
   host.closeAnalyzer();tryCompare(grid,"invalidations",6,500);checkStock();
   // Sony sometimes binds the destination after the animator has finished.
   // A single callback 32 ms later misses these transitions.
   page.is_activated=false;touch.finishedAnimation();wait(110);
   compare(grid.invalidations,6);page.is_activated=true;
   tryCompare(grid,"invalidations",7,500);
   compare(page.invalidations,7);compare(page.scale,1);checkStock();
   page.x=0;home.x=viewport.width;touch.finishedAnimation();
   tryCompare(grid,"invalidations",8,500);
   compare(home.invalidations,1);compare(page.invalidations,7);checkStock();
   home.x=0;page.x=viewport.width;
   page.opacity=0;touch.finishedAnimation();wait(95);
   compare(grid.invalidations,8);page.opacity=1;
   tryCompare(grid,"invalidations",9,500);
   // A new touch, even if it finishes before the next check, cancels the old one.
   page.visible=false;touch.finishedAnimation();wait(65);
   touch.pressed=true;touch.pressed=false;page.visible=true;
   wait(400);compare(grid.invalidations,9);
   // The footer can remain visible while the centre is a native page
   // with no playback properties at all. Touch only its parent grid.
   page.x=0;secondary.x=viewport.width;
   touch.finishedAnimation();tryCompare(grid,"invalidations",10,500);
   compare(provider.player(),null);
   secondary.zoom=0.96;compare(secondary.scale,0.96);secondary.zoom=1;
   // Late Sony footer reconfiguration can resize the viewport again
   // after the first successful refresh. Do not poke during the resize.
   viewport.height=514;grid.height=3*viewport.height;grid.y=-viewport.height;
   firstFrame.restart();
   grid.writes=0;
   tryCompare(grid,"invalidations",11,500);checkStock();
   compare(firstFrame.count,11,"resize must also refresh on the first tick");
   wait(720);
   viewport.height=542;grid.height=3*viewport.height;grid.y=-viewport.height;
   grid.writes=0;
   wait(90);compare(grid.invalidations,11,"no general-purpose size hook");
   grid.cache={};touch.finishedAnimation();wait(460);
   compare(grid.invalidations,11,"ignore unregistered native items");
   secondary.x=0;page.x=viewport.width;
   // A cancelled native fader recentres without finishedAnimation.
   touch.pressed=true;touch.swipeDirection=-1;touch.swipeDirection=0;
   wait(80);compare(grid.invalidations,11);
   touch.pressed=false;tryCompare(grid,"invalidations",12,850);
   touch.pressed=true;touch.swipeDirection=2;touch.pressed=false;
   touch.swipeDirection=0;touch.finishedAnimation();
   tryCompare(grid,"invalidations",13,500);
   wait(520);compare(grid.invalidations,13,"completion consumes the fallback");
   // The same 3x3 grid serves bookmark, queue and sound screens. These
   // pages have no player fields. Model both native signal orderings and
   // return immediately in the opposite direction for each neighbour.
   var endpoints=[["bookmarks",1],["queue",-1],["sound",2],["library",-2]];
   var expected=grid.invalidations;
   for(var j=0;j<endpoints.length;j++){
    secondary.objectName=endpoints[j][0];
    var registry={};registry[secondary.objectName]=secondary;grid.cache=registry;
    for(var back=0;back<2;back++){
     var direction=endpoints[j][1]*(back?-1:1);
     touch.pressed=true;touch.swipeDirection=direction;
     compare(provider.handoffGrid,null,"a new touch drops the temporary texture");
     touch.pressed=false;touch.swipeDirection=0;
     if(Math.abs(direction)===1)grid.x=direction>0?2*grid.baseX:0;
     else grid.y=direction>0?2*grid.baseY:0;
     compare(grid.invalidations,expected,"never touch a moving grid");
     if(back)touch.finishedAnimation();
     grid.x=grid.baseX;grid.y=grid.baseY;grid.writes=0;
     compare(grid.invalidations,++expected,"refresh the grid in the reset event");
     page.x=back?viewport.width:0;secondary.x=back?0:viewport.width;
     if(!back)touch.finishedAnimation();
     compare(provider.handoffGrid,grid);
     var overlay=findChild(viewport,"SonySwipeHandoff");
     verify(!!overlay&&overlay.active&&!overlay.enabled);
     var preview=findChild(overlay,"SonyCenterTexture");
     verify(!!preview);compare(preview.sourceItem,grid);
     compare(preview.textureSize,Qt.size(480,542));
     compare(preview.sourceRect,Qt.rect(480,542,480,542));
     compare(viewport.children[0],grid);
     lag.x=Math.abs(direction)===1?direction*480:0;
     lag.y=Math.abs(direction)===2?direction*271:0;
     firstFrame.restart();expected++;
     tryCompare(firstFrame,"count",expected,400,secondary.objectName+" "+direction);
     var shot=grabImage(viewport);
     verify(shot.green(231,270)>120&&shot.red(231,270)<60,"show the centre despite a stale matrix");
     lag.x=0;lag.y=0;
     compare(grid.invalidations,expected);compare(provider.player(),back?page:null);
     compare(secondary.scale,1);checkStock();
    }
   }
   tryCompare(provider,"handoffGrid",null,500);
   verify(!findChild(viewport,"SonyCenterTexture"),"no texture remains while idle");
   // Detach and reattach before the next tick. A pending completion
   // belongs to the old gesture owner and must not survive the change.
   touch.finishedAnimation();host.shellMotion=null;host.shellMotion=motion;
   wait(90);compare(grid.invalidations,expected,"no writes from a detached gesture");
   // The bundle explicitly uninstalls the listener before deferred Qt
   // destruction. destroy() alone need not run before a 1 ms timer.
   touch.finishedAnimation();provider.uninstall();
   motion.destroy();wait(100);checkStock();
   compare(grid.invalidations,expected,"no delayed writes after teardown");
  }
 }
}
"""


class NativePageMotion(unittest.TestCase):
    bundle = None

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        body = self.bundle or self.directory / "sony-cloud-body.js"
        if not self.bundle:
            subprocess.run([sys.executable, "-X", "utf8", ROOT / "tools/build_sony_cloud_script.py",
                            "--output", body], check=True)
        self.body = body.read_text(encoding="utf-8")

    def test_no_animator_bridge_in_bundle(self):
        for marker in ("ZX300AnimatorProxy", "SonyPageMotion.qml", "pageMotion.install("):
            self.assertFalse(marker in self.body, marker)

    def test_injected_qt_scene(self):
        runner = shutil.which("qmltestrunner")
        if runner:
            command = [runner]
        else:
            try:
                import PySide6.QtQuickTest
            except ImportError:
                self.skipTest("requires qmltestrunner or PySide6.QtQuickTest")
            command = [sys.executable, "-c",
                       "import sys; from PySide6.QtGui import QGuiApplication; "
                       "from PySide6.QtQuickTest import QUICK_TEST_MAIN; "
                       "app=QGuiApplication([]); sys.exit(QUICK_TEST_MAIN('motion',sys.argv))"]
        fixture = self.directory / "tst_native_motion.qml"
        fixture.write_text(SCENE.replace("/* inject */", self.body), encoding="utf-8")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
        report = self.directory / "motion.txt"
        result = subprocess.run([*command, "-input", fixture, "-o", f"{report},txt"],
                                timeout=30, env=env)
        output = report.read_text(encoding="utf-8") if report.exists() else ""
        self.assertEqual(result.returncode, 0, output[-1800:])
        self.assertIn("::test_native_animators()", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--bundle", type=Path)
    options, other = parser.parse_known_args()
    NativePageMotion.bundle = options.bundle
    unittest.main(argv=[sys.argv[0], *other])
