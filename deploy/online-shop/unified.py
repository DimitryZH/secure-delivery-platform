#!/usr/bin/env python3
"""Canonical sequential complete-shop delivery; historical pipelines stay retained."""
import argparse,copy,gzip,hashlib,importlib.util,io,json,os,re,shutil,subprocess,tarfile,urllib.error
from datetime import datetime,timedelta,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('frozen_promotion',HERE/'promotion.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
c=base.c;r=base.r;w=base.w;require=base.require
ENVS=base.ENVS;INTERNAL=base.INTERNAL;PREFIX=base.PREFIX
release_name=base.release_name;utc=base.utc;Live=base.Live;protected_put=base.protected_put;authority=base.authority;capacity=base.capacity;resolved_skaffold=base.resolved_skaffold;native_release=base.native_release
FILES=(*base.FILES,'deploy/online-shop/unified.py','deploy/online-shop/unified-acceptance.py','deploy/online-shop/unified-edge.py','deploy/online-shop/unified-policy-v1.json','deploy/online-shop/promotion-acceptance.json','deploy/online-shop/updated-dev-risk-assessment.md','terraform/foundation/catalog-runtime.tf','terraform/foundation/complete-promotion.tf')

def policy():
 q=r.read(HERE/'unified-policy-v1.json');require(set(q)=={'version','workflow','release_set_id','pipeline','retired_pipeline','order','internal_node_selector','bootstrap_evidence','bootstrap_sha256'} and type(q['version']) is int and q['version']==1 and q['workflow']=='unified-v1' and q['order']==list(ENVS) and q['pipeline']=='complete-shop' and q['retired_pipeline']=='catalog-dev' and q['release_set_id']==base.policy()['release_set_id'],'unified_policy')
 require(q['internal_node_selector']=={'kubernetes.io/os':'linux','kubernetes.io/arch':'amd64','iam.gke.io/gke-metadata-server-enabled':'true'},'unified_shared_placement')
 require(q['bootstrap_evidence']=='promotion-acceptance.json' and r.sha((HERE/q['bootstrap_evidence']).read_bytes().replace(b'\r\n',b'\n'))==q['bootstrap_sha256'],'bootstrap_evidence_binding');return {**base.policy(),**q}

def reviewed(record,revision,validator_revision=None):
 validator_revision=validator_revision or revision;base.reviewed(record,revision,validator_revision)
 if validator_revision!=revision:
  # Reviewed runtime-validator fixes may interpret native API fields without
  # replacing the immutable source, policy, edge checks or historical contracts.
  with r.fetched(r.SDP,revision) as source:
   for name in FILES:
    if name not in ['deploy/online-shop/unified.py','deploy/online-shop/unified-acceptance.py']:require((ROOT/name).read_bytes().replace(b'\r\n',b'\n')==source.blob(name),'unified_deployment_contract_changed')
 with r.fetched(r.SDP,validator_revision) as source:
  for name in FILES:require((ROOT/name).read_bytes().replace(b'\r\n',b'\n')==source.blob(name),'unreviewed_unified_files')
 policy()

def target(env):require(env in ENVS,'unknown_environment');return env

def render(record,revision,refs,env):
 docs=base.render(record,revision,refs,target(env))
 if env in INTERNAL:
  for d in docs:
   if d['kind'] in ['Deployment','DaemonSet']:
    pod=d['spec']['template']['spec'];pod['nodeSelector']=copy.deepcopy(policy()['internal_node_selector'])
 return docs

labels=base.labels

def rendered(record,revision,refs,release,env):
 docs=render(record,revision,refs,env);values=labels(release,env)
 for d in docs:
  if d['kind'] in ['Deployment','DaemonSet','Service']:
   metadata=[d['metadata']]+([d['spec']['template']['metadata']] if d['kind'] in ['Deployment','DaemonSet'] else [])
   for item in metadata:item['labels']={**item.get('labels',{}),**values}
 return docs

def inventory(docs,record,revision,refs,release,env):
 require(r.canonical(docs)==r.canonical(rendered(record,revision,refs,release,env)),'unified_inventory_mismatch')
 return {'environment':env,'resources':len(docs),'release_set_id':record['release_set_id']}

def acceptance_module():
 spec=importlib.util.spec_from_file_location('unified_acceptance',HERE/'unified-acceptance.py');a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a);return a

def edge_module():
 spec=importlib.util.spec_from_file_location('unified_edge',HERE/'unified-edge.py');a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a);return a

