"""Wait on the original Windows process handle; terminate only that owned process at its deadline."""
import ctypes
from ctypes import wintypes
import sys
import time
import json
from pathlib import Path

pid=int(sys.argv[1]);deadline=float(sys.argv[2])
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];k.WaitForSingleObject.restype=wintypes.DWORD
k.TerminateProcess.argtypes=[wintypes.HANDLE,wintypes.UINT];k.CloseHandle.argtypes=[wintypes.HANDLE]
handle=k.OpenProcess(0x00100000|0x0001,False,pid)
if len(sys.argv)>3:
    Path(sys.argv[3]).write_text(json.dumps({'pid':pid,'handle_opened':bool(handle),'deadline':deadline}))
if handle:
    try:
        status=k.WaitForSingleObject(handle,max(0,int((deadline-time.time())*1000)))
        if status==0x102:k.TerminateProcess(handle,124)
    finally:k.CloseHandle(handle)
else:
    raise SystemExit(2)
