#!/usr/bin/env python3
"""Unified three-environment acceptance; native observations are never relabelled."""
import argparse,copy,importlib.util,json,os,re,shutil,signal,socket,subprocess,time,uuid
from datetime import datetime,timedelta,timezone
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('promotion_contract',HERE/'unified.py');p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
spec=importlib.util.spec_from_file_location('frozen_dev_acceptance',HERE/'complete-acceptance.py');dev=importlib.util.module_from_spec(spec);spec.loader.exec_module(dev)
c=p.c;r=p.r;w=p.w;require=p.require

def plans_for(record):
 with r.fetched(r.AML,r.REVISION) as source:
  value=c.plans(source);return value,c.references(source,value)

def runtime_affinity(pod,desired,observed):
 """DaemonSet controller pins each child to its node; accept only that native form."""
 spec=pod['spec'];wanted=desired['spec']['template']['spec']
 if desired['kind']!='DaemonSet':
  require(spec.get('affinity')==wanted.get('affinity'),'runtime_affinity_changed');return
 require(wanted.get('affinity') is None and observed is not None and observed['metadata'].get('uid'),'daemonset_controller_identity')
 require(observed['spec']['template']['spec'].get('affinity') is None and observed['spec']['template']['spec'].get('nodeSelector')==wanted['nodeSelector'],'daemonset_template_placement_changed')
 node=spec.get('nodeName');require(isinstance(node,str) and node,'daemonset_node_binding')
 native={'nodeAffinity':{'requiredDuringSchedulingIgnoredDuringExecution':{'nodeSelectorTerms':[{'matchFields':[{'key':'metadata.name','operator':'In','values':[node]}]}]}}}
 require(spec.get('affinity')==native,'daemonset_native_affinity_changed')
 owners=pod['metadata'].get('ownerReferences',[])
 require(len(owners)==1 and all(owners[0].get(k)==v for k,v in {'apiVersion':'apps/v1','kind':'DaemonSet','name':desired['metadata']['name'],'uid':observed['metadata']['uid'],'controller':True}.items()),'daemonset_pod_owner_mismatch')