def source_bundle(record,revision,refs,release,output):
 release_name(release);output=Path(output);require(not output.exists(),'bundle_must_not_exist');output.mkdir(parents=True)
 annotations={PREFIX+'release-set-id':record['release_set_id'],PREFIX+'producing-configuration':record['configuration_revision'],PREFIX+'deployment-configuration':revision}
 members={}
 for env in ENVS:
  docs=render(record,revision,refs,env);raw=(json.dumps({'apiVersion':'v1','kind':'List','items':docs},indent=2)+'\n').encode();name='rendered/'+env+'/shop.json';members[name]=raw;(output/name).parent.mkdir(parents=True,exist_ok=True);(output/name).write_bytes(raw)
  annotations[PREFIX+'inventory-'+env]=r.sha(r.canonical(rendered(record,revision,refs,release,env)))
 members['skaffold.yaml']=(HERE/'promotion-skaffold.yaml').read_bytes().replace(b'\r\n',b'\n');(output/'skaffold.yaml').write_bytes(members['skaffold.yaml']);buffer=io.BytesIO()
 with tarfile.open(fileobj=buffer,mode='w') as archive:
  for name,raw in sorted(members.items()):
   info=tarfile.TarInfo(name);info.size=len(raw);info.mode=0o644;info.mtime=0;archive.addfile(info,io.BytesIO(raw))
 raw=gzip.compress(buffer.getvalue(),mtime=0);(output/'source.tar.gz').write_bytes(raw);annotations[PREFIX+'source-sha256']=r.sha(raw);annotations[PREFIX+'workflow']='unified-v1'
 result={'release':release,'release_set_id':record['release_set_id'],'deployment_revision':revision,'annotations':annotations,'source_sha256':r.sha(raw),'image_builds':0};(output/'preparation.json').write_text(json.dumps(result,indent=2)+'\n');return result

def create_release(record,revision,refs,release,bundle,live):
 """Use SDK source/render semantics; never pass images, build or bypass flags."""
 release_name(release);bundle=Path(bundle);saved=r.read(bundle/'preparation.json')
 require(saved['release']==release and saved['deployment_revision']==revision and saved['release_set_id']==record['release_set_id'],'bundle_identity')
 raw=(bundle/'source.tar.gz').read_bytes();require(r.sha(raw)==saved['source_sha256']==saved['annotations'][PREFIX+'source-sha256'],'source_archive_hash')
 validate_archive(raw,record,revision,refs)
 root=ROOT/'.local-validation/complete-unified'/release_name(release);root.mkdir(parents=True,exist_ok=True)
 try:
  existing=native_release(live,release);require(all(existing.get('annotations',{}).get(k)==v for k,v in saved['annotations'].items()),'existing_release_collision')
  existing_bytes,obj=live.current_object(existing['skaffoldConfigUri']);require(existing_bytes==raw,'existing_source_collision')
  return {'status':'existing_release','release':existing,'source':obj}
 except urllib.error.HTTPError as error:
  if error.code!=404:raise
 obj=protected_put(live,r.policy()['project']+'-clouddeploy','source/complete-unified/'+release_name(release)+'-'+r.sha(raw)+'.tar.gz',raw,False,root/'source.intent.json')
 executable=shutil.which('gcloud');require(executable is not None,'gcloud_executable_unavailable')
 # --to-target controls the automatic initial rollout and is mutually exclusive
 # with disabling it. Dev is explicitly requested after the unified preflight.
 args=[executable,'deploy','releases','create',release_name(release),'--project='+policy()['project'],'--region='+policy()['region'],'--delivery-pipeline=complete-shop','--source='+obj['uri'].split('#')[0],'--gcs-source-staging-dir=gs://'+r.policy()['project']+'-clouddeploy/source','--skaffold-file=skaffold.yaml','--disable-initial-rollout','--annotations='+','.join(k+'='+v for k,v in saved['annotations'].items()),'--quiet','--format=json']
 with (root/'release.intent.json').open('x') as f:json.dump(args,f);f.flush();os.fsync(f.fileno())
 try:r.command(args)
 except (OSError,subprocess.SubprocessError):native_release(live,release)  # Unknown response: lookup only.
 actual=native_release(live,release);require(all(actual['annotations'].get(k)==v for k,v in saved['annotations'].items()),'existing_release_collision');return {'status':'release_created_no_rollout','release':actual,'source':obj}

def validate_archive(raw,record,revision,refs):
 with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
  files=archive.getmembers();require(len(files)==4 and all(x.isfile() for x in files) and {x.name for x in files}=={'skaffold.yaml',*[f'rendered/{e}/shop.json' for e in ENVS]},'unexpected_archive_members')
  require(archive.extractfile('skaffold.yaml').read()==(HERE/'promotion-skaffold.yaml').read_bytes().replace(b'\r\n',b'\n'),'source_skaffold_mismatch')
  for env in ENVS:require(r.decode(archive.extractfile('rendered/'+env+'/shop.json').read())=={'apiVersion':'v1','kind':'List','items':render(record,revision,refs,env)},'source_manifest_mismatch')

