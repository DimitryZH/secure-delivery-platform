"""Promotion trust, environment and approval regressions. No cloud writes or traffic."""
import copy,importlib.util,io,json,subprocess,sys,tempfile,unittest
from contextlib import contextmanager,redirect_stdout
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock,patch
ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
 s=importlib.util.spec_from_file_location(name,ROOT/path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
p=load('promotion_tests','deploy/online-shop/promotion.py');a=load('promotion_accept_tests','deploy/online-shop/promotion-acceptance.py')
E=p.r.read(ROOT/'cloudbuild/online-shop/updated-complete-acceptance.json');RECORD=p.c.candidate(E['configuration_revision'],E['components'][:-1]);REFS={x['id']:x['plan'] for x in RECORD['components'][:-1]};REV='d'*40;RELEASE='projects/sdp-gcp/locations/us-central1/deliveryPipelines/complete-shop/releases/review-152'

def snapshot(env='stage'):
 docs=p.rendered(RECORD,REV,REFS,RELEASE,env);node={'metadata':{'name':'internal','labels':{**p.policy()['workload_selector'],'kubernetes.io/os':'linux','kubernetes.io/arch':'amd64','iam.gke.io/gke-metadata-server-enabled':'true'}},'spec':{},'status':{'allocatable':{'cpu':'8','memory':'24Gi','pods':'110'},'conditions':[{'type':'Ready','status':'True'}]}}
 s={k:{'items':[]} for k in ['nodes','pods','deployments','daemonsets','services','endpoints','configmaps']};s['nodes']['items']=[node]
 for raw in docs:
  d=copy.deepcopy(raw);d['metadata']['generation']=1
  if d['kind'] in ['Deployment','DaemonSet']:
   pod=copy.deepcopy(d['spec']['template']);pod['metadata'].update(namespace=env,name=d['metadata']['name']+'-pod');pod['spec']['nodeName']='internal';app=pod['spec']['containers'][0];pod['status']={'phase':'Running','conditions':[{'type':'Ready','status':'True'}],'containerStatuses':[{'name':app['name'],'imageID':app['image'],'ready':True,'restartCount':0}]};s['pods']['items'].append(pod)
   d['status']={'observedGeneration':1,**({k:1 for k in ['replicas','updatedReplicas','readyReplicas','availableReplicas']} if d['kind']=='Deployment' else {k:1 for k in ['desiredNumberScheduled','updatedNumberScheduled','numberReady','numberAvailable']})};s['deployments' if d['kind']=='Deployment' else 'daemonsets']['items'].append(d)
  elif d['kind']=='Service':
   s['services']['items'].append(d);s['endpoints']['items'].append({'metadata':copy.deepcopy(d['metadata']),'subsets':[{'addresses':[{'ip':'10.0.0.1','targetRef':{'namespace':env,'kind':'Pod','name':d['spec']['selector']['app']+'-pod'}}]}]})
  elif d['kind']=='ConfigMap':s['configmaps']['items'].append(d)
 return s

class RenderTests(unittest.TestCase):
 def test_same_accepted_identity_and_dev_byte_equivalence(self):
  self.assertEqual(RECORD['release_set_id'],E['release_set_id']);before=p.r.canonical(RECORD)
  self.assertEqual(p.render(RECORD,REV,REFS,'dev'),p.w.render(RECORD,REV,REFS))
  expected={x['repository']+'@'+x['digest'] for x in RECORD['components']}|{p.w.legacy.policy()['collector']['mirror_image']}
  for env in p.INTERNAL:
   docs=p.render(RECORD,REV,REFS,env);self.assertEqual(len(docs),39);self.assertEqual({x['metadata']['namespace'] for x in docs},{env})
   images={v['image'] for d in docs if d['kind'] in ['Deployment','DaemonSet'] for v in d['spec']['template']['spec']['containers']};self.assertEqual(images,expected)
   self.assertFalse(any(d['kind'] in ['Gateway','HTTPRoute','Ingress'] for d in docs))
  self.assertEqual(p.r.canonical(RECORD),before)
 def test_telemetry_redis_and_mounts_are_namespace_bound(self):
  for env in p.INTERNAL:
   docs=p.render(RECORD,REV,REFS,env);maps={d['metadata']['name']:d for d in docs if d['kind']=='ConfigMap'}
   for d in docs:
    if d['kind'] in ['Deployment','DaemonSet']:
     pod=d['spec']['template']['spec'];self.assertFalse(pod['automountServiceAccountToken']);self.assertEqual(pod['nodeSelector']['delivery-capacity'],'complete-shop-internal')
     for volume in pod.get('volumes',[]):
      if 'configMap' in volume:self.assertIn(volume['configMap']['name'],maps)
    if d['kind']=='Service':self.assertEqual(d['spec']['type'],'ClusterIP')
   q=p.collector(RECORD,env);self.assertTrue(all('/pods/'+env+'_' in x for v in q['receivers'].values() for x in v.get('include',[])))
   self.assertEqual(p.collector(RECORD,env,True)['receivers']['redis']['endpoint'],'redis-cart.'+env+'.svc.cluster.local:6379')
   for value in q['processors'].values():
    for attr in value.get('attributes',[]):
     if attr['key'] in ['deployment.environment.name','k8s.namespace.name']:self.assertEqual(attr['value'],env)
 def test_inventory_rejects_external_service_source_and_namespace_changes(self):
  docs=p.rendered(RECORD,REV,REFS,RELEASE,'stage');p.inventory(docs,RECORD,REV,REFS,RELEASE,'stage')
  for change in ['namespace','image','service','label','config']:
   altered=copy.deepcopy(docs)
   if change=='namespace':altered[0]['metadata']['namespace']='dev'
   elif change=='image':next(d for d in altered if d['kind']=='Deployment')['spec']['template']['spec']['containers'][0]['image']='untrusted:latest'
   elif change=='service':next(d for d in altered if d['kind']=='Service')['spec']['type']='LoadBalancer'
   elif change=='label':next(d for d in altered if d['kind']=='Service')['metadata']['labels']['deploy.cloud.google.com/target-id']='prod'
   else:next(d for d in altered if d['kind']=='ConfigMap')['data']['config.json']='{}'
   with self.subTest(change=change),self.assertRaises(ValueError):p.inventory(altered,RECORD,REV,REFS,RELEASE,'stage')
 def test_bundle_deterministic_and_has_no_builds_or_unreviewed_programs(self):
  with tempfile.TemporaryDirectory() as tmp:
   one=Path(tmp)/'one';two=Path(tmp)/'two';b=p.source_bundle(RECORD,REV,REFS,RELEASE,one);p.source_bundle(RECORD,REV,REFS,RELEASE,two);self.assertEqual((one/'source.tar.gz').read_bytes(),(two/'source.tar.gz').read_bytes());p.validate_archive((one/'source.tar.gz').read_bytes(),RECORD,REV,REFS);self.assertEqual(b['image_builds'],0)
   with self.assertRaises(ValueError):p.release_name(RELEASE.replace('complete-shop','catalog-dev'))
 def test_foreign_dev_pods_remain_charged_to_capacity(self):
  s=snapshot();s['pods']['items']=[];s['nodes']['items'][0]['status']['allocatable']['cpu']='4';docs=p.render(RECORD,REV,REFS,'stage');self.assertTrue(p.capacity(s,docs,'stage')['capacity_ready'])
  s['pods']['items']=[{'metadata':{'namespace':'dev','labels':{'app':'frontend'}},'spec':{'nodeName':'internal','containers':[{'resources':{'requests':{'cpu':'3800m','memory':'1Gi'}}}]},'status':{'phase':'Running'}}];self.assertFalse(p.capacity(s,docs,'stage')['capacity_ready'])

class RuntimeTests(unittest.TestCase):
 def test_internal_runtime_and_config_proof(self):
  for env in p.INTERNAL:self.assertEqual(a.runtime(snapshot(env),RECORD,REV,REFS,env,RELEASE)['runtime'],'passed')
 def test_cross_environment_attribution_identity_and_digest_rejected(self):
  for kind in ['namespace_annotation','collector_config','env','imageID','target','token','external']:
   s=snapshot();pod=next(x for x in s['pods']['items'] if x['metadata']['labels']['app']=='frontend')
   if kind=='namespace_annotation':pod['metadata']['annotations'][p.PREFIX+'environment']='dev'
   elif kind=='collector_config':s['configmaps']['items'][0]['data']['config.json']='{}'
   elif kind=='env':next(x for x in pod['spec']['containers'][0]['env'] if x['name']=='ONLINE_SHOP_ENVIRONMENT')['value']='prod'
   elif kind=='imageID':pod['status']['containerStatuses'][0]['imageID']='repo@sha256:'+'0'*64
   elif kind=='target':pod['metadata']['labels']['deploy.cloud.google.com/target-id']='prod'
   elif kind=='token':pod['spec']['automountServiceAccountToken']=True
   else:s['services']['items'][0]['spec']['type']='NodePort'
   with self.subTest(kind=kind),self.assertRaises(ValueError):a.runtime(s,RECORD,REV,REFS,'stage',RELEASE)
 def test_missing_agents_and_unavailable_controllers_rejected(self):
  for kind in ['agent','replicas','generation','endpoint','node','routing','endpoint_namespace']:
   s=snapshot()
   if kind=='agent':s['pods']['items']=[x for x in s['pods']['items'] if x['metadata']['labels']['app']!='catalog-collector']
   elif kind=='replicas':s['deployments']['items'][0]['status']['readyReplicas']=0
   elif kind=='generation':s['daemonsets']['items'][0]['status']['observedGeneration']=0
   elif kind=='endpoint':s['endpoints']['items'][0]['subsets'][0]['notReadyAddresses']=[{'ip':'10.0.0.2'}]
   elif kind=='node':s['nodes']['items'][0]['status']['conditions'].append({'type':'MemoryPressure','status':'True'})
   elif kind=='routing':s['services']['items'][0]['spec']['selector']={'app':'foreign-app'}
   else:s['endpoints']['items'][0]['subsets'][0]['addresses'][0]['targetRef']['namespace']='dev'
   with self.subTest(kind=kind),self.assertRaises(ValueError):a.runtime(s,RECORD,REV,REFS,'stage',RELEASE)

class SignalsTests(unittest.TestCase):
 def test_trace_from_another_environment_or_digest_fails_before_completeness(self):
  now=datetime.now(timezone.utc).isoformat();identity=p.c.APPS[0];row=next(x for x in RECORD['components'] if x['id']==identity)
  journey={'environment':'stage','completed':True,'kind':'issue152-shopping-journey','trace_id':'1'*32,'since':now}
  attrs={'service.name':identity,'service.version':p.r.REVISION,'deployment.environment.name':'stage','release_set_id':RECORD['release_set_id'],'component_digest':row['digest']}
  for key,value in [('deployment.environment.name','dev'),('component_digest','sha256:'+'0'*64)]:
   observation={'trace':{'traceId':journey['trace_id'],'spans':[{'spanId':'1','startTime':now,'labels':{**attrs,key:value}}]}}
   with self.subTest(key=key),self.assertRaisesRegex(ValueError,'trace_environment_or_artifact'):a.signals(observation,RECORD,'stage',journey)
 def test_incomplete_native_trace_is_not_accepted(self):
  journey={'environment':'stage','completed':True,'kind':'issue152-shopping-journey','trace_id':'1'*32,'since':datetime.now(timezone.utc).isoformat()}
  with self.assertRaisesRegex(ValueError,'trace_journey_binding'):a.signals({'trace':{'traceId':journey['trace_id'],'spans':[]}},RECORD,'stage',journey)

class ApprovalTests(unittest.TestCase):
 def setUp(self):
  self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup);self.real_policy=p.policy();gate=patch.object(p,'ROOT',Path(self.directory.name));gate.start();self.addCleanup(gate.stop);gate=patch.object(p,'policy',return_value=self.real_policy);gate.start();self.addCleanup(gate.stop)
 def risk(self):return {'version':1,'environment':'stage','release_set_id':RECORD['release_set_id'],'decision':'owner_accepted','scope':'internal demonstration; synthetic data only; shared trusted cluster','owner_approval_reference':'explicit-owner-decision-reference','accepted_at':datetime.now(timezone.utc).isoformat()}
 def test_risk_requires_exact_environment_release_and_owner_scope(self):
  live=Mock();good=self.risk();live.object.return_value=(p.r.canonical(good),{'sha256':'a'*64});self.assertEqual(p.risk_decision(live,'held','a'*64,RECORD,'stage')['decision'],good)
  for key,value in [('environment','dev'),('decision','pending'),('scope','production approval'),('release_set_id','sha256:'+'0'*64),('owner_approval_reference','')]:
   bad={**good,key:value};live.object.return_value=(p.r.canonical(bad),{})
   with self.subTest(key=key),self.assertRaises(ValueError):p.risk_decision(live,'held','a'*64,RECORD,'stage')
  self.assertTrue(live.object.call_args.kwargs['held'])
 def proof(self):return {'decision':'READY','environment':'stage','release':RELEASE,'release_set_id':RECORD['release_set_id'],'risk_acceptance':{'object':{'sha256':'a'*64}},'observed_at':datetime.now(timezone.utc).isoformat(),'valid_until':(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat()}
 def pending(self):return {'name':RELEASE+'/rollouts/stage-001','targetId':'stage','state':'PENDING_APPROVAL','approvalState':'NEEDS_APPROVAL','annotations':{p.PREFIX+'risk-sha256':'a'*64}}
 def test_uncertain_request_recovers_one_pending_execution_without_approval(self):
  live=Mock();live.pages.return_value=[];live.get.side_effect=[OSError('unknown response'),self.pending()];out=p.request_promotion(live,self.proof());self.assertEqual(out['status'],'pending_owner_approval');self.assertFalse(out['approval_performed']);self.assertEqual(sum(len(x.args)==2 for x in live.get.call_args_list),1)
  live.pages.return_value=[self.pending()];self.assertEqual(p.request_promotion(live,self.proof())['status'],'existing_rollout');self.assertEqual(sum(len(x.args)==2 for x in live.get.call_args_list),1)
 def test_expired_preflight_and_ambiguous_request_do_not_write(self):
  live=Mock();proof={**self.proof(),'valid_until':(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()}
  with self.assertRaises(ValueError):p.request_promotion(live,proof)
  live.get.assert_not_called();live.pages.return_value=[self.pending(),self.pending()]
  with self.assertRaises(ValueError):p.request_promotion(live,self.proof())
  live.get.assert_not_called()
 def test_successful_predecessor_requires_actual_native_approval(self):
  live=Mock();live.pages.return_value=[{**self.pending(),'state':'SUCCEEDED','approvalState':'DOES_NOT_NEED_APPROVAL'}]
  with self.assertRaises(ValueError):p.approved_rollout(live,RELEASE,'stage')
  live.pages.return_value=[{**self.pending(),'state':'SUCCEEDED','approvalState':'APPROVED'}];self.assertEqual(p.approved_rollout(live,RELEASE,'stage')['targetId'],'stage')

class GuardTests(unittest.TestCase):
 def test_native_resolved_logging_default_is_exactly_bounded(self):
  native={'apiVersion':'skaffold/v4beta14','kind':'Config','metadata':{'name':'complete-shop-promotion'},'build':{'tagPolicy':{'gitCommit':{}},'local':{}},'manifests':{'rawYaml':['/workspace/source/rendered/stage/shop.json']},'deploy':{'kubectl':{},'logs':{'prefix':'container'}}}
  p.resolved_skaffold(native,'stage')
  for change in ['hooks','build','helm','namespace','manifest','logging','unknown']:
   altered=copy.deepcopy(native)
   if change=='hooks':altered['deploy']['kubectl']['hooks']={'before':[{'host':{'command':['unsafe']}}]}
   elif change=='build':altered['build']['artifacts']=[{'image':'unsafe'}]
   elif change=='helm':altered['deploy']['helm']={}
   elif change=='namespace':altered['deploy']['kubectl']['defaultNamespace']='dev'
   elif change=='manifest':altered['manifests']['rawYaml']=['/workspace/source/rendered/dev/shop.json']
   elif change=='logging':altered['deploy']['logs']['extra']='unexpected'
   else:altered['customActions']=[{'name':'unexpected'}]
   with self.subTest(change=change),self.assertRaisesRegex(ValueError,'unexpected_resolved_skaffold'):p.resolved_skaffold(altered,'stage')
 def test_original_release_source_and_render_accept_native_default_without_rewrite(self):
  with tempfile.TemporaryDirectory() as temporary:
   directory=Path(temporary)/'bundle';saved=p.source_bundle(RECORD,REV,REFS,RELEASE,directory);source=(directory/'source.tar.gz').read_bytes();manifest=p.r.canonical({'apiVersion':'v1','kind':'List','items':p.rendered(RECORD,REV,REFS,RELEASE,'stage')})
   native={'apiVersion':'skaffold/v4beta14','kind':'Config','metadata':{'name':'complete-shop-promotion'},'build':{'tagPolicy':{'gitCommit':{}},'local':{}},'manifests':{'rawYaml':['/workspace/source/rendered/stage/shop.json']},'deploy':{'kubectl':{},'logs':{'prefix':'container'}}}
   actual={'annotations':saved['annotations'],'skaffoldConfigUri':'gs://fixture/source','targetArtifacts':{'stage':{'artifactUri':'gs://fixture/rendered','manifestPath':'manifest.yaml','skaffoldConfigPath':'skaffold.yaml'}}};live=Mock();live.current_object.side_effect=[(source,{'sha256':p.r.sha(source)}),(manifest,{}),(p.r.canonical(native),{})]
   self.assertEqual(p.artifact_checks(live,actual,RECORD,REV,REFS,RELEASE,'stage')['inventory'],39);self.assertEqual((directory/'source.tar.gz').read_bytes(),source)
   live.cloud.request.assert_not_called()
 def test_separate_reviewed_validator_preserves_original_deployment_revision(self):
  validator='e'*40
  @contextmanager
  def source(repository,revision):
   obj=Mock();obj.blob.side_effect=lambda name:b'old-validator-code' if revision==REV and name=='deploy/online-shop/promotion.py' else (ROOT/name).read_bytes().replace(b'\r\n',b'\n');yield obj
  with patch.object(p.w,'reviewed') as deployment_guard,patch.object(p.c,'reviewed') as validator_guard,patch.object(p.r,'fetched',source):
   p.reviewed(RECORD,REV,validator);deployment_guard.assert_called_once_with(RECORD,REV);validator_guard.assert_called_once_with(validator)
 def test_separate_validator_requires_main_review_and_frozen_deployment_contract(self):
  validator='e'*40
  @contextmanager
  def source(repository,revision):
   obj=Mock();obj.blob.side_effect=lambda name:(ROOT/name).read_bytes().replace(b'\r\n',b'\n') if not (revision==REV and name.endswith('promotion-policy-v1.json')) else b'changed';yield obj
  with patch.object(p.w,'reviewed') as deployment_guard,patch.object(p.c,'reviewed') as validator_guard,patch.object(p.r,'fetched',source):
   with self.assertRaisesRegex(ValueError,'deployment_promotion_contract_changed'):p.reviewed(RECORD,REV,validator)
   deployment_guard.assert_called_once_with(RECORD,REV);validator_guard.assert_called_once_with(validator)
 def test_unmerged_separate_validator_blocks_credentials(self):
  argv=['promotion.py','request','--candidate','unused','--deployment-revision',REV,'--validator-revision','e'*40,'--release',RELEASE]
  with patch.object(p.r,'read',return_value=RECORD),patch.object(p.w,'reviewed'),patch.object(p.c,'reviewed',side_effect=ValueError('not_canonical')),patch.object(p.r,'Cloud') as auth,patch.object(sys,'argv',argv),redirect_stdout(io.StringIO()):self.assertEqual(p.main(),3)
  auth.assert_not_called()
 def test_validator_override_cannot_replace_release_source(self):
  argv=['promotion.py','prepare','--candidate','unused','--deployment-revision',REV,'--validator-revision','e'*40,'--release',RELEASE]
  with patch.object(p.r,'read',return_value=RECORD),patch.object(p,'reviewed') as guard,patch.object(p.r,'Cloud') as auth,patch.object(sys,'argv',argv),redirect_stdout(io.StringIO()):self.assertEqual(p.main(),3)
  guard.assert_not_called();auth.assert_not_called()
 def test_release_creation_resolves_sdk_and_disables_automatic_rollout(self):
  with tempfile.TemporaryDirectory() as temporary:
   directory=Path(temporary);bundle=directory/'bundle';saved=p.source_bundle(RECORD,REV,REFS,RELEASE,bundle);live=Mock();real_policy=p.policy()
   missing=p.urllib.error.HTTPError('release',404,'absent',{},None)
   with patch.object(p,'ROOT',directory),patch.object(p,'policy',return_value=real_policy),patch.object(p,'native_release',side_effect=[missing,{'annotations':saved['annotations']}]),patch.object(p,'protected_put',return_value={'uri':'gs://sdp-gcp-clouddeploy/source/fixed.tar.gz#1'}),patch.object(p.shutil,'which',return_value='C:/SDK/bin/gcloud.CMD'),patch.object(p.r,'command',return_value=b'{}') as command:
    p.create_release(RECORD,REV,REFS,RELEASE,bundle,live)
   args=command.call_args.args[0];self.assertEqual(args[0],'C:/SDK/bin/gcloud.CMD');self.assertIn('--disable-initial-rollout',args);self.assertFalse(any(x.startswith('--to-target') for x in args));self.assertFalse(any(x.startswith('--images') for x in args))
   self.assertTrue((directory/'.local-validation/complete-promotion/review-152/release.intent.json').is_file())
 def test_existing_protected_object_collision_is_not_modified(self):
  live=Mock();live.get.return_value={'generation':'1','size':'5'};live.cloud.request.return_value=b'other'
  with patch.object(p.urllib.request,'build_opener') as opener:
   with self.assertRaisesRegex(ValueError,'protected_object_collision'):p.protected_put(live,'sdp-gcp-attestation-source','fixed',b'owned',True,'unused')
   opener.assert_not_called()
 def test_target_requires_native_approval_matching_snapshot_and_no_automation(self):
  pipeline={'uid':'pipeline','etag':'v1','serialPipeline':{'stages':[{'targetId':env,'profiles':[env]} for env in p.ENVS]}}
  account=p.r.read(ROOT/'deploy/environments.json')['deployment_service_account']
  target={'targetId':'stage','uid':'target','etag':'v1','requireApproval':True,'gke':{'cluster':p.policy()['cluster']},'executionConfigs':[{'usages':['RENDER','DEPLOY'],'serviceAccount':account,'artifactStorage':'gs://sdp-gcp-clouddeploy/rendered/stage'}]}
  live=Mock();release={'deliveryPipelineSnapshot':pipeline,'targetSnapshots':[target]}
  live.get.side_effect=lambda url: release if '/releases/' in url else (pipeline if url.endswith('/complete-shop') else target);live.pages.return_value=[]
  p.target_snapshot(live,RELEASE,'stage')
  target['requireApproval']=False
  with self.assertRaisesRegex(ValueError,'mandatory_target_approval'):p.target_snapshot(live,RELEASE,'stage')
  target['requireApproval']=True;live.pages.return_value=[{'name':'unapproved-automation'}]
  with self.assertRaisesRegex(ValueError,'automatic_promotion_forbidden'):p.target_snapshot(live,RELEASE,'stage')
 def test_unmerged_program_blocked_before_credentials(self):
  @contextmanager
  def missing(*args):
   source=Mock();source.blob.side_effect=OSError('not in canonical main');yield source
  argv=['promotion.py','prepare','--candidate',str(ROOT/'deploy/online-shop/updated-dev-acceptance.json'),'--deployment-revision',REV,'--release',RELEASE,'--output-dir','unused']
  with patch.object(p.r,'read',return_value=RECORD),patch.object(p.w,'reviewed'),patch.object(p.r,'fetched',missing),patch.object(p.r,'Cloud') as auth,patch.object(sys,'argv',argv),redirect_stdout(io.StringIO()):self.assertEqual(p.main(),3)
  auth.assert_not_called()
 def test_forward_uses_namespaced_service_port_80_and_rejects_occupied_port(self):
  with patch.object(a,'_listening',side_effect=[False,True]),patch.object(a.shutil,'which',return_value='kubectl'),patch.object(a.subprocess,'Popen') as proc:
   a._forward(Path('config'),'stage','frontend',8080,Mock());command=proc.call_args.args[0];self.assertIn('8080:80',command);self.assertEqual(command[command.index('-n')+1],'stage')
  with patch.object(a,'_listening',return_value=True),patch.object(a.subprocess,'Popen') as proc:
   with self.assertRaises(ValueError):a._forward(Path('config'),'stage','frontend',8080,Mock())
   proc.assert_not_called()

if __name__=='__main__':unittest.main()
