"""Serialize local inference, close inactive workers, never send records over a network."""
import json
import os
import select
import subprocess
import sys
import threading
from pathlib import Path

_lock=threading.Lock()
_child=None
_info={}

def configured():
    return os.name=='posix' and bool(os.getenv('MZ_PLANNER_PATH'))

def read(timeout):
    if not select.select([_child.stdout],[],[],timeout)[0]:
        raise TimeoutError()
    return json.loads(_child.stdout.readline())

def choose(state,options):
    global _child,_info
    if not configured():raise RuntimeError('not configured')
    if not _lock.acquire(timeout=5):raise TimeoutError()
    try:
        if _child is None or _child.poll() is not None:
            env=dict(os.environ,CUDA_VISIBLE_DEVICES=os.environ.get('MZ_GPU','0'),
                     HF_HUB_OFFLINE='1',HF_HUB_DISABLE_PROGRESS_BARS='1',TOKENIZERS_PARALLELISM='false')
            _child=subprocess.Popen([os.getenv('MZ_PLANNER_PY') or sys.executable,'-u',
                str(Path(__file__).with_name('planner_worker.py'))],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env)
            _info=read(240)
            if not _info.get('ready'):raise ValueError('worker unavailable')
        _child.stdin.write((json.dumps(dict(state=state,choices=options))+'\n').encode())
        _child.stdin.flush()
        answer=read(35)
        index=answer['index']
        if type(index)!=int or not 0<=index<len(options):raise ValueError('invalid action')
        return index,dict(model=_info['model'],arch=_info['arch'],tokens=answer['tokens'],
                          peak_mib=answer['peak_mib'])
    except Exception:
        if _child is not None and _child.poll() is None:
            _child.kill()
            _child.wait()
        _child=None
        raise
    finally:
        _lock.release()
