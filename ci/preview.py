"""Capture a real native Windows demo workspace, using Win32 PrintWindow.
No ECU, updater or private files touched. PNG is presentational only."""
import ctypes as C, struct, sys, time, zlib, base64
from ctypes import wintypes as W
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tkinter as tk
import appearance
from desktop import Desktop

def capture(root,path):
    u=C.windll.user32;g=C.windll.gdi32
    def setup(lib,name,args,res):
        f=getattr(lib,name);f.argtypes=args;f.restype=res;return f
    getparent=setup(u,"GetParent",[W.HWND],W.HWND)
    hwnd=getparent(root.winfo_id()) or root.winfo_id()
    rect=W.RECT();setup(u,"GetWindowRect",[W.HWND,C.POINTER(W.RECT)],W.BOOL)(hwnd,C.byref(rect))
    width,height=rect.right-rect.left,rect.bottom-rect.top
    if not 600<=width<=2500 or not 400<=height<=1600:raise RuntimeError(f"Unexpected screenshot size {width}×{height}")
    dc=setup(u,"GetWindowDC",[W.HWND],W.HDC)(hwnd)
    mem=setup(g,"CreateCompatibleDC",[W.HDC],W.HDC)(dc)
    bmp=setup(g,"CreateCompatibleBitmap",[W.HDC,C.c_int,C.c_int],W.HBITMAP)(dc,width,height)
    select=setup(g,"SelectObject",[W.HDC,W.HANDLE],W.HANDLE);old=select(mem,bmp)
    printwindow=setup(u,"PrintWindow",[W.HWND,W.HDC,W.UINT],W.BOOL)
    if not(printwindow(hwnd,mem,2) or printwindow(hwnd,mem,0)):raise RuntimeError("PrintWindow failed")
    select(mem,old)
    info=C.create_string_buffer(struct.pack("<IiiHHIIiiII",40,width,-height,1,32,0,width*height*4,0,0,0,0))
    pixels=C.create_string_buffer(width*height*4)
    getbits=setup(g,"GetDIBits",[W.HDC,W.HBITMAP,W.UINT,W.UINT,C.c_void_p,C.c_void_p,W.UINT],C.c_int)
    lines=getbits(mem,bmp,0,height,pixels,info,0)
    setup(g,"DeleteObject",[W.HANDLE],W.BOOL)(bmp);setup(g,"DeleteDC",[W.HDC],W.BOOL)(mem)
    setup(u,"ReleaseDC",[W.HWND,W.HDC],C.c_int)(hwnd,dc)
    if lines!=height:raise RuntimeError("Could not read screenshot")
    raw=pixels.raw
    if len(set(raw[::4]))<25:raise RuntimeError("Preview appears blank")
    rows=[]
    for y in range(height):
        row=raw[y*width*4:(y+1)*width*4]
        rgb=bytearray(width*3);rgb[0::3]=row[2::4];rgb[1::3]=row[1::4];rgb[2::3]=row[0::4]
        rows.append(b"\0"+rgb)
    def chunk(t,d):return struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
    png=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(rows),9))+chunk(b"IEND",b"")
    path.write_bytes(png)
    encoded=base64.b64encode(png).decode("ascii")
    print(f"PREVIEW_SIZE={width}x{height} bytes={len(png)}")
    for i in range(0,len(encoded),3000):print(f"PREVIEW_CHUNK={encoded[i:i+3000]}")

if __name__=="__main__":
    root=tk.Tk();app=Desktop(root,preferences=appearance.DEFAULT,auto_updates=False)
    root.geometry("1640x950+0+0")
    app.reset_demo("Stock Honda");app.ws.choose(2);app.refresh_workspace()
    app.select_tab("Edit")
    try:
        end=time.monotonic()+1.25
        while time.monotonic()<end:root.update();time.sleep(.03)
        app.update_metrics(app.data);app.draw_map();app.draw_plot();root.update_idletasks();root.update()
        capture(root,Path(sys.argv[1]))
    finally:root.destroy()
