"""Pure geometry rules shared by the native studio and its tests."""
import math

def tuning_rectangles(width,height,prefs):
    gap=8
    left=min(max(172,int(prefs["sidebar_width"])),max(172,width//6)) if prefs["sidebar"] else 0
    right=min(max(225,int(prefs["telemetry_width"])),max(225,width//5)) if prefs["telemetry"] else 0
    x=left+gap if left else 0
    center=max(1,width-x-right-(gap if right else 0))
    graph=min(238,max(155,int(height*.25))) if prefs["plot"] else 0
    graph=min(graph,max(0,height-215))
    map_h=max(1,height-graph-(gap if graph else 0))
    top=prefs["plot_position"]=="Top"
    return {"explorer":(0,0,left,height) if left else None,
            "map":(x,graph+gap if top and graph else 0,center,map_h),
            "telemetry":(width-right,0,right,height) if right else None,
            "graph":(x,0 if top else map_h+gap,center,graph) if graph else None}

def telemetry_geometry(width,height,count,scale=1.0):
    """Fit cards across the actual width; never shrink below readable height.
    Scroll vertically if the chosen layout can't show all channels."""
    if count<=0:return []
    gap=max(4,round(6*scale));min_width=round(112*scale);min_height=round(66*scale)
    columns=max(1,min(count,int((width+gap)//(min_width+gap))))
    rows=math.ceil(count/columns)
    columns=math.ceil(count/rows)
    card_h=max(min_height,min(round(118*scale),int((height-gap*(rows-1))/rows)))
    usable=max(columns,width-gap*(columns-1))
    return [(round((i%columns)*(usable/columns+gap)),(i//columns)*(card_h+gap),
             round((i%columns+1)*usable/columns)+(i%columns)*gap-round((i%columns)*(usable/columns+gap)),card_h)
            for i in range(count)]


def runtime_layout(width,height,keys,style,scale=1.0):
    """Responsive compact parameter rows and optional RPM hero (rectangles, no cards).
    All channels remain visible by scrolling if the panel is small. Hero is a
    display-only RPM scale; no redline/limit implied.
    """
    keys=list(keys)
    if not keys:return {}
    gap=max(4,round(6*scale));width=max(1,width);height=max(1,height)
    short=height<180*scale and width>=460*scale
    if short:gap=4
    min_row=max(24,round((25 if short else 30)*scale));max_row=max(min_row,round(44*scale))
    xmin,ymin=0,0;region_w=width;region_h=height;out={}
    if style=="Hybrid" and "rpm" in keys:
        keys.remove("rpm")
        hero_min=round((145 if width<1000*scale else 200)*scale)
        if width>=round(460*scale):
            hero_w=min(max(hero_min,round(width*.18)),round(310*scale))
            hero_h=max(round(82*scale),min(height,round(111*scale)))
            out["rpm"]=(0,0,hero_w,hero_h);xmin=hero_w+gap;region_w=width-xmin
        else:
            hero_h=round(96*scale)
            out["rpm"]=(0,0,width,hero_h);ymin=hero_h+gap;region_h=max(1,height-ymin)
    if not keys:return out
    min_w=round((153 if height<180*scale and width<1000*scale else 192)*scale)
    columns=max(1,min(len(keys),(region_w+gap)//(min_w+gap)))
    rows=math.ceil(len(keys)/columns)
    columns=math.ceil(len(keys)/rows)
    row_h=max(min_row,min(max_row,(region_h-gap*(rows-1))//rows))
    if short and (min_row+gap)*rows-gap>region_h:
        # Use full rows and vertical scrolling on very small screens.
        visible=max(1,(region_h+gap)//(min_row+gap))
        row_h=max(min_row,(region_h+gap)//visible-gap)
    col_w=max(1,region_w-gap*(columns-1))/columns
    for i,key in enumerate(keys):
        col,row=i%columns,i//columns
        x=xmin+round(col*(col_w+gap));right=xmin+round((col+1)*col_w+col*gap)
        out[key]=(x,ymin+row*(row_h+gap),max(1,right-x),row_h)
    return out

def compact_table_geometry(scale, zoom, value_width, x_width, y_width, line_height, axis_height):
    """Fixed readable cell size, independent of pane dimensions."""
    scale=max(.5,scale);factor=zoom/100
    return (max(round(45*scale),y_width+12),max(round(22*scale),axis_height+5),
            max(round(48*scale*factor),value_width+10,x_width+8),
            max(round(22*scale*factor),line_height+4,axis_height+4))

def stacked_table_height(natural, available):
    """Show all rows when possible, reserving space for an interactive 3D view."""
    limit=int(available*.69)
    # Fit the last 20×20 demo row when only a few pixels would cause scrolling.
    if limit<natural<=limit+14:limit=natural
    return min(natural,max(78,min(limit,available-140)))

def custom_runtime_layout(width,height,widgets,scale=1.0):
    """Ordered widget flow. Retain readable sizes and scroll rather than crop."""
    width=max(1,width);gap=max(4,round(5*scale));out={};rows=[];row=[];used=0
    for item in widgets:
        kind=item["kind"];size=item["size"];key=item["key"]
        base={"Small":104,"Medium":146,"Large":205}[size]
        if kind=="Gauge":base=max(base,135)
        w=min(width,max(1,round(base*scale)))
        if row and used+gap+w>width:rows.append(row);row=[];used=0
        row.append((key,w));used+=w+(gap if len(row)>1 else 0)
    if row:rows.append(row)
    y=0
    # All styles have the same row height, so changing a widget is predictable.
    h=max(round(94*scale),min(round(118*scale),height))
    for row in rows:
        spare=max(0,width-sum(w for _,w in row)-gap*(len(row)-1));x=0
        for i,(key,w) in enumerate(row):
            grow=round(spare*(i+1)/len(row))-round(spare*i/len(row))
            out[key]=(x,y,w+grow,h);x+=w+grow+gap
        y+=h+gap
    return out
