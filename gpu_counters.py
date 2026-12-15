"""Per-process Windows GPU counters. Return None if the driver does not publish them."""
import ctypes as c,re
from ctypes import wintypes as w
pd=c.WinDLL('pdh')
class Value(c.Structure):_fields_=[('status',w.DWORD),('number',c.c_double)]
class Item(c.Structure):_fields_=[('name',w.LPWSTR),('value',Value)]
class Counters:
    def __init__(self):
        self.query=c.c_void_p();self.counters=[]
        pd.PdhOpenQueryW(None,0,c.byref(self.query))
        for path in (r'\GPU Process Memory(*)\Dedicated Usage',r'\GPU Engine(*)\Utilization Percentage'):
            h=c.c_void_p();ok=pd.PdhAddEnglishCounterW(self.query,path,0,c.byref(h));self.counters.append(None if ok else h)
        pd.PdhCollectQueryData(self.query)
    def get(self,pids):
        pd.PdhCollectQueryData(self.query);out=[]
        for i,h in enumerate(self.counters):
            if not h:out.append(None);continue
            size=w.DWORD();n=w.DWORD()
            pd.PdhGetFormattedCounterArrayW(h,0x200,c.byref(size),c.byref(n),None)
            if not size.value:out.append(None);continue
            buf=c.create_string_buffer(size.value)
            if pd.PdhGetFormattedCounterArrayW(h,0x200,c.byref(size),c.byref(n),buf):out.append(None);continue
            vals=[]
            for item in c.cast(buf,c.POINTER(Item))[:n.value]:
                m=re.search(r'pid_(\d+)_',item.name)
                if m and int(m[1]) in pids and item.value.status<=1:vals.append(item.value.number)
            out.append((sum(vals)/1048576 if i==0 else max(vals)) if vals else None)
        return out

