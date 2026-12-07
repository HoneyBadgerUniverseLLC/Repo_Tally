"""Cross-platform advisory process lock; never delete a live lock file."""
from contextlib import contextmanager
import os

@contextmanager
def exclusive(path):
    with open(path,"a+b") as f:
        if os.name == "nt":
            import msvcrt
            if f.seek(0,2)==0:
                f.write(b"0"); f.flush()
            f.seek(0)
            try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:
                yield False
                return
            try: yield True
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            try: yield True
            finally: fcntl.flock(f,fcntl.LOCK_UN)
