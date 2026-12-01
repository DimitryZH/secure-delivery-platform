#!/usr/bin/env python3
"""Reviewed complete-release promotion; Dev's frozen delivery path stays unchanged."""
import argparse,base64,copy,gzip,hashlib,importlib.util,io,json,os,re,shutil,ssl,subprocess,tarfile,urllib.error,urllib.parse,urllib.request
from datetime import datetime,timedelta,timezone
from itertools import product
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('promotion_dev',HERE/'complete.py');w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
c=w.c;r=c.r;require=c.require
FILES=('deploy/online-shop/promotion.py','deploy/online-shop/promotion-acceptance.py','deploy/online-shop/promotion-policy-v1.json','deploy/online-shop/promotion-skaffold.yaml','deploy/online-shop/promotion-requirements.txt','deploy/online-shop/updated-dev-acceptance.json','cloudbuild/online-shop/updated-complete-acceptance.json')
ENVS=('dev','stage','prod');INTERNAL=('stage','prod');PREFIX='release.secure-delivery.dev/'

def policy():
 p=r.read(HERE/'promotion-policy-v1.json')
 require(set(p)=={'version','project','region','cluster','pipeline','release_set_id','environments','internal_targets','approval_required','workload_selector','collector_cpu_request','isolation'},'promotion_policy_fields')
 require(type(p['version']) is int and p['version']==1 and p['project']==r.policy()['project'] and p['region']==r.policy()['region'] and p['cluster']=='projects/'+p['project']+'/locations/us-central1-a/clusters/secure-delivery-platform' and p['pipeline']=='complete-shop','promotion_binding')
 require(p['environments']==list(ENVS) and p['internal_targets']==list(INTERNAL) and p['approval_required']==list(INTERNAL) and p['workload_selector']=={'delivery-capacity':'complete-shop-internal'} and p['collector_cpu_request']=='100m','promotion_environments')
 require(p['release_set_id']==r.read(ROOT/'cloudbuild/online-shop/updated-complete-acceptance.json')['release_set_id'],'promotion_accepted_release')
 return p

def target(env):
 require(env in ENVS,'unknown_environment');return env

def release_name(release):
 p=policy();prefix='projects/'+p['project']+'/locations/'+p['region']+'/deliveryPipelines/'+p['pipeline']+'/releases/'
 require(re.fullmatch(re.escape(prefix)+r'[a-z][a-z0-9-]{0,62}',release or ''),'promotion_release_resource');return release.removeprefix(prefix)

def reviewed(record,revision,validator_revision=None):
 validator_revision=validator_revision or revision
 w.reviewed(record,revision)
 if validator_revision!=revision:
  # A validator correction must itself be canonical-main reviewed. It cannot
  # replace the deployed policy, source profile, runtime validator or evidence.
  c.reviewed(validator_revision)
  with r.fetched(r.SDP,revision) as source:
   for name in FILES:
    if name!='deploy/online-shop/promotion.py':require((ROOT/name).read_bytes().replace(b'\r\n',b'\n')==source.blob(name),'deployment_promotion_contract_changed')
 with r.fetched(r.SDP,validator_revision) as source:
  for name in FILES:require((ROOT/name).read_bytes().replace(b'\r\n',b'\n')==source.blob(name),'unreviewed_promotion_files')
 require(record['release_set_id']==policy()['release_set_id'],'unaccepted_promotion_release')

def annotations(record,revision,identity,digest,env):
 return {**w.meta(record,revision,identity,digest),PREFIX+'environment':target(env)}

def collector(record,env,metrics=False):
 target(env);q=copy.deepcopy(w.redis_metrics_config(record) if metrics else w.collector_config(record))
 for value in q['processors'].values():
  for attr in value.get('attributes',[]):
   if attr['key'] in ['deployment.environment.name','k8s.namespace.name']:attr['value']=env
  for signal in ['traces','metrics']:
   for kind,expressions in value.get(signal,{}).items():
    value[signal][kind]=[x.replace('resource.attributes["deployment.environment.name"] != "dev"','resource.attributes["deployment.environment.name"] != "'+env+'"') for x in expressions]
 for receiver in q['receivers'].values():
  if 'include' in receiver:receiver['include']=[x.replace('/var/log/pods/dev_','/var/log/pods/'+env+'_') for x in receiver['include']]
  if receiver.get('endpoint')=='redis-cart.dev.svc.cluster.local:6379':receiver['endpoint']='redis-cart.'+env+'.svc.cluster.local:6379'
 return q

