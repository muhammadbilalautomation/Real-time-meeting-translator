import {copy} from './strings.js';
const by=id=>document.getElementById(id);
const dialog=document.querySelector('dialog');
const base='http://127.0.0.1:18746';
const roles=['mic','client','meeting','phones'];
let language=localStorage.getItem('language')==='ur'?'ur':'en';
let status='idle', session=null, muted=false, inventory=[];
let platform=localStorage.getItem('platform')==='zoom'?'zoom':'meet';
let spoken=localStorage.getItem('spoken')==='hi'?'hi':'ur';
let panel='routing',service='checking',started=0;
const t=key=>copy[language][key];
function state(key){status=key;by('status').textContent=t(key)}
function render(){
 document.documentElement.lang=language;document.documentElement.dir=language==='ur'?'rtl':'ltr';
 document.querySelectorAll('[data-t]').forEach(el=>el.textContent=t(el.dataset.t));
 by('language').value=language;by('start').textContent=t(session?'stop':'start');
 by('mute').textContent=t(muted?'unmute':'mute');state(status);selectors();paintSetup();
}
function selectors(){
 by('selectors').replaceChildren();
 for(const role of roles){
  const label=document.createElement('label'),select=document.createElement('select');
  label.textContent=t(role);select.id=role;select.add(new Option(t('choose'),''));
  if(role==='meeting' && platform==='meet' && navigator.mediaDevices?.getDisplayMedia)select.add(new Option(t('tabAudio'),'tab-audio'));
  for(const device of inventory.filter(d=>d.kind===(['mic','meeting'].includes(role)?'audioinput':'audiooutput') && !['default','communications'].includes(d.deviceId))){
   select.add(new Option(device.label||device.kind,device.deviceId));
  }
  select.value=localStorage.getItem(role)||'';select.disabled=!!session;
  select.onchange=()=>{localStorage.setItem(role,select.value);paintSetup()};label.append(select);by('selectors').append(label);
 }
}
function paintSetup(){
 by('spoken').value=spoken;
 for(const id of ['meetBtn','zoomBtn','spoken','clientLang','devices'])by(id).disabled=!!session;
 for(const name of ['meet','zoom'])by(name+'Btn').setAttribute('aria-pressed',String(platform===name));
 by('platformHelp').textContent=t(platform==='meet'?'metHelp':'zmHelp');
 by('instructions').textContent=t(platform)+(platform==='zoom'?' '+t('cables'):'');
 by('routeHint').textContent=t(roles.every(r=>localStorage.getItem(r))?'complete':'missing')+' '+t('privacy');
 by('dialogTitle').textContent=t(panel==='preferences'?'settings':'configure');
 by('preferences').hidden=panel!=='preferences';by('routing').hidden=panel!=='routing';
 by('service').textContent=t(service);
}
function showPanel(name){panel=name;paintSetup();dialog.showModal()}
by('settings').onclick=()=>showPanel('preferences');
by('navConnect').onclick=by('configure').onclick=()=>showPanel('routing');
by('spoken').onchange=e=>{spoken=e.target.value;localStorage.setItem('spoken',spoken)};
for(const name of ['meet','zoom'])by(name+'Btn').onclick=()=>{
 platform=name;localStorage.setItem('platform',name);
 if(name==='meet')localStorage.setItem('meeting','tab-audio');
 else if(localStorage.getItem('meeting')==='tab-audio')localStorage.removeItem('meeting');
 selectors();showPanel('routing');
};
if(platform==='meet' && !localStorage.getItem('meeting'))localStorage.setItem('meeting','tab-audio');
async function checkService(){
 try{const r=await fetch(base+'/health',{signal:AbortSignal.timeout(4000)});service=r.ok&&(await r.json()).ready?'online':'offlineChip'}catch{service='offlineChip'}
 by('service').textContent=t(service);
}
checkService();setInterval(checkService,15000);

