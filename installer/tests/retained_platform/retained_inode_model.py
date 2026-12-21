"""Isolated namespace reference model, NOT a device/installer implementation.

Only accepts a newly created fixture-* child of this module's directory.
Real hardlink/rename/unlink operations exercise the proposed inode transitions.
Unix ownership, ext4 persistence and the actual kernel remount are not simulated.
"""
import hashlib
import os
from pathlib import Path
import stat

HERE=Path(__file__).resolve().parent


def sha(data):return hashlib.sha256(data).hexdigest()
def need(condition):
    if not condition:raise ValueError('Unknown retained-inode namespace; preserve all evidence')


class FixtureModel:
    def __init__(self,root):
        self.root=Path(root).absolute()
        need(self.root.parent==HERE and self.root.name.startswith('fixture-') and
             self.root.is_dir() and not self.root.is_symlink() and not list(self.root.iterdir()))
        self.target=self.root/'plugin.so';self.old=self.root/'original-inode'
        self.new=self.root/'candidate-inode';self.publish=self.root/'publish-alias'
        self.stage=self.root/'staged-new';self.backup=self.root/'backup-copy'
        self.target.write_bytes(b'original plugin');self.stage.write_bytes(b'new plugin');self.backup.write_bytes(b'original plugin')
        self.before_id=self.ident(self.target);self.after_id=self.ident(self.stage)
        self.before_sha=sha(self.target.read_bytes());self.after_sha=sha(self.stage.read_bytes())
        self.events=[];self.observe()

    @staticmethod
    def ident(path):
        s=path.lstat();need(stat.S_ISREG(s.st_mode) and not path.is_symlink())
        return (s.st_dev,s.st_ino)

    @staticmethod
    def absent(path):return not path.exists() and not path.is_symlink()

    def item(self,path,ident,digest,links):
        need(not self.absent(path) and self.ident(path)==ident and path.stat().st_nlink==links)
        need(sha(path.read_bytes())==digest)

    def state(self):
        self.item(self.backup,self.ident(self.backup),self.before_sha,1)
        need(self.ident(self.backup)!=self.before_id)
        target=self.ident(self.target)
        if target==self.before_id:
            if self.absent(self.old):
                self.item(self.target,self.before_id,self.before_sha,1);need(self.absent(self.publish))
                if self.absent(self.new):
                    self.item(self.stage,self.after_id,self.after_sha,1);return 'before'
                self.item(self.new,self.after_id,self.after_sha,1);need(self.absent(self.stage));return 'rolled-back'
            self.item(self.target,self.before_id,self.before_sha,2);self.item(self.old,self.before_id,self.before_sha,2)
            if self.absent(self.new):
                need(self.absent(self.publish));self.item(self.stage,self.after_id,self.after_sha,1);return 'before-pinned'
            need(self.absent(self.stage))
            if self.absent(self.publish):
                self.item(self.new,self.after_id,self.after_sha,1);return 'candidate-pinned'
            self.item(self.new,self.after_id,self.after_sha,2);self.item(self.publish,self.after_id,self.after_sha,2)
            return 'publish-linked'
        need(target==self.after_id and self.absent(self.stage) and self.absent(self.publish))
        self.item(self.old,self.before_id,self.before_sha,1)
        self.item(self.target,self.after_id,self.after_sha,2);self.item(self.new,self.after_id,self.after_sha,2)
        return 'committed'

    def observe(self):
        state=self.state();names=[self.target,self.old,self.new,self.publish,self.stage]
        # Model both original and candidate as mmap-referenced at every point.
        # Neither may lose its final name at any operation boundary.
        for ident in (self.before_id,self.after_id):
            found=[p for p in names if not self.absent(p) and self.ident(p)==ident]
            need(found and found[0].stat().st_nlink==len(found))
        self.events.append(state);return state

    def reopen(self):
        """New observer using unchanged proof, no previous phase/success flag."""
        other=object.__new__(FixtureModel)
        for name in ('root','target','old','new','publish','stage','backup',
                     'before_id','after_id','before_sha','after_sha'):
            setattr(other,name,getattr(self,name))
        other.events=[];other.observe();return other

    def apply_step(self):
        state=self.state()
        if state=='before':os.link(self.target,self.old)
        elif state=='before-pinned':os.replace(self.stage,self.new)
        elif state=='candidate-pinned':os.link(self.new,self.publish)
        elif state=='publish-linked':os.replace(self.publish,self.target)
        else:raise ValueError('Never replay a completed or rolled-back apply')
        return self.observe()

    def rollback_step(self):
        state=self.state()
        if state=='committed':
            # Atomic restoration of the ORIGINAL inode, not a byte-copy backup.
            # The candidate stays named by its own anchor even if already mapped.
            os.replace(self.old,self.target)
        elif state=='publish-linked':
            # Drop only an exact duplicate name. Candidate anchor remains.
            self.publish.unlink()
        elif state in ('before-pinned','candidate-pinned'):
            # Target is still the original inode, so removing the extra name
            # leaves original nlink exactly one and can never orphan it.
            self.old.unlink()
        else:return self.observe()
        return self.observe()