def render(record,revision,refs,env):
 target(env);c.validate_candidate(record,record['configuration_revision'],refs)
 if env=='dev':return w.render(record,revision,refs)
 docs=[d for d in w.render(record,revision,refs) if d['kind'] in ['Deployment','DaemonSet','Service','ServiceAccount','ConfigMap']]
 require(len(docs)==39,'promotion_base_inventory');renames={}
 for d in docs:
  d['metadata']['namespace']=env
  if PREFIX+'environment' in d['metadata'].get('annotations',{}):d['metadata']['annotations'][PREFIX+'environment']=env
  if d['kind']=='ConfigMap':
   metrics=d['metadata']['name'].startswith('shop-redis-metrics-');raw=json.dumps(collector(record,env,metrics),indent=2,sort_keys=True)+'\n';new=('shop-redis-metrics-' if metrics else 'shop-collector-')+r.sha(raw.encode())[:12];renames[d['metadata']['name']]=new;d['metadata']['name']=new;d['data']={'config.json':raw}
  if d['kind'] in ['Deployment','DaemonSet']:
   template=d['spec']['template'];template['metadata']['annotations'][PREFIX+'environment']=env;pod=template['spec']
   pod['nodeSelector'].update(policy()['workload_selector'])
   if d['kind']=='DaemonSet':pod['containers'][0]['resources']['requests']['cpu']=policy()['collector_cpu_request']
   for app in pod['containers']:
    for item in app.get('env',[]):
     if item['name']=='ONLINE_SHOP_ENVIRONMENT':item['value']=env
     if item['name']=='OTEL_EXPORTER_OTLP_ENDPOINT':item['value']='http://catalog-collector.'+env+'.svc.cluster.local:4317'
 for d in docs:
  if d['kind'] in ['Deployment','DaemonSet']:
   for volume in d['spec']['template']['spec'].get('volumes',[]):
    if 'configMap' in volume:volume['configMap']['name']=renames[volume['configMap']['name']]
  if d['kind']=='Service':require(d['spec']['type']=='ClusterIP','internal_service_required')
 return sorted(docs,key=lambda d:(d['kind'],d['metadata']['name']))

def labels(release,env):
 name=release_name(release);p=policy();target(env)
 return {'app.kubernetes.io/managed-by':'google-cloud-deploy','deploy.cloud.google.com/project-id':p['project'],'deploy.cloud.google.com/location':p['region'],'deploy.cloud.google.com/delivery-pipeline-id':p['pipeline'],'deploy.cloud.google.com/release-id':name,'deploy.cloud.google.com/target-id':env}

def rendered(record,revision,refs,release,env):
 docs=render(record,revision,refs,env);values=labels(release,env)
 for d in docs:
  if d['kind'] in ['Deployment','DaemonSet','Service']:
   items=[d['metadata']]
   if d['kind'] in ['Deployment','DaemonSet']:items.append(d['spec']['template']['metadata'])
   for item in items:item['labels']={**item.get('labels',{}),**values}
 return docs

def inventory(docs,record,revision,refs,release,env):
 require(r.canonical(docs)==r.canonical(rendered(record,revision,refs,release,env)),'promotion_inventory_mismatch')
 return {'environment':env,'resources':len(docs),'release_set_id':record['release_set_id'],'internal':env in INTERNAL}