def runtime(snapshot,record,revision,refs,environment,release):
 require(environment in p.ENVS,'internal_environment_required');expected=p.rendered(record,revision,refs,release,environment)
 controllers={d['metadata']['name']:d for d in expected if d['kind'] in ['Deployment','DaemonSet']};nodes={x['metadata']['name']:x for x in snapshot['nodes']['items']};counts={name:0 for name in controllers};agents=set();appnodes=set()
 eligible={name for name,n in nodes.items() if p.matches_node(controllers['catalog-collector']['spec']['template']['spec'],n)}
 for name in eligible:
  node=nodes[name];conditions={x['type']:x['status'] for x in node['status'].get('conditions',[])}
  require(conditions.get('Ready')=='True' and all(conditions.get(k,'False')=='False' for k in ['MemoryPressure','DiskPressure','PIDPressure']) and not node.get('spec',{}).get('unschedulable'),'runtime_node_unhealthy')
 for pod in snapshot['pods']['items']:
  if pod['metadata'].get('namespace')!=environment:continue
  name=pod['metadata'].get('labels',{}).get('app');require(name in controllers,'unexpected_environment_pod');want=controllers[name]['spec']['template'];require(not pod['metadata'].get('deletionTimestamp'),'terminating_environment_pod')
  dev.runtime_annotations(pod,want['metadata']['annotations']);spec=pod['spec'];statuses=pod.get('status',{}).get('containerStatuses',[])
  require(all(pod['metadata'].get('labels',{}).get(k)==v for k,v in p.labels(release,environment).items()),'runtime_clouddeploy_target_binding')
  require(not spec.get('initContainers') and not spec.get('ephemeralContainers') and len(spec['containers'])==len(statuses)==1,'unexpected_runtime_container')
  wanted=want['spec']['containers'][0];actual=spec['containers'][0];status=statuses[0]
  require(actual['image']==wanted['image'] and status['imageID'].removeprefix('docker-pullable://')==wanted['image'] and status['ready'] is True and status['name']==actual['name'],'runtime_digest_or_readiness')
  for key in ['env','args','workingDir','resources','securityContext']:
   require(actual.get(key)==wanted.get(key),'runtime_container_configuration_'+key)
  require(spec.get('automountServiceAccountToken') is False and spec['serviceAccountName']==want['spec']['serviceAccountName'] and spec.get('nodeSelector')==want['spec']['nodeSelector'],'runtime_namespace_identity_placement')
  observed=next((d for d in snapshot['daemonsets']['items'] if d['metadata'].get('namespace')==environment and d['metadata']['name']==name),None)
  runtime_affinity(pod,controllers[name],observed)
  require(pod.get('status',{}).get('phase')=='Running' and any(x['type']=='Ready' and x['status']=='True' for x in pod['status'].get('conditions',[])),'runtime_not_ready')
  require(spec.get('nodeName') in eligible and p.matches_node(want['spec'],nodes[spec['nodeName']]),'runtime_node_mismatch');counts[name]+=1;(agents if name=='catalog-collector' else appnodes).add(spec['nodeName'])
 require(agents==eligible and eligible and appnodes<=agents and counts['catalog-collector']==len(eligible),'collector_coverage')
 require(all(n==1 for key,n in counts.items() if key!='catalog-collector'),'runtime_singleton_membership')
 for kind,field in [('Deployment','deployments'),('DaemonSet','daemonsets')]:
  observed={d['metadata']['name']:d for d in snapshot[field]['items'] if d['metadata'].get('namespace')==environment};wanted={k:d for k,d in controllers.items() if d['kind']==kind};require(set(observed)==set(wanted),'runtime_controller_membership')
  for name,d in observed.items():
   p.delivery_controller(d)
   status=d.get('status',{});require(status.get('observedGeneration')==d['metadata']['generation'],'controller_generation')
   if kind=='Deployment':
    require(d['spec']['replicas']==1 and d['spec']['strategy']==wanted[name]['spec']['strategy'],'controller_strategy')
    require(all(status.get(k)==1 for k in ['replicas','updatedReplicas','readyReplicas','availableReplicas']),'deployment_unavailable')
   else:require(all(status.get(k)==len(eligible) for k in ['desiredNumberScheduled','updatedNumberScheduled','numberReady','numberAvailable']),'daemonset_unavailable')
 services=[s for s in snapshot['services']['items'] if s['metadata'].get('namespace')==environment];require({s['metadata']['name'] for s in services}=={d['metadata']['name'] for d in expected if d['kind']=='Service'},'service_membership')
 require(all(s['spec'].get('type','ClusterIP')=='ClusterIP' and not s['spec'].get('externalIPs') and not s['spec'].get('loadBalancerIP') for s in services),'external_exposure_forbidden')
 endpoints={x['metadata']['name']:x for x in snapshot['endpoints']['items'] if x['metadata'].get('namespace')==environment}
 desired_services={x['metadata']['name']:x for x in expected if x['kind']=='Service'}
 for service in services:
  wanted=desired_services[service['metadata']['name']]['spec'];actual=service['spec']
  require(actual.get('selector')==wanted['selector'] and len(actual['ports'])==len(wanted['ports']) and all(all(observed.get(k)==v for k,v in desired.items()) for observed,desired in zip(actual['ports'],wanted['ports'])),'service_routing_mismatch')
  selected={pod['metadata']['name'] for pod in snapshot['pods']['items'] if pod['metadata'].get('namespace')==environment and all(pod['metadata'].get('labels',{}).get(k)==v for k,v in wanted['selector'].items())}
  subsets=endpoints.get(service['metadata']['name'],{}).get('subsets',[])
  require(subsets and all(x.get('addresses') and not x.get('notReadyAddresses') for x in subsets),'service_endpoints_unavailable')
  require(all(address.get('targetRef',{}).get('namespace')==environment and address['targetRef'].get('kind')=='Pod' and address['targetRef'].get('name') in selected for subset in subsets for address in subset['addresses']),'service_endpoint_environment_mismatch')
 maps={d['metadata']['name']:d for d in expected if d['kind']=='ConfigMap'}
 for name,desired in maps.items():
  observed=next(x for x in snapshot['configmaps']['items'] if x['metadata'].get('namespace')==environment and x['metadata']['name']==name);require(observed.get('immutable') is True and observed['data']==desired['data'],'collector_config_mismatch')
 return {'runtime':'passed','environment':environment,'release_set_id':record['release_set_id'],'deployment_revision':revision,'members':counts,'configuration_data_telemetry_isolation':'passed','hostile_tenant_network_boundary':False}

