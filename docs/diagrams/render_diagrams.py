"""Render all Aeolian Shield schemas (PNG, >=2400px wide) with matplotlib.\n\nManual orthogonal layout: no overlapping boxes, labelled arrows, UML\narrowheads (hollow triangle inheritance, filled diamond composition).\nPlantUML sources (.puml) describe the same diagrams for tools that have\nPlantUML; this script is the renderer of record (no Java/Graphviz needed).\nRun:  python3 render_diagrams.py   (writes PNGs next to this file)\n"""
"""Render all Aeolian Shield schemas to PNG (matplotlib only).\n\nPlantUML sources (.puml, same directory) are the canonical model;\nthis script produces clear, print-legible PNG renderings of the same\nschemas without needing a PlantUML/Graphviz installation.\nRun: python3 render_diagrams.py   (writes PNGs next to this file)\n\nClarity rules: no overlapping boxes, text never touches borders,\northogonal connectors, labelled arrows, correct UML arrowheads,\nmultiplicities, legends where ambiguous. Canvas 1600x1000 unless\nstated; rendered at 200 dpi (>=3000 px wide), fonts legible printed\nfull-width on A4.\n"""
import math, os
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, Polygon, Rectangle

OUT = os.path.dirname(os.path.abspath(__file__))
NAVY="#14406b"; INK="#1a1a1a"; LIGHT="#dce9f5"; LIGHT2="#eef4fb"
AMBER="#fff3cd"; AMBER_EC="#b58900"; GREEN="#dff0d8"; GREEN_EC="#3c763d"
ROSE="#f8e1e1"; ROSE_EC="#a94442"; GREY="#f2f2f2"; GREY_EC="#666666"; WHITE="#ffffff"
TITLE_FS=31; FS=20; SMALL=17; TINY=15

def canvas(title,w=1600,h=1000,subtitle=None):
    fig,ax=plt.subplots(figsize=(w/100,h/100))
    ax.set_xlim(0,w); ax.set_ylim(0,h); ax.set_aspect("equal"); ax.axis("off")
    ax.text(w/2,h-38,title,ha="center",va="center",fontsize=TITLE_FS,fontweight="bold",color=NAVY)
    if subtitle:
        ax.text(w/2,h-84,subtitle,ha="center",va="center",fontsize=SMALL,style="italic",color="#444444")
    return fig,ax

def save(fig,name):
    fig.savefig(os.path.join(OUT,name),dpi=200,bbox_inches="tight",pad_inches=0.15,facecolor="white")
    plt.close(fig); print("wrote",name)

def box(ax,cx,cy,w,h,text,fc=LIGHT,ec=NAVY,fs=FS,bold=False,lw=2.2,tc=INK):
    ax.add_patch(FancyBboxPatch((cx-w/2,cy-h/2),w,h,boxstyle="round,pad=0,rounding_size=14",fc=fc,ec=ec,lw=lw,zorder=3))
    if text:
        ax.text(cx,cy,text,ha="center",va="center",fontsize=fs,fontweight="bold" if bold else "normal",color=tc,zorder=4,linespacing=1.35)
    return (cx,cy,w,h)

def rect(ax,x,y,w,h,fc="none",ec=NAVY,lw=2.0,ls="-",z=1):
    ax.add_patch(Rectangle((x,y),w,h,fc=fc,ec=ec,lw=lw,linestyle=ls,zorder=z))

def label(ax,x,y,text,fs=SMALL,ha="center",va="center",italic=False,bold=False,color=INK,bg=True,z=6,rotation=0):
    bbox=dict(boxstyle="round,pad=0.25",fc="white",ec="none",alpha=0.94) if bg else None
    ax.text(x,y,text,ha=ha,va=va,fontsize=fs,color=color,style="italic" if italic else "normal",
            fontweight="bold" if bold else "normal",bbox=bbox,zorder=z,linespacing=1.3,
            rotation=rotation,rotation_mode="anchor")

def _head(ax,x,y,angle,kind="open",size=27,color=NAVY):
    if kind=="none": return
    back=angle+math.pi; spread=0.42
    p1=(x+size*math.cos(back+spread),y+size*math.sin(back+spread))
    p2=(x+size*math.cos(back-spread),y+size*math.sin(back-spread))
    if kind=="open":
        ax.plot([p1[0],x,p2[0]],[p1[1],y,p2[1]],color=color,lw=2.5,zorder=5,solid_capstyle="round")
    elif kind=="triangle":
        ax.add_patch(Polygon([(x,y),p1,p2],closed=True,fc="white",ec=color,lw=2.5,zorder=5))
    elif kind=="filled":
        ax.add_patch(Polygon([(x,y),p1,p2],closed=True,fc=color,ec=color,lw=2.0,zorder=5))

def _diamond(ax,x,y,angle,filled=True,size=32,color=NAVY):
    ux,uy=math.cos(angle),math.sin(angle); px,py=-uy,ux
    cx,cy=x+ux*size/2,y+uy*size/2
    pts=[(x,y),(cx+px*size*0.32,cy+py*size*0.32),(x+ux*size,y+uy*size),(cx-px*size*0.32,cy-py*size*0.32)]
    ax.add_patch(Polygon(pts,closed=True,fc=color if filled else "white",ec=color,lw=2.5,zorder=5))

def conn(ax,points,head="open",tail="none",ls="-",color=NAVY,lw=2.2,z=2):
    xs=[p[0] for p in points]; ys=[p[1] for p in points]
    ax.plot(xs,ys,color=color,lw=lw,linestyle=ls,zorder=z,solid_capstyle="round",solid_joinstyle="round")
    if head!="none":
        (x1,y1),(x2,y2)=points[-2],points[-1]
        _head(ax,x2,y2,math.atan2(y2-y1,x2-x1),kind=head,color=color)
    if tail in ("diamond","hollow-diamond"):
        (x1,y1),(x2,y2)=points[0],points[1]
        _diamond(ax,x1,y1,math.atan2(y2-y1,x2-x1),filled=(tail=="diamond"),color=color)

def stick(ax,cx,cy,name,sub=None,scale=1.0,color=NAVY):
    s=scale; head_r=26*s; top=cy+78*s
    ax.add_patch(Circle((cx,top-head_r),head_r,fc="white",ec=color,lw=2.7,zorder=4))
    neck=top-2*head_r; hip=cy-8*s
    ax.plot([cx,cx],[neck,hip],color=color,lw=2.7,zorder=4)
    ax.plot([cx-42*s,cx+42*s],[neck-26*s,neck-26*s],color=color,lw=2.7,zorder=4)
    ax.plot([cx,cx-38*s],[hip,cy-78*s],color=color,lw=2.7,zorder=4)
    ax.plot([cx,cx+38*s],[hip,cy-78*s],color=color,lw=2.7,zorder=4)
    label(ax,cx,cy-112*s,name,fs=FS,bold=True,bg=False)
    if sub: label(ax,cx,cy-(146+34*name.count(chr(10)))*s,sub,fs=TINY,italic=True,bg=False,color="#444444")

def class_box(ax,cx,top,w,name,attrs,methods,stereo=None,fc=WHITE,head_fc=LIGHT):
    line_h=27; name_h=88 if stereo else 54
    attr_h=max(16,len(attrs)*line_h+16); meth_h=max(16,len(methods)*line_h+16)
    h=name_h+attr_h+meth_h; left,bottom=cx-w/2,top-h
    rect(ax,left,bottom,w,h,fc=fc,ec=NAVY,lw=2.4,z=3)
    rect(ax,left,top-name_h,w,name_h,fc=head_fc,ec=NAVY,lw=2.4,z=3)
    if stereo:
        label(ax,cx,top-24,stereo,fs=TINY,italic=True,bg=False)
        label(ax,cx,top-64,name,fs=FS,bold=True,bg=False)
    else:
        label(ax,cx,top-name_h/2,name,fs=FS,bold=True,bg=False)
    y=top-name_h-25
    for a in attrs:
        ax.text(left+16,y,a,ha="left",va="center",fontsize=SMALL,color=INK,zorder=4); y-=line_h
    ax.plot([left,left+w],[top-name_h-attr_h]*2,color=NAVY,lw=1.8,zorder=4)
    y=top-name_h-attr_h-25
    for m in methods:
        ax.text(left+16,y,m,ha="left",va="center",fontsize=SMALL,color=INK,zorder=4); y-=line_h
    return (left,bottom,left+w,top)

