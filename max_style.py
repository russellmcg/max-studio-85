"""Local presenter preferences shared by voice, conversation and webcam replies."""
import json, os
from pathlib import Path
from brain import personality, config

FILE = Path(os.environ['LOCALAPPDATA'])/'MaxStudioPublic'/'max-style.json'
DEFAULT = dict(style="You are an original late-night radio host broadcasting from a tiny desktop studio. Answer directly with warmth and quick dry wit. Keep it short. Never claim access to a device without evidence.",
               examples="[happy] You're on the air. What's up?",wake=personality.LINES['wake'],sleep=personality.LINES['sleep'])
current=DEFAULT.copy()

def apply(values):
    global current
    personality.SYSTEM_PROMPT=personality._character_prompt(dict(name='Max',prompt=values['style'],examples=values['examples']))
    personality.LINES.update({k:values[k].replace('{human}',config.HUMAN_NAME) for k in ('wake','sleep')})
    current=values.copy()

def validate(data):
    if not isinstance(data,dict):raise ValueError('Expected style settings')
    clean={}
    for key,limit in dict(style=6000,examples=3000,wake=200,sleep=200).items():
        val=data.get(key)
        if not isinstance(val,str) or len(val)>limit or (key!='examples' and not val.strip()):
            raise ValueError('Check '+key+' and try again.')
        clean[key]=val.strip()
    return clean

def install(core):
    from brain import thinking
    thinking.TOOLS[:]=[t for t in thinking.TOOLS if t['function']['name'] not in {'look','track_face','dance','draw','pictionary'}]
    if FILE.exists():
        try:apply(validate(json.loads(FILE.read_text('utf8'))))
        except (OSError,ValueError):pass
    old=core._console_command
    async def command(action,p):
        if action!='max_style':return await old(action,p)
        if 'values' in p:
            values=validate(p['values'])
            FILE.parent.mkdir(parents=True,exist_ok=True)
            temp=FILE.with_suffix('.tmp')
            temp.write_text(json.dumps(values),'utf8')
            temp.replace(FILE)
            apply(values)
        return dict(values=current,defaults=DEFAULT)
    core._console_command=command
