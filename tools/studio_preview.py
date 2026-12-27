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
    # On CI the virtual screen is often only 1024x768. PrintWindow of a
    # larger Tk canvas leaves off-screen pixels black. Capture each visible
    # tile at a verified window position and stitch a single native frame.
    work=W.RECT()
    if not u.SystemParametersInfoW(0x0030,0,C.byref(work),0):raise RuntimeError("Cannot get desktop work area")
    sw,sh=work.right-work.left,work.bottom-work.top
    origin_x,origin_y=work.left,work.top
    pos=setup(u,"SetWindowPos",[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT],W.BOOL)
    getrect=setup(u,"GetWindowRect",[W.HWND,C.POINTER(W.RECT)],W.BOOL)
    getdc=setup(u,"GetDC",[W.HWND],W.HDC)
    release=setup(u,"ReleaseDC",[W.HWND,W.HDC],C.c_int)
    create_dc=setup(g,"CreateCompatibleDC",[W.HDC],W.HDC)
    create_bitmap=setup(g,"CreateCompatibleBitmap",[W.HDC,C.c_int,C.c_int],W.HBITMAP)
    select=setup(g,"SelectObject",[W.HDC,W.HANDLE],W.HANDLE)
    bitblt=setup(g,"BitBlt",[W.HDC,C.c_int,C.c_int,C.c_int,C.c_int,W.HDC,C.c_int,C.c_int,W.DWORD],W.BOOL)
    getbits=setup(g,"GetDIBits",[W.HDC,W.HBITMAP,W.UINT,W.UINT,C.c_void_p,C.c_void_p,W.UINT],C.c_int)
    delete_bitmap=setup(g,"DeleteObject",[W.HANDLE],W.BOOL)
    delete_dc=setup(g,"DeleteDC",[W.HDC],W.BOOL)
    out=bytearray(width*height*4)
    for oy in range(0,height,sh):
        for ox in range(0,width,sw):
            tw,th=min(sw,width-ox),min(sh,height-oy)
            if not pos(hwnd,W.HWND(-1),origin_x-ox,origin_y-oy,0,0,0x0011):raise RuntimeError("Could not reposition preview")
            root.update();time.sleep(.15);root.update()
            actual=W.RECT();getrect(hwnd,C.byref(actual))
            if (actual.left,actual.top)!=(origin_x-ox,origin_y-oy) or actual.right-actual.left!=width or actual.bottom-actual.top!=height:
                raise RuntimeError(f"Window position changed: {actual.left},{actual.top}, expected {-ox},{-oy}")
            dc=getdc(None);mem=create_dc(dc);bmp=create_bitmap(dc,tw,th);old=select(mem,bmp)
            try:
                if not bitblt(mem,0,0,tw,th,dc,origin_x,origin_y,0x00CC0020|0x40000000):raise RuntimeError("BitBlt failed")
                select(mem,old)
                info=C.create_string_buffer(struct.pack("<IiiHHIIiiII",40,tw,-th,1,32,0,tw*th*4,0,0,0,0))
                pixels=C.create_string_buffer(tw*th*4)
                if getbits(mem,bmp,0,th,pixels,info,0)!=th:raise RuntimeError("Could not read screen tile")
                raw=pixels.raw
                if len(set(raw[::4]))<10:raise RuntimeError(f"Screen tile {ox},{oy} blank")
                for y in range(th):
                    dst=((oy+y)*width+ox)*4;src=y*tw*4
                    out[dst:dst+tw*4]=raw[src:src+tw*4]
            finally:
                select(mem,old);delete_bitmap(bmp);delete_dc(mem);release(None,dc)
    pos(hwnd,W.HWND(-2),0,0,0,0,0x0011)
    raw=bytes(out)
    # If the desktop compositor failed and black-filled a substantial area,
    # don't publish a misleading preview.
    if sum(1 for i in range(0,len(raw),4) if raw[i:i+3]==b"\0\0\0")/(width*height)>.035:
        raise RuntimeError("Preview contains an unexpected black region")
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
        app.closing=True
        capture(root,Path(sys.argv[1]))
    finally:root.destroy()
