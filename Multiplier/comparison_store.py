"""Atomic, locked CSV updates shared by simulation and FPGA reporting."""
import csv
import fcntl
import os
from pathlib import Path
import tempfile


def update_comparison(path, rows, kind='simulation'):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.with_suffix(path.suffix+'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        old=[]
        if path.exists():
            with path.open() as stream:old=list(csv.DictReader(stream))
        if kind=='simulation':
            # A filtered high/low-mode run must not erase other design results.
            incoming={r['job'] for r in rows}
            merged=list(rows)+[r for r in old if r.get('job') not in incoming]
        elif kind=='fpga':
            incoming={r['job'] for r in rows}
            merged=[r for r in old if r.get('job') not in incoming]+list(rows)
        elif kind=='reset':
            merged=list(rows)
        else:raise ValueError(kind)
        fields=list(dict.fromkeys(key for row in merged for key in row))
        descriptor,name=tempfile.mkstemp(prefix=path.name+'.',dir=path.parent)
        try:
            with os.fdopen(descriptor,'w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(merged)
                stream.flush();os.fsync(stream.fileno())
            os.replace(name,path)
            parent_fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(parent_fd)
            finally:os.close(parent_fd)
        finally:
            if os.path.exists(name):os.unlink(name)
    return path
