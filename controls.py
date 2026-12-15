import asyncio,json,os,time
from pathlib import Path
P=Path(os.environ['LOCALAPPDATA'])/'MaxStudioPublic'/'audio-policy.json'
def flags():
    try:return json.loads(P.read_text())
    except (ValueError,OSError):return {}
def install(core):
    f=flags()
    if 'listen' in f:core.config.LISTEN_ON_START=f['listen']
    oldsend=core.send_to_robot
    async def send(msg):
        if msg.get('type')=='mic' and f.get('listen') is False:msg=dict(msg,on=False)
        if msg.get('type')=='volume' and f.get('mute'):msg=dict(msg,level=0)
        return await oldsend(msg)
    core.send_to_robot=send
    core.computer_output_muted=lambda:bool(f.get("mute"))
    original=core.mouth.play
    def play(pcm):
        if f.get('mute'):time.sleep(len(pcm)/32000);return
        return original(pcm)
    core.mouth.play=play
    parked=[None];loader=[None];gate=asyncio.Lock()
    async def load_listener():
        await core.start_listening()
        if f.get('listen') is False and core.ears is not None:
            parked[0]=core.ears;core.ears=None;await asyncio.to_thread(parked[0]._close);await send({'type':'mic','on':False})
    preview_task=[None]
    old=core._console_command
    async def command(action,payload):
        if action == 'max_preview':
            if core.speech_now is not None or core.thinking or f.get('mute'):
                return {'ok':False,'reason':'Busy or muted'}
            return await old('say', {'text':"This is Max, coming to you live from Broadcast Studio."})
        if action not in ('max_listen','max_mute'):return await old(action,payload)
        enabled=payload.get('enabled')
        if type(enabled)!=bool:raise ValueError('enabled must be true or false')
        key='listen' if action=='max_listen' else 'mute';f[key]=enabled
        P.parent.mkdir(parents=True,exist_ok=True);temp=P.with_suffix('.tmp');temp.write_text(json.dumps(f));temp.replace(P)
        if key=='listen':
            if enabled and core.ears is None:
                if parked[0] is not None:
                    core.ears=parked[0];parked[0]=None;await asyncio.to_thread(core.ears._open_wanted);core.pick_mic_source();await core.update_robot_mic()
                elif loader[0] is None or loader[0].done():loader[0]=asyncio.create_task(load_listener())
            elif not enabled:
                if core.ears is not None:
                    parked[0]=core.ears;core.ears=None;await asyncio.to_thread(parked[0]._close)
                await send({'type':'mic','on':False})
        else:
            if enabled:
                import sounddevice as sd
                sd.stop()
            await send({'type':'volume','level':core.speaker_volume})
        return {'ok':True,key:enabled}
    async def ordered(action,payload):
        if action in ('max_listen','max_mute','max_preview','max_appearance'):
            async with gate:return await command(action,payload)
        return await old(action,payload)
    core._console_command=ordered
    previous=core.console_state
    def status():return dict(previous(),max_visual=True,max_muted=bool(f.get('mute')))
    core.console_state=status

