"""Real host hardlinks; fixed temporary fixtures, no device operations."""
from pathlib import Path
import os
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from retained_inode_model import FixtureModel


class Retained(unittest.TestCase):
    def model(self):
        tmp=tempfile.TemporaryDirectory(prefix='fixture-',dir=HERE);self.addCleanup(tmp.cleanup)
        return FixtureModel(Path(tmp.name))

    def test_commit_names_both_inodes_and_restores_exact_original(self):
        m=self.model();old=m.before_id;new=m.after_id
        for expected in ('before-pinned','candidate-pinned','publish-linked','committed'):
            self.assertEqual(m.apply_step(),expected)
        self.assertEqual(m.target.stat().st_nlink,2);self.assertEqual(m.old.stat().st_nlink,1)
        self.assertEqual(m.rollback_step(),'rolled-back')
        self.assertEqual(m.ident(m.target),old);self.assertEqual(m.target.stat().st_nlink,1)
        self.assertEqual(m.ident(m.new),new);self.assertEqual(m.new.stat().st_nlink,1)
        self.assertEqual(m.rollback_step(),'rolled-back')

    def test_every_apply_and_rollback_interruption_keeps_names(self):
        for cut in range(5):
            for rollback_cut in range(3):
                with self.subTest(cut=cut,rollback_cut=rollback_cut):
                    m=self.model()
                    for _ in range(cut):m.apply_step()
                    for _ in range(rollback_cut):m.rollback_step()
                    # Reconstruct the current phase from facts, not a success flag.
                    m=m.reopen()
                    for _ in range(3):m.rollback_step()
                    self.assertIn(m.state(),('before','rolled-back'))
                    self.assertEqual(m.ident(m.target),m.before_id);self.assertEqual(m.target.stat().st_nlink,1)

    def test_same_bytes_copied_original_anchor_is_not_same_inode(self):
        m=self.model();m.apply_step()
        m.old.unlink();m.old.write_bytes(m.target.read_bytes())
        snapshot={p.name:p.read_bytes() for p in m.root.iterdir()}
        with self.assertRaises(ValueError):m.rollback_step()
        self.assertEqual(snapshot,{p.name:p.read_bytes() for p in m.root.iterdir()})

    def test_extra_foreign_hardlink_is_not_a_permitted_nlink_range(self):
        m=self.model();os.link(m.target,m.root/'foreign')
        with self.assertRaises(ValueError):m.apply_step()
        self.assertFalse(m.old.exists())

    def test_candidate_hash_or_pair_drift_preserves_evidence(self):
        for drift in ('corrupt','clone'):
            m=self.model()
            for _ in range(4):m.apply_step()
            if drift=='corrupt':m.new.write_bytes(b'foreign bytes')
            else:
                raw=m.new.read_bytes();m.new.unlink();m.new.write_bytes(raw)
            names=set(p.name for p in m.root.iterdir())
            with self.assertRaises(ValueError):m.rollback_step()
            self.assertEqual(names,set(p.name for p in m.root.iterdir()))

    def test_no_replay_after_commit_or_rollback(self):
        m=self.model()
        for _ in range(4):m.apply_step()
        with self.assertRaises(ValueError):m.apply_step()
        m.rollback_step()
        with self.assertRaises(ValueError):m.apply_step()

    def test_new_observer_after_commit_can_restore_already_referenced_candidate(self):
        m=self.model()
        for _ in range(4):m.apply_step()
        # This is process-observer reconstruction, NOT an actual machine reboot.
        m=m.reopen();self.assertEqual(m.state(),'committed')
        self.assertEqual(m.rollback_step(),'rolled-back')
        m=m.reopen();self.assertEqual(m.new.stat().st_nlink,1)
        self.assertEqual(m.ident(m.new),m.after_id);self.assertEqual(m.ident(m.target),m.before_id)

    def test_reference_model_refuses_external_or_nonempty_root(self):
        with self.assertRaises(ValueError):FixtureModel(HERE)
        m=self.model()
        with self.assertRaises(ValueError):FixtureModel(m.root)


if __name__=='__main__':unittest.main(verbosity=2)
