(() => {
'use strict';
const API='https://fipe.parallelum.com.br/api/v2', HISTORY_API=window.AUTO_FIPE_API||'https://autofipe-history.onrender.com', $=id=>document.getElementById(id);
const money=n=>new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL',maximumFractionDigits:0}).format(n);
const num=s=>Number(String(s||'').replace(/[^\d,]/g,'').replace(/\./g,'').replace(',','.'))||0;
async function get(path){const r=await fetch(API+path);if(!r.ok)throw new Error('FIPE API: HTTP '+r.status);return r.json()}
const refs={brands:[],months:[]};
function mount(){
 if($('comparePanel'))return;
 const main=document.querySelector('main'),footer=main&&main.querySelector('footer');if(!main)return;
 const section=document.createElement('section');section.className='panel';section.id='comparePanel';
 section.innerHTML='<div class="eyebrow">DECISÃO DE COMPRA</div><h2 style="font-size:22px;margin:7px 0">Comparador de veículos</h2><p class="muted" style="font-size:12px">Compare preços atuais, diferenças e histórico mensal FIPE.</p><div class="cmp-grid">'+[0,1].map(i=>'<div class="cmp-choice"><h3>Veículo '+(i+1)+'</h3><div class="field"><label>Marca</label><select id="cmp-brand-'+i+'"><option>Carregando...</option></select></div><div class="field"><label>Modelo</label><select id="cmp-model-'+i+'" disabled><option>Escolha a marca</option></select></div><div class="field"><label>Ano / combustível</label><select id="cmp-year-'+i+'" disabled><option>Escolha o modelo</option></select></div></div>').join('')+'</div><button class="primary" id="cmp-run">Comparar veículos</button><div class="status" id="cmp-msg"></div><div id="cmp-output" hidden><div class="cmp-cards" id="cmp-cards"></div><div class="cmp-delta" id="cmp-delta"></div><h3 style="font-size:15px;margin:22px 0 4px">Histórico FIPE — até 48 meses</h3><div class="muted" style="font-size:11px">Valores nominais das referências retornadas pela API.</div><div class="chart" id="cmp-chart"></div><div class="info-grid" id="cmp-stats"></div></div>';
 const css=document.createElement('style');css.textContent='.cmp-grid,.cmp-cards{display:grid;grid-template-columns:1fr 1fr;gap:14px}.cmp-choice,.cmp-car{background:#0d1728;border:1px solid #2a3b56;border-radius:13px;padding:14px}.cmp-photo{height:145px;margin:-2px 0 12px;border-radius:10px;overflow:hidden;background:linear-gradient(145deg,#dce4e0,#edf0ed);display:grid;place-items:center;color:#667}.cmp-photo{position:relative}.cmp-photo img{width:100%;height:100%;object-fit:cover}.cmp-photo-credit{position:absolute;left:0;right:0;bottom:0;padding:5px 7px;background:linear-gradient(transparent,rgba(0,0,0,.75));color:#fff;font-size:9px;text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cmp-choice h3{font-size:14px;margin:0 0 12px}.cmp-choice select{width:100%;background:#0c1424;border:1px solid #2c3b57;border-radius:10px;padding:11px;color:var(--text)}.cmp-car small{color:var(--muted);font-size:11px}.cmp-car h3{font-size:14px}.cmp-car strong{font-size:24px;color:var(--accent)}.cmp-delta{margin-top:12px;background:#192a3e;border:1px solid #334b65;border-radius:12px;padding:14px;font-size:13px;line-height:1.5}#cmp-chart svg{width:100%;height:100%;overflow:visible}#cmp-chart text{fill:#91a0b8;font-size:11px}.cmp-legend{display:flex;gap:16px;flex-wrap:wrap;font-size:11px;color:var(--muted)}@media(max-width:650px){.cmp-grid,.cmp-cards{grid-template-columns:1fr}}';
 main.insertBefore(css,footer||null);main.insertBefore(section,footer||null);
}
function options(el,list,placeholder){el.innerHTML='<option value="">'+placeholder+'</option>'+list.map(x=>'<option value="'+x.code+'">'+x.name+'</option>').join('');el.disabled=!list.length}
async function init(){
 mount();
 try{
 refs.brands=await get('/cars/brands');refs.months=await get('/references');
 [0,1].forEach(i=>{options($('cmp-brand-'+i),refs.brands,'Selecione a marca');$('cmp-brand-'+i).addEventListener('change',()=>models(i));$('cmp-model-'+i).addEventListener('change',()=>years(i))});
 $('cmp-run').addEventListener('click',compare);
 }catch(e){$('cmp-msg').textContent='Não foi possível iniciar o comparador: '+e.message}
}
async function models(i){const b=$('cmp-brand-'+i).value;options($('cmp-model-'+i),[],'Carregando...');options($('cmp-year-'+i),[],'Escolha o modelo');if(!b)return;try{options($('cmp-model-'+i),await get('/cars/brands/'+b+'/models'),'Selecione o modelo')}catch(e){$('cmp-msg').textContent=e.message}}
async function years(i){const b=$('cmp-brand-'+i).value,m=$('cmp-model-'+i).value;options($('cmp-year-'+i),[],'Carregando...');if(!b||!m)return;try{options($('cmp-year-'+i),await get('/cars/brands/'+b+'/models/'+m+'/years'),'Selecione ano/combustível')}catch(e){$('cmp-msg').textContent=e.message}}
async function vehicle(i){const b=$('cmp-brand-'+i).value,m=$('cmp-model-'+i).value,y=$('cmp-year-'+i).value;if(!b||!m||!y)throw new Error('Preencha marca, modelo e ano dos dois veículos.');const d=await get('/cars/brands/'+b+'/models/'+m+'/years/'+encodeURIComponent(y));return Object.assign(d,{brandId:b,modelId:m,yearId:y,history:[]})}
async function saveSnapshot(c){try{await fetch(HISTORY_API+'/api/snapshots',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({codeFipe:c.codeFipe,brandId:c.brandId,modelId:c.modelId,yearId:c.yearId,brand:c.brand||'',model:c.model||'',modelYear:String(c.modelYear||''),fuel:c.fuel||'',price:c.price||'',referenceMonth:c.referenceMonth||''})})}catch(e){console.info('Banco AutoFipe indisponível',e)}}
async function history(c){
 try{const own=await fetch(HISTORY_API+'/api/history/'+encodeURIComponent(c.codeFipe)+'?year_id='+encodeURIComponent(c.yearId));if(own.ok){const data=await own.json();const stored=(data.history||[]).map(x=>({label:x.month||x.reference,price:Number(x.price)})).filter(x=>x.price>0);if(stored.length)return stored}}catch(e){}
 try{
  const raw=await get('/cars/'+encodeURIComponent(c.codeFipe)+'/years/'+encodeURIComponent(c.yearId)+'/history');
  const arr=Array.isArray(raw)?raw:(Array.isArray(raw.priceHistory)?raw.priceHistory:[]);
  const out=arr.map(x=>({label:x.month||x.referenceMonth||x.refMes||'',price:num(x.price??x.value??x.valorVeiculo)})).filter(x=>x.price>0);
  if(out.length)return out.slice(-48);
 }catch(e){}
 const list=refs.months.slice(-48),out=[];
 for(let k=0;k<list.length;k+=6){
  const batch=await Promise.all(list.slice(k,k+6).map(async r=>{try{const d=await get('/cars/brands/'+c.brandId+'/models/'+c.modelId+'/years/'+encodeURIComponent(c.yearId)+'?reference='+encodeURIComponent(r.code));return {label:r.month||r.name||String(r.code),price:num(d.price)}}catch(e){return null}}));
  out.push(...batch.filter(x=>x&&x.price>0));
 }
 return out.slice(-48);
}
async function compare(){
 const btn=$('cmp-run');btn.disabled=true;btn.textContent='Consultando...';$('cmp-output').hidden=true;$('cmp-msg').textContent='Consultando os veículos e suas referências históricas...';
 try{
  const cars=await Promise.all([vehicle(0),vehicle(1)]);
  await Promise.all(cars.map(saveSnapshot));
  if(cars[0].codeFipe===cars[1].codeFipe&&cars[0].modelYear===cars[1].modelYear)throw new Error('Escolha duas versões diferentes.');
  const hs=await Promise.all(cars.map(history));cars.forEach((c,i)=>c.history=hs[i]);render(cars);
  $('cmp-msg').textContent='Comparação atualizada. A quantidade de pontos depende do histórico disponível na API.';
 }catch(e){$('cmp-msg').textContent=e.message}
 finally{btn.disabled=false;btn.textContent='Comparar veículos'}
}
async function loadComparePhoto(car,index){
 try{
  const params=new URLSearchParams({brand:car.brand||'',model:car.model||'',model_year:String(car.modelYear||'')});
  const response=await fetch(HISTORY_API+'/api/photo?'+params.toString());
  if(!response.ok)return;
  const photo=await response.json();
  const box=$('cmp-photo-'+index);
  if(!box||!photo.found||!photo.imageUrl||!String(photo.imageUrl).startsWith('https://'))return;
  const credit=(photo.fileTitle||'Imagem ilustrativa')+(photo.license?' · '+photo.license:'');box.innerHTML='<img src="'+String(photo.imageUrl).replace(/["<>]/g,'')+'" alt="Foto ilustrativa de '+String(car.brand+' '+car.model).replace(/["<>]/g,'')+'">'+(photo.filePage?'<a class="cmp-photo-credit" href="'+String(photo.filePage).replace(/["<>]/g,'')+'" target="_blank" rel="noopener noreferrer" title="Ver fonte e licença">'+credit.replace(/[&<>"']/g,'')+'</a>':'');
 }catch(e){console.info('Foto do comparador indisponível.',e)}
}
function render(c){
 const p=c.map(x=>num(x.price)),delta=p[0]-p[1],pct=p[1]?delta/p[1]*100:0;
 $('cmp-cards').innerHTML=c.map((x,i)=>'<article class="cmp-car"><div class="cmp-photo" id="cmp-photo-'+i+'">🚘</div><small>VEÍCULO '+(i+1)+'</small><h3>'+x.brand+' '+x.model+' — '+x.modelYear+'</h3><strong>'+ (x.price||'Preço indisponível')+'</strong><p class="muted" style="font-size:11px">Combustível: '+(x.fuel||'não informado')+' · FIPE: '+(x.codeFipe||'—')+'</p></article>').join('');
 c.forEach((car,i)=>loadComparePhoto(car,i));
 $('cmp-delta').innerHTML=p.every(Boolean)?'<b>Diferença atual:</b> '+money(Math.abs(delta))+'. '+(delta===0?'Os veículos têm o mesmo preço FIPE.':(delta>0?c[0].model+' custa '+money(Math.abs(delta))+' a mais que '+c[1].model:c[1].model+' custa '+money(Math.abs(delta))+' a mais que '+c[0].model)+'. Diferença de '+Math.abs(pct).toFixed(1).replace('.',',')+'% em relação ao veículo 2.'):'Não foi possível calcular a diferença: preço ausente.';
 chart(c);
 $('cmp-stats').innerHTML=c.map(x=>{const a=x.history[0]?.price||0,b=x.history.at(-1)?.price||0,d=b-a,v=a?d/a*100:0;return '<div class="info"><strong>'+x.brand+' '+x.model+'</strong><p>'+(x.history.length?'De '+money(a)+' para '+money(b)+': '+(d>=0?'alta':'queda')+' de '+money(Math.abs(d))+' ('+v.toFixed(1).replace('.',',')+'%).':'Histórico insuficiente para calcular a variação.')+'</p></div>'}).join('');
 $('cmp-output').hidden=false;
}
function chart(c){
 const all=c.flatMap(x=>x.history.map(y=>y.price)).filter(Boolean);
 if(!all.length){$('cmp-chart').innerHTML='<p class="muted" style="padding:50px;text-align:center">Sem dados históricos suficientes para comparar.</p>';return}
 const w=800,h=285,p={l:68,r:20,t:18,b:42},min=Math.min(...all)*.94,max=Math.max(...all)*1.06,span=max-min||1,colors=['#71e0b2','#7ca7ff'],x=(i,n)=>p.l+i*(w-p.l-p.r)/Math.max(1,n-1),y=v=>p.t+(max-v)*(h-p.t-p.b)/span;
 let grid='';for(let k=0;k<5;k++){const v=min+(max-min)*k/4,yy=y(v);grid+='<line x1="'+p.l+'" y1="'+yy+'" x2="'+(w-p.r)+'" y2="'+yy+'" stroke="#293953" stroke-dasharray="3 5"/><text x="'+(p.l-9)+'" y="'+(yy+4)+'" text-anchor="end">'+Math.round(v/1000)+'k</text>'}
 let lines='';c.forEach((car,i)=>{const rows=car.history;if(!rows.length)return;const path=rows.map((r,j)=>(j?'L':'M')+x(j,rows.length)+','+y(r.price)).join(' ');lines+='<path d="'+path+'" fill="none" stroke="'+colors[i]+'" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'});
 const labels=c[0].history,ticks=[0,Math.floor((labels.length-1)/3),Math.floor(2*(labels.length-1)/3),labels.length-1].filter((v,i,a)=>v>=0&&a.indexOf(v)===i).map(i=>'<text x="'+x(i,labels.length)+'" y="'+(h-12)+'" text-anchor="middle">'+String(labels[i].label).slice(0,10)+'</text>').join('');
 $('cmp-chart').innerHTML='<svg viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Comparação do histórico FIPE">'+grid+lines+ticks+'</svg><div class="cmp-legend">'+c.map((v,i)=>'<span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:'+colors[i]+';margin-right:5px"></i>'+v.brand+' '+v.model+'</span>').join('')+'</div>';
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();