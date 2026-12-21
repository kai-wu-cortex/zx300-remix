// SPDX-License-Identifier: MIT
//! A library handoff, never a "playing" event. The caller owns the file
//! descriptors and verifies RX2 metadata again at lookup and at release.
const WAIT:u32=0;
const SAVE:u32=1;
const VERIFY:u32=2;
const FAIL:u32=3;
const BUSY:u32=1;
const COMMITTED:u32=2;

#[no_mangle]
pub extern "C" fn zx_sony_prepare(status:i32, received:u32, total:u32,
                                 producer:u32, published:u32, writer:u32)->u32 {
    if producer==1 {return WAIT;} // includes the interval before the first publication
    if producer!=0 || status!=1 || received!=total || !(1..=536_870_912).contains(&total) {
        return FAIL;
    }
    // published=1 denotes an existing library file, 2 a matching announcement
    // for the just-finished stream. Never play an older file on a failed save.
    match (published,writer) {
        (1,_) => VERIFY,
        (2,0) => SAVE,
        (2,BUSY) => WAIT,
        (2,COMMITTED) => VERIFY,
        _ => FAIL,
    }
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn producer_exit_and_complete_prefix_required(){
        for state in [-2,-1,0,1] {
            assert_eq!(zx_sony_prepare(state,123,123,1,2,COMMITTED),WAIT);
            if state!=1 {assert_eq!(zx_sony_prepare(state,123,123,0,2,COMMITTED),FAIL);}
        }
        for (count,total) in [(0,0),(1,2),(3,2),(536_870_913,536_870_913)]{
            assert_eq!(zx_sony_prepare(1,count,total,0,1,0),FAIL);
        }
    }
    #[test]
    fn never_verify_before_matching_save(){
        let plan=|published,writer|zx_sony_prepare(1,20,20,0,published,writer);
        assert_eq!(plan(0,COMMITTED),FAIL);
        assert_eq!(plan(1,0),VERIFY);
        assert_eq!(plan(2,0),SAVE);
        assert_eq!(plan(2,BUSY),WAIT);
        assert_eq!(plan(2,COMMITTED),VERIFY);
        assert_eq!(plan(2,3),FAIL);
        assert_eq!(plan(2,u32::MAX),FAIL);
    }
}
