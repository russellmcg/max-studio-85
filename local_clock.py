"""Answer simple local-clock questions without any language-model request."""
import re
from datetime import datetime

def answer(question,now=None):
    text=' '.join(re.sub(r"[^a-z0-9' ]"," ",question.lower().replace('’',"'")).split())
    text=re.sub(r'^(?:(?:hey |ok |okay )?max |please )+','',text)
    text=re.sub(r'(?: (?:please|max|right now|now))+$','',text)
    if not re.fullmatch(r"(?:(?:can|could|would) you (?:please )?tell me |tell me )?(?:what (?:time (?:is it|it is)|is the (?:current |local )?time)|what's the (?:current |local )?time|the (?:current |local )?time|current time|time check)(?: (?:here|locally))?",text):
        return None
    local=now if now is not None else datetime.now().astimezone()
    return "It's "+local.strftime('%I:%M %p').lstrip('0')+'.'

def install(core):
    old=core.converse
    async def converse(question,*args,**kwargs):
        spoken=answer(question)
        if spoken is None:return await old(question,*args,**kwargs)
        await core.say(spoken)
        return True
    core.converse=converse
