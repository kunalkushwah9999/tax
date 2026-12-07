#!/usr/bin/env python3
"""Read-only engineering integrity and production-gap report. This cannot approve tax or enable live services.

Evidence is split in two groups.
  LOCAL    evidence this machine can regenerate for every build. It must be bound to the current JAR.
  BACKEND  evidence that needs a real MySQL server or the pinned native-worker prerequisites. After a rebuild it may
           still describe an earlier JAR. It is then reported as STALE. Stale evidence never counts as proof that the
           current JAR was verified on that backend, and run.py refuses the MySQL profile until it is current.
"""
from pathlib import Path
import argparse,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[1]
GOLDEN_SHA='e5fcaca1c7364e343f19ae52c7bd1577240a67a3446a508a39525814ccd01924'
ONE_EXPECTED_SKIP={'mysql_http_test_results.json','concurrent_mysql_http_test_results.json','security_local_http_test_results.json','privacy_local_http_test_results.json'}
LOCAL_CHECKS={
 'unit_test_results.json':('startup_unit_groups',27),
 'self_service_test_results.json':('self_service_named_groups',27),
 'workbench_unit_test_results.json':('workbench_named_groups',26),
 'workbench_mutation_results.json':('workbench_detected_defects',8),
 'http_test_results.json':('startup_http_groups',49),
 'https_test_results.json':('https_proxy_groups',13),
 'operations_http_test_results.json':('operations_http_groups',36),
 'workbench_local_http_test_results.json':('workbench_http_groups',24),
 'framed_backup_unit_test_results.json':('framed_backup_unit_groups',8),
 'security_unit_test_results.json':('security_named_groups',20),
 'security_mutation_results.json':('security_detected_defects',10),
 'security_local_http_test_results.json':('security_http_groups',25),
 'privacy_unit_test_results.json':('privacy_unit_groups',15),
 'privacy_local_http_test_results.json':('privacy_http_groups',13),
 'form_unit_test_results.json':('form_named_groups',27),
 'form_mutation_results.json':('form_detected_defects',35),
 'form_local_http_test_results.json':('form_http_groups',13),
 'form_differential_test_results.json':('form_differential_groups',15),
 'client_address_unit_test_results.json':('client_address_unit_groups',13),
 'client_address_mutation_results.json':('client_address_detected_defects',17),
 'client_address_local_http_test_results.json':('client_address_http_groups',8),
 'session_capacity_unit_test_results.json':('session_capacity_unit_groups',6),
 'session_capacity_mutation_results.json':('session_capacity_detected_defects',19),
 'session_capacity_local_http_test_results.json':('session_capacity_http_groups',5),
 'request_limit_unit_test_results.json':('request_limit_unit_groups',22),
 'request_limit_mutation_results.json':('request_limit_detected_defects',67),
 'request_limit_local_http_test_results.json':('request_limit_http_groups',8)}
BACKEND_CHECKS={
 'native_http_test_results.json':('native_http_groups',20),
 'operations_mysql_http_test_results.json':('operations_http_groups',36),
 'operations_concurrent_mysql_http_test_results.json':('operations_http_groups',36),
 'mysql_http_test_results.json':('startup_http_groups',49),
 'mysql_test_results.json':('mysql_named_groups',20),
 'mysql_restore_test_results.json':('mysql_restore_groups',9),
 'concurrent_mysql_http_test_results.json':('startup_http_groups',49),
 'concurrent_mysql_test_results.json':('concurrent_mysql_named_groups',28),
 'concurrent_restore_test_results.json':('concurrent_restore_groups',10),
 'workbench_mysql_http_test_results.json':('workbench_http_groups',24),
 'workbench_mysql_concurrent_http_test_results.json':('workbench_http_groups',24),
 'security_mysql_http_test_results.json':('security_http_groups',25),
 'security_mysql_concurrent_http_test_results.json':('security_http_groups',25),
 'privacy_mysql_http_test_results.json':('privacy_http_groups',13),
 'privacy_mysql_concurrent_http_test_results.json':('privacy_http_groups',13)}
BROWSER='browser_test_results.json'
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def load(name):
 try:return json.loads((ROOT/'build'/name).read_text(encoding='utf-8'))
 except (OSError,ValueError):return None
def sources_changed(report):
 return [source for field in ['inputs','source_inputs','test_sources'] for source,sha in report.get(field,{}).items() if digest(ROOT/source)!=sha]
def content_ok(name,field,count,report):
 return report.get(field)==count and not report.get('failures',0) and not report.get('errors',0) and not report.get('js_errors',[]) and report.get('skipped',0)==(1 if name in ONE_EXPECTED_SKIP else 0)
