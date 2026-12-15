// Uses the launcher's existing loopback-only console API.
(() => {
  const el = id => document.getElementById("fx-" + id);
  const sliders = [...document.querySelectorAll("[data-fx]")];
  const voiceSliders = [...document.querySelectorAll("[data-voice]")];
  const v6 = {bypass:false,base_pitch:1.7,bass:-2.5,presence:3,formant:4,expansion:60,nasal:20};
  const legacyVoice = {...v6,bypass:true};
  const originalVoice = {bypass:true,base_pitch:0,bass:0,presence:0,formant:0,expansion:0,nasal:0};
  let catalog, clip, activeRender, serial = 0, generation = 0, timer;
  let writes = Promise.resolve();
  const urls = {a:null,v:null,b:null};
  const status = message => { el("status").textContent = message; };
  async function api(path, body, audio=false, signal) {
    const opts = body === undefined ? {signal} : {method:"POST", signal,
      headers:{"Content-Type":"application/json","X-Rocky-Console":"1"},body:JSON.stringify(body)};
    const r = await fetch("/launcher/fx/"+path,opts);
    if (!r.ok) throw Error((await r.json()).error || "Request failed");
    if (!audio) return r.json();
    return {blob:await r.blob(),toneMs:Number(r.headers.get("X-Voice-DSP-Ms")),
            fxMs:Number(r.headers.get("X-Broadcast-DSP-Ms"))};
  }
  function controls() {
    if (!el("seed").checkValidity() || el("seed").value === "") throw Error("Enter a whole seed between 0 and 2147483647.");
    const cfg = {enabled:el("enabled").checked,seed:Number(el("seed").value)};
    for (const s of sliders) cfg[s.dataset.fx]=Number(s.value);
    cfg.voice={bypass:el("voice-bypass").checked};
    for(const s of voiceSliders) cfg.voice[s.dataset.voice]=Number(s.value);
    return cfg;
  }
  function display(cfg) {
    el("enabled").checked=cfg.enabled;
    el("seed").value=cfg.seed;
    for (const s of sliders) {
      s.value=cfg[s.dataset.fx];
      s.style.setProperty('--p',s.value+'%');
      el("value-"+s.dataset.fx).textContent=s.value+"%";
    }
    const voice={...legacyVoice,...cfg.voice};
    el("voice-bypass").checked=voice.bypass;
    for(const s of voiceSliders) {
      const value=voice[s.dataset.voice];
      s.value=value;
      s.style.setProperty("--p",100*(value-Number(s.min))/(Number(s.max)-Number(s.min))+"%");
      document.getElementById("vc-out-"+s.dataset.voice).textContent=
        (Number(s.min)<0 && value>0?"+":"")+value+s.dataset.unit;
    }
    const presets={...catalog.defaults,...catalog.custom};
    el("preset").replaceChildren(new Option("Custom settings",""),...Object.keys(presets).map(k=>new Option(k,k)));
    el("preset").value=Object.keys(presets).find(k=>Object.keys(cfg).filter(f=>f!=="voice").every(f=>cfg[f]===presets[k][f]) && Object.keys(voice).every(f=>voice[f]===({...legacyVoice,...presets[k].voice})[f])) || "";
  }
  function clearAudio(which) {
    const a=el(which); a.pause(); a.removeAttribute("src"); a.load();
    if (urls[which]) URL.revokeObjectURL(urls[which]);
    urls[which]=null;
  }
  function setAudio(which,blob) {
    clearAudio(which);
    urls[which]=URL.createObjectURL(blob); el(which).src=urls[which];
  }
  function download(url,name) {
    const a=document.createElement("a"); a.href=url; a.download=name; a.click();
  }
  async function preview() {
    if (!clip) return;
    const token=++serial;
    if (activeRender) activeRender.abort();
    activeRender=new AbortController();
    try {
      const cfg=controls();
      const tone=await api("render",{id:clip.id,config:cfg,stage:"voice"},true,activeRender.signal);
      if(token!==serial)return;
      const full=await api("render",{id:clip.id,config:cfg,stage:"full"},true,activeRender.signal);
      if (token!==serial) return;
      for(const [which, audio] of [["v",tone.blob],["b",full.blob]]) {
        const player=el(which), resume=!player.paused, position=player.currentTime;
        setAudio(which,audio);
        if(resume) { player.currentTime=position; player.play().catch(()=>{}); }
      }
      el("time").textContent="DSP time · Voice "+tone.toneMs.toFixed(1)+" ms · Broadcast "+full.fxMs.toFixed(1)+" ms";
      el("wav").disabled=false; status("Ready · "+clip.seconds.toFixed(1)+" s source");
    } catch(e) { if(token===serial && e.name!=="AbortError") status(e.message); }
  }
  function persist(cfg,name) {
    writes=writes.catch(()=>{}).then(async()=>{
      const next=await api("settings",{config:cfg,...(name?{save:name}:{})});
      catalog.custom=next.custom;
    });
    return writes;
  }
  function changed() {
    clearTimeout(timer); ++serial; activeRender?.abort(); el("wav").disabled=true;
    try {
      const cfg=controls(); display(cfg);
      timer=setTimeout(()=>{persist(cfg).catch(e=>status(e.message)); preview();},120);
    } catch(e) { status(e.message); }
  }
  async function load(allowExample=false) {
    const token=++generation; ++serial; activeRender?.abort(); clip=null;
    clearAudio("a"); clearAudio("v"); clearAudio("b"); el("time").textContent=""; el("wav").disabled=true; status("Loading audio…");
    try {
      let selected;
      try { selected=await api("source",{source:el("source").value}); }
      catch(e) {
        if(!allowExample || token!==generation || el("source").value!=="latest") throw e;
        el("source").value="example"; selected=await api("source",{source:"example"});
      }
      const blob=await api("render",{id:selected.id},true);
      if(token!==generation) return;
      clip=selected; setAudio("a",blob.blob); await preview();
    } catch(e) { if(token===generation)status(e.message); }
  }
  for(const which of Object.keys(urls)) el(which).onplay=()=>{
    for(const other of Object.keys(urls)) if(other!==which)el(other).pause();
  };
  function applyVoice(voice){const cfg=controls();cfg.voice=voice;display(cfg);changed();}
  el("voice-original").onclick=()=>applyVoice(originalVoice);
  el("voice-v6").onclick=()=>applyVoice(v6);
  for(const input of [...sliders,...voiceSliders,el("voice-bypass"),el("enabled"),el("seed")]) input.oninput=changed;
  el("preset").onchange=()=>{const cfg={...catalog.defaults,...catalog.custom}[el("preset").value]; if(cfg){display(cfg);changed();}};
  el("reset").onclick=()=>{display({...catalog.defaults["Classic Max"],voice:controls().voice});changed();};
  el("save").onclick=async()=>{try {
    const name=el("name").value.trim(); if(!name)throw Error("Enter a preset name.");
    clearTimeout(timer); const cfg=controls(); await persist(cfg,name); display(controls());
    el("preset").value=name; await preview(); status("Saved "+name);
  } catch(e){status(e.message);}};
  el("source").onchange=()=>load(); el("load").onclick=()=>load();
  el("wav").onclick=()=>{if(urls.b)download(urls.b,"Broadcast effects.wav");};
  el("json").onclick=()=>{try {
    const u=URL.createObjectURL(new Blob([JSON.stringify(controls(),null,2)],{type:"application/json"}));
    download(u,"Broadcast effects.json"); setTimeout(()=>URL.revokeObjectURL(u),5000);
  } catch(e){status(e.message);}};
  async function open() {
    if(catalog)return;
    try {catalog=await api("settings");display(catalog.config);await load(true);}
    catch(e){status(e.message);}
  }
  const panel=document.getElementById("p-maxfx");
  new MutationObserver(()=>{if(!panel.hidden)open();}).observe(panel,{attributes:true,attributeFilter:["hidden"]});
  if(!panel.hidden)open();
})();
