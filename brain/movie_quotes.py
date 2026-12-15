"""Spoken film quotes, with a short-lived online cache and per-conversation follow-ups."""
from http.client import HTTPException
import html
import json
import random
import re
import time
from functools import lru_cache
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ONLINE = re.compile(r"\b(?:online|internet|web|wikiquote)\b", re.I)
FOLLOW = re.compile(r"(?:(?:please |can you |could you |and |okay |ok |now |then |hey [, ]*)|(?:give|tell|read|find|fetch|get|say|look up|search for) (?:me |us )?)*(?:another(?: one| quote| line)?|one more(?: quote| line)?|a different (?:one|quote|line)|more(?: quotes| lines)?|a new (?:quote|line))(?: please)?", re.I)
TITLE = re.compile(r"\b(?:quote|line|dialogue)s?\s+(?:from|out of)\s+(?:the\s+)?(?:movie|movies|film)\s+(.+)$", re.I)
def key(value):
    return ' '.join(re.findall(r"[a-z0-9]+",value.casefold()))
def intent(question,previous,hackers_request):
    q=re.sub(r"[?!.,]+$","",question.strip()).strip()
    q=re.sub(r"\s+(?:on (?:the )?(?:internet|web|wikiquote)|online|please)$","",q,flags=re.I)
    if hackers_request(q):return 'Hackers', False
    match=TITLE.search(q)
    if match and 0<len(match[1])<=80:return match[1].strip(' "\''),False
    q=re.sub(r"(?i)(?:look|search) (?:online|(?:on )?the (?:web|internet)) for ", "find ", q)
    if previous and FOLLOW.fullmatch(q):return previous,True
    return None,False

def extract(raw):
    lines=[]; keep=False; dialogue=False
    for row in raw.splitlines():
        h=re.fullmatch(r'==\s*([^=]+?)\s*==\s*',row)
        if h:
            heading=h[1].strip().casefold()
            dialogue=heading in ('dialogue','dialog')
            keep=not re.search(r'about|tagline|cast|external|see also|references|links|notes|trailer|quote from|review|sources',heading)
            continue
        if not keep:continue
        if dialogue:
            m=re.match(r"^:+\s*'''[^']{1,100}?:?'''\s*:?\s*(.+)$",row)
            if not m:continue
            line=m[1]
        elif row.startswith('* '):line=row[2:]
        else:continue
        line=re.sub(r'\[\[(?:[^\]|]+\|)?([^\]|]+)\]\]',r'\1',line)
        line=html.unescape(line.replace("'''","").replace("''","")).strip()
        if not 2<=len(line.split())<=20 or any(c in line for c in '<>{}[]|:') or line[-1:] not in '.!?':continue
        lines.append(line)
    return tuple(dict.fromkeys(lines))

@lru_cache(maxsize=32)
def fetch(title,bucket):
    for candidate in (title+' (film)',title):
        url='https://en.wikiquote.org/w/api.php?'+urlencode(dict(action='parse',page=candidate,prop='wikitext',format='json',formatversion=2,redirects=1))
        req=Request(url,headers={'User-Agent':'MaxDesktopCompanion/1.0 (personal quote reader)'})
        with urlopen(req,timeout=5) as res:raw=res.read(1000001)
        if len(raw)>1000000:raise ValueError("oversized page")
        result=json.loads(raw)
        if 'parse' not in result:continue
        page=result['parse'];body=page['wikitext']
        if not re.search(r'\bfilm\b',body.split('\n==')[0],re.I):continue
        lines=extract(body)
        if lines:return lines,page['title']
    return (),None

class Quotes:
    def __init__(self):
        self.title=None; self.last=None; self.used=set()
    def answer(self,question,history,hackers_request,saved,cancelled):
        previous=history[-2] if len(history)>=2 else {}
        same=previous.get('role')=='assistant' and previous.get('content','')==self.last
        title,follow=intent(question,self.title if same else None,hackers_request)
        if not title:
            self.title=self.last=None;self.used.clear();return None
        used=self.used.copy() if same and title==self.title else set()
        explicit=bool(ONLINE.search(question))
        local=saved if title.casefold()=='hackers' else ()
        choices=local
        if explicit or follow or not local or all(key(s) in used for s in local):
            try:online,page=fetch(title[:1].upper()+title[1:],int(time.monotonic()//600))
            except (HTTPException,OSError,ValueError,KeyError):online,page=(),None
            choices=online if explicit else (*online,*local)
            if online and not explicit:
                fresh=[s for s in online if key(s) not in used]
                if fresh:choices=fresh
        available=[s for s in choices if key(s) not in used]
        if cancelled and cancelled.is_set():return None
        if available:
            answer=random.choice(available);used.add(key(answer))
        else:
            answer="I couldn't find another short line on Wikiquote." if used else "I couldn't verify a short line for that film on Wikiquote."
        self.title=title;self.used=used;self.last='[happy] '+answer
        return answer