def target_snapshot(live,release,env):
 p=policy();parent='https://clouddeploy.googleapis.com/v1/projects/'+p['project']+'/locations/'+p['region'];actual=native_release(live,release)
 pipeline=live.get(parent+'/deliveryPipelines/complete-shop');require(not pipeline.get('suspended',False),'unified_pipeline_suspended');configured=live.get(parent+'/targets/'+env);snapshot=next(x for x in actual['targetSnapshots'] if x['targetId']==env)
 expected={'stages':[{'targetId':e,'profiles':[e]} for e in ENVS]}
 require(pipeline['serialPipeline']==actual['deliveryPipelineSnapshot']['serialPipeline']==expected and pipeline['uid']==actual['deliveryPipelineSnapshot']['uid'] and pipeline['etag']==actual['deliveryPipelineSnapshot']['etag'],'pipeline_snapshot_mismatch')
 require(bool(configured.get('requireApproval',False))==(env in INTERNAL) and bool(snapshot.get('requireApproval',False))==(env in INTERNAL),'target_approval_policy')
 require(all(configured.get(k)==snapshot.get(k) for k in ['uid','etag','gke','executionConfigs','requireApproval']),'target_snapshot_mismatch')
 require(configured['gke']['cluster']==p['cluster'],'target_cluster_mismatch')
 expected_sa=r.read(ROOT/'deploy/environments.json')['deployment_service_account']
 require({u for x in configured['executionConfigs'] for u in x['usages']}=={'RENDER','DEPLOY'},'target_execution_usages')
 for x in configured['executionConfigs']:
  require(x['serviceAccount']==expected_sa and x['artifactStorage']=='gs://'+p['project']+'-clouddeploy/rendered/'+env and set(x['usages'])<={'RENDER','DEPLOY'} and not x.get('privatePool'),'target_execution_identity')
  require(not x.get('defaultPool') or (x['defaultPool'].get('serviceAccount')==expected_sa and x['defaultPool'].get('artifactStorage')==x['artifactStorage']),'target_default_pool_identity')
 require(not live.pages(parent+'/deliveryPipelines/complete-shop/automations','automations'),'automatic_promotion_forbidden')
 return actual,configured

def artifact_checks(live,actual,record,revision,refs,release,env):
 import yaml
 annotations=actual.get('annotations',{});require(annotations.get(PREFIX+'workflow')=='unified-v1','not_a_unified_release');require(annotations.get(PREFIX+'release-set-id')==record['release_set_id'] and annotations.get(PREFIX+'deployment-configuration')==revision and annotations.get(PREFIX+'producing-configuration')==record['configuration_revision'],'release_annotations')
 raw,source=live.current_object(actual['skaffoldConfigUri']);require(source['sha256']==annotations.get(PREFIX+'source-sha256'),'immutable_source_hash');validate_archive(raw,record,revision,refs)
 art=actual['targetArtifacts'][env];raw,manifest=live.current_object(art['artifactUri'].rstrip('/')+'/'+art['manifestPath']);docs=[d for d in yaml.safe_load_all(raw) if d is not None]
 if len(docs)==1 and docs[0].get('kind')=='List':docs=docs[0]['items']
 inventory(docs,record,revision,refs,release,env);require(r.sha(r.canonical(docs))==annotations.get(PREFIX+'inventory-'+env),'immutable_inventory_commitment')
 raw,resolved=live.current_object(art['artifactUri'].rstrip('/')+'/'+art['skaffoldConfigPath']);skaf=yaml.safe_load(raw)
 resolved_skaffold(skaf,env)
 return {'source':source,'rendered':manifest,'resolved_skaffold':resolved,'inventory':len(docs)}

