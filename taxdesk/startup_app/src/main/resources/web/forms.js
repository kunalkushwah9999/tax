/* ITR form-applicability guidance. Declarations only: no tax values, no approval, no filing.
   Loaded before app.js and uses its globals (node, section, select, check, button, table, notice, api, mutate, openCase, ui) at call time.
   Every string from the service is rendered with textContent. */
const formStatusText={ELIGIBLE:'No bar found',NOT_ELIGIBLE:'Blocked',UNDETERMINED:'Needs more answers',NOT_ASSESSED:'Not assessed'};
const formSuggestionText={NEEDS_INFORMATION:'More answers needed',OUT_OF_SCOPE_NOT_INDIVIDUAL:'Outside this guide'};
function formLabelMap(catalog){return Object.fromEntries(catalog.facts.map(f=>[f.key,f.label]));}
function formNames(keys,labels){return keys.map(k=>labels[k]||k).join(' · ');}
function formControls(catalog,facts){
 const form=node('form','form-grid'),inputs={};
 for(const f of catalog.facts){const control=select(f.label,f.options.map(o=>[o.value,o.label]),facts[f.key]);inputs[f.key]=control.input;if(f.help)control.label.append(node('small','muted',f.help));form.append(control.label);}
 return {form,read:()=>Object.fromEntries(Object.entries(inputs).map(([key,input])=>[key,input.value]))};
}
function formResultNode(result,catalog){
 const labels=formLabelMap(catalog),box=node('div','form-result'),s=result.suggestion,head=node('div','form-suggestion '+(s.form?'good':'wait'));
 head.setAttribute('role','status');
 head.append(node('strong','',s.form?'Suggested form: '+s.form:(formSuggestionText[s.status]||s.status)),node('span','',s.reasons.join(' ')));
 if(s.needs_information.length)head.append(node('span','','Still needed: '+formNames(s.needs_information,labels)));
 head.append(node('span','muted','A suggestion from your answers only, pending independent review. It is not tax advice, a CA opinion or a filing.'));
 box.append(head,table(['Form','On your answers','Why'],result.forms.map(f=>[f.form,formStatusText[f.status]||f.status,f.blocking_facts.length?'Blocked by: '+formNames(f.blocking_facts,labels):f.missing_facts.length?'Answer: '+formNames(f.missing_facts,labels):'—'])),node('p','muted',result.starter_pack.note));
 const why=node('details');why.append(node('summary','','Rule-by-rule check'),table(['Form','Rule','Result','Basis'],result.forms.flatMap(f=>f.rules.map(r=>[f.form,r.message,r.result,r.basis.join(', ')]))));
 const limits=node('details'),notes=node('ul'),sources=node('ul');
 for(const text of [...result.disclaimers,...result.open_review_points])notes.append(node('li','',text));
 for(const src of catalog.sources){const li=node('li');if(src.url){const link=node('a','',src.code+' · '+src.title);link.href=src.url;link.target='_blank';link.rel='noopener noreferrer';li.append(link,document.createTextNode(' ('+src.kind.replaceAll('_',' ').toLowerCase()+')'));}else li.append(document.createTextNode(src.code+' · '+src.title));sources.append(li);}
 limits.append(node('summary','','Limits of this guide and where the rules came from'),notes,node('p','muted','Sources used for the rules:'),sources);
 box.append(why,limits);return box;
}
async function previewFormGuide(catalog,facts,slot){
 try{const result=await api('/api/form-guide',{method:'POST',body:{facts}});slot.replaceChildren(formResultNode(result,catalog));}
 catch(e){notice(e.message,true);}
}
async function mountPublicFormGuide(){
 const box=document.getElementById('form-guide-box');if(!box)return;
 try{
  const catalog=await api('/api/form-guide'),controls=formControls(catalog,Object.fromEntries(catalog.facts.map(f=>[f.key,'UNKNOWN']))),slot=node('div','form-result-slot'),run=button('Check which form fits',()=>{});
  run.type='submit';controls.form.append(run);controls.form.addEventListener('submit',e=>{e.preventDefault();previewFormGuide(catalog,controls.read(),slot);});
  box.replaceChildren(controls.form,slot);
 }catch{box.replaceChildren(node('p','muted','The form guide could not be loaded. Refresh and try again.'));}
}
function formConflictNode(conflicts){
 const box=node('div','form-result form-conflicts'),head=node('div','form-suggestion wait'),list=node('ul');
 head.setAttribute('role','status');
 head.append(node('strong','','Your ITR scope answers and these declarations disagree'),node('span','muted','Nothing was changed for you. Correct whichever is wrong, then save again. Unknown answers never count as a disagreement.'));
 for(const c of conflicts)list.append(node('li','',c.message));
 head.append(list);box.append(head);return box;
}
async function renderFormEligibility(box){
 const c=ui.case,data=await api('/api/cases/'+c.id+'/form-eligibility'),catalog=data.catalog;
 box.append(section('Which ITR form fits you?','Answer from your own records. This is guidance for choosing a form, not a CA opinion, a return or a tax figure. Independent review of the rules is still pending, so check the official instructions before you choose a form.'));
 if(data.scope_conflicts&&data.scope_conflicts.length)box.append(formConflictNode(data.scope_conflicts));
 const card=section('Your declarations',data.declared?'Saved declarations are shown. Change them and save again if your facts change.':'Nothing is saved yet. Unknown answers keep every form open.'),controls=formControls(catalog,data.facts),slot=node('div','form-result-slot'),consent=check('I reviewed these declarations against my own records. Unknown answers remain unknown.'),save=button('Save declarations',()=>{}),preview=button('Preview without saving',()=>previewFormGuide(catalog,controls.read(),slot),'secondary');
 save.type='submit';controls.form.append(consent.label,save,preview);
 controls.form.addEventListener('submit',e=>{e.preventDefault();mutate('/api/cases/'+c.id+'/form-eligibility',{request_id:crypto.randomUUID(),expected_revision:c.revision,period:catalog.period,facts:controls.read(),facts_reviewed:consent.input.checked},()=>openCase(c.id,'forms'));});
 slot.append(formResultNode(data,catalog));card.append(controls.form,slot);box.append(card);
 if(c.archived)box.querySelectorAll('input,select,button').forEach(x=>x.disabled=true);
}
document.addEventListener('DOMContentLoaded',mountPublicFormGuide);
