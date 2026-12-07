#!/usr/bin/env python3
"""Compiled defects in the ITR form-guide must fail behaviour assertions. No tax-law approval, no CA review."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,tempfile
ROOT=Path(__file__).resolve().parent
J='src/main/java/com/taxplatform/startup/'
FE='FormEligibility.java'
SP='SelfServicePreparation.java'
WS='Workspace.java'
variants=[
 ('unknown_becomes_pass',FE,'return "UNKNOWN";','return "PASS";'),
 ('definite_bar_loses_to_unknown',FE,'String status = failed ? "NOT_ELIGIBLE" : unknown ? "UNDETERMINED" : "ELIGIBLE";','String status = unknown ? "UNDETERMINED" : failed ? "NOT_ELIGIBLE" : "ELIGIBLE";'),
 ('simple_forms_allow_three_house_properties',FE,'"NONE", "ONE", "TWO");','"NONE", "ONE", "TWO", "MORE_THAN_TWO");'),
 ('agricultural_limit_removed',FE,'"NONE", "UP_TO_5000");','"NONE", "UP_TO_5000", "ABOVE_5000");'),
 ('director_bar_dropped',FE,'            rule(p + "DIRECTOR", form, "director", form + " cannot be used by a company director.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");\n',''),
 ('rnor_allowed_in_simple_forms',FE,'RNOR and non-residents cannot use it.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "ROR");','RNOR and non-residents cannot use it.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "ROR", "RNOR");'),
 ('income_ceiling_inverted',FE,'up to ₹1.25 lakh.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "NO");','up to ₹1.25 lakh.", form.equals("ITR-1") ? "P1,P3" : "P1,P4", "YES");'),
 ('itr4_accepts_regular_business',FE,'"P1,P4", "PRESUMPTIVE_ONLY");','"P1,P4", "PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER");'),
 ('itr3_accepts_no_business',FE,'"P1,P6", "PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER");','"P1,P6", "PRESUMPTIVE_ONLY", "REGULAR_OR_OTHER", "NONE");'),
 ('itr4_barred_by_194n_again',FE,'        rule("ITR1.TDS_194N", "ITR-1", "tds_194n", "ITR-1 cannot be used when tax was deducted under section 194N.", "P1,P3", "NO");\n','        rule("ITR1.TDS_194N", "ITR-1", "tds_194n", "ITR-1 cannot be used when tax was deducted under section 194N.", "P1,P3", "NO");\n        rule("ITR4.TDS_194N", "ITR-4", "tds_194n", "ITR-4 cannot be used when tax was deducted under section 194N.", "E", "NO");\n'),
 ('conflict_unknown_fact_counts_as_absent',FE,'        if (value.equals("UNKNOWN")) {\n            return null;\n        }\n        return switch (fact) {','        if (value.equals("UNKNOWN")) {\n            return Boolean.FALSE;\n        }\n        return switch (fact) {'),
 ('conflict_unknown_scope_answer_counts_as_no',FE,'            if (!"YES".equals(answer) && !"NO".equals(answer)) {\n                continue;\n            }','            if (answer == null) {\n                continue;\n            }'),
 ('conflict_loss_question_contradicted_by_scope_yes',FE,'new Link("loss_adjustment", "NO_ONLY",','new Link("loss_adjustment", "TWO_WAY",'),
 ('conflict_salary_only_ignores_house_property',FE,'List.of("business_profession", "capital_gains", "house_property", "agricultural_income", "winnings", "virtual_digital_assets", "foreign_income")));','List.of("business_profession", "capital_gains", "agricultural_income", "winnings", "virtual_digital_assets", "foreign_income")));'),
 ('conflict_task_not_added',SP,'        if(!conflicts.isEmpty())add(tasks,"declarations_consistent",false,"Your ITR scope answers and your Which ITR form declarations contradict each other on "+conflicts.size()+(conflicts.size()==1?" point":" points")+": "+String.join(", ",conflicts.stream().map(c->((String)c.get("scope_question")).replace(\'_\',\' \')).toList())+". Correct whichever is wrong. Nothing is changed for you.");\n',''),
 ('conflict_task_reported_done',SP,'add(tasks,"declarations_consistent",false,','add(tasks,"declarations_consistent",true,'),
 ('conflict_hidden_from_readiness',SP,'out.put("declaration_conflicts",conflicts);','out.put("declaration_conflicts",List.of());'),
 ('conflict_hidden_from_form_tab',WS,'out.put("scope_conflicts",FormEligibility.conflicts(scope==null?null:Json.map(scope.get("answers")),FormEligibility.saved(row)));','out.put("scope_conflicts",List.of());'),
 ('itr1_194n_bar_dropped',FE,'        rule("ITR1.TDS_194N", "ITR-1", "tds_194n", "ITR-1 cannot be used when tax was deducted under section 194N.", "P1,P3", "NO");\n',''),
 ('eligible_primary_form_not_suggested',FE,'if (first.equals("ELIGIBLE")) {','if (false) {'),
 ('broader_form_suggested_while_simpler_unknown',FE,'} else if (first.equals("NOT_ELIGIBLE") && statusOf(forms, fallback).equals("ELIGIBLE")) {','} else if (!first.equals("ELIGIBLE") && statusOf(forms, fallback).equals("ELIGIBLE")) {'),
 ('non_individual_still_assessed',FE,'if (checked.get("individual").equals("NO")) {','if (false) {'),
 ('starter_scope_ignores_house_property',FE,'suggestion.get("form").equals("ITR-1") && facts.get("house_property").equals("NONE")','suggestion.get("form").equals("ITR-1")'),
 ('parser_accepts_extra_keys',FE,'!input.keySet().equals(FACTS.keySet())','!input.keySet().containsAll(FACTS.keySet())'),
 ('parser_accepts_unlisted_values',FE,' || !fact.options().containsKey(text)',''),
 ('explicit_review_flag_ignored',FE,'if (!Workspace.flag(body, "facts_reviewed")) {','if (false) {'),
 ('period_not_checked',FE,'if (!Workspace.text(body, "period", 1, 32).equals(PERIOD)) {','if (false) {'),
 ('official_check_flag_cleared',FE,'out.put("official_instruction_check_required", true);\n        out.put("statutory_form_eligibility_approved", false);','out.put("official_instruction_check_required", false);\n        out.put("statutory_form_eligibility_approved", false);'),
 ('statutory_approval_flag_set',FE,'out.put("statutory_form_eligibility_approved", false);','out.put("statutory_form_eligibility_approved", true);'),
 ('reviewer_approvals_overstated',FE,'review.put("reviewer_cases_approved", 0L);','review.put("reviewer_cases_approved", 12L);'),
 ('public_guide_claims_storage',FE,'out.put("stored", false);','out.put("stored", true);'),
 ('filing_flag_set',FE,'out.put("filing_available", false);','out.put("filing_available", true);'),
 ('stale_revision_and_archive_checks_removed','Workspace.java','revision(row,number(body,"expected_revision"));if(Boolean.TRUE.equals(row.get("archived")))throw new Problem(409,"CASE_ARCHIVED");Map<String,Object> preparation=tools(row);preparation.put("form_facts"','Map<String,Object> preparation=tools(row);preparation.put("form_facts"'),
 ('form_replay_ignored','Workspace.java','var prior=replay(state,actor,body,"form-facts",caseId);if(prior!=null)return prior;',''),
 ('readiness_summary_removed','SelfServicePreparation.java','out.put("form_guidance",FormEligibility.summary(row));','')]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before={str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'src').rglob('*.java'))};results=[]
libs=[ROOT.parent/'java_result_safety/build/tax-result-safety-0.1.4.jar',ROOT.parent/'tax_engine/build/tax-planner-workbench-0.1.0.jar',ROOT.parent/'local_app/build/tax-preparation-local-demo-0.4.0.jar']
for name,file,old,new in variants:
 with tempfile.TemporaryDirectory(prefix='form-defect-') as temporary:
  folder=Path(temporary);shutil.copytree(ROOT/'src',folder/'src');target=folder/J/file;s=target.read_text(encoding='utf-8');assert s.count(old)==1,(name,s.count(old));target.write_text(s.replace(old,new),encoding='utf-8');classes=folder/'classes';classes.mkdir()
  sources=[*sorted((folder/'src/main/java').rglob('*.java')),folder/'src/test/java/com/taxplatform/startup/FormEligibilityTests.java']
  compile=subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','--release','17','--add-modules','jdk.httpserver','-encoding','UTF-8','-proc:none','-Xlint:all','-Werror','-cp',str(ROOT/'build/dependency-classes'),'-d',str(classes),*map(str,sources)],capture_output=True,text=True,timeout=90)
  if compile.returncode:raise RuntimeError('Compile failure is not behavioral evidence: '+name+'\n'+compile.stdout+compile.stderr)
  run=subprocess.run(['java','--add-modules','jdk.httpserver','-cp',os.pathsep.join(map(str,[classes,ROOT/'src/main/resources',*libs])),'com.taxplatform.startup.FormEligibilityTests'],capture_output=True,text=True,timeout=120)
  if run.returncode==0 or 'AssertionError' not in run.stderr:raise RuntimeError('Expected assertion failure missing: '+name+'\n'+run.stdout+run.stderr)
  results.append({'name':name,'compiled':True,'behavioral_assertion_failed':True});print('Detected '+name,flush=True)
assert before=={str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'src').rglob('*.java'))}
report={'form_compiled_defects':len(results),'form_detected_defects':len(results),'source_preserved':True,'inputs':before,'variants':results,'tax_law_approved':False,'security_certification':False}
(ROOT/'build/form_mutation_results.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='inputs'},indent=2))
