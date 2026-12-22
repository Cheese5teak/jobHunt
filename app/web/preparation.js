"use strict";
Object.assign(labels,{
  high:"Priorité haute|High priority",standard:"Priorité normale|Standard priority",
  stretch:"Poste ambitieux|Stretch opportunity",input:"À préciser|Needs input",
  incompatible:"Incompatibilité confirmée|Confirmed mismatch",pending:"En attente|Pending",
  deferred:"Différée|Deferred",failed:"Échec|Failed",review:"À réviser|Review drafts",
  missing_cv:"CV PDF manquant|Missing PDF résumé",role_review:"Poste à vérifier|Check role",
  check_credentials:"Certification à vérifier|Check certification",verify_facts:"Faits à vérifier|Verify facts",
  cv_language_conflict:"Langue du CV à préciser|Confirm CV language",processing_failed:"Traitement interrompu|Processing failed",
  missing_files:"Fichiers manquants|Missing files",missing_experience:"Expérience à confirmer|Confirm experience"
});
const queuePath="/api/preparation";
const priorityOrder=["high","standard","stretch","input","incompatible"];
const queueTitle=t("File de préparation","Preparation queue");
$("queueTitle").textContent=queueTitle;
let batchItems=[];
const queueBody=$("queueBody");

async function loadQueue(){
  const {items,cvs}=await api(queuePath);
  const priority=$("priority")?.value;
  const stage=$("stage")?.value;
  batchItems=items.sort((a,b)=>priorityOrder.indexOf(a.priority)-priorityOrder.indexOf(b.priority) || b.score-a.score);
  $("queueTitle").textContent=queueTitle+" · "+items.length;
  queueBody.innerHTML=`<p class="note">${t("Simulation seulement. Aucune candidature ne sera envoyée.","Mock drafts only. No applications will be sent.")}</p>
    <div class="cvGrid">${Object.entries(cvs).map(([lang,exists])=>`<label>
    CV · ${label(lang)} · ${exists?t("Enregistré","Registered"):t("Manquant","Missing")}
    <input type="file" accept=".pdf,application/pdf" data-cv="${lang}"></label>`).join("")}</div>
    <p class="help">${t("PDF privés, 12 Mo maximum. Les originaux restent intacts.","Private PDF copies, up to 12 MB. Originals remain unchanged.")}</p>
    <div class="actions"><select id="priority" aria-label="Priority"><option value="">${t("Toutes les priorités","All priorities")}</option>${options(priorityOrder,priority)}</select>
    <select id="stage" aria-label="Status"><option value="">${t("Toutes les étapes","All stages")}</option>${options(["pending","review","input","deferred","excluded","failed"],stage)}</select>
    <button class="primary" id="batch">${t("Traiter 100 offres","Process next 100")}</button>
    <button id="stretch">${t("Préparer les offres différées","Prepare deferred jobs")}</button>
    <button id="retry">${t("Réessayer les échecs","Retry failed")}</button></div><div id="queueList"></div>`;
  $("priority").onchange=$("stage").onchange=renderQueue;
  $("batch").onclick=()=>runBatch("pending");
  $("stretch").onclick=()=>runBatch("deferred");
  $("retry").onclick=()=>runBatch("failed");
  for(const field of queueBody.querySelectorAll("[data-cv]"))field.onchange=async()=>{
    const pdf=field.files[0];
    if(!pdf||busy||!safeLeave())return;
    if(!/\.pdf$/i.test(pdf.name)||pdf.size>12582912)return notify(t("PDF invalide ou trop volumineux.","Invalid or oversized PDF."));
    busy=true;
    try{
      const response=await fetch(queuePath+"/cv/"+field.dataset.cv,{method:"PUT",body:pdf,
        headers:{"X-Dashboard":"local","Content-Type":"application/pdf"}});
      if(!response.ok)throw Error(t("PDF non valide","Invalid PDF"));
      await refresh(id(),tab);
      notify(t("CV enregistré. Traitez les offres en attente.","CV saved. Process pending jobs."));
    }catch(error){notify(error.message);}finally{busy=false;}
  };
  renderQueue();
}
function visibleQueue(){
  return batchItems.filter(r=>(!$("priority").value||r.priority===$("priority").value)
    &&(!$("stage").value||r.status===$("stage").value));
}
function renderQueue(){
  const rows=visibleQueue();
  $("queueList").innerHTML=rows.map(r=>`<div class="queueRow">
    <div><strong>${esc(r.title)}</strong><br>${esc(r.company)} · ${esc(label(r.locale)||"—")}
    <br><a href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">${t("Offre originale","Original posting")} ↗</a></div>
    <div><b>${r.score==null?"—":Number(r.score)+"/100"} ${esc(label(r.priority))}</b>
    <br>${badge(r.status)} ${badge(r.state)}<br><small>${esc(r.flags.map(label).join(" · "))}</small></div>
    <div>CV ${esc(r.cv)} · ${r.cv_available?"PDF":t("Manquant","Missing")}<br>
    ${t("Lettres","Letters")} · ${r.letters?"FR + EN":"—"}${r.assistant?`<br>${esc(sessionLabels[r.assistant.status])}`:""}</div>
    <div class="queueActions"><button data-open="${r.id}">${r.letters?t("Réviser","Review"):t("Ouvrir","Open")}</button>
    ${r.letters?`<button data-assist="${r.id}">${t("Candidature assistée","Assisted application")}</button>`:""}
    ${["failed","pending","deferred"].includes(r.status)?`<button data-run="${r.id}">${r.status==="failed"?t("Réessayer","Retry"):t("Traiter","Process")}</button>`:""}</div></div>`).join("") ||
    `<p class="empty">${t("Aucune offre à afficher.","No matching jobs.")}</p>`;
  $("queueList").onclick=async e=>{
    if(busy)return;
    const {open,run,assist}=e.target.dataset;
    if(assist && safeLeave())return openAssistant(Number(assist));
    if(run)return runBatch(rows.find(r=>r.id===Number(run)).status,Number(run));
    if(open && safeLeave()){
      const row=rows.find(r=>r.id===Number(open));
      if(row.letters)file=row.locale==="en-CA"?"letter-en-CA.txt":"letter-fr-CA.txt";
      try{
        await select(row.id,row.letters?2:row.score!=null?1:0);
        $("details").scrollIntoView();
      }catch(error){notify(error.message);}
    }
  };
}
async function runBatch(status,one){
  if(busy||!safeLeave())return;
  const ids=one?[one]:visibleQueue().filter(r=>r.status===status).slice(0,100).map(r=>r.id);
  if(!ids.length)return notify(t("Aucune offre admissible dans ce filtre.","No eligible jobs in this filter."));
  busy=true;
  const buttons=queueBody.querySelectorAll("button");
  buttons.forEach(b=>b.disabled=true);
  $("queueTitle").textContent=t("Traitement… ","Processing… ")+ids.length;
  try{
    const result=await api(queuePath,{ids,retry:status==="failed",include_stretch:status==="deferred"});
    await refresh(id(),tab);
    notify(`${t("Traitées","Processed")} · ${result.processed} / ${t("Échecs","Failed")} · ${result.failed}`);
  }catch(error){notify(error.message);}
  finally{busy=false;buttons.forEach(b=>b.disabled=false);$("queueTitle").textContent=queueTitle+" · "+batchItems.length;}
}
$("preparation").ontoggle=()=>{
  if($("preparation").open)loadQueue().catch(error=>notify(error.message));
};
