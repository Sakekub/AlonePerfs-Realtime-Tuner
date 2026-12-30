"""User-facing Honda channels. Display units and scaling do not define a CAN decoder."""

# A signal is selectable once regardless of how many ECU addresses supply it.
# Native request IDs and archived fields remain available in diagnostic views.
GROUPS={
    "Tuning":("rpm","map","tps","app_d","lambda","afr","injector_pw","ign","ect","iat","battery_v","loop"),
    "Fuel":("lambda","lambda_target","afr","injector_pw","injector_duty","injector_duty_est",
            "fuel_pressure","stft","ltft","loop","cmd_equiv"),
    "Ignition":("ign","knock","knock_count","knock_control","vtc_actual","vtc_target",
                "vtc_duty","vtec_active","vtec_solenoid","vtec_pressure"),
    "Air & temp":("rpm","map","map_voltage","maf","maf_voltage","tps","app_d","load","baro","iat","ect","battery_v"),
    "Gearbox":("speed","gear","trans_input","trans_output","lockup","atf_temp"),
}
TUNING_KEYS=tuple(dict.fromkeys(k for group in GROUPS.values() for k in group))

SEARCH_NAMES={
    "app_d":"accelerator pedal position APP","map":"manifold pressure","tps":"throttle position",
    "injector_pw":"injector pulse width TOUT","injector_duty":"injector duty cycle",
    "map_voltage":"MAP sensor voltage PB","maf_voltage":"MAF sensor voltage AFM",
    "vtc_actual":"VTC actual angle","vtc_target":"VTC target angle",
    "lambda_target":"target lambda CMDEQRAT","knock":"knock retard KNRTD",
    "trans_input":"AT CVT input shaft speed","trans_output":"AT CVT output shaft speed",
    "lockup":"lockup lock up status","lambda":"wideband oxygen","vtec_solenoid":"VTS command",
}

# label, unit, precision, display limits, default log colour
EXTRA={
    "lambda":("Lambda","λ",3,0,2,"#b6ec85"),
    "afr":("AFR","AFR",2,0,30,"#d9a7f2"),
    "lambda_target":("Lambda Target","λ",3,0,2,"#96af63"),
    "injector_pw":("Injector PW · TOUT","ms",3,0,30,"#e5ab70"),
    "injector_duty":("Injector Duty","%",1,0,100,"#a7de76"),
    "injector_duty_est":("Injector Duty · est.","%",1,0,100,"#a7de76"),
    "knock":("Knock Retard","°",1,0,30,"#ef9a8a"),
    "knock_count":("Knock Count","count",0,0,100,"#f6b14e"),
    "knock_control":("Knock control","index",3,0,2,"#ffc268"),
    "map_voltage":("MAP Voltage","V",3,0,5,"#51d5e9"),
    "maf_voltage":("MAF Voltage","V",3,0,5,"#bb67ff"),
    "vtc_actual":("VTC Actual","°",1,-60,60,"#70c9f2"),
    "vtc_target":("VTC Target","°",1,-60,60,"#bdb6ff"),
    "vtc_duty":("VTC Duty","%",1,0,100,"#f19a6b"),
    "vtec_active":("VTEC Active","0/1",0,0,1,"#61dfbc"),
    "vtec_solenoid":("VTEC Solenoid","0/1",0,0,1,"#61dfbc"),
    "vtec_pressure":("VTEC Pressure Switch","0/1",0,0,1,"#4bd2a1"),
    "gear":("Gear Position","gear",0,-1,12,"#ffc178"),
    "trans_input":("AT/CVT Input Speed","rpm",0,0,10000,"#6dd9ed"),
    "trans_output":("AT/CVT Output Speed","rpm",0,0,10000,"#ae9aef"),
    "lockup":("Lock-up Status","0/1",0,0,1,"#77df9f"),
    "atf_temp":("ATF Temperature","°C",0,-40,215,"#f8a970"),
}
# Only equivalent sources share a channel. A VTEC command is not feedback,
# knock control is not retard and OBD commanded ratio is not Honda's target.
ENGINE=("da10","fd_da11","da0e")
SOURCES={"lambda":("o2_eq_i_1","o2_eq_v_1"),"atf_temp":("h_at_da1d_atf",)}
for key,suffix in (("afr","afr"),("knock_control","knock_control"),("vtc_duty","vtc_duty"),
                   ("vtec_solenoid","vtec"),("vtec_pressure","vtec_pressure")):
    SOURCES[key]=tuple("h_"+p+"_"+suffix for p in ENGINE)
PRIMARY={k:base for base,keys in SOURCES.items() for k in keys}
def channel_key(columns,key):
    if key in columns:return key
    found=[k for k in SOURCES.get(key,()) if k in columns]
    return found[0] if len(found)==1 else None