def security_checks(live,env):
 p=policy();cluster=live.cluster or live.get('https://container.googleapis.com/v1/'+p['cluster']);live.cluster=cluster
 require(cluster.get('binaryAuthorization',{}).get('evaluationMode')=='PROJECT_SINGLETON_POLICY_ENFORCE','cluster_admission_not_enforced')
 rule=live.get('https://binaryauthorization.googleapis.com/v1/projects/'+p['project']+'/policy')['clusterAdmissionRules']['us-central1-a.secure-delivery-platform']
 require(rule.get('evaluationMode')=='REQUIRE_ATTESTATION' and rule.get('enforcementMode')=='ENFORCED_BLOCK_AND_AUDIT_LOG' and rule.get('requireAttestationsBy')==[r.binding()['attestor']],'required_attestor_not_enforced')
 account='catalog-telemetry@'+p['project']+'.iam.gserviceaccount.com';iam=live.get('https://iam.googleapis.com/v1/projects/'+p['project']+'/serviceAccounts/'+account+':getIamPolicy',{})
 principal='serviceAccount:'+p['project']+'.svc.id.goog['+env+'/catalog-collector]'
 require(any(x['role']=='roles/iam.workloadIdentityUser' and principal in x.get('members',[]) and not x.get('condition') for x in iam.get('bindings',[])),'namespace_collector_identity_missing')
 project_iam=live.get('https://cloudresourcemanager.googleapis.com/v1/projects/'+p['project']+':getIamPolicy',{'options':{'requestedPolicyVersion':3}})
 for role in ['roles/cloudtrace.agent','roles/monitoring.metricWriter','roles/logging.logWriter']:
  require(any(x['role']==role and 'serviceAccount:'+account in x.get('members',[]) and not x.get('condition') for x in project_iam.get('bindings',[])),'collector_export_permission')
 deployer=r.read(ROOT/'deploy/environments.json')['deployment_service_account']
 for role in ['roles/clouddeploy.jobRunner','roles/container.developer']:
  require(any(x['role']==role and 'serviceAccount:'+deployer in x.get('members',[]) and not x.get('condition') for x in project_iam.get('bindings',[])),'deployer_execution_permission')
 repo=live.get('https://artifactregistry.googleapis.com/v1/projects/'+p['project']+'/locations/'+p['region']+'/repositories/secure-delivery:getIamPolicy')
 for node_account in {x['config']['serviceAccount'] for x in cluster['nodePools']}:
  require(any(x['role']=='roles/artifactregistry.reader' and 'serviceAccount:'+node_account in x.get('members',[]) and not x.get('condition') for x in repo.get('bindings',[])),'node_image_pull_permission')
 exclusions=live.get('https://logging.googleapis.com/v2/projects/'+p['project']+'/exclusions');require(not exclusions.get('nextPageToken'),'exclusion_pagination')
 filters={}
 if env=='dev':
  common='resource.type="k8s_container" resource.labels.cluster_name="secure-delivery-platform" resource.labels.namespace_name="dev" '
  filters['catalog-stdout-owned-by-collector']=common+'resource.labels.container_name="catalog" labels."k8s-pod/app"="productcatalogservice" log_id("stdout")'
  filters['complete-shop-stdout-owned-by-collector']=common+'resource.labels.container_name=("server" OR "redis") labels."k8s-pod/app"=("adservice" OR "cartservice" OR "checkoutservice" OR "currencyservice" OR "emailservice" OR "frontend" OR "paymentservice" OR "recommendationservice" OR "shippingservice" OR "redis-cart") log_id("stdout")'
 else:
  filters['complete-shop-'+env+'-stdout-owned-by-collector']='resource.type="k8s_container" resource.labels.cluster_name="secure-delivery-platform" resource.labels.namespace_name="'+env+'" resource.labels.container_name=("catalog" OR "server" OR "redis") labels."k8s-pod/app"=("productcatalogservice" OR "adservice" OR "cartservice" OR "checkoutservice" OR "currencyservice" OR "emailservice" OR "frontend" OR "paymentservice" OR "recommendationservice" OR "shippingservice" OR "redis-cart") log_id("stdout")'
 for name,expected in filters.items():
  item=next(x for x in exclusions.get('exclusions',[]) if x['name'].split('/')[-1]==name);require(not item.get('disabled',False) and re.sub(r'\s+','',item['filter'])==re.sub(r'\s+','',expected),'stdout_ownership_not_ready')
 sinks=live.get('https://logging.googleapis.com/v2/projects/'+p['project']+'/sinks');require(not sinks.get('nextPageToken') and {x['name'] for x in sinks['sinks']}=={'_Default','_Required'} and all(not x.get('disabled',False) for x in sinks['sinks']),'duplicate_log_sinks')
 require(cluster.get('workloadIdentityConfig',{}).get('workloadPool')==p['project']+'.svc.id.goog','workload_identity_pool')
 namespace=live.kube('/api/v1/namespaces/'+env);require(namespace['status']['phase']=='Active','namespace_unavailable')
 for path in ([] if env=='dev' else ['/apis/gateway.networking.k8s.io/v1/namespaces/'+env+'/gateways','/apis/gateway.networking.k8s.io/v1/namespaces/'+env+'/httproutes','/apis/networking.k8s.io/v1/namespaces/'+env+'/ingresses']):
  require(not live.kube(path).get('items'),'unexpected_public_route')
 permissions=['clouddeploy.rollouts.create','clouddeploy.releases.get','clouddeploy.targets.get','container.clusters.get'];got=live.get('https://cloudresourcemanager.googleapis.com/v1/projects/'+p['project']+':testIamPermissions',{'permissions':permissions});require(set(permissions)<=set(got.get('permissions',[])),'caller_deploy_permissions')
 deployer=r.read(ROOT/'deploy/environments.json')['deployment_service_account'];got=live.get('https://iam.googleapis.com/v1/projects/'+p['project']+'/serviceAccounts/'+deployer+':testIamPermissions',{'permissions':['iam.serviceAccounts.actAs']});require('iam.serviceAccounts.actAs' in got.get('permissions',[]),'caller_deployer_act_as')
 return {'admission':'enforced','namespace_identity':'verified','stdout_ownership':'verified','route_scope':'public Dev' if env=='dev' else 'internal','network_policy_enforcement':bool(cluster.get('networkPolicy',{}).get('enabled')),'isolation':p['isolation']}


