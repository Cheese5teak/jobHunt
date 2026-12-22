"use strict";
const assistDialog=$("assistant");
const assistPath="/api/assist/";
const sessionLabels={
  prepared:t("Préparée","Prepared"),opened:t("Ouverture","Opening"),partial:t("Remplissage partiel","Partially filled"),
  input:t("Réponses à vérifier","Needs input"),blocked:t("Ouverture bloquée","Blocked"),
  interrupted:t("Session interrompue","Interrupted"),handoff:t("Simulation vérifiée","Practice reviewed"),
  skipped:t("Passée","Skipped")
};
let assistantBusy=false;
function assistError(error){
  if(assistDialog.open)$("assistError").textContent=error.message;
  else notify(error.message);
}
async function openAssistant(job){
  try{
    const info=await api(assistPath+job);
    renderAssistant(info);
    if(!assistDialog.open)assistDialog.showModal();
    assistDialog.scrollTop=0;
  }catch(error){assistError(error);}
}
function renderAssistant(info){
  const {job_id:job,company,title,destination,labels:fields,answers,session,active}=info;
  const name=k=>fields[k]?.[+en]||t("Champ inconnu","Unknown field");
  const done=session.status==="handoff";
  const canFinish=active && ["partial","input"].includes(session.status);
  const next=active?t("Vérifiez les valeurs dans Edge. Répondez vous-même aux questions restantes.","Check the values in Edge. Handle remaining questions yourself."):
    done?t("Vérification terminée. Aucun envoi.","Review complete. Nothing was submitted."):
    session.status==="blocked"?t("Vérifiez l’installation de Playwright et Edge.","Check the Playwright and Edge installation."):
    t("Vérifiez vos réponses et la lettre avant d’ouvrir la simulation.","Check your answers and letter before opening the practice form.");
  assistDialog.innerHTML=`<div class="bar"><h2>${esc(title)}</h2><button id="leaveAssist">×</button></div>
    <p>${esc(company)} · ${sessionLabels[session.status]}</p>
    <div class="note">${t("Simulation locale uniquement · Aucun envoi","Local practice only · No submission")}<br>${esc(destination)}</div>
    <p>${esc(next)}</p>
    <p><b>CV · ${esc(info.cv)}</b> · ${info.has_cv?"PDF":t("Absent, pièce jointe désactivée","Missing, attachment disabled")}</p>
    <details><summary>${t("Réponses personnelles","Private answers")}</summary>
    <form id="answerForm" autocomplete="off">
    ${Object.keys(fields).filter(k=>!["cv","letter","question","agreement"].includes(k)).map(k=>{
      const choices=info.options[k];
      const input=choices?`<select name="${k}"><option value="">—</option>${options(choices,answers[k])}</select>`:
        fields[k][2]==="textarea"?`<textarea name="${k}" maxlength="4000">${esc(answers[k])}</textarea>`:
        `<input name="${k}" type="${fields[k][2]}" value="${esc(answers[k])}" maxlength="4000">`;
      return `<label>${esc(name(k))}${input}</label>`;
    }).join("")}
    <label class="auto wide"><input type="checkbox" required>${t("Je confirme toutes les réponses saisies.","I confirm every entered answer.")}</label>
    <button class="wide" ${active?"disabled":""}>${t("Enregistrer localement","Save locally")}</button></form></details>
    <h3>${t("Lettre à vérifier","Review cover letter")}</h3>
    <textarea readonly rows="8" aria-label="Letter">${esc(info.letter)}</textarea>
    <h3>${t("Champs préremplis","Prefilled fields")}</h3>
    <p>${esc(session.completed.map(name).join(" · ")||"—")}</p>
    <h3>${t("À compléter manuellement","Manual questions")}</h3>
    <p>${esc(session.unresolved.map(name).join(" · ")||"—")}</p>
    <p id="assistError" role="alert"></p>
    <div class="actions">
    ${!active&&!done?`<button class="primary" id="startAssist">${t("Lettre vérifiée · Ouvrir Edge","Letter reviewed · Open Edge")}</button>`:""}
    ${canFinish?`<button class="primary" id="finishAssist">${t("Simulation vérifiée et suivante","Finish practice and next")}</button>`:""}
    <button id="checkAssist">${t("Actualiser","Refresh")}</button>
    <button id="skipAssist">${done?t("Suivante","Next"):t("Passer et suivante","Skip and next")}</button>
    </div>`;
  $("leaveAssist").onclick=()=>assistDialog.close();
  $("checkAssist").onclick=()=>openAssistant(job);
  async function perform(action){
    if(assistantBusy)return;
    assistantBusy=true;
    const buttons=assistDialog.querySelectorAll("button:enabled");
    buttons.forEach(b=>b.disabled=true);
    try{await action();}
    catch(error){assistError(error);}
    finally{assistantBusy=false;buttons.forEach(b=>b.disabled=false);}
  }
  $("answerForm").oninput=()=>{
    if($("startAssist"))$("startAssist").disabled=true;
  };
  $("answerForm").onsubmit=e=>{
    e.preventDefault();
    if(active)return;
    const values=Object.fromEntries([...new FormData(e.target)].filter(([,v])=>v.trim()));
    perform(async()=>{
      await api(assistPath+"answers",{confirmed:true,answers:values},"PUT");
      await openAssistant(job);
    });
  };
  if($("startAssist"))$("startAssist").onclick=()=>perform(async()=>{
    if(!confirm(t("Ouvrir uniquement le formulaire local avec ces réponses et la lettre vérifiée?","Open only the local practice form with these answers and the reviewed letter?")))return;
    renderAssistant(await api(assistPath+job+"/open",{version:info.version,confirmed:true}));
  });
  async function advance(confirmed){
    if(confirmed&&!confirm(t("Avez-vous vérifié le formulaire local? Aucun envoi ne sera enregistré.","Did you review the local form? This does not record submission.")))return;
    if(!done)await api(assistPath+job+"/finish",{version:info.version,confirmed});
    const rows=visibleQueue();
    const nextJob=rows.slice(rows.findIndex(r=>r.id===job)+1).find(r=>r.letters && !["skipped","handoff"].includes(r.assistant?.status));
    if(nextJob)await openAssistant(nextJob.id);
    else assistDialog.close();
  }
  $("skipAssist").onclick=()=>perform(()=>advance(false));
  if($("finishAssist"))$("finishAssist").onclick=()=>perform(()=>advance(true));
}
assistDialog.onclose=()=>{assistDialog.replaceChildren();if($("preparation").open)loadQueue().catch(assistError);};