def display_sample(data):
    out=dict(data)
    # Keep the raw PID and recorded samples intact. Missing RPM is unknown.
    if data.get("loop")=="0x00" and data.get("rpm")==0:out["loop"]="OFF"
    for dst in SOURCES:
        if dst not in data:
            src=channel_key(data,dst)
            if src:out[dst]=data[src]
    if "injector_pw" in data and "injector_duty" not in data and "injector_duty_est" not in data:
        est=duty_estimate(data.get("rpm"),data.get("injector_pw"))
        if est is not None:out["injector_duty_est"]=est
    return out

def duty_estimate(rpm,pw):
    """Four-stroke, single injection per two crank revolutions. Never a measured channel."""
    if rpm is None or pw is None or not (0<rpm<=30000 and 0<=pw<=200):return None
    return rpm*pw/1200

def source_hint(k):
    if k=="lambda":return "OBD2"
    if k in SOURCES:return "Honda REF"
    if k=="injector_duty_est":return "1 pulse / 720°"
    if k in EXTRA:return "Log / profile"
    return "OBD2"

# Normalised spellings of named, scaled exports. Raw HDS dumps are not scaled logs.
LOG_NAMES={
    "h2610nerpm":"rpm","h2610mapkpa":"map","h2610igdeg":"ign","h2610toutms":"injector_pw",
    "h2610absth":"tps","h2610ectdegc":"ect","h2610iatdegc":"iat","h2610vspkmh":"speed",
    "h2610vbv":"battery_v","h2610clv":"load","h2610afmv":"maf_voltage","h2610pbv":"map_voltage",
    "h2610gairgs":"maf","h2611lambdaafr":"afr","h2611lambda":"lambda","h2611cmdeqrat":"lambda_target",
    "h2612app":"app_d","h2612ngp":"gear","h2612vts":"vtec_solenoid","h2662knrtddeg":"knock",
    "mapvoltagev":"map_voltage","mapsensorvoltagev":"map_voltage","mapvoltage":"map_voltage",
    "mapsensorvoltage":"map_voltage","mafvoltagev":"maf_voltage","mafsensorvoltagev":"maf_voltage",
    "mafsensorvoltage":"maf_voltage","pbv":"map_voltage","afmv":"maf_voltage",
    "knrtddeg":"knock","knockretarddeg":"knock","knockretard":"knock","knockcount":"knock_count",
    "knockcontrolindex":"knock_control","vtcactualangle":"vtc_actual","vtctargetangle":"vtc_target",
    "vtcactualdeg":"vtc_actual","vtctargetdeg":"vtc_target","vtcactualangledeg":"vtc_actual",
    "vtctargetangledeg":"vtc_target","vtcangle":"vtc_actual","vtecactive":"vtec_active",
    "lockupstatus":"lockup","atcvtinputspeedrpm":"trans_input","atcvtoutputspeedrpm":"trans_output",
    "inputspeedrpm":"trans_input","outputspeedrpm":"trans_output","gearposition":"gear","ngp":"gear",
    "vtcactual":"vtc_actual","vtctarget":"vtc_target","vtecactive01":"vtec_active",
    "lockupstatus01":"lockup","knockcountcount":"knock_count","gearpositiongear":"gear",
    "app":"app_d","acceleratorpedalapp":"app_d","acceleratorpedalposition":"app_d",
    "lambdatarget":"lambda_target","cmdeqrat":"lambda_target","targetlambdacmdeqrat":"lambda_target",
    "injectorpwms":"injector_pw","injectorpulsewidthms":"injector_pw","toutms":"injector_pw",
    "injectorpulsewidthtout":"injector_pw","injectorpulsewidthtoutms":"injector_pw",
    "injectorpwtout":"injector_pw","injectorpwtoutms":"injector_pw","injectorduty":"injector_duty",
    "ecuinjduty":"injector_duty","ecuinjpwms":"injector_pw","ecugear":"gear",
    "eculambdatarget":"lambda_target","ecufuelpresskpa":"fuel_pressure",
    "ecuignitiontiming":"ign","ecubarokpa":"baro","atftemperaturec":"atf_temp",
    "ectc":"ect","iatc":"iat","coolantc":"ect","speedkmh":"speed","voltv":"battery_v",
    "airflowgs":"maf","mafgs":"maf",
}
for prefix in ("at","cvt","atcvt","transmission"):
    for direction in ("input","output"):
        for suffix in ("speed","speedrpm","shaftspeed","shaftspeedrpm"):
            LOG_NAMES[prefix+direction+suffix]="trans_"+direction