def approved_rollout(live,release,env):
 rows=live.pages('https://clouddeploy.googleapis.com/v1/'+release+'/rollouts','rollouts');rows=[x for x in rows if x.get('targetId')==target(env)]
 expected='APPROVED' if env in INTERNAL else 'DOES_NOT_NEED_APPROVAL'
 require(len(rows)==1 and rows[0]['state']=='SUCCEEDED' and rows[0]['approvalState']==expected,'successful_sequential_rollout_required');return rows[0]

def writer(live):
 parent='https://clouddeploy.googleapis.com/v1/projects/'+policy()['project']+'/locations/'+policy()['region']+'/deliveryPipelines/'
 legacy=live.get(parent+'catalog-dev');current=live.get(parent+'complete-shop')
 require(legacy.get('suspended') is True and not current.get('suspended',False),'single_active_delivery_writer_required')
 for name in ['catalog-dev','complete-shop']:require(not live.pages(parent+name+'/automations','automations'),'automatic_promotion_forbidden')
 return {'active_pipeline':'complete-shop','retained_suspended_pipeline':'catalog-dev'}

def conflicts(live,release,env,*,pending_allowed=True):
 parent='https://clouddeploy.googleapis.com/v1/projects/'+policy()['project']+'/locations/'+policy()['region']+'/deliveryPipelines/'
 for pipeline in ['catalog-dev','complete-shop']:
  for rel in live.pages(parent+pipeline+'/releases','releases'):
   for row in live.pages('https://clouddeploy.googleapis.com/v1/'+rel['name']+'/rollouts','rollouts'):
    if row['state'] not in ['SUCCEEDED','FAILED','CANCELLED','HALTED','APPROVAL_REJECTED']:
     require(pending_allowed and pipeline=='complete-shop' and rel['name']==release and row['targetId']==env and env in INTERNAL and row['state']=='PENDING_APPROVAL' and row['approvalState']=='NEEDS_APPROVAL','conflicting_rollout')

def historical(live,record,refs,env,snapshot=None):
 snapshot=snapshot or live.snapshot();a=acceptance_module();accepted=r.read(HERE/'promotion-acceptance.json')
 require(accepted['status']=='accepted_internal_demonstration' and accepted['release_set_id']==record['release_set_id'],'accepted_bootstrap_required')
 if env=='dev':
  old=r.read(HERE/'updated-dev-acceptance.json');release=old['cloud_deploy']['release'];revision=old['deployment_revision'];rollout=live.get('https://clouddeploy.googleapis.com/v1/'+old['cloud_deploy']['rollout']);require(rollout['state']=='SUCCEEDED','historical_dev_rollout_failed')
  proof=a.dev.runtime(snapshot,record,revision,a.plans_for(record)[0],refs,live.cloud);expected=w.legacy.clouddeploy_labels({'release_resource':release,'target_resource':'projects/'+policy()['project']+'/locations/'+policy()['region']+'/targets/dev'})
 else:
  release='projects/'+policy()['project']+'/locations/'+policy()['region']+'/deliveryPipelines/complete-shop/releases/'+accepted['cloud_deploy']['release'];revision=accepted['deployment_revision'];rollout=base.approved_rollout(live,release,env);proof=base.acceptance_module().runtime(snapshot,record,revision,refs,env,release);expected=base.labels(release,env)
 for field in ['pods','deployments','daemonsets']:
  for item in snapshot[field]['items']:
   if item['metadata'].get('namespace')!=env:continue
   require(all(item['metadata'].get('labels',{}).get(k)==v for k,v in expected.items()),'historical_delivery_owner_mismatch')
   if field!='pods':
    delivery_controller(item);require(all(item['spec']['template']['metadata'].get('labels',{}).get(k)==v for k,v in expected.items()),'historical_template_owner_mismatch')
 return {'environment':env,'release':release,'deployment_revision':revision,'rollout':rollout['name'],'runtime':proof}