# Frozen Dev overlap accounting, with an explicit target namespace.
def capacity(snapshot, documents, environment):
    target(environment)
    # Actual old Pods stay charged to their nodes. New replicas obey the reviewed
    # selectors; a feasible aggregate or hypothetical repacking is insufficient.
    nodes=snapshot["nodes"]["items"];pods=snapshot["pods"]["items"];bins=[]
    active=[p for p in pods if p.get("status",{}).get("phase") not in ("Succeeded","Failed")]
    shop=(*c.MEMBERS,"catalog-collector","shop-redis-metrics")
    def member(p):
        return p["metadata"].get("namespace")==environment and p["metadata"].get("labels",{}).get("app") in shop
    for node in nodes:
        labels=node["metadata"]["labels"]
        require(labels.get("kubernetes.io/os")=="linux" and labels.get("kubernetes.io/arch")=="amd64"
            and labels.get("iam.gke.io/gke-metadata-server-enabled")=="true" and not node["spec"].get("taints")
            and not node["spec"].get("unschedulable") and any(x["type"]=="Ready" and x["status"]=="True" for x in node["status"]["conditions"]),"node_constraints_or_readiness")
        current=[p for p in active if p.get("spec",{}).get("nodeName")==node["metadata"]["name"] and not member(p)]
        alloc=node["status"]["allocatable"]
        bins.append([w.ap.quantity(alloc["cpu"],True)-sum(w.ap.pod_requests(p,"cpu") for p in current),
            w.ap.quantity(alloc["memory"])-sum(w.ap.pod_requests(p,"memory") for p in current),int(alloc["pods"])-len(current)])
    require(bins,"no_nodes")
    indices={n["metadata"]["name"]:i for i,n in enumerate(nodes)}
    def need(p):return [w.ap.pod_requests(p,"cpu"),w.ap.pod_requests(p,"memory"),1]
    def eligible(spec):
        require(not any(spec.get(k) for k in ("nodeName","affinity","topologySpreadConstraints","tolerations"))
                and spec.get("schedulerName","default-scheduler")=="default-scheduler","unsupported_capacity_placement")
        return [i for i,n in enumerate(nodes) if all(n["metadata"]["labels"].get(k)==v
                for k,v in spec.get("nodeSelector",{}).items())]
    demand=[];recreate=[]
    for d in documents:
        if d["kind"] not in ("Deployment","DaemonSet"):continue
        pod=d["spec"]["template"];targets=eligible(pod["spec"]);new=(need(pod),targets)
        old=[p for p in active if member(p) and p["metadata"]["labels"]["app"]==d["metadata"]["name"] and p.get("spec",{}).get("nodeName")]
        require(all(p["spec"]["nodeName"] in indices for p in old),"capacity_old_node_unknown")
        if d["kind"]=="DaemonSet":
            for i in targets:
                existing=[p for p in old if indices[p["spec"]["nodeName"]]==i]
                # maxSurge=0: reserve one agent, or larger actual old requests.
                amounts=[max(new[0][axis],sum(need(p)[axis] for p in existing)) for axis in range(3)]
                demand.append((amounts,[i]))
            if not targets:demand.append(new)
        elif d["spec"]["strategy"]["type"]=="Recreate":
            require(len(old)<=1,"capacity_recreate_not_singleton")
            # Evaluate every before/after placement combination for singleton
            # Redis and metrics. Never invent overlapping Redis replicas.
            choices=[new]
            if old:choices.append((need(old[0]),[indices[old[0]["spec"]["nodeName"]]]))
            recreate.append(choices)
        else:
            demand += [(need(p),[indices[p["spec"]["nodeName"]]]) for p in old]
            # First-ever namespace creation has one desired replica. A later
            # rolling update still charges the actual old Pod plus maxSurge=1.
            demand += [new for _ in range(max(1,2-len(old)) if old else 1)]
    # Preserve the existing 800m operational/negative-test budget and add hard
    # 100m/128Mi headroom on each node, rather than aggregate-only free space.
    demand += [(amounts,list(range(len(bins)))) for amounts in
        [[100,128*1024**2,0] for _ in range(3)] + [[200,256*1024**2,1],[300,512*1024**2,0]]]
    demand += [([100,128*1024**2,0],[i]) for i in range(len(bins))]
    outcomes=[]
    for choices in product(*recreate):
        remaining=copy.deepcopy(bins);failures=sum(any(x<0 for x in row) for row in remaining)
        # Constrained old/new placements precede unbound operational reserves.
        for amounts,targets in sorted(demand+list(choices),key=lambda x:(len(x[1]),-x[0][0],-x[0][1])):
            index=next((i for i in targets if all(have>=amount for have,amount in zip(remaining[i],amounts))),None)
            if index is None:failures+=1
            else:remaining[index]=[have-amount for have,amount in zip(remaining[index],amounts)]
        outcomes.append((failures,remaining))
    failures,budget=max(outcomes,key=lambda x:(x[0],-min(row[0] for row in x[1])))
    pending=[p for p in active if not p.get("spec",{}).get("nodeName")]
    return {"capacity_ready":not failures and not pending,"unscheduled_budget_items":failures,"unassigned_pods":len(pending),
        "node_count":len(bins),"application_overlap_replicas":2,"redis_overlap_replicas":1,"collector_per_node":1,
        "per_node_headroom_cpu_m":100,"recreate_placement_scenarios":len(outcomes),
        "remaining_bins":[{"node":n["metadata"]["name"],"cpu_m":float(row[0]),"memory_mi":float(row[1]/1024**2),"slots":row[2]}
            for n,row in zip(nodes,budget)]}


def utc(value):
 value=datetime.fromisoformat(value.replace('Z','+00:00'));require(value.tzinfo is not None,'timezone_required');return value