def legend(ax,x,y,items,title="Legend",w=440):
    row_h=42; h=54+len(items)*row_h
    rect(ax,x,y-h,w,h,fc=WHITE,ec=GREY_EC,lw=1.8,z=3)
    label(ax,x+18,y-29,title,fs=SMALL,bold=True,ha="left",bg=False)
    cy=y-76
    for kind,text in items:
        x1,x2=x+24,x+106
        if kind=="line": conn(ax,[(x1,cy),(x2,cy)],head="none")
        elif kind=="dash": conn(ax,[(x1,cy),(x2,cy)],head="open",ls=(0,(6,4)))
        elif kind=="open": conn(ax,[(x1,cy),(x2,cy)],head="open")
        elif kind=="triangle": conn(ax,[(x1,cy),(x2,cy)],head="triangle")
        elif kind=="diamond": conn(ax,[(x1,cy),(x2,cy)],head="none",tail="diamond")
        elif kind=="hollow": conn(ax,[(x1,cy),(x2,cy)],head="none",tail="hollow-diamond")
        elif kind=="filled": conn(ax,[(x1,cy),(x2,cy)],head="filled")
        ax.text(x+124,cy,text,ha="left",va="center",fontsize=TINY,color=INK,zorder=4)
        cy-=row_h
    return h

# ------------------------------------------------------------- use case
# ================= v4 layouts =================
def _legend_strip(ax,y,items):
    x=60
    label(ax,x,y,"Legend:",fs=SMALL,bold=True,ha="left",bg=False)
    x+=150
    for kind,text in items:
        if kind=="diamond": conn(ax,[(x,y),(x+80,y)],head="none",tail="diamond")
        elif kind=="triangle": conn(ax,[(x,y),(x+80,y)],head="triangle")
        elif kind=="dash": conn(ax,[(x,y),(x+80,y)],head="open",ls=(0,(6,4)))
        else: conn(ax,[(x,y),(x+80,y)],head="open")
        label(ax,x+95,y,text,fs=TINY,ha="left",bg=False)
        x+=95+len(text)*13+70

def use_case():
    fig,ax=canvas("Use-Case Diagram",2200,1550,
                  "Stick figures = human actors  •  amber boxes = system / external actors")
    rect(ax,540,110,1080,1340,fc=LIGHT2,ec=NAVY,lw=2.6,z=0)
    label(ax,1080,1412,"Aeolian Shield system boundary",fs=FS,bold=True,bg=False,color=NAVY)
    rows=[(("UC-1\nCreate scenario",820),("UC-2\nDefine hazard",1340),1290),
          (("UC-4\nAllocate shelters",820),("UC-3\nRun simulation\n(+ policy/weather)",1340),1065),
          (("UC-5\nWhat-if comparison",820),("UC-6\nIssue alerts\n(simulated)",1340),840),
          (("UC-7\nReplay & export",820),("UC-8\nView map & alerts",1340),615),
          (("UC-9\nManage evacuation\npolicy (DSL)",820),("UC-10\nLog in / administer\nusers",1340),390)]
    centres={}
    for (t1,x1),(t2,x2),y in rows:
        for text,x in ((t1,x1),(t2,x2)):
            ax.add_patch(Ellipse((x,y),430,150,fc=WHITE,ec=NAVY,lw=2.4,zorder=3))
            ax.text(x,y,text,ha="center",va="center",fontsize=SMALL,zorder=4,linespacing=1.3)
            centres[text.split("\n")[0]]=(x,y)
    actors=[(250,1290,"Planner"),(250,1065,"Municipal\nOperator"),
            (250,840,"Shelter\nManager"),(250,615,"Citizen"),(250,390,"Admin")]
    for x,y,name in actors:
        stick(ax,x,y,name,scale=0.82)
    # association channels: one vertical bus per actor, left of boundary
    def assoc(actor_y, uc, bus_x):
        ux,uy=centres[uc]
        if ux>1000:  # right column: route above the left ellipse
            conn(ax,[(300,actor_y),(bus_x,actor_y),(bus_x,uy+95),(ux,uy+95),(ux,uy+75)],head="none")
        else:
            conn(ax,[(300,actor_y),(bus_x,actor_y),(bus_x,uy),(ux-215,uy)],head="none")
    assoc(1290,"UC-1",470); assoc(1290,"UC-2",450); assoc(1290,"UC-5",430)
    assoc(1290,"UC-9",410); assoc(1290,"UC-7",390)
    assoc(1065,"UC-3",500); assoc(1065,"UC-6",480)
    assoc(840,"UC-4",500)
    assoc(615,"UC-8",500); assoc(615,"UC-7",480)
    assoc(390,"UC-10",500)
    label(ax,250,215,"login (UC-10) applies\nto every human actor",fs=TINY,italic=True)
    sys_actors=[(1065,"Simulation Engine\n+ Policy Runtime"),(840,"Event Bus +\nNotification Adapters"),
                (615,"Leaflet /\nOpenStreetMap"),(1290,"Open-Meteo\nWeather API")]
    for y,name in sys_actors:
        box(ax,1900,y,430,140,name+"\n«system actor»",fc=AMBER,ec=AMBER_EC,fs=SMALL,bold=True)
    conn(ax,[(1555,1065),(1685,1065)],head="none")          # UC-3 -> engine
    conn(ax,[(1555,840),(1685,840)],head="none")            # UC-6 -> bus
    conn(ax,[(1555,615),(1685,615)],head="none")            # UC-8 -> OSM
    conn(ax,[(1685,1290),(1630,1290),(1630,1105),(1555,1105)],head="none")  # weather -> UC-3
    label(ax,1080,55,"All island/population data synthetic — training simulator, not a real emergency system",
          fs=SMALL,italic=True,color=ROSE_EC)
    save(fig,"use-case.png")