def delivery_controller(item):
 metadata=item['metadata'];require(not metadata.get('ownerReferences'),'another_reconciling_controller')
 keys=set(metadata.get('labels',{}))|set(metadata.get('annotations',{}))
 require(not any(key.startswith(('argocd.argoproj.io/','kustomize.toolkit.fluxcd.io/','helm.toolkit.fluxcd.io/','meta.helm.sh/')) for key in keys),'another_reconciling_controller')
 require(not any(any(name in field.get('manager','').lower() for name in ['argocd','flux','helm-controller']) for field in metadata.get('managedFields',[])),'another_reconciling_controller')

def owners(live,record,revision,refs,release,env,*,after=False):
 snapshot=live.snapshot();limit=ENVS.index(target(env));result=[]
 for index,name in enumerate(ENVS):
  if index<limit or (index==limit and after):
   rollout=approved_rollout(live,release,name);proof=acceptance_module().runtime(snapshot,record,revision,refs,name,release);result.append({'environment':name,'owner':'complete-shop','rollout':rollout['name'],'runtime':proof})
  else:result.append(historical(live,record,refs,name,snapshot))
 return result

def risk_decision(live,uri,digest,record,env):
 if env in INTERNAL:return base.risk_decision(live,uri,digest,record,env)
 require(env=='dev','unknown_risk_environment');old=r.read(HERE/'updated-dev-acceptance.json');decision=old['owner_risk_acceptance']
 require(decision['explicit'] is True and decision['release_set_id']==record['release_set_id'] and decision['scope']=='public demonstration Dev environment; synthetic data only' and decision['blanket_security_exception'] is False and decision['production_security_approval'] is False and decision['security_controls_preserved'] is True,'dev_owner_risk_scope')
 require(decision['assessment']=='updated-dev-risk-assessment.md','dev_owner_risk_source')
 return {'decision':decision,'object':{'sha256':r.sha(r.canonical(decision)),'source':'reviewed updated-dev-acceptance.json and updated-dev-risk-assessment.md'},'reused':True}

def baseline(live,record,revision,refs,release,output):
 conflicts(live,release,'dev',pending_allowed=False);snap=live.snapshot();proof=[historical(live,record,refs,e,snap) for e in ENVS];edge=edge_module().observe(live,record,revision,refs,runtime=True)
 namespaces=live.kube('/api/v1/namespaces')['items'];uids={e:next(x['metadata']['uid'] for x in namespaces if x['metadata']['name']==e) for e in ENVS}
 controllers={field+'/'+x['metadata']['namespace']+'/'+x['metadata']['name']:x['metadata']['uid'] for field in ['deployments','daemonsets'] for x in snap[field]['items'] if x['metadata'].get('namespace') in ENVS}
 value={'version':1,'workflow':'unified-v1','release':release,'release_set_id':record['release_set_id'],'deployment_revision':revision,'bootstrap_sha256':policy()['bootstrap_sha256'],'historical_runtime':proof,'edge_monitoring':edge,'namespace_uids':uids,'controller_uids':controllers,'observed_at':datetime.now(timezone.utc).isoformat()}
 raw=r.canonical(value);path=Path(output);require(not path.exists(),'baseline_output_must_not_exist');path.mkdir(parents=True);obj=protected_put(live,policy()['project']+'-attestation-source','complete-unified-v1/'+record['release_set_id'][7:]+'/'+revision+'/'+release_name(release)+'/baseline-'+r.sha(raw)+'.json',raw,True,path/'baseline-upload.intent.json');(path/'baseline.private.json').write_bytes(raw)
 return {'baseline':obj,'status':'historical_runtime_and_controls_verified','mutation':'new held evidence only'}

def preservation(live,record,revision,refs,uri,sha,release,*,deployment_binding=False):
 raw,obj=live.object(uri,sha,held=True);held=r.decode(raw)
 require(held['version']==1 and held['workflow']=='unified-v1' and held['release']==release and held['release_set_id']==record['release_set_id'] and held['deployment_revision']==revision and held['bootstrap_sha256']==policy()['bootstrap_sha256'],'transition_baseline_binding')
 edge_observation=edge_module().observe(live,record,revision,refs,runtime=True,deployment_binding=deployment_binding);require(edge_observation['fingerprint']==held['edge_monitoring']['fingerprint'],'dev_edge_or_monitoring_config_changed')
 namespaces=live.kube('/api/v1/namespaces')['items'];require(all(next(x['metadata']['uid'] for x in namespaces if x['metadata']['name']==env)==uid for env,uid in held['namespace_uids'].items()),'namespace_recreated')
 for field in ['deployments','daemonsets']:
  rows=live.kube('/apis/apps/v1/'+field)['items'];observed={field+'/'+x['metadata']['namespace']+'/'+x['metadata']['name']:x['metadata']['uid'] for x in rows if x['metadata'].get('namespace') in ENVS}
  require(observed=={k:v for k,v in held['controller_uids'].items() if k.startswith(field+'/')},'controller_replaced_during_ownership_transition')
 return {'preservation':'passed','baseline':obj,'edge':'passed','monitoring_config':'unchanged','fingerprint':edge_observation['fingerprint'],'https_check_id':edge_observation['https_check_id']}

