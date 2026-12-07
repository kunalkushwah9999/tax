#!/usr/bin/env python3
"""Actual HTTP checks for the ITR form-applicability guide: the public stateless check and the case-bound declarations.
These tests cannot approve statutory tax outputs, ITR forms or filings."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess,sys,tempfile,unittest,uuid
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'itr_forms'))
import verifier
H=None
PERIOD='FY2025-26-AY2026-27'
def facts(**override):
 base=dict(individual='YES',residency='ROR',income_above_50_lakh='NO',business_profession='NONE',capital_gains='NONE',losses_carried='NO',house_property='NONE',agricultural_income='NONE',winnings='NO',virtual_digital_assets='NO',foreign_assets='NO',foreign_income='NO',foreign_tax_relief='NO',director='NO',unlisted_equity='NO',esop_deferred_tax='NO',tds_194n='NO')
 base.update(override);return base
class FormEligibilityHttp(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.a=H.Client();cls.a.register('form_customer');cls.b=H.Client();cls.b.register('form_other');cls.staff=H.Client().login('team_staff');cls.admin=H.Client().login('ops_admin');cls.anon=H.Client();cls.anon.bootstrap()
 def setUp(self):self.row=self.a.create('Synthetic form declarations')
 def url(self,row=None):return '/api/cases/'+(row or self.row)['id']+'/form-eligibility'
 def body(self,f=None,**change):return dict(request_id=str(uuid.uuid4()),expected_revision=self.a.case(self.row['id'])['revision'],period=PERIOD,facts=f if f is not None else facts(),facts_reviewed=True)|change
 def save(self,body,status=200,client=None):return (client or self.a).call(self.url(),'POST',body,status=status)[0]
 def revision(self):return self.a.case(self.row['id'])['revision']
 def test_01_public_catalog_needs_no_session_and_matches_the_verifier_domain(self):
  data,_=H.Client().call('/api/form-guide');self.assertEqual(data['period'],PERIOD);self.assertEqual(len(data['facts']),17);self.assertEqual({f['key'] for f in data['facts']},set(verifier.DOMAIN))
  for fact in data['facts']:
   values=[o['value'] for o in fact['options']];self.assertEqual(values[0],'UNKNOWN');self.assertEqual(set(values[1:]),set(verifier.DOMAIN[fact['key']]),fact['key']);self.assertTrue(all(o['label'] for o in fact['options']))
  self.assertEqual((data['review']['independent_review'],data['review']['reviewer_cases_approved'],data['review']['reviewer_cases_total']),('PENDING',0,12));self.assertTrue(data['open_review_points'] and data['disclaimers'] and data['sources'])
 def test_02_public_check_is_stateless_csrf_protected_and_method_strict(self):
  result,_=self.anon.call('/api/form-guide','POST',{'facts':facts()});self.assertEqual(result['suggestion']['form'],'ITR-1');self.assertIs(result['stored'],False);self.assertEqual(verifier.normalise_service_output(result),verifier.evaluate(facts()))
  for flag in ['filing_available','tax_values_released','ca_required_determined','statutory_form_eligibility_approved']:self.assertIs(result[flag],False)
  for override,form in [(dict(business_profession='PRESUMPTIVE_ONLY',tds_194n='YES'),'ITR-4'),(dict(tds_194n='YES'),'ITR-2')]:
   result,_=self.anon.call('/api/form-guide','POST',{'facts':facts(**override)});self.assertEqual(result['suggestion']['form'],form,override);self.assertEqual(verifier.normalise_service_output(result),verifier.evaluate(facts(**override)),override)
  self.anon.call('/api/form-guide','POST',{'facts':facts()},status=403,headers={'X-CSRF-Token':None});self.anon.call('/api/form-guide','POST',{'facts':facts()},status=403,headers={'Origin':'https://malicious.invalid'});self.anon.call('/api/form-guide','POST',{'facts':facts()},status=403,headers={'X-CSRF-Token':'wrong'})
  H.Client().call('/api/form-guide','POST',{'facts':facts()},status=401);self.anon.call('/api/form-guide','PUT',None,status=405);self.anon.call('/api/form-guide','DELETE',None,status=405)
 def test_03_public_check_rejects_bad_shapes_values_and_oversized_bodies(self):
  missing={k:v for k,v in facts().items() if k!='director'}
  for body,code in [({},'UNEXPECTED_FIELDS'),({'facts':facts(),'extra':1},'UNEXPECTED_FIELDS'),({'facts':'ITR-1'},'FORM_FACTS_REQUIRED'),({'facts':{}},'FORM_FACTS_REQUIRED'),({'facts':[]},'FORM_FACTS_REQUIRED'),({'facts':missing},'FORM_FACTS_REQUIRED'),({'facts':{**facts(),'tax_approved':'YES'}},'FORM_FACTS_REQUIRED'),({'facts':facts(director='MAYBE')},'FORM_FACT_VALUE_INVALID'),({'facts':facts(director='yes')},'FORM_FACT_VALUE_INVALID'),({'facts':facts(director=True)},'FORM_FACT_VALUE_INVALID'),({'facts':facts(director=None)},'FORM_FACT_VALUE_INVALID'),({'facts':facts(residency='YES')},'FORM_FACT_VALUE_INVALID')]:self.assertEqual(self.anon.call('/api/form-guide','POST',body,status=400)[0]['status'],code,body)
  self.assertEqual(self.anon.call('/api/form-guide','POST',{'facts':facts(),'pad':'x'*5000},status=413)[0]['status'],'REQUEST_TOO_LARGE');self.anon.call('/api/form-guide','POST',b'{"facts":',status=400,headers={'Content-Type':'application/json'});self.assertEqual(self.anon.call('/api/form-guide','POST',b'{}',status=415)[0]['status'],'JSON_REQUIRED')
 def test_04_every_reviewer_case_over_http_matches_the_independent_verifier(self):
  cases=json.loads((ROOT.parent/'itr_forms/reviewer_cases_v1.json').read_text(encoding='utf-8'));self.assertEqual((cases['case_count'],cases['approved_case_count']),(12,0))
  for case in cases['cases']:
   result,_=self.anon.call('/api/form-guide','POST',{'facts':case['facts']});self.assertEqual(verifier.normalise_service_output(result),verifier.evaluate(case['facts']),case['case_id'])
 def test_05_case_declarations_default_save_and_readiness_summary(self):
  data,_=self.a.call(self.url());self.assertFalse(data['declared']);self.assertEqual(data['suggestion']['status'],'NEEDS_INFORMATION');self.assertEqual(set(data['facts'].values()),{'UNKNOWN'});self.assertEqual(len(data['catalog']['facts']),17);before=self.revision()
  self.assertEqual(self.save(self.body(facts(house_property='TWO')))['status'],'APPLIED');self.assertEqual(self.revision(),before+1)
  data,_=self.a.call(self.url());self.assertTrue(data['declared'] and data['facts_reviewed']);self.assertEqual(data['suggestion']['form'],'ITR-1');self.assertEqual(verifier.normalise_service_output(data),verifier.evaluate(facts(house_property='TWO')))
  readiness,_=self.a.call('/api/cases/'+self.row['id']+'/itr-readiness');summary=readiness['form_guidance'];self.assertEqual((summary['declared'],summary['suggested_form'],summary['independent_review']),(True,'ITR-1','PENDING'));self.assertIs(readiness['scope_is_statutory_form_eligibility'],False);self.assertIs(readiness['tax_values_released'],False);self.assertIs(readiness['filing_available'],False)
  self.assertEqual(self.save(self.body(facts(business_profession='REGULAR_OR_OTHER')))['status'],'APPLIED');self.assertEqual(self.a.call(self.url())[0]['suggestion']['form'],'ITR-3')
 def test_06_case_declarations_reject_incomplete_review_wrong_period_stale_revision_and_bad_facts(self):
  before=self.revision()
  for change,status,code in [({'facts_reviewed':False},400,'FORM_EXPLICIT_FACT_REVIEW_REQUIRED'),({'facts_reviewed':'true'},400,'EXPLICIT_BOOLEAN_REQUIRED'),({'period':'FY2024-25-AY2025-26'},400,'FORM_PERIOD_UNSUPPORTED'),({'expected_revision':before+50},409,'STALE_CASE'),({'tax_approved':True},400,'UNEXPECTED_FIELDS'),({'facts':facts(director='MAYBE')},400,'FORM_FACT_VALUE_INVALID'),({'facts':{}},400,'FORM_FACTS_REQUIRED')]:self.assertEqual(self.save(self.body(**change),status)['status'],code,change)
  self.assertEqual(self.revision(),before);self.assertFalse(self.a.call(self.url())[0]['declared'])
 def test_07_exact_retry_replays_and_a_changed_retry_conflicts(self):
  body=self.body(facts(house_property='ONE'));before=self.revision();first=self.save(body);second=self.save(body);self.assertEqual((first['status'],second['status']),('APPLIED','REPLAYED'));self.assertEqual(self.revision(),before+1)
  self.assertEqual(self.save(dict(body,facts=facts(house_property='TWO')),409)['status'],'IDEMPOTENCY_CONFLICT');self.assertEqual(self.a.call(self.url())[0]['facts']['house_property'],'ONE')
 def test_08_other_customers_staff_admins_and_anonymous_clients_are_denied(self):
  self.save(self.body())
  for client in (self.b,self.staff,self.admin):client.call(self.url(),status=404);self.assertEqual(client.call(self.url(),'POST',self.body(),status=404)[0]['status'],'CASE_NOT_FOUND')
  self.a.call('/api/cases/'+self.row['id']+'/grants','POST',dict(request_id=str(uuid.uuid4()),expected_revision=self.revision(),preparer_username='team_staff',expires_days=7,consent=True));self.staff.call(self.url(),status=404)
  H.Client().call(self.url(),status=401);self.anon.call(self.url(),status=401);self.anon.call(self.url(),'POST',self.body(),status=401)
 def test_09_case_read_hides_declarations_export_includes_them_and_audit_never_holds_values(self):
  self.save(self.body(facts(business_profession='PRESUMPTIVE_ONLY')));case=self.a.case(self.row['id']);self.assertNotIn('self_service',case);self.assertNotIn('form_facts',json.dumps(case));self.assertNotIn('PRESUMPTIVE_ONLY',json.dumps(case))
  saved=self.a.call('/api/cases/'+self.row['id']+'/export')[0]['case']['self_service_preparation']['form_facts'];self.assertIs(saved['declaration_only'],True);self.assertEqual(saved['facts']['business_profession'],'PRESUMPTIVE_ONLY')
  audit=json.dumps(self.admin.call('/api/audit')[0]);self.assertIn('FORM_FACTS_DECLARED',audit);self.assertNotIn('PRESUMPTIVE_ONLY',audit);self.assertNotIn('LTCG_112A',audit)
 def test_10_case_delete_denies_retained_requests(self):
  body=self.body();self.save(body);self.a.call('/api/cases/'+self.row['id']+'/delete','POST',dict(expected_revision=self.revision(),confirm='DELETE'));self.save(body,404);self.a.call(self.url(),status=404)
 def test_11_served_script_and_page_use_no_inline_code_and_keep_the_security_policy(self):
  script,h=self.a.call('/forms.js');self.assertIn('renderFormEligibility',script);self.assertIn('mountPublicFormGuide',script);self.assertIn('text/javascript',h['Content-Type']);self.assertNotIn('innerHTML',script);self.assertNotIn('eval(',script)
  page,ph=self.anon.call('/');self.assertIn('src="/forms.js"',page);self.assertIn('id="form-guide"',page);self.assertNotIn(' style=',page);self.assertIn("script-src 'self'",ph['Content-Security-Policy'])
 def test_12_health_version_and_independent_release_gates_are_unchanged(self):
  self.assertEqual(self.anon.call('/api/health')[0]['version'],'5.5.0');ready=self.anon.call('/api/bootstrap')[0]['readiness'];self.assertEqual(ready['independent_approved_outputs'],0)
 def test_13_scope_answers_that_contradict_the_form_declarations_are_reported_and_never_repaired(self):
  base='/api/cases/'+self.row['id'];ready=self.a.call(base+'/itr-readiness')[0];self.assertEqual(list(ready['questions']),list(verifier.SCOPE_QUESTIONS))
  positive={'individual','ordinary_resident','adult_under_60_throughout_fy','salary_and_ordinary_interest_only'};answers={k:'YES' if k in positive else 'NO' for k in ready['questions']}
  scope=lambda a:dict(request_id=str(uuid.uuid4()),expected_revision=self.revision(),period=PERIOD,answers=a,answers_reviewed=True)
  self.assertEqual(self.a.call(base+'/itr-scope','POST',scope(answers))[0]['status'],'APPLIED')
  ready=self.a.call(base+'/itr-readiness')[0];self.assertEqual(ready['declaration_conflicts'],[]);self.assertNotIn('declarations_consistent',[t['code'] for t in ready['tasks']]);self.assertEqual(self.a.call(self.url())[0]['scope_conflicts'],[])
  self.save(self.body(facts()));self.assertEqual(self.a.call(base+'/itr-readiness')[0]['declaration_conflicts'],[]);self.assertEqual(self.a.call(self.url())[0]['scope_conflicts'],[])
  bad=facts(business_profession='PRESUMPTIVE_ONLY',house_property='TWO');self.save(self.body(bad));expected=verifier.scope_conflicts(answers,bad)
  self.assertEqual([c['scope_question'] for c in expected],['business_or_profession','house_property','salary_and_ordinary_interest_only'])
  ready=self.a.call(base+'/itr-readiness')[0];form=self.a.call(self.url())[0]
  for found in (ready['declaration_conflicts'],form['scope_conflicts']):
   self.assertEqual([{k:c[k] for k in ('scope_question','scope_answer','form_facts')} for c in found],expected);self.assertTrue(all(c['message'] and c['code']=='SCOPE_FORM_CONFLICT' for c in found))
  task={t['code']:t for t in ready['tasks']}['declarations_consistent'];self.assertEqual(task['status'],'ACTION_NEEDED');self.assertIn('3 points',task['message']);self.assertNotEqual(ready['status'],'SUPPORTED_PREPARATION_DECLARED_COMPLETE')
  self.assertEqual(ready['answers'],answers);self.assertEqual(form['facts'],bad)
  for flag in ['filing_available','tax_values_released','ca_required_determined']:self.assertIs(ready[flag],False)
  self.save(self.body(facts(business_profession='UNKNOWN',house_property='UNKNOWN')))
  ready=self.a.call(base+'/itr-readiness')[0];self.assertEqual(ready['declaration_conflicts'],[]);self.assertNotIn('declarations_consistent',[t['code'] for t in ready['tasks']])
  for client in (self.b,self.staff,self.admin):client.call(self.url(),status=404);client.call(base+'/itr-readiness',status=404)
def run_existing(http):
 global H
 H=http;result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FormEligibilityHttp));profile=http.PROFILE_ARGS[http.PROFILE_ARGS.index('--storage')+1] if http.PROFILE_ARGS else 'local'
 report={'form_http_groups':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),'jar_sha256':hashlib.sha256((ROOT/'build/tax-platform-startup-5.5.0.jar').read_bytes()).hexdigest(),'storage_profile':profile,'real_http':True,'synthetic_data_only':True,'independent_tax_approval':False,'reviewer_cases_approved':0,'source_inputs':{'test_form_eligibility.py':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'../itr_forms/verifier.py':hashlib.sha256((ROOT.parent/'itr_forms/verifier.py').read_bytes()).hexdigest(),'../itr_forms/reviewer_cases_v1.json':hashlib.sha256((ROOT.parent/'itr_forms/reviewer_cases_v1.json').read_bytes()).hexdigest()}}
 (ROOT/'build'/('form_'+profile.replace('-','_')+'_http_test_results.json')).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report));return result.wasSuccessful()
if __name__=='__main__':
 spec=importlib.util.spec_from_file_location('form_base_http',ROOT/'test_http.py');http=importlib.util.module_from_spec(spec);spec.loader.exec_module(http)
 with tempfile.TemporaryDirectory(prefix='tax-form-http-') as name:
  http.DATA=Path(name)/'data'
  for username,role in [('ops_admin','ADMIN'),('team_staff','PREPARER')]:subprocess.run([sys.executable,str(ROOT/'run.py'),'--data-dir',str(http.DATA),'--operator-json'],input=json.dumps({'username':username,'display_name':'Synthetic '+role,'password':http.PASSWORD,'role':role}).encode(),check=True,stdout=subprocess.PIPE)
  http.start()
  try:ok=run_existing(http)
  finally:http.stop()
  sys.exit(0 if ok else 1)
