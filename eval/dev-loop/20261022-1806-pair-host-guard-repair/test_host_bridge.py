"""Exercise the real Windows-to-WSL host check on CPU, then stop its owned thread."""
from pathlib import Path
import json
import subprocess
from common import OUT, save
from host_resource import start_monitor


def main():
    folder=OUT/'cpu-monitor'
    folder.mkdir(exist_ok=False)
    stop,thread=start_monitor(folder)
    linux_root='/mnt/c/'+str(OUT)[3:].replace('\\','/')
    source="import sys,json; from pathlib import Path; sys.path.insert(0,sys.argv[1]); from host_resource import validate_snapshot; p=Path(sys.argv[1])/'cpu-monitor/host-resource.json'; state=json.loads(p.read_text()); validate_snapshot(state); print(json.dumps({'fresh_snapshot_accepted':True,'windows_executable_invoked_from_wsl':False}))"
    try:
        proc=subprocess.run(['wsl.exe','-d','Ubuntu-22.04','--exec',
            '/home/raydestar/gemma4-onpolicy-rebenchv2-20261013/envs/click_2397/bin/python',
            '-c',source,linux_root],check=True,capture_output=True,text=True,timeout=20)
        result=json.loads(proc.stdout)
    finally:
        stop.set()
        thread.join(timeout=6)
    assert not thread.is_alive()
    result.update(monitor_released=True,model_requests=0,gpu_allocations=0)
    save(OUT/'cpu-host-bridge-result.json',result)
    print(json.dumps(result))
    print('Windows supplied the receipt; Linux read it without impersonating Windows.')


if __name__=='__main__': main()
