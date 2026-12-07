import QtQuick 2.3
import QtTest 1.0
import "../resources/astrapod" as Addons
Item {
    width:480;height:800
    Item {id:touch;property bool pressed:false;signal finishedAnimation()}
    Item {id:fakeSwipe;width:480;height:800
        Item {width:480;height:800
            Item {id:grid;width:1440;height:2400
                Item {property var item:page;property url source:"fixture.qml"
                    Item {id:page;width:480;height:800
                        ListView {id:list;width:480;height:800;model:40
                            property bool is_flick_control:false
                            flickDeceleration:1;pixelAligned:false;maximumFlickVelocity:8000
                            displayMarginBeginning:170;displayMarginEnd:170
                            delegate:Rectangle{width:480;height:88;color:"black"}
                        }
                    }
                }
            }
        }
    }
    Component {id:factory;Addons.SonyScrollMotion{}}
    TestCase {
        name:"SonyMotion";when:windowShown
        property var addon
        function init(){grid.x=0;grid.y=0;list.cancelFlick();list.contentY=0;addon=factory.createObject(parent,{swipe:fakeSwipe,touchGrid:touch});addon.refresh();tryCompare(list,"flickDeceleration",1800,2000);}
        function cleanup(){list.cancelFlick();addon.destroy();wait(50);compare(list.flickDeceleration,1);compare(list.pixelAligned,false);compare(list.maximumFlickVelocity,8000);compare(list.displayMarginBeginning,170);compare(list.displayMarginEnd,170);touch.pressed=false;}
        function test_native_inertia_is_interruptible(){
            var tune=addon.controllers[0];
            verify(tune.releaseFriction(300)<tune.releaseFriction(2400));
            compare(tune.releaseFriction(100000),2800);
            list.contentY=500;list.flickDeceleration=tune.releaseFriction(1200);
            var n=tune.inertiaStarts;
            mousePress(list,200,600);
            for(var i=1;i<=8;i++)mouseMove(list,200,600-i*30,20);
            var releasedY=list.contentY;mouseRelease(list,200,360);
            compare(tune.inertiaStarts,n+1);
            wait(80);var y=list.contentY;
            verify(y>releasedY);verify(list.flicking);
            mousePress(list,200,300);wait(80);verify(!list.flicking);
            var stopped=list.contentY;wait(80);compare(list.contentY,stopped);
            compare(tune.inertiaStarts,n+1);
            mouseRelease(list,200,300);list.cancelFlick();
        }
        function test_custom_motion_defers_discovery(){
            var h={moving:true,settling:false},a={moving:false};
            addon.homeControllers=[h];addon.albumControllers=[a];
            addon.schedule(page);var n=addon.scanCount;wait(400);compare(addon.scanCount,n);
            h.moving=false;h.settling=true;addon.resume();wait(100);compare(addon.scanCount,n);
            h.settling=false;a.moving=true;addon.resume();wait(100);compare(addon.scanCount,n);
            a.moving=false;addon.defer();tryVerify(function(){return addon.pending.length===0;},2000);verify(addon.scanCount>n);
            addon.homeControllers=[];addon.albumControllers=[];
        }
        function test_no_idle_tree_scans(){var n=addon.scanCount;wait(1700);compare(addon.scanCount,n);}
        function test_touch_defers_discovery(){touch.pressed=true;addon.schedule(page);var n=addon.scanCount;wait(400);compare(addon.scanCount,n);verify(addon.pending.length>0);touch.pressed=false;tryVerify(function(){return addon.pending.length===0;},2000);verify(addon.scanCount>n);}
        function test_finish_keeps_exact_layout(){grid.x=-480;grid.y=-542;wait(50);var n=addon.transformSyncs;touch.finishedAnimation();tryVerify(function(){return addon.transformSyncs>n;},1000);compare(grid.x,-480);compare(grid.y,-542);}
        function test_bridged_animation_skips_late_repair(){addon.pageMotionEnabled=true;var n=addon.transformSyncs;touch.finishedAnimation();wait(50);compare(addon.transformSyncs,n);}
        function test_revisit_page_is_tuned_once(){var n=addon.controllers.length;page.visible=false;wait(10);page.visible=true;wait(600);compare(addon.controllers.length,n);compare(list.flickDeceleration,1800);}
    }
}
