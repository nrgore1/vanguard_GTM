"use strict";
const el=id=>document.getElementById(id), notice=text=>{el("notice").textContent=text};
const api=async(path, method="GET", body)=>{
  const r=await fetch("/api/liqmint/"+path,{method,credentials:"same-origin",cache:"no-store",
    ...(body?{headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{})});
  if(!r.ok){
    const data=await r.json();
    const error=new Error(typeof data.detail==="string"?data.detail:"Check the values and try again.");
    error.status=r.status;throw error;
  }
  return r.json();
};
const statuses=["Not started","In progress","Blocked","Done"];
function render(rows){
  const root=el("tasks");root.replaceChildren();
  if(!rows.length){root.append("No current tasks are assigned to you in Vanguard.");return;}
  for(const task of rows){
    const article=document.createElement("article");
    const title=document.createElement("h2");
    title.textContent=task.task_id+" · "+task.description;
    const meta=document.createElement("p");
    meta.textContent=(task.property_id==="liqmint"?"LiqMint Individual":"LiqMint Institutional")+" · "+(task.priority||"No priority")+" · "+(task.due_date?"Due "+task.due_date:"No due date");
    if(!task.can_update){
      const message=document.createElement("p");
      message.textContent=task.status+(task.locked?" · Locked pending explicit outreach approval":" · Review only");
      article.append(title,meta,message);root.append(article);continue;
    }
    const label=document.createElement("label");label.textContent="Status ";
    const select=document.createElement("select");select.setAttribute("aria-label","Status for "+task.task_id);
    for(const status of statuses)select.add(new Option(status,status,status===task.status,status===task.status));
    const button=document.createElement("button");button.type="button";button.textContent="Save status";
    button.onclick=async()=>{
      button.disabled=true;
      try{await api("tasks/"+task.id,"PATCH",{status:select.value});notice("Status saved in Vanguard.")}
      catch(e){notice(e.message)}finally{button.disabled=false;}
    };
    label.append(select);article.append(title,meta,label,button);root.append(article);
  }
}
async function show(){
  for(const id of ["login","change","logout","tasks"])el(id).hidden=true;
  el("tasks").replaceChildren();
  try{
    const session=await api("session");
    el("logout").hidden=false;
    if(session.change_required){el("change").hidden=false;return;}
    el("tasks").hidden=false;
    render((await api("tasks")).tasks);
    if(session.company_reviewer){
      const data=await api("company");
      const box=document.createElement("section"),title=document.createElement("h2");
      title.textContent="Vireoka campaigns · review only";box.append(title);
      for(const c of data.campaigns){const p=document.createElement("p");p.textContent=c.name+" · "+c.status;box.append(p);}
      el("tasks").append(box);
    }
  }catch(e){
    if(e.status===401)el("login").hidden=false;
    else notice(e.message);
  }
}
for(const [id,path] of [["login","login"],["change","password"]]){
  el(id).onsubmit=async e=>{
    e.preventDefault();const form=e.currentTarget;const button=form.querySelector("button");
    button.disabled=true;
    try{await api(path,"POST",Object.fromEntries(new FormData(form)));form.reset();notice(id==="change"?"Password changed. Sign in with your new password.":"");await show();}
    catch(e){notice(e.message)}finally{button.disabled=false;}
  };
}
el("logout").onclick=async()=>{try{await api("logout","POST",{});notice("Signed out.");await show()}catch(e){notice(e.message)}};
show();