class Live:
 def __init__(self,cloud):self.cloud=cloud;self.cluster=None
 def get(self,url,body=None):return r.decode(self.cloud.request(url,body))
 def pages(self,url,key,body=None):
  rows=[];token='';seen=set()
  for _ in range(100):
   query=url+('&' if '?' in url else '?')+urllib.parse.urlencode({'pageToken':token}) if body is None else url
   data=self.get(query,{**body,**({'pageToken':token} if token else {})} if body is not None else None);rows+=data.get(key,[]);token=data.get('nextPageToken','')
   if not token:return rows
   require(token not in seen,'pagination_cycle');seen.add(token)
  raise ValueError('pagination_incomplete')
 def kube(self,path):
  if self.cluster is None:self.cluster=self.get('https://container.googleapis.com/v1/'+policy()['cluster'])
  context=ssl.create_default_context(cadata=base64.b64decode(self.cluster['masterAuth']['clusterCaCertificate']).decode())
  request=urllib.request.Request('https://'+self.cluster['endpoint']+path,headers={'Authorization':'Bearer '+self.cloud.token})
  with urllib.request.urlopen(request,context=context,timeout=60) as response:return r.decode(response.read())
 def snapshot(self):
  return {key:self.kube(path) for key,path in {'nodes':'/api/v1/nodes','pods':'/api/v1/pods','deployments':'/apis/apps/v1/deployments','daemonsets':'/apis/apps/v1/daemonsets','services':'/api/v1/services','endpoints':'/api/v1/endpoints','configmaps':'/api/v1/configmaps'}.items()}
 def object(self,uri,expected=None,held=False):
  match=re.fullmatch(r'gs://(sdp-gcp-(?:clouddeploy|attestation-source))/([^#]+)#([1-9][0-9]*)',uri or '');require(match is not None,'protected_object_required')
  bucket,name,gen=match.groups();url='https://storage.googleapis.com/storage/v1/b/'+bucket+'/o/'+urllib.parse.quote(name,safe='');meta=self.get(url+'?generation='+gen)
  require(meta['generation']==gen,'object_generation_mismatch');raw=self.cloud.request(url+'?alt=media&generation='+gen+'&ifGenerationMatch='+gen);digest=r.sha(raw)
  require(int(meta['size'])==len(raw) and (expected is None or digest==expected.removeprefix('sha256:')),'object_bytes_mismatch')
  if held:require(meta.get('temporaryHold') is True,'object_hold_required')
  else:require(utc(meta['retentionExpirationTime'])>=datetime.now(timezone.utc)+timedelta(minutes=75),'insufficient_artifact_protection')
  return raw,{'uri':uri,'sha256':digest,'generation':gen,'size':len(raw),'temporaryHold':meta.get('temporaryHold',False),'retention_expires_at':meta.get('retentionExpirationTime'),'observed_at':datetime.now(timezone.utc).isoformat()}
 def current_object(self,uri):
  bucket,name=uri.removeprefix('gs://').split('/',1);meta=self.get('https://storage.googleapis.com/storage/v1/b/'+bucket+'/o/'+urllib.parse.quote(name,safe=''));return self.object(uri+'#'+meta['generation'])

def authority(record,value,refs,live):
 c.validate_candidate(record,record['configuration_revision'],refs)
 require(record['release_set_id']==policy()['release_set_id'],'unaccepted_release_set')
 accepted=r.read(ROOT/'cloudbuild/online-shop/updated-complete-acceptance.json')['candidate_protection'];raw,_=live.object(accepted['uri'],accepted['sha256'],held=True)
 require(r.canonical(r.decode(raw))==r.canonical(record),'accepted_candidate_bytes_binding')
 proof=c.attest(record,record['configuration_revision'],value,refs,live.cloud,inspect=True)
 require(proof['status']=='trusted' and len(proof['components'])==11,'complete_trust_required');w.legacy.verify_support(live.cloud,w.legacy.collector_occurrence());return proof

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
 raw=gzip.compress(buffer.getvalue(),mtime=0);(output/'source.tar.gz').write_bytes(raw);annotations[PREFIX+'source-sha256']=r.sha(raw)
 result={'release':release,'release_set_id':record['release_set_id'],'deployment_revision':revision,'annotations':annotations,'source_sha256':r.sha(raw),'image_builds':0};(output/'preparation.json').write_text(json.dumps(result,indent=2)+'\n');return result

def protected_put(live,bucket,name,raw,hold,ledger):
 """One create-only mutation, then read-only recovery; exact bytes or collision."""
 base='https://storage.googleapis.com/storage/v1/b/'+bucket+'/o/'+urllib.parse.quote(name,safe='')
 try:meta=live.get(base)
 except urllib.error.HTTPError as error:
  if error.code!=404:raise
  ledger=Path(ledger);ledger.parent.mkdir(parents=True,exist_ok=True)
  with ledger.open('x') as f:json.dump({'bucket':bucket,'name':name,'sha256':r.sha(raw)},f);f.flush();os.fsync(f.fileno())
  url='https://storage.googleapis.com/upload/storage/v1/b/'+bucket+'/o?'+urllib.parse.urlencode({'uploadType':'media','name':name,'ifGenerationMatch':0})
  request=urllib.request.Request(url,data=raw,headers={'Authorization':'Bearer '+live.cloud.token,'Content-Type':'application/octet-stream'},method='POST')
  try:
   with urllib.request.build_opener(r.SafeRedirect()).open(request,timeout=90) as response:meta=r.decode(response.read())
  except (OSError,ValueError):meta=live.get(base)  # No repeated POST.
 gen=meta['generation'];uri='gs://'+bucket+'/'+name+'#'+gen
 existing=live.cloud.request(base+'?alt=media&generation='+gen+'&ifGenerationMatch='+gen)
 require(existing==raw and int(meta['size'])==len(raw),'protected_object_collision')
 if hold and not meta.get('temporaryHold'):
  request=urllib.request.Request(base+'?generation='+gen+'&ifGenerationMatch='+gen,data=r.canonical({'temporaryHold':True}),headers={'Authorization':'Bearer '+live.cloud.token,'Content-Type':'application/json'},method='PATCH')
  try:
   with urllib.request.build_opener(r.SafeRedirect()).open(request,timeout=60) as response:response.read()
  except OSError:pass  # Readback below decides; never waive an unknown hold.
 actual,proof=live.object(uri,r.sha(raw),held=hold);require(actual==raw,'protected_object_collision');return proof

