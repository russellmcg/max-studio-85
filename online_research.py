"""Short-lived conversational context for explicit public research."""
import json
import re
import time
from email.utils import parsedate_to_datetime

from brain import diagnostics as diag
import live_information as live
import wikipedia_reader as wiki
import web_lookup

MORE = re.compile(r"(?:(?:hey max|okay|ok|please|can you|could you|and)\s+)*(?:tell me more|go on|keep going|what else(?: did you find)?|give me more details|dig deeper|say more|look (?:it|that) up)(?: about (?:it|that|this)| on (?:it|that))?(?: please)?", re.I)
EXPLICIT = re.compile(r"^(?:(?:hey max|please|can you|could you)\s+)*(?:look up|look online for|search (?:the )?(?:web|internet)(?: for)?|search online for|find (?:information|info) (?:online )?(?:on|about)|(?:tell me|read) about)\s+(.+)$",re.I)

NO_MORE = "I couldn't verify another detail about that online."

def clean(text):
    return ' '.join(text.strip(' .,?!').split())

def past_tool(history):
    # Only inspect the immediately preceding exchange, and reuse public tool arguments.
    for msg in reversed(history[:-1]):
        if msg.get('role') == 'user':
            break
        for call in msg.get('tool_calls', []) or []:
            fn = call.get('function', {})
            field = {'search_web':'query', 'read_wikipedia':'topic'}.get(fn.get('name'))
            if field:
                try:
                    value = json.loads(fn['arguments'])[field]
                    if isinstance(value, str):
                        return value
                except (ValueError, KeyError, TypeError):
                    pass
    return ''

class Research:
    def __init__(self):
        self.topic = ''
        self.last = ''
        self.seen = set()
        self.started = 0

    def remember(self, topic, line):
        self.topic = topic
        self.last = line
        self.started = time.monotonic()

    def decide(self, question, history, previous, required):
        q = clean(question)
        follow = bool(MORE.fullmatch(q))
        preceding = history[-2] if len(history) >= 2 else {}
        last = re.sub(r'^\[\w+\]\s*', '', str(preceding.get('content','')))
        same = preceding.get('role') == 'assistant' and last == self.last and time.monotonic()-self.started < 900
        match = EXPLICIT.match(q) or re.match(r'^(?:look|search) (.+?) (?:up online|up on the web|online)$',q,re.I)
        topic = self.topic if follow and same else past_tool(history) if follow else clean(match[1]) if match else ''
        if not (follow and same):
            self.seen.clear()
            self.topic = self.last = ''
        if not topic:
            line, audit = live.decide(question,previous) if required else (None,None)
            if line == live.FAIL and audit and audit.get('route',{}).get('kind') == 'search' and not live.LIVE.search(question) and diag.text(question)==question:
                line = self.detail(question,audit) or line
            if line and audit and audit.get('requests') and line != live.FAIL:
                self.remember(question,line)
                self.seen.add(line.casefold())
            return line,audit
        topic = re.sub(r'\s+(?:online|on the internet)$','',topic,flags=re.I)
        if not topic or len(topic)>240 or diag.text(topic)!=topic:
            return live.FAIL,dict(requests=[],started_at=live.stamp(),answered_at=live.stamp())
        if live.LIVE.search(topic):
            # Reuse validated providers for time-sensitive facts.
            line, audit = live.decide(topic,'')
            line = line or live.FAIL
            if follow and line.casefold() in self.seen:
                for row in (audit or {}).get('requests',[]):
                    if row.get('source') not in ('BBC','Google News'):continue
                    for item in row.get('result') or []:
                        title = item.get('title','')
                        if title and live.young(parsedate_to_datetime(item['published']),1) and not any(title.casefold() in used for used in self.seen):
                            line = "Another headline: "+title
                            break
                    if line.casefold() not in self.seen:break
            if follow and line.casefold() in self.seen:
                line = "I checked again. That source has no new detail to add."
        else:
            audit = dict(requests=[],started_at=live.stamp(),route={'kind':'online_research'})
            line = self.detail(topic,audit) or NO_MORE
        self.remember(topic,line)
        self.seen.add(line.casefold())
        return line,audit

    def detail(self, topic, audit):
        def request(name, query, fn):
            row = dict(source=name,query=query,requested_at=live.stamp())
            audit['requests'].append(row)
            start = diag.ns()
            try:
                row['result'] = fn()
                return row['result']
            except (OSError,ValueError,KeyError,IndexError,TypeError) as exc:
                row['error'] = type(exc).__name__
                return {}
            finally:
                row['retrieved_at'] = audit['answered_at'] = live.stamp()
                diag.span(diag.ctx.get(),'internet_'+name,start,diag.ns())
        # Request the current article revision on every turn, reusing the HTTP reader.
        article = request('Wikipedia',topic,lambda:wiki.api('en',time.monotonic_ns(),action='query',titles=topic,redirects=1,prop='extracts|pageprops',explaintext=1,exchars=8000,ppprop='disambiguation')['query']['pages'][0])
        if 'disambiguation' not in article.get('pageprops',{}):
            for para in article.get('extract','').splitlines():
                if para.startswith('='):continue
                for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z])',para):
                    sentence = sentence.strip()
                    if 40 <= len(sentence) <= 370 and sentence.endswith(('.','!','?')) and sentence.casefold() not in self.seen:
                        self.seen.add(sentence.casefold())
                        return 'From Wikipedia: '+sentence
        data = request('Bing',topic,lambda:json.loads(web_lookup.search({'query':topic,'fresh':True})[0]))
        terms = set(re.findall(r'\w{3,}',topic.lower())) - set('the for how does what are about and from that with tell more'.split())
        for row in data.get('results',[]):
            excerpt = row['excerpt'].strip()
            if not terms.intersection(re.findall(r'\w+',row['title'].lower())) or not excerpt:continue
            if excerpt.casefold() not in self.seen:
                self.seen.add(excerpt.casefold())
                return f"A search result from {row['source']} says: {excerpt}"
        return ''