def predecessors(live,record,revision,refs,release,env,previous):
 result=[]
 for name in ENVS[:ENVS.index(target(env))]:
  uri,sha=previous[name];raw,obj=live.object(uri,sha,held=True);proof=r.decode(raw)
  require(proof['version']==1 and proof['environment']==name and proof['release']==release and proof['release_set_id']==record['release_set_id'] and proof['deployment_revision']==revision and proof.get('workflow')=='unified-v1','same_release_predecessor_required')
  require(all(proof[k][k]=='passed' for k in ['runtime','signals','journey','cleanup']) and proof['preservation']['preservation']=='passed','complete_predecessor_acceptance_required')
  rollout=approved_rollout(live,release,name);require(rollout['name']==proof['rollout'],'predecessor_rollout_binding');acceptance_module().runtime(live.snapshot(),record,revision,refs,name,release)
  if name=='dev':require(proof['natural_monitoring']['natural_monitoring']=='passed','dev_natural_monitoring_required')
  result.append({'environment':name,'acceptance':obj,'rollout':rollout['name']})
 return result

def preflight(live,record,revision,value,refs,release,env,risk_uri,risk_sha,baseline_uri,baseline_sha,previous):
 target(env);trust=authority(record,value,refs,live);started=datetime.now(timezone.utc);risk=risk_decision(live,risk_uri,risk_sha,record,env);single_writer=writer(live);conflicts(live,release,env)
 actual,_=target_snapshot(live,release,env);require(actual['renderState']=='SUCCEEDED','render_not_succeeded')
 rows=[x for x in live.pages('https://clouddeploy.googleapis.com/v1/'+release+'/rollouts','rollouts') if x.get('targetId')==env]
 if rows:
  expected={PREFIX+'workflow':'unified-v1',PREFIX+'risk-sha256':risk['object']['sha256'],PREFIX+'release-set-id':record['release_set_id']}
  require(len(rows)==1 and rows[0].get('annotations')==expected,'pending_rollout_risk_or_workflow_mismatch')
 raw,_=live.object(baseline_uri,baseline_sha,held=True);require(r.decode(raw)['release']==release,'baseline_wrong_release')
 upstream=predecessors(live,record,revision,refs,release,env,previous);current=owners(live,record,revision,refs,release,env)
 security=security_checks(live,env);preserved=preservation(live,record,revision,refs,baseline_uri,baseline_sha,release,deployment_binding=env!='dev');budget=capacity(live.snapshot(),render(record,revision,refs,env),env);require(budget['capacity_ready'],'insufficient_rolling_overlap_capacity')
 if env=='dev':
  gateway=next(d for d in render(record,revision,refs,env) if d['kind']=='Gateway');w.gateway_dry_run(gateway,live.cloud)
 artifacts=artifact_checks(live,actual,record,revision,refs,release,env);ended=datetime.now(timezone.utc);require(ended-started<=timedelta(minutes=5),'preflight_collection_stale')
 return {'decision':'READY','workflow':'unified-v1','release':release,'environment':env,'release_set_id':record['release_set_id'],'deployment_revision':revision,'observed_at':ended.isoformat(),'valid_until':(started+timedelta(minutes=5)).isoformat(),'approval_required':env in INTERNAL,'risk_acceptance':risk,'writer':single_writer,'predecessors':upstream,'current_owners':current,'trust':trust,'security':security,'preservation':preserved,'capacity':budget,'artifacts':artifacts,'mutation_performed':False}

