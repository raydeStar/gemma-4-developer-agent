"""Windows collects host state; WSL only reads the resulting dated JSON receipt."""
import json
import os
from pathlib import Path
import subprocess
import threading
import time


def inspect_host():
    assert os.name=='nt','Only Windows may execute the Windows process inventory'
    proc=subprocess.run(['tasklist.exe','/FI','IMAGENAME eq UnrealEditor.exe','/FO','CSV','/NH'],
        capture_output=True,text=True,errors='replace',timeout=5,check=True,
        creationflags=subprocess.CREATE_NO_WINDOW)
    return {'at':time.time(),'status':'ok','unreal_active':'UnrealEditor.exe' in proc.stdout}


def validate_snapshot(snapshot, now=None):
    now=time.time() if now is None else now
    assert snapshot.get('status')=='ok','Host monitoring failed'
    assert isinstance(snapshot.get('at'),(int,float)) and -2<=now-snapshot['at']<=10,'Host resource snapshot stale'
    assert snapshot.get('unreal_active') is False,'Unreal active or host state unknown'


def publish(folder, state):
    temporary=folder/'host-resource.tmp'
    temporary.write_text(json.dumps(state),encoding='utf-8')
    temporary.replace(folder/'host-resource.json')
    with (folder/'host-resource-events.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps(state)+'\n')


def start_monitor(folder):
    first=inspect_host()
    validate_snapshot(first)
    publish(folder,first)
    stop=threading.Event()
    def monitor():
        while not stop.wait(2):
            try:
                state=inspect_host()
            except Exception as exc:
                state={'at':time.time(),'status':'error','error_type':type(exc).__name__,'unreal_active':None}
            publish(folder,state)
    thread=threading.Thread(target=monitor,daemon=True)
    thread.start()
    return stop,thread


if __name__=='__main__':
    state=inspect_host()
    validate_snapshot(state)
    folder=Path(__file__).resolve().parent
    with (folder/'cpu-host-probe.json').open('x',encoding='utf-8') as f:
        json.dump(state,f,indent=2)
    print('Windows host probe passed. The butler now asks the correct operating system.')
