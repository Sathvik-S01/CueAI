"""Small synthetic smoke benchmark, not an estimate of field accuracy."""

from .analysis import classify

SAMPLES = [
    ("GTS","Firewall rules applied. Please validate connectivity.","GTS","ACTION REQUESTED","Support"),
    ("Support","Please have Engineering investigate the trace.","Support","ACTION REQUESTED","Engineering"),
    ("Customer","We attached the logs you asked for.","Customer","CUSTOMER RESPONSE","Support"),
    ("Engineering","We are still investigating the crash.","Engineering","WAITING","Engineering"),
    ("GTS","The dependency cleared this afternoon.","GTS","BLOCKER REMOVED","Support"),
    ("Engineering","Our proposed fix is ready to test.","Engineering","RESOLUTION PROPOSED","Support"),
    ("DBA","Which database version is affected?","DBA","QUESTION","Support"),
    ("Incident Management","FYI: bridge notes are available.","GTS","FYI","GTS"),
    ("SAP","No action required; maintenance notice only.","SAP","FYI","SAP"),
    ("Customer","It still fails after the restart.","Customer","CUSTOMER RESPONSE","Support"),
    ("Support","Could you ask DBA to check the replica?","Support","ACTION REQUESTED","DBA"),
    ("DBA","Index rebuild in progress.","DBA","WAITING","DBA"),
    ("Engineering","A workaround is available for testing.","Engineering","RESOLUTION PROPOSED","Support"),
    ("GTS","Do you have the latest bundle?","GTS","QUESTION","Support"),
]


def evaluate():
    labels = owners = 0
    for team,text,current,label,owner in SAMPLES:
        a = classify(text,team,current,"P2",synthetic=True)
        labels += a["classification"]==label
        owners += a["suggested_owner"]==owner
    return {"samples":len(SAMPLES),"classification_correct":labels,"owner_correct":owners}


if __name__=="__main__":
    print(evaluate())