def request_rollout(live,proof):
 require(proof['decision']=='READY' and proof['workflow']=='unified-v1' and proof['environment'] in ENVS and datetime.now(timezone.utc)<utc(proof['valid_until']),'fresh_unified_preflight_required');env=proof['environment'];release=proof['release'];url='https://clouddeploy.googleapis.com/v1/'+release+'/rollouts'
 body={'targetId':env,'annotations':{PREFIX+'workflow':'unified-v1',PREFIX+'risk-sha256':proof['risk_acceptance']['object']['sha256'],PREFIX+'release-set-id':proof['release_set_id']}}
 rows=[x for x in live.pages(url,'rollouts') if x.get('targetId')==env]
 if rows:require(len(rows)==1 and rows[0].get('annotations')==body['annotations'],'existing_unified_rollout_collision');return {'status':'existing_rollout','rollout':rows[0],'resubmitted':False}
 root=ROOT/'.local-validation/complete-unified'/release_name(release);root.mkdir(parents=True,exist_ok=True);name=env+'-001'
 with (root/(env+'.rollout.intent.json')).open('x') as f:json.dump({'release':release,'rollout_id':name,'body':body,'preflight':proof},f);f.flush();os.fsync(f.fileno())
 try:live.get(url+'?rolloutId='+name,body)
 except (OSError,ValueError):pass
 row=live.get(url+'/'+name);require(row['targetId']==env and row.get('annotations')==body['annotations'],'rollout_readback_binding')
 if env in INTERNAL:require(row['state']=='PENDING_APPROVAL' and row['approvalState']=='NEEDS_APPROVAL','native_owner_approval_required')
 else:require(row['approvalState']=='DOES_NOT_NEED_APPROVAL' and row['state'] in ['PENDING','IN_PROGRESS','SUCCEEDED'],'unexpected_dev_approval_or_state')
 return {'status':'pending_owner_approval' if env in INTERNAL else 'dev_rollout_requested','rollout':row,'approval_performed':False,'resubmitted':False}

def matches_node(spec,node):
 require(not spec.get('affinity'),'unexpected_runtime_affinity')
 return all(node['metadata']['labels'].get(k)==v for k,v in spec.get('nodeSelector',{}).items())


def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['baseline','prepare','create-release','preflight','request','runtime','journey','accept'])
 for name in ['candidate','deployment-revision','validator-revision','release','environment','output-dir','bundle','risk-object','risk-sha256','baseline','baseline-sha256','dev-acceptance','dev-acceptance-sha256','stage-acceptance','stage-acceptance-sha256','journey-dir']:parser.add_argument('--'+name,required=name in ['candidate','deployment-revision','release'])
 args=parser.parse_args()
 try:
  record=r.read(args.candidate);revision=args.deployment_revision;validator=args.validator_revision or revision;release=args.release;release_name(release)
  require(validator==revision or args.action in ['preflight','request','runtime','journey','accept'],'validator_override_cannot_create_source_or_baseline')
  reviewed(record,revision,validator);a=acceptance_module();value,refs=a.plans_for(record);c.validate_candidate(record,record['configuration_revision'],refs);live=Live(r.Cloud());env=args.environment
  previous={'dev':(args.dev_acceptance,args.dev_acceptance_sha256),'stage':(args.stage_acceptance,args.stage_acceptance_sha256)}
  if args.action=='baseline':authority(record,value,refs,live);result=baseline(live,record,revision,refs,release,args.output_dir)
  elif args.action=='prepare':authority(record,value,refs,live);result=source_bundle(record,revision,refs,release,args.output_dir)
  elif args.action=='create-release':authority(record,value,refs,live);writer(live);result=create_release(record,revision,refs,release,args.bundle,live)
  elif args.action in ['preflight','request']:
   result=preflight(live,record,revision,value,refs,release,env,args.risk_object,args.risk_sha256,args.baseline,args.baseline_sha256,previous)
   if args.action=='request':result=request_rollout(live,result)
  else:
   authority(record,value,refs,live);writer(live);rollout=approved_rollout(live,release,env);risk=risk_decision(live,args.risk_object,args.risk_sha256,record,env);require(rollout['annotations'].get(PREFIX+'risk-sha256')==risk['object']['sha256'] and rollout['annotations'].get(PREFIX+'workflow')=='unified-v1','rollout_risk_or_workflow_binding')
   if args.action=='runtime':result=a.runtime(live.snapshot(),record,revision,refs,env,release)
   elif args.action=='journey':
    predecessors(live,record,revision,refs,release,env,previous);owners(live,record,revision,refs,release,env,after=True);preservation(live,record,revision,refs,args.baseline,args.baseline_sha256,release,deployment_binding=True);result=a.owned_journey(live,record,revision,refs,env,release,args.output_dir)
   else:result=a.accept(live,record,revision,refs,env,release,args.journey_dir,args.baseline,args.baseline_sha256,previous)
  result['validator_revision']=validator;print(json.dumps(result,sort_keys=True));return 0
 except (OSError,ValueError,KeyError,TypeError,AttributeError,StopIteration,subprocess.SubprocessError):
  print(json.dumps({'status':'BLOCKED','trusted':False,'reason':'unified_contract_or_evidence_failed'}));return 3

if __name__=='__main__':raise SystemExit(main())