def signals(snapshot,record,environment,journey):
 require(environment in p.ENVS and journey.get('environment')==environment and journey.get('completed') is True and journey.get('kind')=='issue157-shopping-journey','journey_environment_binding')
 trace=snapshot['trace'];require(trace['traceId']==journey['trace_id'] and trace.get('spans'),'trace_journey_binding');start=p.utc(journey['since']);rows={x['id']:x for x in record['components']};spans={};services=set();edges=set()
 for span in trace['spans']:
  attrs=span.get('labels',{});identity=attrs.get('service.name');require(identity in c.APPS,'unknown_trace_component');require(attrs.get('service.version')==r.REVISION and attrs.get('deployment.environment.name')==environment and attrs.get('release_set_id')==record['release_set_id'] and attrs.get('component_digest')==rows[identity]['digest'],'trace_environment_or_artifact')
  require(start-dev.CLOCK_SKEW<=p.utc(span['startTime'])<=datetime.now(timezone.utc)+dev.CLOCK_SKEW,'trace_time_window');sid=format(int(span['spanId']),'016x');require(sid not in spans,'duplicate_span');spans[sid]=(identity,span);services.add(identity)
 for identity,span in spans.values():
  parent=span.get('parentSpanId');parent=format(int(parent),'016x') if parent else None
  if parent in spans and spans[parent][0]!=identity:edges.add((spans[parent][0],identity))
 connected={c.APPS[0]}
 for _ in c.APPS:
  for a,b in edges:
   if a in connected or b in connected:connected.update([a,b])
 require(services==connected==set(c.APPS) and len(edges)>=9,'incomplete_application_trace');logged=set()
 for log in snapshot['logs'].get('entries',[]):
  attrs=log.get('labels',{});identity=attrs.get('service.name');body=log.get('jsonPayload',{});sid=log.get('spanId')
  if identity not in c.APPS or not dev.server_completion(identity,body,sid,spans):continue
  require(log.get('trace')=='projects/'+r.policy()['project']+'/traces/'+trace['traceId'] and body.get('trace_id')==trace['traceId'] and body.get('span_id')==sid and sid in spans and spans[sid][0]==identity,'native_log_correlation')
  require(attrs.get('service.version')==r.REVISION and attrs.get('deployment.environment.name')==environment and attrs.get('release_set_id')==record['release_set_id'] and attrs.get('component_digest')==rows[identity]['digest'] and log.get('resource',{}).get('labels',{}).get('namespace_name')==environment,'log_environment_or_artifact')
  require(log.get('resource',{}).get('type')=='k8s_container' and log.get('logName')=='projects/'+r.policy()['project']+'/logs/online-shop%2Fcatalog' and p.utc(log['timestamp'])>=start,'log_stream_or_window');logged.add(identity)
 require(logged==set(c.APPS),'incomplete_component_logs');measured=set();redis=False
 for series in snapshot['metrics'].get('timeSeries',[]):
  attrs=series.get('metric',{}).get('labels',{});identity=attrs.get('service_name')
  if identity not in rows:continue
  require(attrs.get('deployment_environment_name')==environment and attrs.get('release_set_id')==record['release_set_id'] and attrs.get('component_digest')==rows[identity]['digest'] and attrs.get('service_version')==(r.REVISION if identity in c.APPS else c.redis_policy()['redis_version']),'metric_environment_or_artifact')
  positive=any(p.utc(v['interval']['endTime'])>=start and float(v.get('value',{}).get('int64Value',v.get('value',{}).get('doubleValue',0)))>0 for v in series.get('points',[]))
  if identity=='redis-cart':redis=redis or (positive and series['metric']['type'].startswith('workload.googleapis.com/redis.'))
  elif positive and attrs.get('kind')=='server' and series['metric']['type']=='workload.googleapis.com/online_shop.transport.requests':measured.add(identity)
 require(measured==set(c.APPS) and redis and snapshot.get('original_stdout_duplicate_entries')==0 and snapshot.get('sink_review_no_duplicates') is True,'metrics_or_duplicate_ingestion')
 return {'signals':'passed','environment':environment,'application_components':sorted(services),'cross_service_edges':len(edges),'native_component_logs':sorted(logged),'redis_native_metrics':True}