def native_release(live,release):return live.get('https://clouddeploy.googleapis.com/v1/'+release)

def create_release(record,revision,refs,release,bundle,live):
 """Use SDK source/render semantics; never pass images, build or bypass flags."""
 release_name(release);bundle=Path(bundle);saved=r.read(bundle/'preparation.json')
 require(saved['release']==release and saved['deployment_revision']==revision and saved['release_set_id']==record['release_set_id'],'bundle_identity')
 raw=(bundle/'source.tar.gz').read_bytes();require(r.sha(raw)==saved['source_sha256']==saved['annotations'][PREFIX+'source-sha256'],'source_archive_hash')
 validate_archive(raw,record,revision,refs)
 root=ROOT/'.local-validation/complete-promotion'/release_name(release);root.mkdir(parents=True,exist_ok=True)
 try:
  existing=native_release(live,release);require(all(existing.get('annotations',{}).get(k)==v for k,v in saved['annotations'].items()),'existing_release_collision')
  existing_bytes,obj=live.current_object(existing['skaffoldConfigUri']);require(existing_bytes==raw,'existing_source_collision')
  return {'status':'existing_release','release':existing,'source':obj}
 except urllib.error.HTTPError as error:
  if error.code!=404:raise
 obj=protected_put(live,r.policy()['project']+'-clouddeploy','source/complete-promotion/'+release_name(release)+'-'+r.sha(raw)+'.tar.gz',raw,False,root/'source.intent.json')
 executable=shutil.which('gcloud');require(executable is not None,'gcloud_executable_unavailable')
 # --to-target controls the automatic initial rollout and is mutually exclusive
 # with disabling it. Stage is selected by the later approved rollout request.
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

def risk_decision(live,uri,digest,record,env):
 raw,proof=live.object(uri,digest,held=True);decision=r.decode(raw)
 require(set(decision)=={'version','environment','release_set_id','decision','scope','owner_approval_reference','accepted_at'},'risk_decision_fields')
 require(type(decision['version']) is int and decision['version']==1 and decision['environment']==env and decision['release_set_id']==record['release_set_id'] and decision['decision']=='owner_accepted','environment_owner_acceptance_required')
 require(decision['scope']=='internal demonstration; synthetic data only; shared trusted cluster' and type(decision['owner_approval_reference']) is str and decision['owner_approval_reference'].strip() and utc(decision['accepted_at'])<=datetime.now(timezone.utc),'owner_acceptance_scope')
 return {'decision':decision,'object':proof}

def target_snapshot(live,release,env):
 p=policy();parent='https://clouddeploy.googleapis.com/v1/projects/'+p['project']+'/locations/'+p['region'];actual=native_release(live,release)
 pipeline=live.get(parent+'/deliveryPipelines/complete-shop');configured=live.get(parent+'/targets/'+env);snapshot=next(x for x in actual['targetSnapshots'] if x['targetId']==env)
 expected={'stages':[{'targetId':e,'profiles':[e]} for e in ENVS]}
 require(pipeline['serialPipeline']==actual['deliveryPipelineSnapshot']['serialPipeline']==expected and pipeline['uid']==actual['deliveryPipelineSnapshot']['uid'] and pipeline['etag']==actual['deliveryPipelineSnapshot']['etag'],'pipeline_snapshot_mismatch')
 require(configured.get('requireApproval') is True and snapshot.get('requireApproval') is True,'mandatory_target_approval')
 require(all(configured.get(k)==snapshot.get(k) for k in ['uid','etag','gke','executionConfigs','requireApproval']),'target_snapshot_mismatch')
 require(configured['gke']['cluster']==p['cluster'],'target_cluster_mismatch')
 expected_sa=r.read(ROOT/'deploy/environments.json')['deployment_service_account']
 require({u for x in configured['executionConfigs'] for u in x['usages']}=={'RENDER','DEPLOY'},'target_execution_usages')
 for x in configured['executionConfigs']:
  require(x['serviceAccount']==expected_sa and x['artifactStorage']=='gs://'+p['project']+'-clouddeploy/rendered/'+env and set(x['usages'])<={'RENDER','DEPLOY'} and not x.get('privatePool'),'target_execution_identity')
  require(not x.get('defaultPool') or (x['defaultPool'].get('serviceAccount')==expected_sa and x['defaultPool'].get('artifactStorage')==x['artifactStorage']),'target_default_pool_identity')
 require(not live.pages(parent+'/deliveryPipelines/complete-shop/automations','automations'),'automatic_promotion_forbidden')
 return actual,configured

