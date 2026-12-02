"""Own-console host: no key injection, no credentials, no provisioning or system-wide settings.

Disables Quick Edit only on this console, restores its mode on exit, and records native
visibility/selection health. Reference: learn.microsoft.com/windows/console/setconsolemode
"""
import ctypes
from ctypes import wintypes
import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
import tkinter as tk

folder=Path(sys.argv[1]).resolve()
node=Path(sys.argv[2]).resolve()
channel=json.loads((folder/'channel.json').read_text(encoding='utf8'))
k=ctypes.WinDLL('kernel32',use_last_error=True)
u=ctypes.WinDLL('user32',use_last_error=True)
k.GetStdHandle.argtypes=[wintypes.DWORD];k.GetStdHandle.restype=wintypes.HANDLE
k.GetConsoleMode.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
k.SetConsoleMode.argtypes=[wintypes.HANDLE,wintypes.DWORD]
k.GetConsoleWindow.restype=wintypes.HWND
u.IsWindowVisible.argtypes=[wintypes.HWND];u.IsWindowVisible.restype=wintypes.BOOL
u.IsIconic.argtypes=[wintypes.HWND];u.IsIconic.restype=wintypes.BOOL
class Coord(ctypes.Structure):
    _fields_=[('x',wintypes.SHORT),('y',wintypes.SHORT)]
class SmallRect(ctypes.Structure):
    _fields_=[('left',wintypes.SHORT),('top',wintypes.SHORT),('right',wintypes.SHORT),('bottom',wintypes.SHORT)]
class Selection(ctypes.Structure):
    _fields_=[('flags',wintypes.DWORD),('anchor',Coord),('rectangle',SmallRect)]
k.GetConsoleSelectionInfo.argtypes=[ctypes.POINTER(Selection)]
handle=k.GetStdHandle(-10 & 0xffffffff)
original=wintypes.DWORD()
if not k.GetConsoleMode(handle,ctypes.byref(original)):
    raise SystemExit('OWN_CONSOLE_REQUIRED')
if not k.SetConsoleMode(handle,(original.value|0x80)&~0x40):
    raise SystemExit('CONSOLE_MODE_FAILED')
child=None
viewer=tk.Tk();viewer.withdraw();viewer.title('VIGIA - confira a captura; responda somente no terminal')
viewer.protocol('WM_DELETE_WINDOW',viewer.withdraw)
image_label=tk.Label(viewer);image_label.pack()
shown=None
try:
    # Inherit this visible console and TTY. No redirected/automated stdin is supplied.
    child=subprocess.Popen([str(node),'--import','tsx','scripts/association-console.ts','listen',str(folder)],cwd=Path(__file__).resolve().parents[1])
    while child.poll() is None:
        hwnd=k.GetConsoleWindow();selection=Selection();mode=wintypes.DWORD()
        selected_ok=bool(k.GetConsoleSelectionInfo(ctypes.byref(selection)))
        mode_ok=bool(k.GetConsoleMode(handle,ctypes.byref(mode)))
        proof={'channel_id':channel['channel_id'],'host_pid':os.getpid(),'helper_pid':child.pid,'window_handle':int(hwnd or 0),
            'window_visible':bool(hwnd and u.IsWindowVisible(hwnd)),'minimized':bool(hwnd and u.IsIconic(hwnd)),
            'selection_flags':selection.flags if selected_ok else -1,'quick_edit_disabled':mode_ok and not bool(mode.value&0x40),
            'own_console':True,'updated_at_ms':int(time.time()*1000)}
        target=folder/'console-host.json';temp=folder/('console-host.tmp-'+uuid.uuid4().hex)
        try:
            temp.write_text(json.dumps(proof,indent=2),encoding='utf8')
            for attempt in range(10):
                try:os.replace(temp,target);break
                except PermissionError:
                    if attempt==9:raise
                    time.sleep(.02)
        finally:
            if temp.exists():temp.unlink()
        request_file=folder/'console-request.json'
        if request_file.exists() and shown is None:
            request=json.loads(request_file.read_text(encoding='utf8'))
            image=Path(request['image']).resolve()
            if (request['channel_id']==channel['channel_id'] and image==folder/'associacao.png'
                and request['expires_at_ms']>int(time.time()*1000)
                and hashlib.sha256(image.read_bytes()).hexdigest()==request['image_sha256']):
                original_image=tk.PhotoImage(file=str(image));display_image=original_image.zoom(2,2).subsample(3,3)
                image_label.configure(image=display_image);viewer.deiconify();shown=request['request_id']
        viewer.update()
        time.sleep(.3)
except Exception as error:
    (folder/'host-failure.json').write_text(json.dumps({'code':type(error).__name__,'at_ms':int(time.time()*1000),'channel_id':channel['channel_id']}),encoding='utf8')
    print('CONSOLE_HOST_FAILED_SEM_AUTORIZACAO',flush=True)
finally:
    if child is not None and child.poll() is None:
        child.terminate()
        child.wait(timeout=3)
    viewer.destroy()
    k.SetConsoleMode(handle,original.value)