import http.cookiejar,html,urllib.error,urllib.parse,urllib.request
def journey(base, output, environment):
    require(environment in p.ENVS,"internal_environment_required")
    endpoint=environment=="dev"
    require(base==("https://shop.runtimeplatforms.dev" if endpoint else "http://127.0.0.1:8080"),"owned_frontend_origin_required")
    expected="https://shop.runtimeplatforms.dev" if endpoint else "http://127.0.0.1:8080"
    require(base==expected,"frontend_origin_not_approved")
    origin=urllib.parse.urlsplit(expected)
    output=Path(output);require(not output.exists(),"journey_output_must_not_exist");output.mkdir(parents=True)
    count=0
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            nonlocal count
            count+=1;require(count<=20,"journey_request_budget")
            target=urllib.parse.urlsplit(newurl)
            require(target.scheme==origin.scheme and target.netloc==origin.netloc and not target.fragment,"unexpected_frontend_redirect")
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    jar=http.cookiejar.CookieJar();opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(jar),Redirect())
    session="issue157-"+uuid.uuid4().hex;trace=uuid.uuid4().hex
    jar.set_cookie(http.cookiejar.Cookie(0,"shop_session-id",session,None,False,origin.hostname,False,False,"/",True,origin.scheme=="https",None,True,None,None,{}))
    def request(path,data=None):
        nonlocal count
        count+=1;require(count<=20,"journey_request_budget")
        req=urllib.request.Request(base+path,data=urllib.parse.urlencode(data).encode() if data is not None else None,
            headers={"traceparent":"00-"+trace+"-"+uuid.uuid4().hex[:16]+"-01"})
        with opener.open(req,timeout=20) as response:
            require(response.status==200,"shopping_http_failure");raw=response.read(2*1024*1024+1)
        require(len(raw)<=2*1024*1024,"shopping_response_too_large")
        (output/(str(count).zfill(2)+".private.html")).write_bytes(raw)
        return raw.decode("utf-8")
    since=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
    completed=False
    def save_session():
        (output/"session.private.json").write_text(json.dumps({"version":1,"kind":"issue157-shopping-journey", "environment":environment,
            "session":session,"completed":completed,"trace_id":trace,"since":since,
            "cleanup_target":"projects/"+r.policy()["project"]+"/locations/us-central1-a/clusters/secure-delivery-platform/namespaces/"+environment+"/services/redis-cart","cleanup_endpoint":"127.0.0.1:16379"}),encoding="utf-8")
    save_session()  # Preserve ownership/scope before the first request, including failed journeys.
    try:
        expected=c.r.read(HERE/"catalog-expectations-v1.json")
        require(expected["revision"]==c.r.REVISION and expected["workload_path"]==c.r.WORKLOAD,"catalog_expectations_source_mismatch")
        home=request("/");products=re.findall(r'/product/([A-Za-z0-9_-]+)',home)
        require(set(products)=={p["id"] for p in expected["products"]},"browse_products_missing")
        selected=expected["products"][0];product=selected["id"]
        detail=html.unescape(request("/product/"+product))
        require(product in detail and selected["name"] in detail,"product_details_missing")
        request("/setCurrency",{"currency_code":"EUR"})
        require(any(x.name=="shop_currency" and x.value=="EUR" for x in jar),"currency_selection_not_retained")
        request("/cart",{"product_id":product,"quantity":"1"})
        require(product in request("/cart"),"cart_add_missing")
        request("/cart",{"product_id":product,"quantity":"1"})
        cart=request("/cart");require(re.search(r"Quantity:\s*2",cart),"cart_quantity_addition_missing")
        order=request("/cart/checkout",{"email":"issue100@example.invalid","street_address":"1 Test Street","zip_code":"94043","city":"Test City",
            "state":"CA","country":"United States","credit_card_number":"4111111111111111","credit_card_expiration_month":"12",
            "credit_card_expiration_year":str(datetime.now(timezone.utc).year+2),"credit_card_cvv":"123"})
        require("Adventure, confirmed." in order and "Confirmation #" in order and "Simulated tracking #" in order
                and re.search(r"[0-9a-f]{8}-[0-9a-f-]{27,}",order),"checkout_confirmation_missing")
        require("Your shopping cart is empty. Find something for your next adventure." in request("/cart"),"post_checkout_cart_not_empty")
        completed=True
        result={"journey":"passed","environment":environment,"browse_details_currency_cart_checkout_confirmation":True,"trace_id":trace,"since":since,
            "synthetic_session":session,"cleanup":"Cart cleared; exact Redis session key still requires scoped DEL per documented AML semantics."}
    finally:
        # Clear only the isolated session. AML ClearCart writes an empty protobuf
        # value, so a separately recorded exact-key DEL is still required.
        try:request("/cart/empty",{})
        finally:
            save_session()
    return {**result,"requests":count}
