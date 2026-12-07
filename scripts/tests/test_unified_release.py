"""Unified release regressions: no cloud writes, rollout or application traffic."""
import copy,importlib.util,json,sys,tempfile,unittest
from contextlib import contextmanager,redirect_stdout
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock,patch
import io
ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
 s=importlib.util.spec_from_file_location(name,ROOT/path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
u=load('unified_test','deploy/online-shop/unified.py');a=load('unified_accept_test','deploy/online-shop/unified-acceptance.py');edge=u.edge_module()
e=u.r.read(ROOT/'cloudbuild/online-shop/updated-complete-acceptance.json');RECORD=u.c.candidate(e['configuration_revision'],e['components'][:-1]);REFS={x['id']:x['plan'] for x in RECORD['components'][:-1]};READ=u.r.read;REV='d'*40;RELEASE='projects/sdp-gcp/locations/us-central1/deliveryPipelines/complete-shop/releases/unified-test'

def snapshot(env):
 nodes=[]
 for name,label in [('dev-node','complete-shop-dev'),('internal-node','complete-shop-internal'),('default-node','default')]:
  nodes.append({'metadata':{'name':name,'labels':{'delivery-capacity':label,'kubernetes.io/os':'linux','kubernetes.io/arch':'amd64','iam.gke.io/gke-metadata-server-enabled':'true'}},'spec':{},'status':{'allocatable':{'cpu':'8','memory':'24Gi','pods':'110'},'conditions':[{'type':'Ready','status':'True'}]}})
 s={k:{'items':[]} for k in ['pods','deployments','daemonsets','services','endpoints','configmaps']};s['nodes']={'items':nodes}
 for raw in u.rendered(RECORD,REV,REFS,RELEASE,env):
  d=copy.deepcopy(raw);d['metadata'].update(generation=1,uid='uid-'+env+'-'+d['metadata']['name'])
  if d['kind'] in ['Deployment','DaemonSet']:
   names=[n['metadata']['name'] for n in nodes if u.matches_node(d['spec']['template']['spec'],n)]
   for index,name in enumerate(names if d['kind']=='DaemonSet' else names[:1]):
    pod=copy.deepcopy(d['spec']['template']);pod['metadata'].update(namespace=env,name=d['metadata']['name']+'-'+str(index));pod['spec']['nodeName']=name
    if d['kind']=='DaemonSet':
     pod['metadata']['ownerReferences']=[{'apiVersion':'apps/v1','kind':'DaemonSet','name':d['metadata']['name'],'uid':d['metadata']['uid'],'controller':True}]
     pod['spec']['affinity']={'nodeAffinity':{'requiredDuringSchedulingIgnoredDuringExecution':{'nodeSelectorTerms':[{'matchFields':[{'key':'metadata.name','operator':'In','values':[name]}]}]}}}
    container=pod['spec']['containers'][0];pod['status']={'phase':'Running','conditions':[{'type':'Ready','status':'True'}],'containerStatuses':[{'name':container['name'],'ready':True,'imageID':container['image'],'restartCount':0}]};s['pods']['items'].append(pod)
   d['status']={'observedGeneration':1,**({k:1 for k in ['replicas','updatedReplicas','readyReplicas','availableReplicas']} if d['kind']=='Deployment' else {k:len(names) for k in ['desiredNumberScheduled','updatedNumberScheduled','numberReady','numberAvailable']})};s['deployments' if d['kind']=='Deployment' else 'daemonsets']['items'].append(d)
  elif d['kind']=='Service':s['services']['items'].append(d)
  elif d['kind']=='ConfigMap':s['configmaps']['items'].append(d)
 for service in s['services']['items']:
  pods=[x for x in s['pods']['items'] if all(x['metadata']['labels'].get(k)==v for k,v in service['spec']['selector'].items())];s['endpoints']['items'].append({'metadata':service['metadata'],'subsets':[{'addresses':[{'ip':'10.0.0.1','targetRef':{'kind':'Pod','namespace':env,'name':x['metadata']['name']}} for x in pods]}]})
 return s

class RenderRuntime(unittest.TestCase):
 def test_native_daemonset_affinity_rejects_placement_and_owner_drift(self):
  for field in ['wrong_node','extra_term','preferred','missing','owner_uid','owner_kind','not_controller','template_affinity','template_selector','deployment_affinity']:
   s=snapshot('dev');pod=next(x for x in s['pods']['items'] if x['metadata']['labels']['app']=='catalog-collector');ds=s['daemonsets']['items'][0]
   if field=='wrong_node':pod['spec']['affinity']['nodeAffinity']['requiredDuringSchedulingIgnoredDuringExecution']['nodeSelectorTerms'][0]['matchFields'][0]['values']=['other-node']
   elif field=='extra_term':pod['spec']['affinity']['nodeAffinity']['requiredDuringSchedulingIgnoredDuringExecution']['nodeSelectorTerms'].append({})
   elif field=='preferred':pod['spec']['affinity']['nodeAffinity']['preferredDuringSchedulingIgnoredDuringExecution']=[]
   elif field=='missing':pod['spec'].pop('affinity')
   elif field=='owner_uid':pod['metadata']['ownerReferences'][0]['uid']='other-controller'
   elif field=='owner_kind':pod['metadata']['ownerReferences'][0]['kind']='ReplicaSet'
   elif field=='not_controller':pod['metadata']['ownerReferences'][0]['controller']=False
   elif field=='template_affinity':ds['spec']['template']['spec']['affinity']={}
   elif field=='template_selector':ds['spec']['template']['spec']['nodeSelector']={}
   else:next(x for x in s['pods']['items'] if x['metadata']['labels']['app']=='frontend')['spec']['affinity']=copy.deepcopy(pod['spec']['affinity'])
   with self.subTest(field=field),self.assertRaises(ValueError):a.runtime(s,RECORD,REV,REFS,'dev',RELEASE)

 def test_all_three_render_and_runtime_same_images(self):
  images=None
  for env in u.ENVS:
   docs=u.render(RECORD,REV,REFS,env);self.assertEqual(len(docs),45 if env=='dev' else 39);current={x['image'] for d in docs if d['kind'] in ['Deployment','DaemonSet'] for x in d['spec']['template']['spec']['containers']}
   if images is not None:self.assertEqual(images,current)
   images=current;proof=a.runtime(snapshot(env),RECORD,REV,REFS,env,RELEASE);self.assertEqual(proof['runtime'],'passed');self.assertEqual(proof['members']['catalog-collector'],3)
 def test_dev_spec_and_public_security_bindings_preserved(self):
  self.assertEqual(u.render(RECORD,REV,REFS,'dev'),u.base.render(RECORD,REV,REFS,'dev'))
  docs=u.render(RECORD,REV,REFS,'dev');gateway=next(x for x in docs if x['kind']=='Gateway');self.assertEqual(gateway['metadata']['annotations']['networking.gke.io/certmap'],'shop-dev-edge');self.assertEqual(next(x for x in docs if x['kind']=='GCPBackendPolicy')['spec']['default']['securityPolicy'],'shop-dev-edge')
 def test_native_labels_and_cross_namespace_endpoints_are_not_adopted_by_relabeling(self):
  for field in ['pipeline','namespace','image','placement']:
   s=snapshot('dev');pod=next(x for x in s['pods']['items'] if x['metadata']['labels']['app']=='frontend')
   if field=='pipeline':pod['metadata']['labels']['deploy.cloud.google.com/delivery-pipeline-id']='catalog-dev'
   elif field=='namespace':s['endpoints']['items'][0]['subsets'][0]['addresses'][0]['targetRef']['namespace']='stage'
   elif field=='image':pod['status']['containerStatuses'][0]['imageID']='wrong@sha256:'+'0'*64
   else:pod['spec']['nodeName']='internal-node'
   with self.subTest(field=field),self.assertRaises(ValueError):a.runtime(s,RECORD,REV,REFS,'dev',RELEASE)
 def test_three_node_collector_coverage_required_for_shared_internal_placement(self):
  s=snapshot('stage');s['pods']['items']=[x for x in s['pods']['items'] if not (x['metadata']['labels']['app']=='catalog-collector' and x['spec']['nodeName']=='default-node')]
  with self.assertRaisesRegex(ValueError,'collector_coverage'):a.runtime(s,RECORD,REV,REFS,'stage',RELEASE)
 def test_source_bundle_contains_all_three_profiles_and_workflow_commitment(self):
  with tempfile.TemporaryDirectory() as directory:
   path=Path(directory)/'bundle';v=u.source_bundle(RECORD,REV,REFS,RELEASE,path);u.validate_archive((path/'source.tar.gz').read_bytes(),RECORD,REV,REFS);self.assertEqual(v['annotations'][u.PREFIX+'workflow'],'unified-v1');self.assertEqual(v['image_builds'],0)

 def test_existing_capacity_model_and_reserves_remain_unchanged(self):
  self.assertIs(u.capacity,u.base.capacity)
  snap=snapshot('stage')
  for n in snap['nodes']['items']:n['status']['allocatable']['cpu']='4' if n['metadata']['name']!='default-node' else '2'
  for pod in snap['pods']['items']:pod['spec']['nodeName']='internal-node'
  snap['pods']['items']=[p for p in snap['pods']['items'] if not (p['metadata']['labels']['app']=='catalog-collector' and p['metadata']['name']!='catalog-collector-0')]
  snap['pods']['items'].append({'metadata':{'namespace':'prod','labels':{'app':'foreign'}},'spec':{'nodeName':'internal-node','containers':[{'resources':{'requests':{'cpu':'1500m','memory':'1Gi'}}}]},'status':{'phase':'Running'}})
  old=u.base.capacity(snap,u.base.render(RECORD,REV,REFS,'stage'),'stage');new=u.capacity(snap,u.render(RECORD,REV,REFS,'stage'),'stage');self.assertFalse(old['capacity_ready']);self.assertTrue(new['capacity_ready']);self.assertEqual(new['per_node_headroom_cpu_m'],100);self.assertEqual(new['application_overlap_replicas'],2)

class Gates(unittest.TestCase):
 def test_only_one_active_writer_and_no_automation(self):
  live=Mock();live.get.side_effect=[{'suspended':False},{}]
  with self.assertRaisesRegex(ValueError,'single_active_delivery_writer_required'):u.writer(live)
  live.get.side_effect=[{'suspended':True},{}];live.pages.return_value=[];self.assertEqual(u.writer(live)['active_pipeline'],'complete-shop')
  live.get.side_effect=[{'suspended':True},{}];live.pages.return_value=[{'name':'automatic'}]
  with self.assertRaisesRegex(ValueError,'automatic_promotion_forbidden'):u.writer(live)
 def test_another_reconciling_controller_is_a_blocker_not_relabelled(self):
  for change in ['owner','argo','flux']:
   item={'metadata':{}}
   if change=='owner':item['metadata']['ownerReferences']=[{'kind':'Operator','controller':True}]
   elif change=='argo':item['metadata']['labels']={'argocd.argoproj.io/instance':'other'}
   else:item['metadata']['managedFields']=[{'manager':'flux-kustomize-controller'}]
   with self.subTest(change=change),self.assertRaisesRegex(ValueError,'another_reconciling_controller'):u.delivery_controller(item)
 def test_legacy_inflight_rollout_blocks_takeover(self):
  live=Mock();live.pages.side_effect=[[{'name':'projects/legacy/releases/old'}],[{'targetId':'dev','state':'IN_PROGRESS'}]]
  with self.assertRaisesRegex(ValueError,'conflicting_rollout'):u.conflicts(live,RELEASE,'dev')
 def test_pending_rollout_cannot_substitute_another_risk_record(self):
  live=Mock();live.pages.return_value=[{'targetId':'stage','annotations':{u.PREFIX+'risk-sha256':'wrong'}}]
  with patch.object(u,'authority',return_value={}),patch.object(u,'risk_decision',return_value={'object':{'sha256':'a'*64}}),patch.object(u,'writer',return_value={}),patch.object(u,'conflicts'),patch.object(u,'target_snapshot',return_value=({'renderState':'SUCCEEDED'},{})):
   with self.assertRaisesRegex(ValueError,'pending_rollout_risk_or_workflow_mismatch'):u.preflight(live,RECORD,REV,{},REFS,RELEASE,'stage','risk','hash','baseline','hash',{})
  live.object.assert_not_called()
 def test_native_dev_target_remains_without_approval_and_internal_targets_cannot_relax(self):
  pipeline={'uid':'pipeline','etag':'v1','serialPipeline':{'stages':[{'targetId':env,'profiles':[env]} for env in u.ENVS]}};account=u.r.read(ROOT/'deploy/environments.json')['deployment_service_account']
  target={'targetId':'dev','uid':'target','etag':'v1','gke':{'cluster':u.policy()['cluster']},'executionConfigs':[{'usages':['RENDER','DEPLOY'],'serviceAccount':account,'artifactStorage':'gs://sdp-gcp-clouddeploy/rendered/dev'}]};release={'deliveryPipelineSnapshot':pipeline,'targetSnapshots':[target]};live=Mock();live.get.side_effect=lambda url:release if '/releases/' in url else (pipeline if url.endswith('/complete-shop') else target);live.pages.return_value=[]
  u.target_snapshot(live,RELEASE,'dev');target['requireApproval']=True
  with self.assertRaisesRegex(ValueError,'target_approval_policy'):u.target_snapshot(live,RELEASE,'dev')
 def test_dev_risk_reuses_existing_scoped_decision_without_new_owner_record(self):
  live=Mock();proof=u.risk_decision(live,None,None,RECORD,'dev');self.assertTrue(proof['reused']);self.assertIn('public demonstration',proof['decision']['scope']);live.object.assert_not_called()
  with self.assertRaises(ValueError):u.risk_decision(live,None,None,{**RECORD,'release_set_id':'sha256:'+'0'*64},'dev')
 def test_dev_does_not_need_native_approval_stage_prod_do(self):
  live=Mock();live.pages.return_value=[{'targetId':'dev','state':'SUCCEEDED','approvalState':'DOES_NOT_NEED_APPROVAL'}];u.approved_rollout(live,RELEASE,'dev')
  for env in u.INTERNAL:
   live.pages.return_value=[{'targetId':env,'state':'SUCCEEDED','approvalState':'DOES_NOT_NEED_APPROVAL'}]
   with self.assertRaises(ValueError):u.approved_rollout(live,RELEASE,env)
 def test_no_historical_or_different_release_acceptance_can_skip_dev(self):
  live=Mock();proof={'version':1,'workflow':'unified-v1','environment':'dev','release':RELEASE+'-other','release_set_id':RECORD['release_set_id'],'deployment_revision':REV};live.object.return_value=(u.r.canonical(proof),{})
  with self.assertRaisesRegex(ValueError,'same_release_predecessor_required'):u.predecessors(live,RECORD,REV,REFS,RELEASE,'stage',{'dev':('held','hash')})
  live.pages.assert_not_called()
 def test_predecessor_missing_telemetry_or_cleanup_is_rejected(self):
  for field in ['signals','cleanup']:
   proof={'version':1,'workflow':'unified-v1','environment':'dev','release':RELEASE,'release_set_id':RECORD['release_set_id'],'deployment_revision':REV,**{k:{k:'passed'} for k in ['runtime','signals','journey','cleanup']},'preservation':{'preservation':'passed'}};proof[field][field]='failed';live=Mock();live.object.return_value=(u.r.canonical(proof),{})
   with self.subTest(field=field),self.assertRaisesRegex(ValueError,'complete_predecessor_acceptance_required'):u.predecessors(live,RECORD,REV,REFS,RELEASE,'stage',{'dev':('held','hash')})
 def test_same_release_dev_and_stage_proofs_are_both_required_before_prod(self):
  proofs={}
  for env in ['dev','stage']:
   proofs[env]={'version':1,'workflow':'unified-v1','environment':env,'release':RELEASE,'release_set_id':RECORD['release_set_id'],'deployment_revision':REV,'rollout':RELEASE+'/rollouts/'+env+'-001',**{key:{key:'passed'} for key in ['runtime','signals','journey','cleanup','preservation']},'natural_monitoring':{'natural_monitoring':'passed'}}
  live=Mock();live.object.side_effect=lambda uri,sha,held:(u.r.canonical(proofs[uri]),{'uri':uri,'sha256':sha});live.pages.return_value=[{'targetId':env,'name':proofs[env]['rollout'],'state':'SUCCEEDED','approvalState':'APPROVED' if env=='stage' else 'DOES_NOT_NEED_APPROVAL'} for env in ['dev','stage']]
  validator=Mock();validator.runtime.return_value={'runtime':'passed'}
  with patch.object(u,'acceptance_module',return_value=validator):
   result=u.predecessors(live,RECORD,REV,REFS,RELEASE,'prod',{'dev':('dev','d'),'stage':('stage','s')});self.assertEqual([x['environment'] for x in result],['dev','stage']);self.assertEqual(validator.runtime.call_count,2)
   proofs['stage']['release']=RELEASE+'-other'
   with self.assertRaisesRegex(ValueError,'same_release_predecessor_required'):u.predecessors(live,RECORD,REV,REFS,RELEASE,'prod',{'dev':('dev','d'),'stage':('stage','s')})
 def test_dev_request_starts_only_dev_without_approving_internal_targets(self):
  proof={'decision':'READY','workflow':'unified-v1','environment':'dev','release':RELEASE,'release_set_id':RECORD['release_set_id'],'risk_acceptance':{'object':{'sha256':'a'*64}},'valid_until':(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()};row={'targetId':'dev','annotations':{u.PREFIX+'workflow':'unified-v1',u.PREFIX+'risk-sha256':'a'*64,u.PREFIX+'release-set-id':RECORD['release_set_id']},'state':'IN_PROGRESS','approvalState':'DOES_NOT_NEED_APPROVAL'};live=Mock();live.pages.return_value=[];live.get.side_effect=[{},row]
  with tempfile.TemporaryDirectory() as directory,patch.object(u,'ROOT',Path(directory)):
   result=u.request_rollout(live,proof);self.assertEqual(result['status'],'dev_rollout_requested');self.assertFalse(result['approval_performed']);self.assertEqual(live.get.call_args_list[0].args[1]['targetId'],'dev')
 def test_validator_override_cannot_change_source_or_transition_baseline(self):
  for action in ['baseline','prepare','create-release']:
   argv=['unified.py',action,'--candidate','unused','--deployment-revision',REV,'--validator-revision','e'*40,'--release',RELEASE]
   with patch.object(u.r,'read',side_effect=lambda path:RECORD if str(path)=='unused' else READ(path)),patch.object(u,'reviewed') as guard,patch.object(u.r,'Cloud') as auth,patch.object(sys,'argv',argv),redirect_stdout(io.StringIO()):self.assertEqual(u.main(),3)
   guard.assert_not_called();auth.assert_not_called()
 def test_unmerged_unified_program_fails_before_credentials(self):
  @contextmanager
  def source(*args):
   obj=Mock();obj.blob.side_effect=OSError('not in main');yield obj
  argv=['unified.py','prepare','--candidate','unused','--deployment-revision',REV,'--release',RELEASE,'--output-dir','unused']
  with patch.object(u.r,'read',side_effect=lambda path:RECORD if str(path)=='unused' else READ(path)),patch.object(u.base,'reviewed'),patch.object(u.r,'fetched',source),patch.object(u.r,'Cloud') as auth,patch.object(sys,'argv',argv),redirect_stdout(io.StringIO()):self.assertEqual(u.main(),3)
  auth.assert_not_called()
 def test_validator_override_keeps_source_contracts_frozen_and_requires_reviewed_acceptance(self):
  validator='e'*40
  for drift in [None,'deploy/online-shop/unified-policy-v1.json','deploy/online-shop/unified-edge.py','unreviewed-acceptance']:
   @contextmanager
   def source(repository,revision):
    def blob(name):
     content=(ROOT/name).read_bytes().replace(b'\r\n',b'\n')
     if revision==REV and (name=='deploy/online-shop/unified-acceptance.py' or name==drift):return b'deployed version'
     if revision==validator and drift=='unreviewed-acceptance' and name=='deploy/online-shop/unified-acceptance.py':return b'not reviewed'
     return content
    yield Mock(blob=blob)
   with self.subTest(drift=drift),patch.object(u.base,'reviewed') as frozen,patch.object(u.r,'fetched',source):
    if drift is None:u.reviewed(RECORD,REV,validator)
    else:
     with self.assertRaisesRegex(ValueError,'unified_deployment_contract_changed|unreviewed_unified_files'):u.reviewed(RECORD,REV,validator)
    frozen.assert_called_once_with(RECORD,REV,validator)
 def test_uncertain_request_is_lookup_only_and_native_stage_approval_is_never_performed(self):
  proof={'decision':'READY','workflow':'unified-v1','environment':'stage','release':RELEASE,'release_set_id':RECORD['release_set_id'],'risk_acceptance':{'object':{'sha256':'a'*64}},'valid_until':(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()};row={'targetId':'stage','annotations':{u.PREFIX+'workflow':'unified-v1',u.PREFIX+'risk-sha256':'a'*64,u.PREFIX+'release-set-id':RECORD['release_set_id']},'state':'PENDING_APPROVAL','approvalState':'NEEDS_APPROVAL'};live=Mock();live.pages.return_value=[];live.get.side_effect=[OSError('unknown'),row]
  with tempfile.TemporaryDirectory() as directory,patch.object(u,'ROOT',Path(directory)):
   out=u.request_rollout(live,proof);self.assertFalse(out['approval_performed']);self.assertEqual(sum(len(x.args)==2 for x in live.get.call_args_list),1)
   live.pages.return_value=[row];u.request_rollout(live,proof);self.assertEqual(sum(len(x.args)==2 for x in live.get.call_args_list),1)
 def test_missing_predecessor_blocks_shopping_traffic_even_after_native_success(self):
  argv=['unified.py','journey','--candidate','unused','--deployment-revision',REV,'--release',RELEASE,'--environment','stage','--output-dir','unused']
  validator=Mock();validator.plans_for.return_value=({},REFS);rollout={'annotations':{u.PREFIX+'risk-sha256':'a'*64,u.PREFIX+'workflow':'unified-v1'}}
  with patch.object(u.r,'read',side_effect=lambda path:RECORD if str(path)=='unused' else READ(path)),patch.object(u,'reviewed'),patch.object(u.r,'Cloud'),patch.object(u,'Live'),patch.object(u,'acceptance_module',return_value=validator),patch.object(u,'authority'),patch.object(u,'writer'),patch.object(u,'approved_rollout',return_value=rollout),patch.object(u,'risk_decision',return_value={'object':{'sha256':'a'*64}}),patch.object(u,'predecessors',side_effect=ValueError('predecessor_missing')),patch.object(sys,'argv',argv),redirect_stdout(io.StringIO()):self.assertEqual(u.main(),3)
  validator.owned_journey.assert_not_called()
 def test_stale_preflight_cannot_create_any_rollout(self):
  live=Mock()
  with self.assertRaises(ValueError):u.request_rollout(live,{'decision':'READY','workflow':'unified-v1','environment':'dev','valid_until':(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()})
  live.get.assert_not_called()

class Edge(unittest.TestCase):
 def test_preservation_returns_edge_identity_after_controller_uid_checks(self):
  edge_result={'fingerprint':'fixed-edge','https_check_id':'original-https'}
  held={'version':1,'workflow':'unified-v1','release':RELEASE,'release_set_id':RECORD['release_set_id'],'deployment_revision':REV,'bootstrap_sha256':u.policy()['bootstrap_sha256'],'edge_monitoring':edge_result,'namespace_uids':{e:e+'-uid' for e in u.ENVS},'controller_uids':{'deployments/dev/frontend':'frontend-uid','daemonsets/stage/catalog-collector':'collector-uid'}}
  resources={'/api/v1/namespaces':{'items':[{'metadata':{'name':e,'uid':e+'-uid'}} for e in u.ENVS]},'/apis/apps/v1/deployments':{'items':[{'metadata':{'namespace':'dev','name':'frontend','uid':'frontend-uid'}}]},'/apis/apps/v1/daemonsets':{'items':[{'metadata':{'namespace':'stage','name':'catalog-collector','uid':'collector-uid'}}]}}
  live=Mock();live.object.side_effect=lambda *args,**kwargs:(u.r.canonical(held),{'temporaryHold':True});live.kube.side_effect=lambda path:copy.deepcopy(resources[path])
  with patch.object(u,'edge_module',return_value=Mock(observe=Mock(return_value=edge_result))):
   result=u.preservation(live,RECORD,REV,REFS,'held-baseline','digest',RELEASE)
   self.assertEqual(result['preservation'],'passed');self.assertEqual(result['fingerprint'],'fixed-edge');self.assertEqual(result['https_check_id'],'original-https')
   resources['/apis/apps/v1/daemonsets']['items'][0]['metadata']['uid']='replacement'
   with self.assertRaisesRegex(ValueError,'controller_replaced_during_ownership_transition'):u.preservation(live,RECORD,REV,REFS,'held-baseline','digest',RELEASE)
   resources['/apis/apps/v1/daemonsets']['items'][0]['metadata']['uid']='collector-uid'
   resources['/api/v1/namespaces']['items'][0]['metadata']['uid']='replacement'
   with self.assertRaisesRegex(ValueError,'namespace_recreated'):u.preservation(live,RECORD,REV,REFS,'held-baseline','digest',RELEASE)
   resources['/api/v1/namespaces']['items'][0]['metadata']['uid']='dev-uid';held['edge_monitoring']={'fingerprint':'changed'}
   with self.assertRaisesRegex(ValueError,'dev_edge_or_monitoring_config_changed'):u.preservation(live,RECORD,REV,REFS,'held-baseline','digest',RELEASE)

 def test_native_edge_adapter_preserves_enforced_controls_and_known_api_defaults(self):
  from test_complete_shop import CompleteTests
  fixture=CompleteTests().endpoint_fixture({'observed_at':datetime.now(timezone.utc).isoformat(),'evidence_ref':'fixture'},datetime.now(timezone.utc));accepted=u.r.read(ROOT/'deploy/online-shop/updated-dev-acceptance.json')['synthetic_monitor'];fixture['armor']['fingerprint']='fixed'
  for rule in fixture['armor']['rules']:
   if rule['priority'] in [1000,2000]:rule['preview']=False
  auth={'name':'_authorization.'+u.w.ENDPOINT_HOST+'.','type':'CNAME','data':'authorization.example.'}
  records=[fixture['dns'],{'name':auth['name'],'type':auth['type'],'rrdatas':[auth['data']]}]
  cloud={'zone':{'dnsName':u.w.ENDPOINT_HOST+'.','nameServers':['ns.example.']},'address':fixture['address'],'ssl':fixture['ssl_policy'],'armor':fixture['armor'],'cert':fixture['certificate'],'entry':{'state':'ACTIVE','hostname':u.w.ENDPOINT_HOST,'certificates':[fixture['certificate']['name'].replace('projects/sdp-gcp/','projects/'+u.r.policy()['project_number']+'/')]},'auth':{'dnsResourceRecord':auth},'function':{'name':'shop-dev-browse','state':'ACTIVE','buildConfig':{'build':accepted['build']},'serviceConfig':{'revision':accepted['function_revision']}}}
  live=Mock();live.cluster={'networkConfig':{'gatewayApiConfig':{'channel':'CHANNEL_STANDARD'}}}
  def get(url):
   key=next(key for part,key in [('managedZones','zone'),('/addresses/','address'),('/sslPolicies/','ssl'),('/securityPolicies/','armor'),('/certificates/','cert'),('/certificateMapEntries/','entry'),('/dnsAuthorizations/','auth'),('/functions/','function')] if part in url);return copy.deepcopy(cloud[key])
  def pages(url,key):
   if key=='rrsets':return copy.deepcopy(records)
   if key=='uptimeCheckConfigs':return [{'name':'projects/sdp-gcp/uptimeCheckConfigs/'+name,'httpCheck':{'useSsl':True,'validateSsl':True},'monitoredResource':{'labels':{'host':u.w.ENDPOINT_HOST}}} for name in accepted['observed_checks']]
   return [{'name':'policy-'+str(i),'displayName':'Online Shop policy '+str(i),'enabled':True} for i in range(3)]+[{'name':'collector-export-policy','displayName':'Telemetry Collector export failure','enabled':True}]
  resources={}
  for desired in u.w.endpoint_resources(RECORD,REV):
   item=copy.deepcopy(desired);item['spec']=edge.edge_spec(desired);item['metadata'].update(generation=1,uid='fixed-'+desired['kind']+desired['metadata']['name']);types=['Accepted','Programmed'] if desired['kind']=='Gateway' else ['Accepted','ResolvedRefs'] if desired['kind']=='HTTPRoute' else ['Attached'];conditions=[{'type':kind,'status':'True',**({'observedGeneration':1} if desired['kind'] in ['Gateway','HTTPRoute'] else {})} for kind in types];item['status']={'parents':[{'conditions':conditions}]} if desired['kind']=='HTTPRoute' else {'conditions':conditions};resources[desired['kind']+'/'+desired['metadata']['name']]=item
  def kube(url):
   if 'gatewayclasses/' in url:return {'status':{'conditions':[{'type':'Accepted','status':'True'}]}}
   plural=url.split('/')[-2];kind={'gateways':'Gateway','httproutes':'HTTPRoute','gcpgatewaypolicies':'GCPGatewayPolicy','gcpbackendpolicies':'GCPBackendPolicy','healthcheckpolicies':'HealthCheckPolicy'}[plural];return copy.deepcopy(resources[kind+'/'+url.split('/')[-1]])
  @contextmanager
  def https(url,**kwargs):
   response=Mock();response.status=200 if url.endswith('/_healthz') else 403;yield response
  def dns(name,kind):return [['ns.example.']]*2 if kind=='NS' else [fixture['dns']['rrdatas']]*2 if kind=='A' else [[auth['data']]]*2 if kind=='CNAME' else [[],[]]
  live.get.side_effect=get;live.pages.side_effect=pages;live.kube.side_effect=kube
  with patch.object(edge,'public_dns',dns),patch.object(edge.urllib.request,'urlopen',https):
   proof=edge.observe(live,RECORD,REV,REFS,runtime=True,deployment_binding=True);self.assertEqual(proof['edge'],'passed')
   cloud['ssl']['minTlsVersion']='TLS_1_0'
   with self.assertRaisesRegex(ValueError,'endpoint_tls_policy_mismatch'):edge.observe(live,RECORD,REV,REFS,runtime=True)
   cloud['ssl']['minTlsVersion']='TLS_1_2';resources['GCPBackendPolicy/shop-dev-edge']['spec']['default']['securityPolicy']='other-policy'
   with self.assertRaisesRegex(ValueError,'edge_route_or_policy_changed'):edge.observe(live,RECORD,REV,REFS,runtime=True)
 def test_http_route_defaulting_is_narrow(self):
  docs=u.w.endpoint_resources(RECORD,REV)
  for desired in docs:
   normalized=edge.edge_spec(desired)
   if desired['kind']=='HTTPRoute':self.assertEqual(normalized['parentRefs'][0]['kind'],'Gateway')
  redirect=next(x for x in docs if x['metadata']['name']=='shop-http-redirect');normalized=edge.edge_spec(redirect);self.assertNotIn('port',normalized['rules'][0]['filters'][0]['requestRedirect']);self.assertEqual(normalized['rules'][0]['matches'],[{'path':{'type':'PathPrefix','value':'/'}}])
 def test_native_monitoring_requires_current_frontend_digest_and_instance(self):
  frontend=next(x for x in RECORD['components'] if x['id']=='frontend');live=Mock();live.pages.side_effect=[[{'jsonPayload':{'monitor':'shop-dev-browse-v1','environment':'dev','requests':3,'application_trace_id':'a'*32}}],[{'points':[{'value':{'boolValue':True}}]}]];live.kube.return_value={'items':[{'metadata':{'name':'current'},'spec':{'containers':[{'image':frontend['repository']+'@'+frontend['digest']}]}}]};live.get.return_value={'spans':[{'labels':{'service.name':'frontend','deployment.environment.name':'dev','release_set_id':RECORD['release_set_id'],'service.version':u.r.REVISION,'component_digest':frontend['digest'],'service.instance.id':'old-instance'}}]}
  with tempfile.TemporaryDirectory() as directory:
   with self.assertRaisesRegex(ValueError,'natural_monitoring_pending'):edge.natural(live,RECORD,datetime.now(timezone.utc).isoformat(),'https-check',Path(directory)/'evidence.json')
 def test_cleanup_cannot_touch_other_namespace_or_unowned_key(self):
  with patch.object(a.socket,'create_connection') as connect:
   with self.assertRaisesRegex(ValueError,'cleanup_scope_mismatch'):a.exact_cleanup({'version':1,'kind':'issue157-shopping-journey','environment':'dev','session':'somebody-else'},'dev')
   connect.assert_not_called()

if __name__=='__main__':unittest.main()