def class_domain():
    fig,ax=canvas("Class Diagram 1 — Core Domain",2000,1850,
                  "Compartments: name / attributes / operations  •  + public  − private")
    isl=class_box(ax,1000,1720,520,"Island",
        ["+ id, name: str","+ synthetic: bool = True",
         "− zones: dict[str, Zone]","− routes: dict[str, Route]",
         "− shelters, ports: dict","− groups: list[Group]"],
        ["+ add_zone() / add_route() / …","+ total_population: int",
         "+ vulnerable_population: int","+ clone() · to_dict()/from_dict()"])
    ib=isl[1]
    parts=[(260,"Zone",["+ id, name: str","+ kind: ZoneKind","+ x, y: float (0..100)",
                         "+ population: int","+ vulnerable_pop.: int"],
            ["+ distance_to(other): float","+ to_dict()/from_dict()"],"1..*"),
           (720,"Route",["+ id: str","+ source_id, dest_id: str","+ distance_km: float",
                         "+ capacity_per_tick: int","+ mode: TransportMode",
                         "+ base_time_ticks: float","+ closed: bool"],
            ["+ other_end(zone_id): str","+ to_dict()/from_dict()"],"0..*"),
           (1180,"Shelter",["+ id, name: str","+ zone_id: str","+ capacity: int",
                            "+ accessible: bool","+ supplies: int","+ open: bool"],
            ["+ effective_capacity: int","+ to_dict()/from_dict()"],"0..*"),
           (1640,"Port",["+ id, name: str","+ zone_id: str",
                         "+ ferry_capacity/tick: int","+ open: bool"],
            ["+ to_dict()/from_dict()"],"0..*")]
    for cx,name,attrs,meths,mult in parts:
        class_box(ax,cx,1220,420,name,attrs,meths)
        conn(ax,[(cx,1280),(cx,1220)],head="none")
        label(ax,cx+12,1250,mult,fs=TINY,ha="left")
    conn(ax,[(260,1280),(1640,1280)],head="none")
    conn(ax,[(1000,ib),(1000,1280)],head="none",tail="diamond")
    label(ax,1000,ib-30,"Island 1 ◆— parts (composition)",fs=TINY,italic=True)
    class_box(ax,260,790,420,"PopulationGroup",
        ["+ id, name: str","+ zone_id: str","+ size: int",
         "+ vulnerable_count: int","+ needs_accessible: bool"],
        ["+ vulnerable: bool","+ to_dict()/from_dict()"])
    conn(ax,[(260,1280),(260,790)],head="none")
    label(ax,272,840,"1..* groups",fs=TINY,ha="left")
    scen=class_box(ax,790,830,540,"Scenario  «State pattern»",
        ["+ id, name: str","+ state: ScenarioState",
         "+ closed_route_ids: set[str]","+ extra_ferry_capacity: int",
         "+ opened_shelter_ids: set[str]",
         "+ routing/allocation: str","+ max_ticks, seed: int"],
        ["+ validate/start/pause/resume","+ complete() / archive()",
         "+ effective_island(): Island","+ clone() · summary(): dict"])
    # diamond at the Scenario (whole) end; label rotated in the 40-unit
    # corridor between the Route and Shelter boxes so it touches neither
    conn(ax,[(950,830),(950,ib)],head="none",tail="diamond")
    label(ax,950,1050,"1 ◆— 1 island",fs=TINY,rotation=90)
    haz=class_box(ax,1450,830,560,"Hazard",
        ["+ kind: str (class attr.)","+ sector_zone_ids: set[str]",
         "+ start/peak_tick: int","+ max_intensity: float (0..1)"],
        ["+ intensity_at(tick, zone)","   {abstract}",
         "+ edge_weight_factor(…)","+ to_dict()/from_dict()"],stereo="«abstract»")
    conn(ax,[(1060,700),(1170,700)],head="none",tail="diamond")
    label(ax,1115,735,"1 ◆— 1",fs=TINY)
    subs=[("AshFallHazard","ash_fall · block ≥ 0.98"),("LavaFlowHazard","lava_flow · block ≥ 0.70"),
          ("GasPlumeHazard","gas_plume · block ≥ 0.90"),("TsunamiAlertHazard","tsunami · block ≥ 0.85")]
    for i,(n,note) in enumerate(subs):
        cx=1240+(i%2)*440; cy=340-(i//2)*180
        box(ax,cx,cy,420,140,n+"\n"+note,fc=WHITE,fs=SMALL)
        conn(ax,[(cx,cy+70),(cx,460),(1450,460),(1450,haz[1])],
             head="triangle" if i==0 else "none")
    label(ax,1450,428,"each subclass overrides intensity_at()",fs=TINY,italic=True)
    class_box(ax,260,410,420,"Alert",
        ["+ id: str","+ level: AlertLevel","+ message: str",
         "+ tick: int","+ scenario_id: str | None","+ zone_id: str | None"],
        ["+ to_dict()/from_dict()"])
    box(ax,740,350,460,150,"«enumeration»\nAlertLevel\ninfo · watch\nwarning · emergency",fc=GREY,ec=GREY_EC,fs=TINY)
    box(ax,740,180,460,150,"«enumeration»\nScenarioState\ndraft · validated · running\npaused · completed · archived",fc=GREY,ec=GREY_EC,fs=TINY)
    conn(ax,[(470,350),(510,350)],head="open"); label(ax,490,398,"level",fs=TINY,rotation=90)
    conn(ax,[(1000,scen[1]),(1000,180),(970,180)],head="open")
    label(ax,1000,330,"state",fs=TINY,rotation=90)
    _legend_strip(ax,70,[("diamond","composition"),("triangle","inheritance"),("open","association")])
    label(ax,1450,70,"ZoneKind · TransportMode: see §6.2",fs=TINY,italic=True,color="#444444")
    save(fig,"class-domain.png")

def class_services():
    fig,ax=canvas("Class Diagram 2 — Users, Strategies, Engine, Services",2000,1750,
                  "Hollow triangle = inheritance  •  dashed arrow = dependency")
    user=class_box(ax,500,1620,500,"User",
        ["+ id, name: str","+ role: str (class attr.)"],
        ["+ permissions {abstract}","+ can(action): bool","+ to_dict()"],
        stereo="«abstract»")
    for cx,n,perm in [(150,"Planner","all actions"),(390,"Municipal\nOperator","run · alert"),
                      (630,"Shelter\nManager","allocate · view"),(870,"Citizen","view only")]:
        box(ax,cx,1240,225,150,n+"\n"+perm,fc=WHITE,fs=SMALL)
        conn(ax,[(cx,1315),(cx,1345),(500,1345),(500,user[1])],
             head="triangle" if cx==150 else "none")
    rout=class_box(ax,1500,1620,560,"RoutingStrategy",
        ["+ name: str (class attr.)"],
        ["+ edge_cost(route, hazard,","   congestion) {abstract}","+ weight_fn()"],
        stereo="«abstract»  «Strategy»")
    for cx,n,note in [(1260,"Fastest\nRouting","time only"),(1500,"Safest\nRouting","hazard ×8"),
                      (1740,"Balanced\nRouting","time + hazard")]:
        box(ax,cx,1240,225,150,n+"\n"+note,fc=WHITE,fs=SMALL)
        conn(ax,[(cx,1315),(cx,1345),(1500,1345),(1500,rout[1])],
             head="triangle" if cx==1260 else "none")
    alloc=class_box(ax,500,1100,560,"AllocationStrategy",
        ["+ name: str (class attr.)"],
        ["+ allocate(groups, shelters,","   island): AllocationResult",
         "# _group_order() {abstract}","# _shelter_order() {abstract}"],
        stereo="«abstract»  «Strategy»")
    for cx,n,note in [(170,"Nearest\nAllocation","by distance"),
                      (470,"Capacity\nBalanced\nAllocation","by load ratio"),
                      (770,"Vulnerable First\nAllocation","vulnerable first")]:
        box(ax,cx,720,275,170,n+"\n"+note,fc=WHITE,fs=SMALL)
        conn(ax,[(cx,805),(cx,825),(500,825),(500,alloc[1])],
             head="triangle" if cx==170 else "none")
    eng=class_box(ax,1180,1100,500,"SimulationEngine",
        ["− event_bus: EventBus | None","− lock: threading.Lock"],
        ["+ run(scenario): Result","− _run_locked(scenario)",
         "− _initial_chunks(…)","− _snapshot(…): TickSnapshot"])
    res=class_box(ax,1680,1100,460,"SimulationResult",
        ["+ scenario_id: str","+ scenario_name: str","+ metrics: dict",
         "+ timeline: list[Snapshot]","+ alerts: list[Alert]","+ allocation: dict"],
        ["+ to_dict(): dict"])
    conn(ax,[(1430,900),(1450,900)],head="open"); label(ax,1395,815,"creates",fs=TINY)
    tick=class_box(ax,1680,720,460,"TickSnapshot",
        ["+ tick, evacuated: int","+ sheltered, ferried: int",
         "+ in_transit, waiting: int","+ shelter_loads: dict",
         "+ route_congestion: dict","+ hazard_max_int.: float"],
        ["+ to_dict(): dict"])
    conn(ax,[(1600,res[1]),(1600,tick[3])],head="none",tail="diamond")
    label(ax,1612,(res[1]+tick[3])/2,"1 ◆— 0..*",fs=TINY,ha="left")
    facade=class_box(ax,350,470,560,"Facade", 
        ["− scenario/alert/analytics svc","− engine: SimulationEngine",
         "− results: dict[str, Result]"],
        ["+ create_scenario(…)","+ validate(id) · run(id)",
         "+ what_if(…) · compare(ids)","+ export_json/csv/log(id)"],
        stereo="«AeolianShieldFacade»")
    box(ax,920,270,420,240,"Application services\n\nScenarioService\nAllocationService\nAlertService\nAnalyticsService",fc=LIGHT,fs=SMALL)
    conn(ax,[(630,270),(710,270)],head="open"); label(ax,670,270,"delegates",fs=TINY,rotation=90)
    box(ax,1420,270,460,240,"Factories  «Factory»\n\nHazardFactory.create(…)\nScenarioFactory.create(…)\nrouting_strategy(name)\nallocation_strategy(name)",fc=AMBER,ec=AMBER_EC,fs=SMALL)
    box(ax,1810,270,300,240,"EventBus\n«Observer»\nsubscribe · publish\n\nAppConfig\n«Singleton»",fc=GREEN,ec=GREEN_EC,fs=SMALL)
    conn(ax,[(920,390),(920,620),(1180,620),(1180,eng[1])],head="open",ls=(0,(6,4)))
    label(ax,1050,655,"services use engine",fs=TINY)
    _legend_strip(ax,70,[("triangle","inheritance"),("diamond","composition"),("dash","dependency")])
    save(fig,"class-services.png")


# ================= remaining schemas =================
def _msg(ax,x1,x2,y,text,dashed=False,fs=SMALL):
    conn(ax,[(x1,y),(x2,y)],head="open",ls=(0,(7,5)) if dashed else "-")
    label(ax,(x1+x2)/2,y+26+28*text.count("\n"),text,fs=fs,bg=False)

def sequence():
    fig,ax=canvas("Sequence Diagram — Login, Policy & Weather Run",2400,1650,
                  "Solid arrow = call  •  dashed arrow = return  •  messages numbered in order")
    actors=[(220,"Planner"),(560,"API Controller\napi.py (MVC)"),(900,"Facade\nservices.py"),
            (1240,"Auth / RBAC\nsecurity.py"),(1580,"Policy Service\n+ Open-Meteo"),(1920,"Simulation\nEngine"),(2240,"EventBus")]
    for x,name in actors:
        box(ax,x,1470,300,130,name,fc=LIGHT,fs=SMALL,bold=True)
        ax.plot([x,x],[1405,170],color=NAVY,lw=1.8,ls=(0,(6,5)),zorder=1)
    for x,y1,y2 in [(560,1320,230),(900,950,300),(1240,1255,1180),(1240,1020,975),(1580,880,800),(1920,720,380),(2240,475,435)]:
        rect(ax,x-13,y2,26,y1-y2,fc="#cfe0f1",ec=NAVY,lw=1.6,z=2)
    _msg(ax,220,560,1320,"1: POST /api/auth/login")
    _msg(ax,560,1240,1255,"2: authenticate + issue token",fs=TINY)
    _msg(ax,1240,560,1180,"3: signed token (role claim)",dashed=True,fs=TINY)
    _msg(ax,220,560,1100,"4: POST run (Bearer, weather)",fs=TINY)
    _msg(ax,560,1240,1020,"5: verify token + RBAC [run]",fs=TINY)
    _msg(ax,560,900,950,"6: run_simulation(id, policy, weather)")
    _msg(ax,900,1580,880,"7: resolve policy (parse +\nvalidate) · fetch weather",fs=TINY)
    _msg(ax,1580,900,800,"8: PolicyDocument +\nWeatherSnapshot (or fallback)",dashed=True,fs=TINY)
    _msg(ax,900,1920,720,"9: run(scenario, policy, weather)")
    rect(ax,1720,430,620,240,fc="none",ec=ROSE_EC,lw=2.2,z=1)
    rect(ax,1720,615,150,55,fc=ROSE,ec=ROSE_EC,lw=2.2,z=3)
    label(ax,1795,642,"loop",fs=SMALL,bold=True,bg=False)
    label(ax,2050,640,"[each tick]",fs=TINY,bg=False)
    conn(ax,[(1933,580),(2050,580),(2050,535),(1933,535)],head="open")
    label(ax,2065,545,"10: policy evaluate →\nactions · Dijkstra · move",fs=TINY,ha="left")
    conn(ax,[(1920,475),(2240,475)],head="open")
    label(ax,2080,500,"11: publish(alert / firing)",fs=TINY,bg=False)
    _msg(ax,1920,900,380,"12: SimulationResult\n(metrics, firings, weather)",dashed=True,fs=TINY)
    _msg(ax,900,560,300,"13: result dict",dashed=True)
    _msg(ax,560,220,230,"14: 200 JSON",dashed=True)
    box(ax,1200,95,1700,100,"Errors: 401 unauthenticated · 403 insufficient role · 400 invalid policy (line/column)\n404 unknown entity · 409 invalid state transition",
        fc=ROSE,ec=ROSE_EC,fs=SMALL)
    save(fig,"sequence-run-simulation.png")

def _decision(ax,cx,cy,w,h,text,fc=AMBER):
    pts=[(cx,cy+h/2),(cx+w/2,cy),(cx,cy-h/2),(cx-w/2,cy)]
    ax.add_patch(Polygon(pts,closed=True,fc=fc,ec=AMBER_EC,lw=2.4,zorder=3))
    ax.text(cx,cy,text,ha="center",va="center",fontsize=SMALL,zorder=4,linespacing=1.3)

def activity():
    fig,ax=canvas("Activity Diagram — Planning Process",2000,1700,
                  "Swimlanes show who does each step  •  [guard] labels on decision branches")
    lanes=[(40,600,"Planner",LIGHT),(640,1280,"System (API + services)",GREEN),
           (1320,1960,"Simulation Engine",AMBER)]
    for x1,x2,name,fc in lanes:
        rect(ax,x1,60,x2-x1,1480,fc=fc,ec=NAVY,lw=1.6,z=0)
        label(ax,(x1+x2)/2,1505,name,fs=FS,bold=True,bg=False,color=NAVY)
    ax.add_patch(Circle((320,1430),26,fc=INK,ec=INK,zorder=4))
    box(ax,320,1320,430,110,"Create scenario\n(name, island, strategies)",fc=WHITE,fs=SMALL)
    conn(ax,[(320,1404),(320,1375)])
    box(ax,960,1320,500,110,"Persist scenario\n(memory / JSON / SQLite)",fc=WHITE,fs=SMALL)
    conn(ax,[(535,1320),(710,1320)]); label(ax,622,1355,"save",fs=TINY)
    box(ax,320,1160,430,110,"Define hazard sector\n+ what-if levers",fc=WHITE,fs=SMALL)
    conn(ax,[(960,1265),(960,1215),(535,1215),(535,1160)])
    box(ax,960,1160,500,110,"Validate scenario\n(state: draft → validated)",fc=WHITE,fs=SMALL)
    conn(ax,[(535,1160),(710,1160)])
    _decision(ax,960,990,420,170,"valid?")
    conn(ax,[(960,1105),(960,1075)])
    conn(ax,[(750,990),(120,990),(120,1160),(105,1160)])
    label(ax,430,1025,"[no] fix problems",fs=SMALL)
    box(ax,320,830,430,110,"Run simulation",fc=WHITE,fs=SMALL,bold=True)
    conn(ax,[(960,905),(960,885),(320,885)]); label(ax,640,920,"[yes]",fs=SMALL)
    box(ax,960,830,500,110,"Check role + state\n(planner/operator, validated)",fc=WHITE,fs=SMALL)
    conn(ax,[(535,830),(710,830)])
    box(ax,1640,830,520,110,"Build island graph\n(edge weights from hazard)",fc=WHITE,fs=SMALL)
    conn(ax,[(1210,830),(1380,830)])
    box(ax,1640,660,520,110,"Execute one tick\n(move, ferry, shelter, alerts)",fc=WHITE,fs=SMALL)
    conn(ax,[(1640,775),(1640,715)])
    _decision(ax,1640,500,460,180,"all evacuated\nor max_ticks?")
    conn(ax,[(1640,605),(1640,590)])
    conn(ax,[(1870,500),(1930,500),(1930,660),(1900,660)])
    label(ax,1830,440,"[no] next tick",fs=TINY)
    box(ax,960,500,500,110,"Store result + publish alerts\n(EventBus → adapters)",fc=WHITE,fs=SMALL)
    conn(ax,[(1410,500),(1210,500)]); label(ax,1310,535,"[yes]",fs=SMALL)
    rect(ax,90,390,460,22,fc=INK,ec=INK,z=3)
    conn(ax,[(960,445),(960,430),(320,430),(320,412)])
    for cx,text in [(140,"Replay\ntimeline"),(320,"Compare\nwhat-if"),(500,"Export\nJSON/CSV\n.ics")]:
        box(ax,cx,270,165,110,text,fc=WHITE,fs=TINY)
        conn(ax,[(cx,390),(cx,325)])
    rect(ax,90,170,460,22,fc=INK,ec=INK,z=3)
    for cx in (140,320,500): conn(ax,[(cx,215),(cx,192)])
    ax.add_patch(Circle((320,110),30,fc=WHITE,ec=INK,lw=2.4,zorder=4))
    ax.add_patch(Circle((320,110),17,fc=INK,ec=INK,zorder=5))
    conn(ax,[(320,170),(320,140)])
    label(ax,960,300,"fork / join: the three\nreview actions are independent",fs=SMALL,italic=True)
    label(ax,1640,300,"● initial   ◎ final\n◆ decision with [guards]",fs=SMALL,italic=True)
    save(fig,"activity-planning.png")

def state():
    fig,ax=canvas("State Diagram — Scenario Lifecycle",2000,1350,
                  "Transition label:  event [guard] / action  •  enforced by Scenario._TRANSITIONS")
    ax.add_patch(Circle((110,980),24,fc=INK,ec=INK,zorder=4))
    states=[(330,980,"draft"),(720,980,"validated"),(1130,980,"running"),
            (1130,600,"paused"),(1560,980,"completed"),(1560,600,"archived")]
    for x,y,name in states:
        box(ax,x,y,300,120,name,fc=LIGHT,fs=FS,bold=True)
    conn(ax,[(134,980),(180,980)])
    def tr(pts,text,tx,ty,dashed=False):
        conn(ax,pts,ls=(0,(7,5)) if dashed else "-")
        label(ax,tx,ty,text,fs=SMALL)
    tr([(480,1010),(570,1010)],"validate\n[problems = ∅]",525,1085)
    tr([(870,980),(980,980)],"start",925,1020)
    tr([(1130,920),(1130,660)],"pause",1205,790)
    tr([(1060,660),(1060,920)],"resume",975,790)
    tr([(1280,980),(1410,980)],"complete\n[evacuated or max_ticks]",1345,1085)
    tr([(1280,600),(1410,600),(1410,920)],"complete",1425,760)
    tr([(1560,920),(1560,660)],"archive",1645,790)
    tr([(330,920),(330,500),(1560,500),(1560,540)],"archive (discard draft)",760,545,dashed=True)
    tr([(720,920),(720,720),(1490,720),(1490,660)],"archive",900,760,dashed=True)
    ax.add_patch(Circle((1860,600),32,fc=WHITE,ec=INK,lw=2.4,zorder=4))
    ax.add_patch(Circle((1860,600),18,fc=INK,ec=INK,zorder=5))
    conn(ax,[(1710,600),(1828,600)])
    label(ax,330,820,"invalid transition\n→ InvalidStateTransition (HTTP 409)",fs=TINY,italic=True,color=ROSE_EC)
    rect(ax,90,90,1820,300,fc=GREY,ec=GREY_EC,lw=1.8,z=0)
    label(ax,1000,345,"Inset — zone alert level per tick (derived from hazard intensity, not stored state)",
          fs=SMALL,bold=True,bg=False)
    lv=[(300,"info",GREEN,GREEN_EC),(720,"watch",AMBER,AMBER_EC),
        (1140,"warning",AMBER,AMBER_EC),(1560,"emergency",ROSE,ROSE_EC)]
    for x,name,fc,ec in lv: box(ax,x,220,320,110,name,fc=fc,ec=ec,fs=FS,bold=True)
    for (x1,_,_,_),(x2,_,_,_),g in zip(lv,lv[1:],["[intensity rises]","[≥ 0.50]","[≥ 0.85]"]):
        conn(ax,[(x1+160,220),(x2-160,220)]); label(ax,(x1+x2)/2,294,g,fs=TINY)
    label(ax,1000,130,"alerts issued at warning (≥ 0.50) and emergency (≥ 0.85); level falls again as intensity decays",
          fs=SMALL,italic=True,bg=False)
    save(fig,"state-scenario.png")

def component():
    fig,ax=canvas("Component / Architecture Schema — MVC + Layered Monolith",2300,1800,
                  "Dependencies point downwards only  •  external third-party systems on the right")
    layers=[(1460,1690,"Presentation — View + Controller (MVC)",LIGHT),
            (1240,1440,"Facade + Security",GREEN),
            (960,1220,"Application services",LIGHT),
            (620,940,"Simulation core + domain (Model)",AMBER),
            (220,600,"Infrastructure",GREY)]
    for y1,y2,name,fc in layers:
        rect(ax,40,y1,1760,y2-y1,fc=fc,ec=NAVY,lw=1.8,z=0)
        label(ax,70,y2-32,name,fs=SMALL,bold=True,bg=False,color=NAVY,ha="left")
    def comp(cx,cy,w,text,fc=WHITE,h=125):
        box(ax,cx,cy,w,h,text,fc=fc,fs=SMALL)
    comp(360,1565,560,"Leaflet Map View\nOSM tiles · GeoJSON layers")
    comp(960,1565,560,"REST Controller\napi.py · auth + RBAC")
    comp(1500,1565,420,"CLI Controller\ncli.py")
    comp(620,1340,820,"«AeolianShieldFacade» services.py\nsingle entry point",fc=GREEN)
    comp(1430,1340,560,"Auth / RBAC / Encryption\nsecurity.py",fc=GREEN)
    for cx,n in [(280,"ScenarioService"),(620,"AllocationService"),
                 (960,"AlertService"),(1300,"AnalyticsService"),(1640,"PolicyService")]:
        comp(cx,1080,310,n+"\nservices.py")
    comp(420,780,620,"SimulationEngine + PolicyRuntime\nsimulation.py · policy.py")
    comp(1080,780,520,"Strategies + IslandGraph\nstrategies.py · graph.py")
    comp(1560,780,420,"Domain model\ndomain.py")
    comp(420,410,620,"Repositories «interface»\nscenarios · policies · accounts\nmemory · JSON · SQLite",h=150)
    comp(1080,410,520,"Adapters\nGeoJSON · iCalendar · notify",h=150)
    comp(1560,410,420,"Weather Adapter\nweather.py (Open-Meteo)",h=150)
    def dep(x,y1,y2,text=None):
        conn(ax,[(x,y1),(x,y2)])
        if text: label(ax,x+14,(y1+y2)/2,text,fs=TINY,ha="left")
    dep(360,1500,1440,"GeoJSON"); dep(960,1500,1440,"calls"); dep(1500,1500,1440)
    dep(1430,1275,1220,"RBAC")
    for cx in (280,620,960,1300,1640):
        conn(ax,[(620,1275),(620,1180),(cx,1180),(cx,1145)])
    label(ax,640,1210,"delegates",fs=TINY,ha="left")
    dep(620,1015,940,"allocate"); dep(1640,1015,940,"policy doc")
    dep(420,715,600,"persist"); dep(1560,715,600,"serialise")
    conn(ax,[(960,1015),(960,600),(1300,600),(1300,485)])
    label(ax,980,700,"alerts / exports",fs=TINY,ha="left")
    # external systems
    rect(ax,1860,220,400,1470,fc=AMBER,ec=AMBER_EC,lw=2.0,z=0)
    label(ax,2060,1645,"External\nthird-party",fs=SMALL,bold=True,bg=False,color=AMBER_EC)
    box(ax,2060,1470,340,150,"OpenStreetMap\ntile service",fc=WHITE,ec=AMBER_EC,fs=SMALL)
    box(ax,2060,1240,340,150,"Leaflet.js\nCDN library",fc=WHITE,ec=AMBER_EC,fs=SMALL)
    box(ax,2060,1010,340,150,"Open-Meteo\nweather API",fc=WHITE,ec=AMBER_EC,fs=SMALL)
    box(ax,2060,780,340,150,"cryptography\nFernet library",fc=WHITE,ec=AMBER_EC,fs=SMALL)
    conn(ax,[(640,1565),(1890,1565),(1890,1470)],ls=(0,(7,5)))
    label(ax,1200,1625,"tiles (fallback: SVG)",fs=TINY)
    conn(ax,[(1770,410),(1890,410),(1890,1010)],ls=(0,(7,5)))
    label(ax,1830,700,"HTTPS JSON\n(fallback: synthetic)",fs=TINY)
    conn(ax,[(1710,1340),(1890,1340),(1890,780)],ls=(0,(7,5)))
    label(ax,1830,1050,"encrypt\nfields",fs=TINY)
    box(ax,920,110,1700,110,"Cross-cutting: EventBus «Observer» · AppConfig «Singleton» · Factories «Factory»\ntyped errors — may be used by any layer",
        fc=ROSE,ec=ROSE_EC,fs=SMALL)
    save(fig,"component.png")

def deployment():
    fig,ax=canvas("Deployment Diagram",2200,1500,
                  "One container in production; external services have offline fallbacks; CI tests + builds")
    def node(cx,cy,w,h,title,body,fc=LIGHT):
        rect(ax,cx-w/2+18,cy-h/2+18,w,h,fc=fc,ec=NAVY,lw=2.2,z=2)
        rect(ax,cx-w/2,cy-h/2,w,h,fc=WHITE,ec=NAVY,lw=2.2,z=3)
        label(ax,cx,cy+h/2-42,title,fs=FS,bold=True,bg=False,color=NAVY)
        label(ax,cx,cy-30,body,fs=SMALL,bg=False)
    node(340,1120,560,320,"«device» Browser","Leaflet map + policy editor\nlogin · run · compare\n(Planner / Citizen)")
    node(340,620,560,320,"«device» Workstation","CLI artefact (local package)\ndemo · policy · weather\nexport · benchmarks")
    node(1120,870,680,560,"«container» Docker app","python:3.12-slim, non-root\nrequirements: cryptography\naeolian_shield :8000\nhealth: GET /api/health\nsecrets via env vars")
    node(1830,620,560,320,"«volume» Data","aeolian_shield.db (SQLite)\nscenarios · policies\naccounts (encrypted fields)",fc=AMBER)
    node(1830,1120,560,320,"«node» CI runner","GitHub Actions\ninstall deps · compile gate\n222 tests · demo smoke\nDocker image build",fc=GREEN)
    node(1120,330,680,240,"«external» Third-party services","OpenStreetMap tiles · Leaflet CDN\nOpen-Meteo weather API\n(all with offline fallbacks)",fc=AMBER)
    conn(ax,[(620,1120),(780,980)]); label(ax,665,1120,"HTTPS :8000\nBearer token",fs=TINY)
    conn(ax,[(620,620),(780,760)]); label(ax,665,585,"local process\n(same facade)",fs=TINY)
    conn(ax,[(1460,760),(1550,680)]); label(ax,1505,770,"file I/O\nSQLite",fs=TINY)
    conn(ax,[(1550,1120),(1460,1020)],ls=(0,(7,5))); label(ax,1505,1145,"builds\nimage",fs=TINY)
    conn(ax,[(1000,590),(1000,450)]); label(ax,1015,520,"HTTPS JSON\n(timeout + cache)",fs=TINY,ha="left")
    conn(ax,[(120,960),(60,960),(60,330),(780,330)],ls=(0,(7,5)))
    label(ax,95,640,"tiles / CDN",fs=TINY,rotation=90)
    box(ax,1120,120,1600,110,"docker compose up → app on :8000, data volume mounted\nAEOLIAN_SECRET_KEY / AEOLIAN_ENCRYPTION_KEY from environment",
        fc=GREY,ec=GREY_EC,fs=SMALL)
    save(fig,"deployment.png")

def _entity(ax,cx,top,w,name,rows,fc=LIGHT):
    rh=34; hh=52; h=hh+rh*len(rows)+14
    rect(ax,cx-w/2,top-h,w,h,fc=WHITE,ec=NAVY,lw=2.2,z=3)
    rect(ax,cx-w/2,top-hh,w,hh,fc=fc,ec=NAVY,lw=2.2,z=4)
    label(ax,cx,top-hh/2,name,fs=FS,bold=True,bg=False,color=NAVY)
    for i,r in enumerate(rows):
        label(ax,cx-w/2+16,top-hh-24-i*rh,r,fs=SMALL,ha="left",bg=False)
    return top-h

def data_schema():
    fig,ax=canvas("Data Schema — Persisted Entities (ER-style)",2300,2050,
                  "PK = primary key  •  FK = foreign key  •  1 / 0..* = cardinality at each end")
    scen=_entity(ax,1150,1900,600,"SCENARIO",
        ["PK  id: str","    name: str","    state: ScenarioState",
         "FK  island_id → ISLAND","FK  policy_id → POLICY (nullable)",
         "    policy_source: str (snapshot)","    closed_route_ids: set[str]",
         "    routing / allocation: str","    max_ticks, seed, version: int"])
    isl=_entity(ax,360,1900,540,"ISLAND",
        ["PK  id: str","    name: str","    synthetic: bool = True"])
    haz=_entity(ax,1940,1900,560,"HAZARD (embedded)",
        ["    kind: str (subclass)","    sector_zone_ids: set[str]",
         "    start_tick, peak_tick: int","    max_intensity: float"])
    zone=_entity(ax,360,1420,540,"ZONE",
        ["PK  id: str","FK  island_id → ISLAND","    name, kind: str",
         "    x, y: float","    population: int","    vulnerable_population: int"])
    route=_entity(ax,1150,1420,600,"ROUTE",
        ["PK  id: str","FK  source_id → ZONE","FK  dest_id → ZONE",
         "    distance_km: float","    capacity_per_tick: int",
         "    mode: TransportMode","    closed: bool"])
    shel=_entity(ax,1940,1420,560,"SHELTER",
        ["PK  id: str","FK  zone_id → ZONE","    capacity, supplies: int",
         "    accessible, open: bool"])
    port=_entity(ax,1940,1080,560,"PORT",
        ["PK  id: str","FK  zone_id → ZONE",
         "    ferry_capacity_per_tick: int","    open: bool"])
    grp=_entity(ax,360,980,540,"POPULATION_GROUP",
        ["PK  id: str","FK  zone_id → ZONE","    size: int",
         "    vulnerable_count: int","    needs_accessible: bool"])
    pol=_entity(ax,360,640,540,"POLICY",
        ["PK  id: str","    name: str","    source: str (DSL)",
         "    version: int","    history: list (prior sources)"])
    usr=_entity(ax,360,300,540,"USER_ACCOUNT",
        ["PK  id: str","    username: str (unique)","    role: str (RBAC)",
         "    password_hash: str (PBKDF2,","      Fernet-encrypted at rest)",
         "    active: bool · version: int"])
    res=_entity(ax,1150,980,600,"RESULT",
        ["PK  scenario_id → SCENARIO","    metrics: dict (JSON)",
         "    allocation: dict (JSON)","    policy_firings: list",
         "    weather: dict | null","    synthetic: bool = True"])
    tick=_entity(ax,1940,760,560,"TICK_SNAPSHOT",
        ["FK  result → RESULT (list)","    tick: int",
         "    evacuated / sheltered: int","    ferried / waiting: int",
         "    shelter_loads: dict","    route_congestion: dict"])
    alert=_entity(ax,1150,560,600,"ALERT",
        ["PK  id: str","FK  scenario_id → SCENARIO","FK  zone_id → ZONE (nullable)",
         "    level: AlertLevel","    message: str · tick: int"])
    def rel(pts,a,b,la,lb):
        conn(ax,pts,head="none"); label(ax,*la,a,fs=TINY); label(ax,*lb,b,fs=TINY)
    rel([(630,1810),(850,1810)],"1","1",(680,1845),(800,1845))
    rel([(1450,1810),(1660,1810)],"1","1",(1500,1845),(1610,1845))
    rel([(360,isl),(360,1420)],"1","1..*",(320,1620),(320,1470))
    rel([(630,1290),(850,1290)],"1","0..*",(680,1325),(800,1325))
    # SHELTER/PORT zone FKs shown in entity rows (no misleading ROUTE line)
    rel([(360,zone),(360,980)],"1","0..*",(320,1090),(320,1025))
    rel([(850,1650),(760,1650),(760,850),(850,850)],"1","0..1",(715,1580),(715,920))
    rel([(1450,850),(1600,850),(1600,620),(1660,620)],"1","0..*",(1500,885),(1610,660))
    rel([(1050,res),(1050,560)],"1","0..*",(1010,690),(1010,600))
    rel([(630,520),(760,520),(760,1700),(850,1700)],"0..*","1",(675,560),(800,1740))
    box(ax,1520,190,1420,170,
        "Physical: SQLite scenarios(id PK, name, data) + documents(collection, id, data);\n"
        "data = JSON nesting ISLAND → ZONE/ROUTE/SHELTER/PORT/GROUP + HAZARD.\n"
        "Schema v2, tested v1→v2 migration; same documents in JSON / in-memory repos.",
        fc=AMBER,ec=AMBER_EC,fs=SMALL)
    save(fig,"data-schema.png")

def island_network():
    fig,ax=canvas("Island Network Schema — Isola Finta (synthetic)",2000,1500,
                  "Schematic map from seed.py  •  numbers on routes = capacity per tick  •  not to scale")
    blob=[(300,1150),(620,1320),(1050,1300),(1420,1080),(1500,720),(1330,330),
          (950,180),(520,220),(280,560)]
    ax.add_patch(Polygon(blob,closed=True,fc="#e8f3e2",ec=GREEN_EC,lw=3,zorder=1))
    ax.add_patch(Polygon([(620,1320),(1050,1300),(1230,980),(760,900),(560,1080)],
                 closed=True,fc=ROSE,ec=ROSE_EC,lw=2,alpha=0.55,zorder=2))
    label(ax,800,1130,"baseline hazard sector\n(summit · north · east)",fs=SMALL,color=ROSE_EC)
    Z={"summit":(50,14,"Summit Crater",0),"north-coast":(30,30,"North Coast",800),
       "east-village":(73,36,"East Village",1200),"west-village":(22,52,"West Village",900),
       "central-town":(50,54,"Central Town",2000),"south-town":(46,78,"South Town",1500),
       "port-zone":(63,88,"Main Port",300),"shelter-hill":(36,68,"Shelter Hill",0),
       "east-fields":(80,62,"East Fields",0),"north-jetty":(18,24,"North Jetty",0)}
    def P(z): x,y,_,_=Z[z]; return (250+x*12.5, 1330-y*11.5)
    R=[("summit","north-coast",120),("summit","east-village",120),
       ("north-coast","central-town",350),("north-coast","west-village",250),
       ("north-coast","north-jetty",200),("east-village","central-town",350),
       ("east-village","east-fields",300),("west-village","central-town",350),
       ("west-village","shelter-hill",300),("central-town","shelter-hill",450),
       ("central-town","south-town",450),("central-town","east-fields",300),
       ("shelter-hill","south-town",400),("south-town","port-zone",500),
       ("east-fields","port-zone",300),("east-fields","south-town",250)]
    for a,b,cap in R:
        x1,y1=P(a); x2,y2=P(b)
        ax.plot([x1,x2],[y1,y2],color="#7a8a99",lw=1.5+cap/160,zorder=3,solid_capstyle="round")
        label(ax,(x1+x2)/2,(y1+y2)/2,str(cap),fs=TINY)
    for z,(x,y,name,pop) in Z.items():
        px,py=P(z)
        ax.add_patch(Circle((px,py),17,fc=NAVY,ec=WHITE,lw=2,zorder=5))
        txt=name+(f"\npop. {pop:,}" if pop else "")
        off={"summit":(0,70),"north-jetty":(-110,-10),"north-coast":(10,78),
             "east-village":(0,78),"west-village":(-20,78),"central-town":(0,78),
             "shelter-hill":(-40,70),"east-fields":(0,70),"south-town":(-30,82),
             "port-zone":(0,-78)}[z]
        label(ax,px+off[0],py+off[1],txt,fs=SMALL,bold=True)
    for z,cap,closed,dx,dy,ha in [("shelter-hill","shelter 1,800",False,-60,-95,"right"),
                         ("east-fields","shelter 1,500",False,0,-85,"left"),
                         ("south-town","shelter 1,200",False,-70,-95,"right"),
                         ("west-village","1,000 (closed)",True,0,-95,"right")]:
        px,py=P(z)
        rect(ax,px+dx-13,py+dy-13,26,26,fc=ROSE if closed else GREEN,ec=ROSE_EC if closed else GREEN_EC,lw=2,z=6)
        label(ax,px+dx+(22 if ha=="left" else -22),py+dy,cap,fs=TINY,ha=ha)
    for z,cap in [("port-zone","ferry 150/tick"),("north-jetty","boats 50/tick")]:
        px,py=P(z)
        ax.add_patch(Circle((px-45,py+45),20,fc="#bcd6f2",ec=NAVY,lw=2.2,zorder=6))
        label(ax,px-45,py+45,"⚓",fs=SMALL,bg=False)
        label(ax,px-45,py+92,cap,fs=TINY)
    conn(ax,[(1880,1120),(1880,1240)]); label(ax,1880,1270,"N",fs=FS,bold=True)
    rect(ax,1560,180,400,900,fc=WHITE,ec=NAVY,lw=2.2,z=3)
    label(ax,1760,1020,"Legend",fs=FS,bold=True,bg=False,color=NAVY)
    items=[("●  zone (population)","#123f63"),("—  route, capacity/tick","#7a8a99"),
           ("■  shelter, capacity",GREEN_EC),("■  shelter (closed)",ROSE_EC),
           ("⚓  port, ferry cap./tick",NAVY),("▓  hazard sector",ROSE_EC)]
    for i,(t,c) in enumerate(items):
        label(ax,1600,940-i*80,t,fs=TINY,ha="left",bg=False,color=c)
    label(ax,1760,430,"10 zones · 16 routes\n4 shelters · 2 ports\npopulation 6,700\nvulnerable 1,340",fs=SMALL,bg=False)
    label(ax,1760,260,"SYNTHETIC DATA\ntraining simulator\nonly",fs=TINY,bold=True,bg=False,color=ROSE_EC)
    save(fig,"island-network.png")

def tick_flow():
    fig,ax=canvas("Simulation Tick Algorithm — One Tick of the Engine",2000,1450,
                  "simulation.py SimulationEngine._run_locked  •  deterministic: seeded shuffle breaks ties")
    def step(cx,cy,w,text,fc=WHITE,bold=False):
        box(ax,cx,cy,w,120,text,fc=fc,fs=SMALL,bold=bold)
    step(300,1200,460,"START tick t\nwaiting / in-transit chunks",fc=LIGHT,bold=True)
    step(820,1200,460,"1 · Hazard intensity\nper zone (ramp to peak)")
    _decision(ax,1330,1200,420,170,"intensity\n≥ 0.50 / 0.85?")
    step(1760,1200,400,"Issue alerts\nwarning / emergency",fc=ROSE)
    conn(ax,[(530,1200),(590,1200)]); conn(ax,[(1050,1200),(1120,1200)])
    conn(ax,[(1540,1200),(1560,1200)]); label(ax,1500,1248,"[yes]",fs=TINY)
    conn(ax,[(1330,1115),(1330,1010),(820,1010)])
    label(ax,1080,1045,"[no] or after alerting",fs=TINY)
    step(820,930,460,"2 · Advance chunks\narrivals: shelter / port queue")
    step(300,930,460,"3 · Ferry boarding\n≤ port throughput per tick")
    conn(ax,[(590,930),(530,930)])
    _decision(ax,300,680,460,180,"all evacuated\nor t = max_ticks?")
    conn(ax,[(300,870),(300,770)])
    step(820,680,460,"4 · Rebuild graph weights\nhazard × congestion\n× strategy")
    conn(ax,[(530,680),(590,680)]); label(ax,560,720,"[no]",fs=TINY)
    step(1340,680,460,"5 · Dijkstra (path cache\nper tick, seeded order)")
    conn(ax,[(1050,680),(1110,680)])
    step(1760,430,400,"6 · Move chunk\nmin(chunk, route cap,\ndeparture cap 2,000)")
    conn(ax,[(1570,680),(1760,680),(1760,490)])
    step(1320,430,420,"7 · Congestion update\n(route load ratios)")
    conn(ax,[(1560,430),(1530,430)])
    step(820,430,460,"8 · Snapshot tick\n(evacuated, sheltered, …)")
    conn(ax,[(1110,430),(1050,430)])
    step(300,430,460,"t ← t + 1\nloop to START",fc=LIGHT,bold=True)
    conn(ax,[(590,430),(530,430)])
    conn(ax,[(70,430),(35,430),(35,1200),(70,1200)])
    step(820,180,700,"END — SimulationResult\nmetrics + timeline + alerts + allocation",fc=GREEN,bold=True)
    conn(ax,[(300,590),(300,520),(560,520),(560,180),(470,180)]); label(ax,600,320,"[yes]",fs=SMALL)
    label(ax,1500,180,"travel time grows with hazard factor;\nblocked routes (intensity ≥ threshold)\nare removed from the graph",
          fs=SMALL,italic=True)
    save(fig,"tick-algorithm.png")


def policy_dsl():
    fig,ax=canvas("Evacuation Policy DSL — Grammar, Pipeline & Lifecycle",2300,1650,
                  "Custom rule-policy language: no eval, validated before storage, interpreted every tick")
    # grammar box
    rect(ax,60,560,980,940,fc=LIGHT2,ec=NAVY,lw=2.4,z=1)
    label(ax,550,1440,"Grammar (EBNF, abbreviated)",fs=FS,bold=True,bg=False,color=NAVY)
    grammar=("policy    := \"POLICY\" IDENT statement*\n"
             "rule      := \"WHEN\" condition \"THEN\" action\n"
             "directive := \"PRIORITISE\" \"vulnerable\" \"FIRST\"\n"
             "           | \"ALLOCATE\" \"BY\" strategy\n"
             "             [\"WHERE\" \"accessible\" \"=\" BOOL]\n"
             "           | \"ROUTE\" \"BY\" strategy\n"
             "             [\"WITH\" weight+]\n"
             "condition := or_expr\n"
             "or_expr   := and_expr (\"OR\" and_expr)*\n"
             "and_expr  := not_expr (\"AND\" not_expr)*\n"
             "not_expr  := \"NOT\" not_expr | \"(\" condition \")\"\n"
             "           | operand OP NUMBER\n"
             "operand   := tick | hazard.<kind> | unassigned\n"
             "           | waiting | evacuated | sheltered\n"
             "           | ferried | vulnerable_coverage\n"
             "           | congestion.<route-id>\n"
             "           | shelter_load.<shelter-id>\n"
             "action    := (\"CLOSE\"|\"OPEN\") (\"route\"|\"shelter\") IDENT\n"
             "           | \"ADD\" \"FERRY\" INTEGER\n"
             "           | \"ALERT\" LEVEL [STRING]")
    ax.text(95,1380,grammar,ha="left",va="top",fontsize=TINY,
            family="monospace",color=INK,zorder=4,linespacing=1.45)
    # pipeline
    steps=[(1420,"Lexer","tokens with\nline / column"),
           (1700,"Parser","rec. descent\n→ AST (no eval)"),
           (1980,"Semantic\nvalidation","ids · strategies\nranges vs island")]
    for cx,title,body in steps:
        box(ax,cx,1330,250,210,title+"\n"+body,fc=WHITE,fs=SMALL,bold=False)
    conn(ax,[(1545,1330),(1575,1330)]); conn(ax,[(1825,1330),(1855,1330)])
    conn(ax,[(1040,1330),(1295,1330)])
    label(ax,1170,1375,"source",fs=TINY)
    box(ax,1700,1030,760,190,"PolicyRuntime interpreter\nedge-triggered rule evaluation\nevery simulation tick",fc=GREEN,ec=GREEN_EC,fs=SMALL)
    conn(ax,[(1980,1225),(1980,1125),(1900,1125)])
    box(ax,1420,760,520,210,"Engine actions\nclose/open route · shelter\nadd ferry · alert\nre-allocate waiting chunks",fc=AMBER,ec=AMBER_EC,fs=SMALL)
    box(ax,1980,760,520,210,"Directives applied\nrouting / allocation strategy\nhazard & congestion weights\naccessible-only · vulnerable-first",fc=AMBER,ec=AMBER_EC,fs=SMALL)
    conn(ax,[(1550,935),(1450,865)]); conn(ax,[(1850,935),(1950,865)])
    box(ax,1700,540,760,150,"Firings logged in timeline + result\ntick · condition · actions (deterministic)",fc=WHITE,fs=SMALL)
    conn(ax,[(1420,655),(1550,585)]); conn(ax,[(1980,655),(1850,585)])
    # lifecycle strip
    rect(ax,60,120,2180,380,fc=GREY,ec=GREY_EC,lw=2.0,z=0)
    label(ax,650,455,"Policy lifecycle (CRUD + versioning)",fs=FS,bold=True,bg=False,color=NAVY)
    life=[(300,"Write in\neditor / CLI"),(650,"Validate\nline/col feedback"),
          (1000,"Save (v1)\nvalidated only"),(1350,"Attach to\nscenario"),
          (1700,"Run: interpret\nper tick"),(2030,"Update → v2\n(history kept)")]
    for cx,text in life:
        box(ax,cx,300,300,170,text,fc=WHITE,fs=SMALL)
    for (x1,_),(x2,_) in zip(life,life[1:]):
        conn(ax,[(x1+150,300),(x2-150,300)])
    label(ax,1150,165,"Demo policy ash_response: 5 firings, west hall opened at tick 3, evacuation 15 → 11 ticks",
          fs=SMALL,italic=True,color=ROSE_EC)
    save(fig,"policy-dsl.png")

if __name__=="__main__":
    use_case(); class_domain(); class_services(); sequence(); activity()
    state(); component(); deployment(); data_schema(); island_network(); tick_flow(); policy_dsl(); ui_navigation()

# ------------------------------------------------- UI navigation (Fig. 13)
def ui_navigation():
    fig, ax = canvas(
        "UI Navigation & Page-Flow Schema — Multi-Page Product Interface",
        2400, 1560,
        "Hash routing (deep-linkable, back button works)  \u2022  every button wired to the JSON API  \u2022  role-aware UI, server RBAC enforces")
    rect(ax, 50, 330, 2300, 1080, fc=LIGHT2, ec=NAVY, lw=2.4, z=1)
    label(ax, 1200, 1362, "Application shell \u2014 sidebar navigation + topbar (role badge, weather chip, synthetic-data badge) + footer disclaimer",
          fs=SMALL, bold=True, color=NAVY)
    box(ax, 290, 1100, 400, 320,
        "LOGIN\n#/login\n\nsplit-screen brand panel\ndemo account chips\nshow / hide password\nerror handling",
        fc=AMBER, ec=AMBER_EC, fs=TINY)
    box(ax, 880, 1100, 500, 320,
        "COMMAND DASHBOARD\n#/dashboard\n\nKPI cards \u00b7 weather card\nmini-map preview\nrecent scenarios / alerts\nquick actions (all wired)",
        fc=GREEN, ec=GREEN_EC, fs=TINY, bold=True)
    conn(ax, [(490, 1140), (630, 1140)])
    label(ax, 560, 1185, "login (token)", fs=TINY)
    conn(ax, [(630, 1050), (490, 1050)], ls=(0, (6, 4)))
    label(ax, 560, 1005, "logout / 401", fs=TINY)
    pages = [
        (1500, 1190, "LIVE MAP  #/map\nLeaflet/OSM, layer toggles\nscenario recolour\noffline SVG fallback", WHITE, NAVY),
        (2030, 1190, "SCENARIOS  #/scenarios\nsearch / filter / sort\nfull CRUD, validate, clone\nattach policy", WHITE, NAVY),
        (1500, 900, "SIMULATION  #/simulation/:id\nanimated tick replay + scrub\ncharts, shelter bars\nexports JSON / CSV / iCal", WHITE, NAVY),
        (2030, 900, "COMPARE  #/compare\ntwo scenarios or what-if\ndelta table + bars\nswap sides", WHITE, NAVY),
        (420, 640, "POLICY STUDIO  #/policies\nDSL editor + highlighting\nvalidate, version history\nattach, run with policy", WHITE, NAVY),
        (1040, 640, "ALERTS  #/alerts\nfilter level / scenario\nissue alert (role-gated)\nacknowledge (local state)", WHITE, NAVY),
        (1660, 640, "ADMIN / USERS  #/admin\nadmin only; locked page\nfor other roles\nuser CRUD, role badges", ROSE, ROSE_EC),
        (420, 450, "SETTINGS  #/settings\naccount, permissions matrix\nsystem health, version\nsynthetic disclaimer", WHITE, NAVY),
    ]
    for cx, cy, text, fc, ec in pages:
        box(ax, cx, cy, 480, 200, text, fc=fc, ec=ec, fs=TINY)
    conn(ax, [(1130, 1190), (1260, 1190)])
    conn(ax, [(1130, 1060), (1190, 1060), (1190, 900), (1260, 900)])
    label(ax, 1190, 990, "run baseline", fs=TINY)
    conn(ax, [(880, 940), (880, 780), (650, 780), (650, 745)])
    label(ax, 770, 820, "open Policy Studio", fs=TINY)
    conn(ax, [(2030, 1090), (2030, 1030), (1620, 1030), (1620, 1005)])
    label(ax, 1830, 1065, "run / results", fs=TINY)
    conn(ax, [(660, 600), (880, 600), (880, 820), (1260, 820)])
    label(ax, 770, 560, "run with policy", fs=TINY)
    box(ax, 1450, 450, 1150, 170,
        "Role-aware UI: citizen = read-only \u00b7 shelter_manager = view/export\n"
        "operator/planner = run & manage \u00b7 admin = all + users\n"
        "forbidden actions hidden/disabled with reason; server returns 401/403",
        fc=AMBER, ec=AMBER_EC, fs=TINY)
    rect(ax, 50, 50, 2300, 200, fc=LIGHT, ec=NAVY, lw=2.4, z=1)
    label(ax, 1200, 208, "JSON API (Bearer token, RBAC per endpoint) \u2014 Controller", fs=SMALL, bold=True, color=NAVY)
    label(ax, 1200, 140,
          "/api/dashboard \u00b7 /api/scenarios CRUD+run+export \u00b7 /api/policies CRUD+validate \u00b7 /api/compare \u00b7 /api/alerts\n"
          "/api/island/geojson?scenario_id= \u00b7 /api/weather (Open-Meteo) \u00b7 /api/users (admin) \u00b7 /api/health/detail",
          fs=SMALL)
    for x in (290, 880, 1500, 2030):
        conn(ax, [(x, 330), (x, 255)], ls=(0, (6, 4)))
    label(ax, 1200, 292, "fetch (JSON) \u2014 loading skeletons, toasts and confirm modals on every page", fs=TINY, italic=True)
    save(fig, "ui-navigation.png")