def resolved_skaffold(skaf,env):
 target(env)
 require(set(skaf)=={'apiVersion','kind','metadata','build','manifests','deploy'} and skaf['apiVersion'] in ['skaffold/v4beta7','skaffold/v4beta14'] and skaf['kind']=='Config' and skaf['metadata']=={'name':'complete-shop-promotion'},'unexpected_resolved_skaffold')
 # Skaffold adds this exact log presentation default. It changes no deployer,
 # hooks, namespace, image or build behavior; reject all other additions.
 require(skaf['build'] in ({},{'tagPolicy':{'gitCommit':{}},'local':{}}) and skaf['deploy'] in ({'kubectl':{}},{'kubectl':{},'logs':{'prefix':'container'}}) and skaf['manifests']=={'rawYaml':['/workspace/source/rendered/'+env+'/shop.json']},'unexpected_resolved_skaffold')

def artifact_checks(live,actual,record,revision,refs,release,env):
 import yaml
 annotations=actual.get('annotations',{});require(annotations.get(PREFIX+'release-set-id')==record['release_set_id'] and annotations.get(PREFIX+'deployment-configuration')==revision and annotations.get(PREFIX+'producing-configuration')==record['configuration_revision'],'release_annotations')
 raw,source=live.current_object(actual['skaffoldConfigUri']);require(source['sha256']==annotations.get(PREFIX+'source-sha256'),'immutable_source_hash');validate_archive(raw,record,revision,refs)
 art=actual['targetArtifacts'][env];raw,manifest=live.current_object(art['artifactUri'].rstrip('/')+'/'+art['manifestPath']);docs=[d for d in yaml.safe_load_all(raw) if d is not None]
 if len(docs)==1 and docs[0].get('kind')=='List':docs=docs[0]['items']
 inventory(docs,record,revision,refs,release,env);require(r.sha(r.canonical(docs))==annotations.get(PREFIX+'inventory-'+env),'immutable_inventory_commitment')
 raw,resolved=live.current_object(art['artifactUri'].rstrip('/')+'/'+art['skaffoldConfigPath']);skaf=yaml.safe_load(raw)
 resolved_skaffold(skaf,env)
 return {'source':source,'rendered':manifest,'resolved_skaffold':resolved,'inventory':len(docs)}

def approved_rollout(live,release,env):
 rows=live.pages('https://clouddeploy.googleapis.com/v1/'+release+'/rollouts','rollouts');matching=[x for x in rows if x.get('targetId')==env]
 require(len(matching)==1 and matching[0]['state']=='SUCCEEDED' and matching[0]['approvalState']=='APPROVED','approved_successful_predecessor_required');return matching[0]

def predecessor(live,record,revision,refs,env,uri=None,digest=None):
 a=acceptance_module()
 if env=='stage':
  dev=r.read(HERE/'updated-dev-acceptance.json');require(dev['release_set_id']==record['release_set_id'],'dev_acceptance_release')
  rollout=live.get('https://clouddeploy.googleapis.com/v1/'+dev['cloud_deploy']['rollout']);require(rollout['state']=='SUCCEEDED' and rollout['targetId']=='dev','dev_rollout_not_succeeded')
  # Use the unchanged Dev validator and original deployment SHA, never relabel a Pod.
  proof=a.dev.runtime(live.snapshot(),record,dev['deployment_revision'],a.plans_for(record)[0],refs,live.cloud);require(proof['runtime']=='passed','dev_not_preserved');return {'environment':'dev','rollout':rollout['name'],'runtime':proof}
 require(env=='prod','invalid_predecessor');raw,obj=live.object(uri,digest,held=True);proof=r.decode(raw)
 require(proof.get('environment')=='stage' and proof.get('release_set_id')==record['release_set_id'] and proof.get('deployment_revision')==revision and proof.get('runtime',{}).get('runtime')=='passed' and proof.get('signals',{}).get('signals')=='passed' and proof.get('journey',{}).get('journey')=='passed' and proof.get('cleanup',{}).get('cleanup')=='passed','stage_acceptance_required')
 rollout=approved_rollout(live,proof['release'],'stage');require(rollout['name']==proof['rollout'],'stage_rollout_binding');a.runtime(live.snapshot(),record,revision,refs,'stage',proof['release']);dev_proof=predecessor(live,record,revision,refs,'stage');return {'environment':'stage','acceptance':obj,'rollout':rollout['name'],'preserved_dev':dev_proof}

