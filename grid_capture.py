"""Render only the component grid and tab strip to a local PNG."""
import ctypes as c,struct,zlib
import winui as ui,parts
u=ui.u
g=c.WinDLL('gdi32')
def raster(h):
    rect=(c.c_long*4)()
    ui.require(u.GetClientRect(h,c.byref(rect)),'No rectangle')
    w,b=rect[2:]
    ui.require(1<=w<=12000 and 1<=b<=300,'Unusual bar size')
    src=u.GetDC(h)
    dc=g.CreateCompatibleDC(src)
    img=g.CreateCompatibleBitmap(src,w,b)
    old=g.SelectObject(dc,img)
    try:
        if u.GetForegroundWindow()==u.GetAncestor(h,2) and u.IsWindowVisible(h):
            ui.require(g.BitBlt(dc,0,0,w,b,src,0,0,0x00CC0020),'Capture failed')
        else:
            parts.send(h,0x318,dc,12)
        g.SelectObject(dc,old)
        header=struct.pack('<IiiHHIIiiII',40,w,-b,1,32,0,0,0,0,0,0)
        buf=c.create_string_buffer(w*b*4)
        ui.require(g.GetDIBits(dc,img,0,b,buf,header,0)==b,'No bitmap')
        return w,b,buf.raw
    finally:
        g.SelectObject(dc,old);g.DeleteObject(img);g.DeleteDC(dc);u.ReleaseDC(h,src)
def save(path,images):
    def chunk(t,x):
        return struct.pack('>I',len(x))+t+x+struct.pack('>I',zlib.crc32(t+x))
    w=max(i[0] for i in images);b=sum(i[1] for i in images)
    rows=[]
    for width,height,buf in images:
        for y in range(height):
            line=buf[4*width*y:4*width*(y+1)]
            rgb=bytearray([255])*(w*3)
            for j in range(3):rgb[j:width*3:3]=line[2-j::4]
            rows.append(b'\0'+rgb)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,b,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows)))+chunk(b'IEND',b''))


