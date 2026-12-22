"use strict";
const discovery = $("discoveryBody");
let filterOverrides={};
const diagnosticLabels={
  no_content:t("Réponse vide de Gmail · résultats à confirmer","Gmail returned no content · results unconfirmed"),
  query:t("Requête et libellés","Query and labels"),senders:t("Après expéditeur","After sender filter"),
  subjects:t("Après objet","After subject filter"),incremental:t("Depuis le dernier passage","Incremental window"),
  matched:t("Messages trouvés","Matching messages"),seen:t("Déjà traités","Already processed"),
  fetched:t("Messages lus","Messages read"),rejected:t("En-têtes écartés","Rejected headers"),
  unsupported:t("Formats inconnus","Unsupported templates"),malformed:t("Erreurs de lecture","Parsing failures"),
  listings:t("Offres extraites","Extracted jobs"),incomplete:t("Extraits incomplets","Incomplete listings")
};
function stages(values){
  return Object.entries(values).map(([k,n])=>`<span class="badge">${esc(diagnosticLabels[k])}${k==="no_content"?"":" · "+Number(n)}</span>`).join("");
}
$("discoveryTitle").textContent=t("Découverte · Alertes Gmail","Discovery · Gmail alerts");
const connectionText={
  disabled:t("Désactivé","Disabled"), missing_client:t("Identifiants manquants","Missing credentials"),
  connect:t("Connexion requise","Authorization required"),authorized:t("Autorisation enregistrée","Authorization saved")
};
async function loadDiscovery(){
  const {connection,updated,report,leads}=await api("/api/discovery");
  const counts=[
    [t("Nouvelles pistes","New leads"),report.new],[t("Offres importées","Jobs imported"),report.imported],
    [t("Doublons ignorés","Duplicates skipped"),report.duplicates],[t("À compléter","Incomplete leads"),leads.length]
  ];
  discovery.innerHTML=`<div class="bar"><div><strong>Gmail · ${connectionText[connection]}</strong>
    <p class="help">${t("Dernière synchronisation","Last sync")} · ${updated?new Date(updated).toLocaleString(document.documentElement.lang):"—"}</p></div>
    <button id="sync" class="primary" ${connection==="authorized"?"data-enabled":"disabled"}>${t("Découvrir des offres","Discover jobs")}</button></div>
    ${connection==="authorized"?"":`<p class="note">${t("Configuration facultative dans README.md. Import manuel toujours disponible.","Optional setup in README.md. Manual import remains available.")}</p>`}
    <div class="actions">${counts.map(([name,value])=>`<span class="badge">${name} · ${value}</span>`).join("")}</div>
    ${report.errors.map(e=>`<p class="note">${esc(e)}</p>`).join("")}
    ${report.stages?`<h3>${t("Dernière analyse","Last scan")}</h3><div class="actions">${stages(report.stages)}</div>`:""}
    <details><summary>${t("Filtres et diagnostic","Filters and diagnostics")}</summary>
      <p class="help">${t("Modifications pour cette page seulement. Aperçu sans lire les messages.","Overrides apply to this page only. Preview reads no message bodies.")}</p>
      <label>${t("Requête Gmail","Gmail query")}<input id="gmailQ" placeholder=".env" maxlength="1024"></label>
      <label>${t("Identifiants de libellés","Label IDs")}<input id="gmailL" placeholder=".env" maxlength="500"></label>
      <label class="auto"><input type="checkbox" id="noLabels">${t("Sans filtre de libellé","Ignore label IDs")}</label>
      <button id="previewGmail" ${connection==="authorized"?"":"disabled"}>${t("Compter les messages","Preview counts")}</button>
      <div id="counts" class="actions" role="status"></div>
    </details><div id="leads"></div>`;
  $("gmailQ").value=filterOverrides.query||"";
  $("gmailL").value=filterOverrides.labels||"";
  $("noLabels").checked=filterOverrides.labels==="";
  function filters(){
    filterOverrides={query:$("gmailQ").value,labels:$("noLabels").checked?"":$("gmailL").value.trim()||null};
    return filterOverrides;
  }
  $("previewGmail").onclick=async()=>{
    $("counts").textContent=t("Calcul…","Counting…");
    try{$("counts").innerHTML=stages(await api("/api/discovery/preview",filters()));}
    catch(error){$("counts").textContent=error.message;}
  };
  $("sync").onclick=()=>runDiscovery("/api/discovery/sync",filters());
  for(const lead of leads){
    const summary=document.createElement("details");
    summary.innerHTML=`<summary>${esc([lead.fields.title,lead.fields.company_name,lead.fields.location,
      lead.source].filter(Boolean).join(" · "))}</summary>`;
    summary.ontoggle=()=>{
      if(summary.open && !summary.querySelector("form"))openLead(summary,lead);
    };
    $("leads").append(summary);
  }
}
function openLead(node,lead){
  const f=lead.fields;
  const form=document.createElement("form");
  const names={title:t("Titre","Title"),company_name:t("Entreprise","Company"),location:label("location"),
    language:label("language"),salary:t("Salaire","Salary"),original_url:t("Lien original","Original link"),
    application_url:t("Lien de candidature","Application link")};
  form.innerHTML=`<div class="bar wide"><small>${esc(new Date(lead.discovered_at).toLocaleString(document.documentElement.lang))}</small>
    ${f.original_url?`<a href="${esc(f.original_url)}" target="_blank" rel="noopener noreferrer">${t("Voir l’offre","View posting")} ↗</a>`:""}</div>
    <p class="wide help">${t("Champs manquants","Missing fields")} · ${lead.missing.map(k=>names[k]||"Description").join(", ")}</p>
    <p class="wide help">${["original_url","application_url"].map((k,i)=>{
      const kind=i?lead.application_kind:lead.listing_kind;
      return names[k]+" · "+(kind==="board"?t("Babillard","Job board"):kind==="external_unverified"?t("Site externe non vérifié","Unverified external site"):"—");
    }).join(" / ")}</p>
    ${Object.entries(names).map(([k,name])=>`<label class="${k.includes("url")?"wide":""}">${name}
    <input type="${k.includes("url")?"url":"text"}" name="${k}" value="${esc(f[k])}" ${["title","company_name","original_url"].includes(k)?"required":""}></label>`).join("")}
    ${f.snippet?`<p class="help wide">${t("Extrait","Excerpt")} · ${esc(f.snippet)}</p>`:""}
    <label class="wide">${t("Description complète","Full description")}<textarea rows="5" name="description" required>${esc(f.description)}</textarea></label>
    <div class="actions wide"><button class="primary">${t("Importer cette offre","Import job")}</button>
    <button type="button">${t("Enrichir via une API autorisée","Enrich via approved API")}</button></div>`;
  const path="/api/discovery/"+lead.id;
  form.onsubmit=e=>{
    e.preventDefault();
    runDiscovery(path+"/complete",Object.fromEntries([...new FormData(form)].filter(([,v])=>v.trim())));
  };
  form.querySelector("button[type=button]").onclick=()=>runDiscovery(path+"/enrich",{});
  node.append(form);
}
async function runDiscovery(path,input){
  if(busy || !safeLeave())return;
  busy=true;
  const buttons=discovery.querySelectorAll("button");
  buttons.forEach(b=>b.disabled=true);
  $("sync").textContent=t("En cours…","Working…");
  try{
    const result=await api(path+prepareOption(),input);
    dirty=false;
    await loadDiscovery();
    if(result.job_id)$("status").value=$("locale").value=$("search").value="";
    await refresh(result.job_id||id(),result.job_id?0:tab);
    notify(t("Découverte mise à jour","Discovery updated"));
  }catch(error){
    buttons.forEach(b=>b.disabled=false);
    $("sync").disabled=!discovery.querySelector("#sync[data-enabled]");
    $("sync").textContent=t("Découvrir des offres","Discover jobs");
    notify(error.message);
  }finally{busy=false;}
}
$("discovery").ontoggle=()=>{
  if($("discovery").open) loadDiscovery().catch(error=>notify(error.message));
};