def acceptance_module():
 spec=importlib.util.spec_from_file_location('promotion_acceptance',HERE/'promotion-acceptance.py');a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a);return a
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
 item=next(x for x in exclusions.get('exclusions',[]) if x['name'].split('/')[-1]=='complete-shop-'+env+'-stdout-owned-by-collector')
 expected=('resource.type="k8s_container" resource.labels.cluster_name="secure-delivery-platform" resource.labels.namespace_name="'+env+'" resource.labels.container_name=("catalog" OR "server" OR "redis") labels."k8s-pod/app"=("productcatalogservice" OR "adservice" OR "cartservice" OR "checkoutservice" OR "currencyservice" OR "emailservice" OR "frontend" OR "paymentservice" OR "recommendationservice" OR "shippingservice" OR "redis-cart") log_id("stdout")')
 require(not item.get('disabled',False) and re.sub(r'\s+','',item['filter'])==re.sub(r'\s+','',expected),'stdout_ownership_not_ready')
 sinks=live.get('https://logging.googleapis.com/v2/projects/'+p['project']+'/sinks');require(not sinks.get('nextPageToken') and {x['name'] for x in sinks['sinks']}=={'_Default','_Required'} and all(not x.get('disabled',False) for x in sinks['sinks']),'duplicate_log_sinks')
 require(cluster.get('workloadIdentityConfig',{}).get('workloadPool')==p['project']+'.svc.id.goog','workload_identity_pool')
 namespace=live.kube('/api/v1/namespaces/'+env);require(namespace['status']['phase']=='Active','namespace_unavailable')
 for path in ['/apis/gateway.networking.k8s.io/v1/namespaces/'+env+'/gateways','/apis/gateway.networking.k8s.io/v1/namespaces/'+env+'/httproutes','/apis/networking.k8s.io/v1/namespaces/'+env+'/ingresses']:
  require(not live.kube(path).get('items'),'unexpected_public_route')
 permissions=['clouddeploy.rollouts.create','clouddeploy.releases.get','clouddeploy.targets.get','container.clusters.get'];got=live.get('https://cloudresourcemanager.googleapis.com/v1/projects/'+p['project']+':testIamPermissions',{'permissions':permissions});require(set(permissions)<=set(got.get('permissions',[])),'caller_deploy_permissions')
 deployer=r.read(ROOT/'deploy/environments.json')['deployment_service_account'];got=live.get('https://iam.googleapis.com/v1/projects/'+p['project']+'/serviceAccounts/'+deployer+':testIamPermissions',{'permissions':['iam.serviceAccounts.actAs']});require('iam.serviceAccounts.actAs' in got.get('permissions',[]),'caller_deployer_act_as')
 return {'admission':'enforced','namespace_identity':'verified','stdout_ownership':'verified','internal_routes':'verified','network_policy_enforcement':bool(cluster.get('networkPolicy',{}).get('enabled')),'isolation':p['isolation']}

def preflight(live,record,revision,value,refs,release,env,risk_uri,risk_sha,previous_uri=None,previous_sha=None):
 require(env in INTERNAL,'promotion_target_must_be_internal');started=datetime.now(timezone.utc)
 trust=authority(record,value,refs,live);started=datetime.now(timezone.utc);risk=risk_decision(live,risk_uri,risk_sha,record,env);actual,configured=target_snapshot(live,release,env);require(actual['renderState']=='SUCCEEDED','render_not_succeeded')
 upstream=predecessor(live,record,revision,refs,env,previous_uri,previous_sha)
 if env=='prod':
  raw,_=live.object(previous_uri,previous_sha,held=True);require(r.decode(raw)['release']==release,'predecessor_must_use_same_clouddeploy_release')
 security=security_checks(live,env);snapshot=live.snapshot();budget=capacity(snapshot,render(record,revision,refs,env),env);require(budget['capacity_ready'],'insufficient_environment_overlap_capacity')
 for field in ['pods','deployments','daemonsets']:
  for item in snapshot[field]['items']:
   if item['metadata'].get('namespace')==env:
    annotations=item['metadata'].get('annotations',{})
    require(annotations.get(PREFIX+'environment')==env and annotations.get(PREFIX+'release-set-id')==record['release_set_id'],'foreign_namespace_workload_requires_review')
 require(all(s['spec'].get('type','ClusterIP')=='ClusterIP' and not s['spec'].get('externalIPs') for s in snapshot['services']['items'] if s['metadata'].get('namespace')==env),'unexpected_external_service')
 artifact=artifact_checks(live,actual,record,revision,refs,release,env)
 # A pending approval for this same target is allowed for a fresh approval check;
 # all other active rollouts, in either retained or new pipeline, block.
 for pipeline in ['catalog-dev','complete-shop']:
  parent='https://clouddeploy.googleapis.com/v1/projects/'+policy()['project']+'/locations/'+policy()['region']+'/deliveryPipelines/'+pipeline
  for rel in live.pages(parent+'/releases','releases'):
   for row in live.pages('https://clouddeploy.googleapis.com/v1/'+rel['name']+'/rollouts','rollouts'):
    if row['state'] not in ['SUCCEEDED','FAILED','CANCELLED','HALTED','APPROVAL_REJECTED']:
     require(rel['name']==release and row['targetId']==env and row.get('approvalState')=='NEEDS_APPROVAL' and row['state']=='PENDING_APPROVAL','conflicting_rollout')
 completed=datetime.now(timezone.utc);require(completed-started<=timedelta(minutes=5),'preflight_collection_stale')
 return {'decision':'READY','environment':env,'release':release,'release_set_id':record['release_set_id'],'deployment_revision':revision,'observed_at':completed.isoformat(),'valid_until':(started+timedelta(minutes=5)).isoformat(),'approval_required':True,'risk_acceptance':risk,'predecessor':upstream,'trust':trust,'security':security,'capacity':budget,'artifacts':artifact,'mutation_performed':False}

