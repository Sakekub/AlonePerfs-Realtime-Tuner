"""Collapse exact native ignition/lambda aliases in the explorer, not the model."""
from dataclasses import replace
from studio_ui import match_map
import kp_import


def phase5(m):
    return bool(getattr(m,"phase5_native",False) or getattr(m,"phase5_review",False))


def visible_in_explorer(m):
    """Hide the legacy Civic FD RNA-Y340 review folder, not its audit records."""
    return not (getattr(m,"phase5_review",False)
                and not getattr(m,"phase5_native",False)
                and getattr(m,"phase5_folder","").strip().casefold()=="civic fd rna-y340")


class Navigation:
    def __init__(self,ws):
        self.ws=ws
        self.indices={}
        self.numbers={}
        self.alias_targets=set()
        self.native={}
        session=getattr(ws,"kp_session",None)
        binding=getattr(ws,"kp_binding",None)
        if not isinstance(session,tuple) or session[0]!=ws.sha or not binding:
            return
        pack=session[2]
        candidates={}
        for n,e in enumerate(pack.maps):
            i=kp_import.matching_map(ws,e)
            if i is None:continue
            m=ws.maps[i]
            if m.offset is None or not m.id.startswith(("ign","lambda")):continue
            candidates.setdefault(i,[]).append(n)
        folders=dict(pack.folders)
        for i,nums in candidates.items():
            m=ws.maps[i]
            valid=[n for n in nums if n in binding.targets]
            if not valid:continue
            # Prefer the real map pack's primary family, not an alias in another folder.
            preferred="ignition main" if m.id.startswith("ign") else "fuel"
            primary=min(valid,key=lambda n:(folders.get(pack.maps[n].group_id,"").casefold()!=preferred,
                                            pack.maps[n].name.casefold()!=m.name.casefold(),n))
            node=f"kp{primary}"
            if getattr(m,"phase5_native",False):
                node=f"m{i}"
            else:
                self.native[i]=primary
            self.indices[i]=node
            for n in nums:
                self.numbers[n]=node
            for n in valid:
                t=binding.targets[n]
                self.indices[t]=node
                if t!=i:self.alias_targets.add(t)

    def node(self,i):
        if i in self.indices:return self.indices[i]
        if 0<=i<len(self.ws.maps):
            m=self.ws.maps[i]
            if hasattr(m,"kp_number"):return f"kp{m.kp_number}"
        return f"m{i}"

    def groups(self,pack,query):
        hits=set()
        for g in pack.groups(query):
            for n in g.indices:
                node=self.numbers.get(n,f"kp{n}")
                if node.startswith("kp"):hits.add(int(node[2:]))
        if query:
            hits.update(n for i,n in self.native.items() if match_map(self.ws.maps[i],query))
        return tuple(replace(g,indices=tuple(n for n in g.indices if n in hits))
                     for g in pack.groups() if any(n in hits for n in g.indices))

    def native_search(self,i,pack,query):
        if not query:return False
        node=f"m{i}"
        return any(self.numbers.get(n)==node for g in pack.groups(query) for n in g.indices)