by('language').onchange=e=>{language=e.target.value;localStorage.setItem('language',language);render()};
async function refresh(){
 let probe;
 try{probe=await navigator.mediaDevices.getUserMedia({audio:true});inventory=await navigator.mediaDevices.enumerateDevices();
 const available=inventory.filter(d=>d.deviceId && !['communications','default'].includes(d.deviceId));
 const preferred={mic:['audioinput',/microphone/i],phones:['audiooutput',/headphones|speakers/i],client:['audiooutput',/cable(?: a)? input/i],meeting:['audioinput',/cable b output/i]};
 for(const [role,[kind,pattern]] of Object.entries(preferred)){
  const saved=localStorage.getItem(role);
  if(role==='meeting' && saved==='tab-audio' || available.some(d=>d.kind===kind && d.deviceId===saved))continue;
  const matches=available.filter(d=>d.kind===kind && pattern.test(d.label));localStorage.removeItem(role);
  if(matches.length===1)localStorage.setItem(role,matches[0].deviceId);
 }
 selectors();paintSetup();state('ready')}
 catch{state('permission');dialog.close()}finally{probe?.getTracks().forEach(t=>t.stop())}
}
by('devices').onclick=refresh;
function finish(key='idle'){
 const old=session;session=null;old?.abort.abort();old?.tab?.getTracks().forEach(track=>track.stop());
 for(const c of old?.channels||[]){
  c.done?.();c.stream?.getTracks().forEach(t=>t.stop());c.ctx?.close().catch(()=>{});c.player.pause();c.player.removeAttribute('src');c.player.load();if(c.url)URL.revokeObjectURL(c.url);
 }
 by('inMeter').value=by('outMeter').value=0;started=0;muted=false;by('mute').disabled=true;state(key);render();
}
async function channel(s,direction,input,output){
 const outgoing=direction==='out';
 const c={player:new Audio(),generation:0,frames:[],size:0,quiet:0};
 s.channels.push(c);let queued=0,chain=Promise.resolve();
 await c.player.setSinkId(output);
 const stream=input==='tab-audio'?s.tab:await navigator.mediaDevices.getUserMedia({audio:{deviceId:{exact:input},echoCancellation:outgoing}});
 if(session!==s){stream.getTracks().forEach(t=>t.stop());return}
 c.stream=stream;stream.getAudioTracks()[0].onended=()=>{if(session===s)finish('changed')};
 c.ctx=new AudioContext({sampleRate:16000});await c.ctx.resume();
 const source=c.ctx.createMediaStreamSource(stream),processor=c.ctx.createScriptProcessor(512,1,1);
 function send(){
  const pcm=new Int16Array(c.size);let i=0;
  for(const frame of c.frames)for(const x of frame)pcm[i++]=Math.max(-32768,Math.min(32767,x*32768));
  c.frames=[];c.size=c.quiet=0;const gen=c.generation;
  const valid=()=>session===s && c.generation===gen;
  if(++queued>6){finish('busy');return}
  chain=chain.then(async()=>{
   if(!valid())return;
   const response=await fetch(base+'/phrase/'+direction+'?language='+spoken,{method:'POST',body:pcm,signal:s.abort.signal});
   if(!response.ok)throw Error();
   const result=await response.json();if(!valid()||!result.text)return;
   const row=document.createElement('li'),name=document.createElement('small');name.textContent=outgoing?by('spoken').selectedOptions[0].text+' → English':'English → '+by('spoken').selectedOptions[0].text;row.append(name,document.createTextNode(result.text));by('lines').append(row);by('empty').hidden=true;
   if(c.url)URL.revokeObjectURL(c.url);
   const bytes=Uint8Array.from(atob(result.audio),ch=>ch.charCodeAt(0));c.url=URL.createObjectURL(new Blob([bytes],{type:result.mime}));c.player.src=c.url;
   await new Promise((resolve,reject)=>{c.done=resolve;c.player.onended=resolve;c.player.onerror=reject;c.player.play().catch(reject)});
  }).catch(()=>{if(valid())finish('failure')}).finally(()=>queued--);
 }
 processor.onaudioprocess=e=>{
  if(session!==s || outgoing&&muted)return;
  const data=e.inputBuffer.getChannelData(0);let sum=0;for(const x of data)sum+=x*x;
  const rms=Math.sqrt(sum/data.length);by(outgoing?'outMeter':'inMeter').value=rms;
  if(!c.size && rms<0.006)return;c.frames.push(data.slice());c.size+=data.length;c.quiet=rms<0.006?c.quiet+data.length:0;
  if(c.size>=64000 || c.size>=9600 && c.quiet>=4096)send();
 };source.connect(processor);processor.connect(c.ctx.destination);
}
by('mute').onclick=()=>{const c=session?.channels[0];if(!c)return;muted=!muted;
 if(muted){c.generation++;c.frames=[];c.size=c.quiet=0;c.player.pause();c.done?.();by('outMeter').value=0}
 by('mute').textContent=t(muted?'unmute':'mute')};
by('start').onclick=async()=>{
 if(session){finish();return}
 if(!('setSinkId' in HTMLMediaElement.prototype)){state('unsupported');return}
 const [mic,client,meeting,phones]=roles.map(r=>localStorage.getItem(r));
 if(!mic||!client||!meeting||!phones){state('setup');showPanel('routing');return}
 if(mic===meeting||client===phones){state('distinct');return}
 const s={channels:[],abort:new AbortController()};session=s;render();state('loading');
 try{
  if(meeting==='tab-audio'){
   const shared=await navigator.mediaDevices.getDisplayMedia({video:{displaySurface:'browser'},audio:true,selfBrowserSurface:'exclude',systemAudio:'exclude'});
   const valid=shared.getVideoTracks()[0]?.getSettings().displaySurface==='browser' && shared.getAudioTracks().length>0;
   if(!valid || session!==s){shared.getTracks().forEach(track=>track.stop());if(session===s)finish('tabRequired');return}
   s.tab=shared;
  }
 }catch{if(session===s)finish('tabRequired');return}
 try{
  const r=await fetch(base+'/health',{signal:AbortSignal.any([s.abort.signal,AbortSignal.timeout(4000)])});if(!r.ok || !(await r.json()).ready)throw Error();
 }catch{if(session===s)finish('offline');return}
 try{
  await channel(s,'out',mic,client);if(session!==s)return;await channel(s,'in',meeting,phones);if(session!==s)return;
  started=Date.now();by('empty').hidden=false;by('lines').replaceChildren();by('mute').disabled=false;state('live');
 }catch{if(session===s)finish('failure')}
};
window.addEventListener('pagehide',()=>finish());render();

const canvas=by('wave'),ctx=canvas.getContext('2d');
const history=[new Array(72).fill(0),new Array(72).fill(0)];
setInterval(()=>{
 const width=canvas.clientWidth,height=canvas.clientHeight;
 if(canvas.width!==width)canvas.width=width;if(canvas.height!==height)canvas.height=height;
 ctx.clearRect(0,0,width,height);
 for(const [i,meter] of ['outMeter','inMeter'].entries()){
  const values=history[i];values.shift();values.push(Math.min(1,by(meter).value/.12));ctx.fillStyle=i?'#76cadc':'#b4ef83';
  values.forEach((v,j)=>{const h=2+v*(height-4);ctx.fillRect((i*72+j)*width/144,(height-h)/2,Math.max(1,width/180),h)});
 }
 const sec=started?Math.floor((Date.now()-started)/1000):0;
 by('clock').textContent=[Math.floor(sec/60),sec%60].map(n=>String(n).padStart(2,'0')).join(':');
},120);