def request_promotion(live,proof):
 require(proof['decision']=='READY' and proof['environment'] in INTERNAL and datetime.now(timezone.utc)<utc(proof['valid_until']),'fresh_preflight_required')
 release=proof['release'];env=proof['environment'];url='https://clouddeploy.googleapis.com/v1/'+release+'/rollouts';existing=live.pages(url,'rollouts');rows=[x for x in existing if x.get('targetId')==env]
 if rows:
  require(len(rows)==1,'ambiguous_rollout');require(rows[0].get('annotations',{}).get(PREFIX+'risk-sha256')==proof['risk_acceptance']['object']['sha256'],'existing_rollout_risk_binding');return {'status':'existing_rollout','rollout':rows[0],'resubmitted':False}
 root=ROOT/'.local-validation/complete-promotion'/release_name(release);root.mkdir(parents=True,exist_ok=True);name=env+'-001';body={'targetId':env,'annotations':{PREFIX+'risk-sha256':proof['risk_acceptance']['object']['sha256'],PREFIX+'release-set-id':proof['release_set_id']}}
 with (root/(env+'.rollout.intent.json')).open('x') as f:json.dump({'release':release,'rollout_id':name,'body':body,'preflight':proof['observed_at']},f);f.flush();os.fsync(f.fileno())
 try:live.get(url+'?rolloutId='+name,body)
 except (OSError,ValueError):pass  # Recovery below only; never a second create.
 result=live.get(url+'/'+name);require(result['targetId']==env and result.get('approvalState')=='NEEDS_APPROVAL' and result['state']=='PENDING_APPROVAL','pending_owner_approval_required')
 return {'status':'pending_owner_approval','rollout':result,'resubmitted':False,'approval_performed':False,'next':'Owner approval only after a fresh canonical preflight; this tool has no approve action.'}

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['render','capacity','prepare','create-release','preflight','request','runtime','journey','accept'])
 for name in ['candidate','deployment-revision','validator-revision','release','environment','output-dir','bundle','snapshot','risk-object','risk-sha256','stage-acceptance','stage-acceptance-sha256','journey-dir']:
  parser.add_argument('--'+name,required=name in ['candidate','deployment-revision','release'])
 args=parser.parse_args()
 try:
  record=r.read(args.candidate);revision=args.deployment_revision;validator_revision=args.validator_revision or revision;release=args.release;release_name(release)
  require(validator_revision==revision or args.action in ['preflight','request','runtime','journey','accept'],'validator_override_cannot_create_release')
  if args.action in ['render','capacity']:
   require(re.fullmatch(r.SHA,revision or ''),'invalid_deployment_revision');value,refs=acceptance_module().plans_for(record)
   result=render(record,revision,refs,target(args.environment)) if args.action=='render' else capacity(r.read(args.snapshot),render(record,revision,refs,target(args.environment)),args.environment)
  else:
   reviewed(record,revision,validator_revision);a=acceptance_module();value,refs=a.plans_for(record);c.validate_candidate(record,record['configuration_revision'],refs);live=Live(r.Cloud())
   if args.action=='prepare':authority(record,value,refs,live);result=source_bundle(record,revision,refs,release,args.output_dir)
   elif args.action=='create-release':authority(record,value,refs,live);result=create_release(record,revision,refs,release,args.bundle,live)
   elif args.action in ['preflight','request']:
    result=preflight(live,record,revision,value,refs,release,args.environment,args.risk_object,args.risk_sha256,args.stage_acceptance,args.stage_acceptance_sha256)
    if args.action=='request':result=request_promotion(live,result)
   else:
    authority(record,value,refs,live);require(args.environment in INTERNAL,'internal_environment_required');rollout=approved_rollout(live,release,args.environment)
    risk=risk_decision(live,args.risk_object,args.risk_sha256,record,args.environment);require(rollout.get('annotations',{}).get(PREFIX+'risk-sha256')==risk['object']['sha256'] and rollout.get('annotations',{}).get(PREFIX+'release-set-id')==record['release_set_id'],'rollout_owner_risk_binding')
    if args.action=='runtime':result=a.runtime(live.snapshot(),record,revision,refs,args.environment,release)
    elif args.action=='journey':result=a.owned_journey(live,record,revision,refs,args.environment,release,args.output_dir)
    else:result=a.accept(live,record,revision,refs,args.environment,release,args.journey_dir)
  if isinstance(result,dict):result['validator_revision']=validator_revision
  print(json.dumps(result,sort_keys=True));return 0
 except (OSError,ValueError,KeyError,TypeError,AttributeError,StopIteration,subprocess.SubprocessError):
  print(json.dumps({'status':'BLOCKED','trusted':False,'reason':'promotion_contract_or_evidence_failed'}));return 3

if __name__=='__main__':raise SystemExit(main())
