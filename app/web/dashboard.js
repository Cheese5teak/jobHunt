"use strict";
const $ = id => document.getElementById(id);
const en = localStorage.getItem("lang") === "en";
const t = (fr, english) => en ? english : fr;
const esc = value => String(value ?? "").replace(/[&<>"']/g, c =>
  ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[c]);
const labels = {
  discovered:"Nouvelle|New", evaluated:"Évaluée|Evaluated", qualified:"Retenue|Shortlisted",
  manual_review:"À vérifier|Needs review", archive:"Archivée|Archived", draft:"Brouillon|Draft",
  pending_review:"À réviser|Pending review", approved:"Approuvée|Approved", submitted:"Envoyée|Submitted",
  interview:"Entrevue|Interview", rejected:"Refusée|Rejected", closed:"Fermée|Closed", offer:"Offre reçue|Offer",
  accepted:"Acceptée|Accepted", declined:"Déclinée|Declined", bilingual:"Bilingue|Bilingual",
  technical:"Technique|Technical", relevant_experience:"Expérience|Experience", growth:"Progression|Growth",
  language:"Langue|Language", compensation:"Salaire|Compensation", stability:"Stabilité|Stability",
  location:"Lieu|Location", high_priority:"Priorité haute|High priority", low_priority:"Priorité basse|Low priority",
  blocked:"Bloquée|Blocked", excluded:"Exclue|Excluded", required:"Exigence|Required",
  preferred:"Atout|Preferred", eligibility:"Admissibilité|Eligibility", direct:"Correspondance|Direct",
  transferable:"Transférable|Transferable", unmet:"Non satisfaite|Unmet", unconfirmed:"À confirmer|Unconfirmed",
  "resume.txt":"CV|Résumé", "letter-fr-CA.txt":"Lettre · FR|Letter · FR","letter-en-CA.txt":"Lettre · EN|Letter · EN",
  "fr-CA":"Français|French", "en-CA":"Anglais|English", permanent:"Permanent|Permanent",
  remote:"Télétravail|Remote", hybrid:"Hybride|Hybrid", onsite:"Sur place|On site",
  currency_unconfirmed:"Devise à vérifier|Check currency", annual_base_unconfirmed:"Base annuelle à vérifier|Check annual base",
  below_target:"Salaire sous la cible|Below salary target", salary_clarification:"Salaire à préciser|Clarify salary",
  arrangement_unconfirmed:"Mode de travail à vérifier|Verify work arrangement", geographic_restriction:"Restriction géographique|Geographic restriction",
  remote_region_unknown:"Région de télétravail inconnue|Remote region unknown", location_needs_review:"Lieu à vérifier|Review location",
  current_employer_unknown:"Employeur actuel inconnu|Current employer unknown",excluded_employer:"Employeur exclu|Excluded employer",
  permanence_unknown:"Permanence inconnue|Permanence unknown",contract_outside_preference:"Contrat hors préférences|Contract outside preferences",
  language_unknown:"Langue inconnue|Unknown language",source_conflict:"Sources contradictoires|Conflicting sources",
  experience_review:"Expérience à vérifier|Review experience",seniority_unknown:"Niveau inconnu|Seniority unknown",
  requirements_unconfirmed:"Exigences à vérifier|Check requirements", mandatory_unmet:"Exigence non satisfaite|Missing requirement",
  salary_unknown:"Salaire inconnu|Unknown salary", verify_eligibility:"Vérifier l’admissibilité|Verify eligibility",
  mandatory_unconfirmed:"Exigences à confirmer|Verify requirements",location_unknown:"Lieu inconnu|Unknown location"
};
const label = k => Object.hasOwn(labels,k) ? labels[k].split("|")[+en] : String(k ?? "").replaceAll("_"," ");
const paths = [
 "M4 7h16v14H4zM9 7V4h6v3M4 12q8 4 16 0M12 13v3",
 "M4 21V3M4 21h17M9 16v-5m5 5V6m5 10v-3",
 "M21 3 3 10l8 3 3 8zM11 13 21 3",
 "M3 5h18v13H9l-6 4zM8 10h8m-8 4h4"
];
const icon = i => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${paths[i]}"/></svg>`;
const options = (values, current) => values.map(v =>
  `<option value="${esc(v)}" ${v === current ? "selected":""}>${esc(label(v))}</option>`).join("");
const badge = state => `<span class="badge ${["approved","submitted","offer","interview","accepted"].includes(state)?"good":["manual_review","pending_review","draft"].includes(state)?"wait":""}">${esc(label(state))}</span>`;
let rows = [], data, tab=0, file="resume.txt", dirty=false, timer, busy=false, revision=0;
const id = () => data?.job.id;
const url = () => "/api/jobs/"+id();
const safeLeave = () => !dirty || confirm(t("Abandonner les modifications?","Discard unsaved edits?"));
window.onbeforeunload = event => { if(dirty){event.preventDefault(); event.returnValue=true;} };
function notify(text){
  clearTimeout(timer);
  $("message").textContent=text; $("message").hidden=false;
  timer=setTimeout(()=> $("message").hidden=true,5000);
}
async function api(path, body, method="POST"){
  const response=await fetch(path, body===undefined ? {} : {
    method, headers:{"Content-Type":"application/json","X-Dashboard":"local"}, body:JSON.stringify(body)
  });
  if(!response.ok){
    const code=(await response.json()).detail;
    const errors={
      already_open:t("Fermez la simulation Edge en cours, puis actualisez.","Close the active Edge practice window, then refresh."),
      review_required:t("Actualisez et vérifiez de nouveau la lettre et les réponses.","Refresh and review the letter and answers again."),
      prepare_first:t("Relancez la préparation de cette offre.","Prepare this job again."),
      stale:t("Les données ont changé. Actualisez la file.","Inputs have changed. Refresh the queue."),
      length:t("Vérifiez le texte. Maximum de 159 mots par lettre.","Check the text. Letters may contain at most 159 words."),
      eligible_evaluation_required:t("Vérifiez les critères de l’offre avant de générer les documents.","Check the job requirements before generating documents."),
      locked:t("Version modifiée ou verrouillée. Rechargez la page.","Version changed or locked. Reload the page."),
      job_not_found:t("Offre introuvable.","Job not found."),
      invalid:t("Vérifiez les champs et l’adresse de l’offre.","Check all fields and the posting URL.")
    };
    if(path.startsWith("/api/discovery/")) throw Error(
      t("Découverte interrompue. Vérifiez la configuration ou complétez manuellement.","Discovery stopped. Check setup or complete manually.")+" ("+code+")");
    throw Error(errors[code] || t("Action impossible. Vérifiez les données et la base locale.","Action failed. Check the inputs and local database."));
  }
  return response.json();
}
$("autoLabel").textContent=t("Préparer automatiquement les offres importées en simulation","Automatically prepare imported jobs in mock mode");
$("autoPrepare").checked=localStorage.getItem("autoPrepare")!=="false";
$("autoPrepare").onchange=()=>localStorage.setItem("autoPrepare",$("autoPrepare").checked);
const prepareOption=()=>"?prepare="+$("autoPrepare").checked;
const addText=t("Importer une offre","Import a job");
$("local").textContent=t("Local · Simulation","Local · Mock");
$("heading").textContent=t("Mes candidatures","My applications");
$("language").textContent=t("EN","FR");
$("language").onclick=()=>{if(safeLeave()){dirty=false;localStorage.setItem("lang",t("en","fr"));location.reload();}};
document.documentElement.lang=t("fr-CA","en-CA");
$("search").placeholder=t("Rechercher un poste, une entreprise…","Search title, company or location…");
$("search").ariaLabel=$("search").placeholder;
$("listTitle").textContent=t("Offres d’emploi","Job postings");
$("status").ariaLabel=t("Statut","Status");
$("status").innerHTML=`<option value="">${t("Tous les statuts","All statuses")}</option>`+options(Object.keys(labels).slice(0,15));
$("locale").ariaLabel=label("language");
$("locale").innerHTML=`<option value="">${t("Langues","Languages")}</option>`+options(["fr-CA","en-CA","bilingual"]);
$("add").textContent="＋ "+addText;
$("add").onclick=()=>{if(safeLeave())$("import").showModal();};
$("close").onclick=()=>$("import").close();
$("formTitle").textContent=addText;
$("saveJob").textContent=t("Enregistrer l’offre","Save job");
$("fields").innerHTML=`
<label>${t("Titre du poste","Job title")} *<input required name="title" maxlength="480"></label>
<label>${t("Entreprise","Company")} *<input required name="company_name"></label>
<label class="wide">${t("Lien de l’offre","Posting URL")} *<input name="original_url" type="url" placeholder="https://" required></label>
<label>${label("location")}<input name="location"></label>
<label>${label("language")}<select name="language"><option value="">—</option>${options(["fr-CA","en-CA","bilingual"])}</select></label>
<label class="wide">Description *<textarea rows="7" name="description" required></textarea></label>
<label>${t("Mode de travail","Work arrangement")}<select name="work_arrangement"><option value="">—</option>${options(["remote","hybrid","onsite"])}</select></label>
<label>${t("Type d’emploi","Job type")}<input name="employment_type" placeholder="Permanent"></label>
<label>${t("Base annuelle min. (CAD)","Annual base min. (CAD)")}<input name="salary_min" type="number" min="0"></label>
<label>${t("Base annuelle max. (CAD)","Annual base max. (CAD)")}<input name="salary_max" type="number" min="0"></label>`;
$("posting").onsubmit=async e=>{
  e.preventDefault();
  if(busy)return;
  busy=true; $("saveJob").disabled=true; $("problem").textContent="";
  try{
    const input=Object.fromEntries([...new FormData(e.target)].filter(([,v])=>v.trim()));
    for(const k of ["salary_min","salary_max"]) if(input[k]){
      input[k]=Number(input[k]);input.salary_currency="CAD";input.salary_period="annual_base";
    }
    const result=await api("/api/jobs"+prepareOption(),input);
    $("import").close(); e.target.reset();
    $("status").value=$("search").value=$("locale").value="";
    dirty=false; await refresh(result.job_id,0);
    notify(result.outcome==="unchanged"?t("Offre déjà enregistrée","Already saved"):t("Offre enregistrée","Job saved"));
  }catch(error){$("problem").textContent=error.message;}
  finally{busy=false;$("saveJob").disabled=false;}
};
function stats(){
  const values=[rows.length,rows.filter(r=>r.score!=null).length,rows.filter(r=>r.submitted_at).length,rows.filter(r=>r.state==="interview").length];
  $("stats").innerHTML=[t("Offres","Jobs"),t("Avec score","Scored"),t("Envoyées","Submitted"),t("En entrevue","Interviewing")].map((name,i)=>
    `<div class="stat">${icon(i)}<div>${name}<strong>${values[i]}</strong></div></div>`).join("");
}
const norm=s=>s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
function list(){
  const filtered=rows.filter(r=>(!$("status").value || r.state===$("status").value) &&
    (!$("locale").value || r.locale===$("locale").value) &&
    norm([r.title,r.company,r.location].join(" ")).includes(norm($("search").value.trim())));
  $("count").textContent=filtered.length;
  $("list").innerHTML=filtered.map(r=>`<button data-id="${r.id}" class="job ${r.id===id()?"active":""}">
    <b>${esc(r.title)}</b><small>${esc([r.company,r.location].filter(Boolean).join(" · "))}</small>
    <span class="bar">${badge(r.state)}<span class="score">${r.score==null?"":Number(r.score)+" / 100"}</span></span></button>`).join("") ||
    `<div class="empty">${t("Aucune offre","No jobs found")}</div>`;
}
for(const name of ["status","locale","search"]) $(name).oninput=list;
$("list").onclick=e=>{
  const button=e.target.closest("button");
  if(button && !busy && safeLeave()) select(Number(button.dataset.id),0).catch(err=>notify(err.message));
};
async function select(jobId,index){
  const ticket=++revision;
  const result=jobId?await api("/api/jobs/"+jobId):null;
  if(ticket!==revision)return;
  data=result;tab=index;dirty=false;
  if(data) rows.find(r=>r.id===jobId).state=data.tracking.state;
  list();render();
}
async function refresh(jobId,index){
  rows=await api("/api/jobs");stats();await select(jobId??rows[0]?.id,index);
  if($("preparation").open)await loadQueue();
}
async function act(path,input,index,method){
  if(busy || (dirty && method!=="PUT" && !safeLeave()))return;
  busy=true;
  const buttons=document.querySelectorAll("article button");
  buttons.forEach(b=>b.disabled=true);
  try{
    await api(url()+path,input,method);dirty=false;
    await refresh(id(),index);
    notify(t("Enregistré localement","Saved locally"));
  }catch(err){notify(err.message);}
  finally{busy=false;buttons.forEach(b=>b.disabled=false);}
}
const tabNames=[t("Offre","Posting"),t("Analyse","Analysis"),"Documents",t("Suivi","Tracking")];
function render(){
  if(!data){
    $("details").innerHTML=`<div class="empty">${icon(0)}<h2>${t("Votre première offre","Your first job")}</h2>
      <p>${t("Ajoutez une offre pour analyser le poste et préparer vos documents.","Add a job to evaluate it and prepare your documents.")}</p>
      <button class="primary" id="first">${addText}</button></div>`;
    $("first").onclick=$("add").onclick;
    return;
  }
  const {job:j,tracking:a,evaluation:v,package:p}=data;
  const meta=[j.company,j.location,label(j.locale),label(j.work_arrangement),label(j.employment_type)];
  if(j.salary_text)meta.push(j.salary_text);
  else if(j.salary_min!=null || j.salary_max!=null)meta.push([j.salary_min,j.salary_max].filter(n=>n!=null).join(" – ")+" "+j.currency+" "+(j.salary_period||""));
  const locked=a.submitted_at || a.state==="archive";
  $("details").innerHTML=`<div class="top"><div class="row">
    <span class="avatar tone${j.id%4}">${esc(j.company.slice(0,2).toUpperCase())}</span>
    <div><h2>${esc(j.title)}</h2><div class="meta">${esc(meta.filter(Boolean).join(" · "))}</div></div></div>
    <div class="bar">${badge(a.state)}<a id="source" target="_blank" rel="noopener noreferrer">${t("Offre originale","Original posting")} ↗</a></div>
    <div class="actions"><button class="primary" id="evaluate">${t("Évaluer","Evaluate")} · ${t("simulation","mock")}</button>
    ${locked?"":`<button id="generate">${t("Générer les documents","Generate documents")}</button>`}</div></div>
    <nav>${tabNames.map((name,i)=>`<button class="${i===tab?"active":""}">${name}</button>`).join("")}</nav>
    <section class="pane" id="pane"></section>`;
  if(/^https?:\/\//i.test(j.source_url))$("source").href=j.source_url;
  if(/^https:\/\//i.test(j.application_url)){
    const apply=$("source").cloneNode(false);
    apply.id="applicationLink";apply.href=j.application_url;
    apply.textContent=t("Lien de candidature","Application link")+" ↗";
    $("source").after(apply);
  }
  $("evaluate").onclick=()=>act("/evaluate",{},1);
  if(!locked)$("generate").onclick=()=>act("/generate",{},2);
  document.querySelectorAll("nav button").forEach((b,i)=>b.onclick=()=>{
    if(safeLeave()){dirty=false;tab=i;render();}
  });
  if(tab===0)$("pane").innerHTML=`<h3>Description</h3><div class="description">${esc(j.description)}</div>`;
  if(tab===1)analysis(v);
  if(tab===2)editor(p,locked);
  if(tab===3)tracking(a,p);
}
function analysis(v){
  if(!v){$("pane").textContent=t("Lancez une évaluation simulée.","Run a mock evaluation.");return;}
  $("pane").innerHTML=`<h2>${v.score==null?esc(label(v.status)):Number(v.score)+" / 100"} · ${esc(label(v.decision))}</h2>
    <p class="help">${t("Simulation locale. Vérifiez les exigences et l’admissibilité.","Local simulation. Verify requirements and eligibility.")}</p>
    ${v.flags.length?`<div class="note">${esc(v.flags.map(label).join(" · "))}</div>`:""}
    ${Object.entries(v.ratings).map(([k,n])=>`<div class="metric"><span>${esc(label(k))}</span><progress max="100" value="${Number(n)}"></progress>${Number(n)}</div>`).join("")}
    ${v.requirements.map(r=>`<h3>${esc(label(r.kind))} · ${esc(label(r.match))}</h3><p>${esc(r.excerpt)}</p><small>${esc(r.fact_ids.join(", "))}</small>`).join("")}`;
}
function editor(p,locked){
  if(!p){$("pane").textContent=t("Générez un CV et deux lettres pour commencer.","Generate a résumé and two letters to begin.");return;}
  const canEdit=p.current && !locked;
  $("pane").innerHTML=`<div class="bar"><select aria-label="Document" id="file">${options(Object.keys(p.files),file)}</select>
    <a class="download" download href="${url()}/files/${file}">↓ ${t("Télécharger","Download")}</a></div>
    <p class="note">${p.current?t("Simulation · Ne pas envoyer · Révision obligatoire","Mock · Do not submit · Review required"):t("Ancienne version. Régénérez les documents.","Old version. Regenerate documents.")} · ${esc(label(p.primary))}</p>
    ${p.cv_available?`<a download href="/api/preparation/cv/${esc(p.cv)}">↓ CV · ${esc(p.cv)} (PDF)</a>`:t("CV PDF manquant","Missing PDF résumé")}
    <textarea id="editor" aria-label="Document" ${canEdit?"":"readonly"}></textarea>
    <div class="bar actions"><span id="words" class="help"></span>${canEdit?`<button class="primary" id="save">${t("Enregistrer","Save edits")}</button>`:""}</div>`;
  $("file").onchange=e=>{
    if(!safeLeave()){e.target.value=file;return;}
    file=e.target.value;dirty=false;editor(p,locked);
  };
  const input=$("editor");
  input.value=p.files[file];
  input.oninput=()=>{
    dirty=input.value!==p.files[file];
    const count=input.value.replace(/^SIMULATION .*\n/,"").match(/\S+/g)?.length||0;
    $("words").textContent=count+(file==="resume.txt"?"":" / 159")+" "+t("mots","words")+(dirty?t(" · Non enregistré"," · Unsaved"):"");
    document.querySelector(".download").hidden=dirty;
  };
  input.oninput();
  if(canEdit)$("save").onclick=()=>act("/files/"+file,{version:p.version,body:input.value},2,"PUT");
}
function tracking(a,p){
  $("pane").innerHTML=`<form id="track"><label>${t("Statut","Status")}
    <select id="state">${options([a.state,...data.transitions],a.state)}</select></label>
    <label>${t("Prochaine étape","Next action")}<input id="next" maxlength="300"></label>
    <label>${t("Échéance","Due date")}<input id="due" type="date"></label>
    <small>${t("Suivi manuel uniquement. Aucun envoi.","Manual tracking only. Nothing is sent.")}</small>
    <button class="primary">${t("Mettre à jour","Update tracking")}</button></form>
    <h3>${t("Historique","History")}</h3>${data.events.map(e=>`<div class="bar history">${badge(e.new_state)}<time>${esc(e.timestamp)} UTC</time></div>`).join("")}`;
  $("next").value=a.next_action||"";$("due").value=a.due_date||"";
  $("track").onsubmit=e=>{
    e.preventDefault();
    const state=$("state").value;
    const prompt=state==="approved"?t("Avez-vous vérifié et approuvé cette version et ses faits?","Have you verified and approved this version and its claims?"):
      t("Confirmez-vous avoir déjà envoyé la candidature vous-même?","Confirm you already submitted this application yourself.");
    const needs=state!==a.state && ["approved","submitted"].includes(state);
    if(needs && !confirm(prompt))return;
    act("/tracking",{state,version:p?.version,confirmed:needs,next_action:$("next").value,due_date:$("due").value||null},3);
  };
}
refresh(null,0).catch(err=>notify(err.message));