def _listening(port):
 with socket.socket() as probe:return probe.connect_ex(('127.0.0.1',port))==0

def _forward(config,environment,service,port,log):
 require(not _listening(port),'loopback_port_already_owned');exe=shutil.which('kubectl');require(exe is not None,'kubectl_missing')
 env={**os.environ,'CLOUDSDK_CONTAINER_USE_APPLICATION_DEFAULT_CREDENTIALS':'false'}
 child=subprocess.Popen([exe,'--kubeconfig='+str(config),'-n',environment,'port-forward','service/'+service,str(port)+':'+('80' if service=='frontend' else '6379'),'--address=127.0.0.1'],stdout=log,stderr=log,env=env,**({'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}))
 try:
  deadline=time.monotonic()+45
  while not _listening(port):require(child.poll() is None and time.monotonic()<deadline,'owned_forward_unavailable');time.sleep(.25)
  return child
 except BaseException:_stop(child,port);raise

def _stop(child,port):
 if child.poll() is None:
  if os.name=='nt':subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True,timeout=20)
  else:os.killpg(child.pid,signal.SIGTERM)
  child.wait(timeout=20)
 require(not _listening(port),'owned_forward_not_closed')

def exact_cleanup(record,environment):
 expected='projects/'+r.policy()['project']+'/locations/us-central1-a/clusters/secure-delivery-platform/namespaces/'+environment+'/services/redis-cart'
 require(environment in p.ENVS and type(record.get('version')) is int and record['version']==1 and record.get('kind')=='issue157-shopping-journey' and record.get('environment')==environment and record.get('cleanup_target')==expected and record.get('cleanup_endpoint')=='127.0.0.1:16379' and re.fullmatch(r'issue157-[0-9a-f]{32}',record.get('session','')),'cleanup_scope_mismatch')
 key=record['session'].encode()
 with socket.create_connection(('127.0.0.1',16379),5) as stream:
  for command in [b'DEL',b'EXISTS']:
   request=b'*2\r\n$'+str(len(command)).encode()+b'\r\n'+command+b'\r\n$'+str(len(key)).encode()+b'\r\n'+key+b'\r\n';stream.sendall(request);answer=stream.recv(64)
   require(answer in ([b':0\r\n',b':1\r\n'] if command==b'DEL' else [b':0\r\n']),'owned_key_cleanup_failed')
 return {'cleanup':'passed','environment':environment,'exact_synthetic_key_removed':True,'other_keys_modified':False}

def owned_journey(live,record,revision,refs,environment,release,output):
 runtime(live.snapshot(),record,revision,refs,environment,release);p.security_checks(live,environment)
 output=Path(output);require(not output.exists(),'journey_directory_must_not_exist');output.mkdir(parents=True);cluster=live.cluster;plugin=shutil.which('gke-gcloud-auth-plugin');require(plugin is not None,'gke_auth_plugin_missing')
 config={'apiVersion':'v1','kind':'Config','clusters':[{'name':'approved','cluster':{'server':'https://'+cluster['endpoint'],'certificate-authority-data':cluster['masterAuth']['clusterCaCertificate']}}],'users':[{'name':'operator','user':{'exec':{'apiVersion':'client.authentication.k8s.io/v1beta1','command':plugin,'interactiveMode':'Never','provideClusterInfo':True}}}],'contexts':[{'name':'approved','context':{'cluster':'approved','user':'operator','namespace':environment}}],'current-context':'approved'}
 path=output/'kubeconfig.private.json';path.write_text(json.dumps(config));front=redis=None;failure=None;result=None
 with (output/'forwards.private.log').open('wb') as log:
  try:
   front=_forward(path,environment,'frontend',8080,log) if environment!='dev' else None;redis=_forward(path,environment,'redis-cart',16379,log);(output/'forward-ownership.private.json').write_text(json.dumps({'environment':environment,'frontend_pid':front.pid if front is not None else None,'redis_pid':redis.pid,'at':datetime.now(timezone.utc).isoformat()}))
   result=journey('https://shop.runtimeplatforms.dev' if environment=='dev' else 'http://127.0.0.1:8080',output/'journey',environment);(output/'result.private.json').write_text(json.dumps(result))
  except BaseException as error:failure=error
  finally:
   try:
    if (output/'journey/session.private.json').exists() and redis is not None:
     cleanup=exact_cleanup(r.read(output/'journey/session.private.json'),environment);(output/'cleanup.private.json').write_text(json.dumps(cleanup))
   finally:
    try:
     if front is not None:_stop(front,8080)
    finally:
     if redis is not None:_stop(redis,16379)
    (output/'forwards-closed.private.json').write_text(json.dumps({'ports_closed':(environment=='dev' or not _listening(8080)) and not _listening(16379)}))
 if failure:raise failure
 return result

def collect_signals(live,record,environment,journey_record):
 require(journey_record.get('environment')==environment and journey_record.get('kind')=='issue157-shopping-journey' and journey_record.get('completed') is True and re.fullmatch(r'[0-9a-f]{32}',journey_record.get('trace_id','')),'journey_environment_binding')
 try:trace=live.get('https://cloudtrace.googleapis.com/v1/projects/'+r.policy()['project']+'/traces/'+journey_record['trace_id'])
 except urllib.error.HTTPError as error:
  if error.code!=404:raise
  trace={'traceId':journey_record['trace_id'],'spans':[]}
 since=journey_record['since'];end=datetime.now(timezone.utc).isoformat();native='projects/'+r.policy()['project']+'/traces/'+journey_record['trace_id'];parent='https://logging.googleapis.com/v2/entries:list'
 logs=live.pages(parent,'entries',{'resourceNames':['projects/'+r.policy()['project']],'filter':'log_id("online-shop/catalog") AND resource.labels.namespace_name="'+environment+'" AND trace="'+native+'" AND timestamp>="'+since+'"','pageSize':1000})
 series=[]
 for metric in ['workload.googleapis.com/online_shop.transport.requests','workload.googleapis.com/redis.memory.used']:
  query=urllib.parse.urlencode({'filter':'metric.type="'+metric+'" AND metric.labels.release_set_id="'+record['release_set_id']+'" AND metric.labels.deployment_environment_name="'+environment+'"','interval.startTime':since,'interval.endTime':end,'view':'FULL','pageSize':1000});series+=live.pages('https://monitoring.googleapis.com/v3/projects/'+r.policy()['project']+'/timeSeries?'+query,'timeSeries')
 names=' OR '.join('labels."k8s-pod/app"="'+x['id']+'"' for x in record['components']);duplicates=live.pages(parent,'entries',{'resourceNames':['projects/'+r.policy()['project']],'filter':'resource.type="k8s_container" AND resource.labels.namespace_name="'+environment+'" AND log_id("stdout") AND ('+names+') AND timestamp>="'+since+'"','pageSize':1000})
 sinks=live.get('https://logging.googleapis.com/v2/projects/'+r.policy()['project']+'/sinks');require(not sinks.get('nextPageToken'),'sink_pagination')
 return {'trace':trace,'logs':{'entries':logs},'metrics':{'timeSeries':series},'original_stdout_duplicate_entries':len(duplicates),'sink_review_no_duplicates':{x['name'] for x in sinks['sinks']}=={'_Default','_Required'}}

def accept(live,record,revision,refs,environment,release,directory,baseline,baseline_sha,previous):
 directory=Path(directory);owner=r.read(directory/'journey/session.private.json');journey_result=r.read(directory/'result.private.json');cleanup=r.read(directory/'cleanup.private.json');require(journey_result.get('journey')=='passed' and journey_result.get('environment')==environment and cleanup.get('cleanup')=='passed' and cleanup.get('environment')==environment and r.read(directory/'forwards-closed.private.json')['ports_closed'] is True,'complete_journey_cleanup_required')
 snapshot=live.snapshot();runtime_proof=runtime(snapshot,record,revision,refs,environment,release);security=p.security_checks(live,environment);rollout=p.approved_rollout(live,release,environment)
 predecessors=p.predecessors(live,record,revision,refs,release,environment,previous)
 p.owners(live,record,revision,refs,release,environment,after=True)
 preservation=p.preservation(live,record,revision,refs,baseline,baseline_sha,release,deployment_binding=True)
 deadline=time.monotonic()+480;attempt=0;run_id=uuid.uuid4().hex
 while True:
  observation=collect_signals(live,record,environment,owner);(directory/('signals-snapshot-'+run_id+'-'+str(attempt)+'.private.json')).write_text(json.dumps(observation))
  try:
   signal_proof=signals(observation,record,environment,owner)
   natural=p.edge_module().natural(live,record,rollout['deployEndTime'],preservation['https_check_id'],directory/('natural-monitoring-'+run_id+'-'+str(attempt)+'.private.json'))
   break
  except ValueError as error:
   require(str(error) in ['trace_journey_binding','incomplete_application_trace','incomplete_component_logs','metrics_or_duplicate_ingestion','natural_monitoring_pending'],'signals_attribution_or_policy_failed')
   require(observation['original_stdout_duplicate_entries']==0 and observation['sink_review_no_duplicates'] is True,'duplicate_ingestion_unproven')
   require(time.monotonic()<deadline,'signals_propagation_or_validation_failed');time.sleep(30);attempt+=1
 proof={'version':1,'workflow':'unified-v1','environment':environment,'release':release,'rollout':rollout['name'],'release_set_id':record['release_set_id'],'deployment_revision':revision,'runtime':runtime_proof,'signals':signal_proof,'journey':journey_result,'cleanup':cleanup,'security':security,'natural_monitoring':natural,'predecessors':predecessors,'preservation':preservation,'observed_at':datetime.now(timezone.utc).isoformat()}
 # Keep sessions and raw API payloads private. Publication carries only the scoped result.
 proof['journey']={k:v for k,v in journey_result.items() if k!='synthetic_session'};raw=r.canonical(proof);name='complete-unified-v1/'+record['release_set_id'][7:]+'/'+revision+'/'+environment+'/acceptance-'+r.sha(raw)+'.json';obj=p.protected_put(live,r.policy()['project']+'-attestation-source',name,raw,True,directory/'acceptance-upload.intent.json');return {'acceptance':proof,'protected_record':obj,'next_environment':'prod' if environment=='stage' else None,'automatic_promotion':False}

# Imported modules and collected data have no CLI route around unified.py's
# canonical-main review, complete artifact guard or native approval checks.
