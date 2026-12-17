"use strict";
const $=id=>document.getElementById(id);
function add(parent,tag,text){
  const el=document.createElement(tag); el.textContent=text; parent.append(el); return el;
}
async function api(url,options){
  const response=await fetch(url,options);
  if (!response.ok) throw new Error("Request failed. Refresh the campaign and try again. HTTP "+response.status);
  return response.json();
}
function table(parent,headers,rows){
  const t=add(add(parent,"section",""),"table","");
  [headers,...rows].forEach((values,i)=>{
    const tr=t.insertRow();
    values.forEach(v=>add(tr,i?"td":"th",v));
  });
}
let current;
async function refresh(){
  const all=await api("/api/experiments");
  const selected=$("choose").value;
  $("choose").replaceChildren(); $("history").replaceChildren();
  table($("history"),["Campaign","Model","Strategy","Issued","Cost in tokens","State"],
    all.map(c=>[c.name,c.model,c.variant,c.issued+"/"+c.scheduled,Object.values(c.arms).reduce((n,a)=>n+a.tokens,0),c.score?.outcome||c.action]));
  all.forEach(c=>add($("choose"),"option",c.name));
  if(!all.length){$("status").textContent="No campaigns yet. Freeze a campaign in the CLI.";return;}
  if(all.some(c=>c.name===selected))$("choose").value=selected;
  current=await api("/api/experiments/"+$("choose").value);
  const c=current;
  $("coverage").max=c.scheduled;$("coverage").value=c.issued;
  $("status").textContent=c.sealed?"Blind evaluation in progress. Findings are hidden.":c.issued+" / "+c.scheduled+" issued · "+(c.score?.outcome||"Ungraded");
  const result=$("results");result.replaceChildren();
  table(result,["Arm","Issued","Decisive","Errors","Unmetered","Seconds","Tokens","Behavioral hits","Actionable","High impact / M"],
    Object.entries(c.arms).map(([arm,a])=>[arm,a.issued,c.sealed?"—":a.decisive,a.errors,a.unmetered,a.seconds.toFixed(1),a.tokens,c.score?.totals?.[arm]?.behavior??"—",c.score?.totals?.[arm]?.actionable??"—",c.score?.yieldPerMillion?.[arm]?.toFixed(2)??"—"]));
  if(c.score)add(result,"pre",JSON.stringify(c.score,null,2));
  const details=$("details");details.replaceChildren();
  for(const r of c.rows||[]){
    const d=add(details,"details","");
    add(d,"summary",r.arm+" · "+r.id+" · "+r.verdict+" · "+r.tokens+" tokens");
    d.ontoggle=()=>{
      if(!d.open||d.childElementCount>1)return;
      add(d,"p",r.summary||r.status);
      for(const f of [...r.findings,...(r.refuted||[])]){
        add(d,"h2",f.priority+" · "+f.title+" · "+f.state);
        add(d,"p",[f.trigger,f.behavior,f.impact,f.test,f.reason].filter(Boolean).join("\n"));
        for(const e of f.evidence)add(d,"pre",e.path+":"+e.line+" @ "+e.revision+"\n"+e.quote);
      }
      for(const x of r.excerpts)add(d,"pre",x.path+":"+x.start+" @ "+x.revision+"\n"+x.reason+"\n"+x.text);
      add(d,"pre",JSON.stringify(r.stages,null,2));
    };
  }
}
function error(e){$("status").textContent=e.message;}
for(const action of ["pause","run","cancel"])$(action).onclick=async()=>{
  if(!current||action==="cancel"&&!confirm("Cancel this campaign permanently?"))return;
  try{
    const metadata=await api("/api/index");
    await api("/api/experiments/"+current.name,{method:"POST",headers:{"Content-Type":"application/json","X-Review-UI":"1","X-Snapshot":metadata.digest,"X-Review-Inputs":metadata.inputDigest},body:JSON.stringify({action,lock:current.lock})});
    await refresh();
  }catch(e){error(e);}
};
$("export").onclick=()=>{
  if(!current)return;
  const {rows,...metrics}=current;
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([JSON.stringify(metrics,null,2)],{type:"application/json"}));
  a.download=current.name+".json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
$("choose").onchange=$("refresh").onclick=()=>refresh().catch(error);
refresh().catch(error);
