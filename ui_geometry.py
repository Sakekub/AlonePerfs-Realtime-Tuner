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
    card_h=max(min_height,min(round(118*scale),int((height-gap*(rows-1))/rows)))
    usable=max(columns,width-gap*(columns-1))
    return [(round((i%columns)*(usable/columns+gap)),(i//columns)*(card_h+gap),
             round((i%columns+1)*usable/columns)+(i%columns)*gap-round((i%columns)*(usable/columns+gap)),card_h)
            for i in range(count)]