def reviewer_cases():
 """The shipped reviewer file must stay blank. Real reviewer expectations are imported into a NEW file."""
 problems=[];path=ROOT.parent/'itr_forms'/'reviewer_cases_v1.json'
 try:data=json.loads(path.read_text(encoding='utf-8'));cases=data['cases']
 except (OSError,KeyError,ValueError):return ['ITR_FORM_REVIEWER_CASES_MISSING_OR_INVALID'],0,0
 approved=sum(1 for case in cases if case.get('review',{}).get('decision')=='APPROVED')
 blank=all(value is None for case in cases for value in case.get('expected',{}).values()) and all(case.get('review',{}).get('decision')=='PENDING' for case in cases)
 if len(cases)!=12 or data.get('case_count')!=12:problems.append('ITR_FORM_REVIEWER_CASE_COUNT')
 if approved or data.get('approved_case_count')!=0 or not blank:problems.append('ITR_FORM_REVIEWER_CASES_NOT_BLANK_REQUIRES_REVIEW')
 return problems,len(cases),approved
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',choices=['engineering','production'],default='engineering');args=p.parse_args();problems=[];stale=[];browser_native=None
 try:
  build=json.loads((ROOT/'build/build_results.json').read_text());version=build['version'];jar=ROOT/'build'/('tax-platform-startup-'+version+'.jar');expected=build['jar_sha256']
  if digest(jar)!=expected:problems.append('JAR_HASH_MISMATCH')
  for name,sha in build['inputs'].items():
   if digest(ROOT/name)!=sha:problems.append('SOURCE_OR_RESOURCE_CHANGED:'+name)
  components={'tax-result-safety-0.1.4.jar':'java_result_safety','tax-planner-workbench-0.1.0.jar':'tax_engine','tax-preparation-local-demo-0.4.0.jar':'local_app'}
  for filename,sha in build['components'].items():
   if digest(ROOT.parent/components[filename]/'build'/filename)!=sha:problems.append('COMPONENT_CHANGED:'+filename)
  for name,(field,count) in LOCAL_CHECKS.items():
   report=load(name)
   if report is None:problems.append('FAILED_OR_MISSING_CHECK:'+name);continue
   if not content_ok(name,field,count,report):problems.append('FAILED_OR_MISSING_CHECK:'+name)
   if 'jar_sha256' in report and report['jar_sha256']!=expected:problems.append('TEST_ARTIFACT_MISMATCH:'+name)
   problems.extend('TEST_SOURCE_MISMATCH:'+name+':'+source for source in sources_changed(report))
  report=load(BROWSER)
  if report is None:problems.append('FAILED_OR_MISSING_CHECK:'+BROWSER)
  else:
   browser_native=report.get('native_checks_enabled')
   shape=(browser_native is True and report.get('browser_checks_passed')==45 and report.get('browser_checks_skipped',0)==0) or (browser_native is False and report.get('browser_checks_passed')==43 and report.get('browser_checks_skipped')==2)
   if not shape or report.get('failures',0) or report.get('js_errors',[]):problems.append('FAILED_OR_MISSING_CHECK:'+BROWSER)
   if report.get('jar_sha256')!=expected:problems.append('TEST_ARTIFACT_MISMATCH:'+BROWSER)
   problems.extend('TEST_SOURCE_MISMATCH:'+BROWSER+':'+source for source in sources_changed(report))
  for name,(field,count) in BACKEND_CHECKS.items():
   report=load(name)
   if report is None:stale.append({'file':name,'reason':'MISSING'});continue
   if report.get('jar_sha256')!=expected:stale.append({'file':name,'reason':'DESCRIBES_OTHER_JAR','evidence_jar_sha256':report.get('jar_sha256')});continue
   if sources_changed(report):stale.append({'file':name,'reason':'TEST_SOURCE_CHANGED_AFTER_EVIDENCE'});continue
   if not content_ok(name,field,count,report):problems.append('FAILED_OR_MISSING_CHECK:'+name)
  if digest(ROOT.parent/'golden_cases_v0.json')!=GOLDEN_SHA:problems.append('ORIGINAL_GOLDEN_CORPUS_CHANGED')
  corpus=json.loads((ROOT.parent/'golden_cases_v0.json').read_text());approved=corpus.get('approved_case_count',0)
  if len(corpus['cases'])!=30 or approved!=0:problems.append('GOLDEN_METADATA_REQUIRES_REVIEW')
 except (OSError,KeyError,ValueError) as e:problems.append('MISSING_OR_INVALID_ARTIFACT:'+type(e).__name__);version='unknown';expected='unknown';approved=0
 form_problems,form_cases,form_approved=reviewer_cases();problems.extend(form_problems)
 gates={'independent_tax_rule_release':False,'independent_itr_form_rule_review':False,'full_itr_gst_capital_gains_coverage':False,'authorized_live_filing':False,'live_payment_commercial_release':False,'verified_real_ca_service':False,'production_infrastructure_and_security':False,'measured_100000_user_capacity':False,'production_restore_promotion':False}
 mysql_stale=[item for item in stale if 'mysql' in item['file'] or 'restore' in item['file']]
 output={'version':version,'mode':args.mode,'engineering_checks_ok':not problems,'engineering_issues':problems,'current_jar_sha256':expected,'independent_approved_tax_outputs':approved,
  'itr_form_reviewer_cases':form_cases,'independent_approved_itr_form_cases':form_approved,
  'browser_native_checks_executed':browser_native,
  'backend_evidence':{'current_for_this_jar':not stale,'mysql_evidence_current_for_this_jar':not mysql_stale,'native_evidence_current_for_this_jar':not [item for item in stale if item['file'].startswith('native')],'stale_or_missing':stale,'note':'MySQL and native-worker evidence needs a real MySQL server or the pinned native prerequisites. Stale evidence does not verify this JAR on that backend.'},
  'production_gates':gates,'production_ready':False,'tax_or_filing_authority_created':False,'synthetic_data_only':True};print(json.dumps(output,indent=2));return 0 if args.mode=='engineering' and not problems else 2
if __name__=='__main__':sys.exit(main())
