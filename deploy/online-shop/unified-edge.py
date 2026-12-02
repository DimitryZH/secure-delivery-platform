"""Native Dev edge and monitoring preservation for the unified release path."""
import copy,hashlib,json,re,urllib.error,urllib.parse,urllib.request
from datetime import datetime,timezone,timedelta
import importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('edge_promotion',HERE/'promotion.py');p=importlib.util.module_from_spec(s);s.loader.exec_module(p)
w=p.w;r=p.r;require=p.require

def digest(value):return r.sha(r.canonical(value))
def public_dns(name,kind):
 results=[]
 for server in ['https://dns.google/resolve','https://cloudflare-dns.com/dns-query']:
  request=urllib.request.Request(server+'?'+urllib.parse.urlencode({'name':name,'type':kind}),headers={'Accept':'application/dns-json'})
  with urllib.request.urlopen(request,timeout=20) as response:result=json.load(response)
  require(result.get('Status')==0,'public_dns_failure');results.append([x['data'] for x in result.get('Answer',[]) if x['type']=={'A':1,'NS':2,'CNAME':5,'AAAA':28,'DS':43,'CAA':257}[kind]])
 return results

def edge_spec(document):
 value=copy.deepcopy(document['spec'])
 if document['kind']=='HTTPRoute':
  for parent in value['parentRefs']:parent.setdefault('group','gateway.networking.k8s.io');parent.setdefault('kind','Gateway')
  for rule in value['rules']:rule.setdefault('matches',[{'path':{'type':'PathPrefix','value':'/'}}])
 return value

def observe(live,record,revision,refs,*,runtime=False,deployment_binding=False):
 project=p.policy()['project'];name=w.ENDPOINT_NAME;host=w.ENDPOINT_HOST;compute='https://compute.googleapis.com/compute/v1/projects/'+project+'/global/'
 zone=live.get('https://dns.googleapis.com/dns/v1/projects/'+project+'/managedZones/'+name);records=live.pages('https://dns.googleapis.com/dns/v1/projects/'+project+'/managedZones/'+name+'/rrsets','rrsets');address=live.get(compute+'addresses/'+name);address.setdefault('ipVersion','IPV4')
 ssl=live.get(compute+'sslPolicies/'+name);armor=live.get(compute+'securityPolicies/'+name);certroot='https://certificatemanager.googleapis.com/v1/projects/'+project+'/locations/global/'
 cert=live.get(certroot+'certificates/'+name);entry=live.get(certroot+'certificateMaps/'+name+'/certificateMapEntries/'+name);authorization=live.get(certroot+'dnsAuthorizations/'+name)
 rr=next(x for x in records if x['type']=='A' and x['name']==host+'.');require(rr['rrdatas']==[address['address']] and zone['dnsName']==host+'.','edge_dns_binding')
 auth=authorization['dnsResourceRecord'];require(any(x['name']==auth['name'] and x['type']==auth['type'] and x['rrdatas']==[auth['data']] for x in records),'certificate_dns_authorization')
 canonical=lambda value:value.replace('projects/'+project+'/', 'projects/'+r.policy()['project_number']+'/')
 cert=copy.deepcopy(cert);cert['name']=canonical(cert['name']);entry=copy.deepcopy(entry);entry['certificates']=[canonical(x) for x in entry['certificates']]
 require(entry['state']=='ACTIVE' and entry['hostname']==host and entry['certificates']==[cert['name']],'edge_certificate_map')
 for observed in public_dns(host,'NS'):require(set(observed)==set(zone['nameServers']),'dns_delegation_changed')
 for observed in public_dns(host,'A'):require(observed==rr['rrdatas'],'public_address_changed')
 for observed in public_dns(auth['name'],'CNAME'):require(observed==[auth['data']],'public_certificate_authorization')
 for kind in ['AAAA','DS','CAA']:
  for observed in public_dns(host,kind):require(not observed,'unexpected_dns_policy')
 rules=copy.deepcopy(armor['rules'])
 for rule in rules:
  require(not rule.get('headerAction'),'unexpected_armor_header_action')
  if 'rateLimitOptions' in rule:require(rule['rateLimitOptions'].get('enforceOnKeyName','')=='','armor_key_override');rule['rateLimitOptions'].pop('enforceOnKeyName',None)
 item={'observed_at':datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),'evidence_ref':'native Dev edge readbacks','project':project,'hostname':host,'scope':'global','address':address,'ssl_policy':{k:ssl[k] for k in ['name','profile','minTlsVersion']},'certificate':cert,'certificate_map':{'name':name,'hostname':host,'certificates':entry['certificates']},'dns':{'name':rr['name'],'type':'A','rrdatas':rr['rrdatas'],'delegation_matches_reviewed_child_zone':True},'armor':{'name':name,'type':armor['type'],'rules':rules}}
 w.endpoint_evidence(item,datetime.now(timezone.utc),armor_mode='enforcement')
 cluster=live.cluster or live.get('https://container.googleapis.com/v1/'+p.policy()['cluster']);require(cluster['networkConfig']['gatewayApiConfig']['channel']=='CHANNEL_STANDARD','gateway_api_channel')
 class_state=live.kube('/apis/gateway.networking.k8s.io/v1/gatewayclasses/gke-l7-global-external-managed');require(any(x['type']=='Accepted' and x['status']=='True' for x in class_state['status']['conditions']),'gateway_class_unavailable')
 paths={'Gateway':('gateway.networking.k8s.io','gateways'),'HTTPRoute':('gateway.networking.k8s.io','httproutes'),'GCPGatewayPolicy':('networking.gke.io','gcpgatewaypolicies'),'GCPBackendPolicy':('networking.gke.io','gcpbackendpolicies'),'HealthCheckPolicy':('networking.gke.io','healthcheckpolicies')};edge=[]
 for desired in w.endpoint_resources(record,revision):
  group,plural=paths[desired['kind']];actual=live.kube('/apis/'+group+'/v1/namespaces/dev/'+plural+'/'+desired['metadata']['name']);require(actual['spec']==edge_spec(desired),'edge_route_or_policy_changed')
  if deployment_binding:require(all(actual['metadata'].get('annotations',{}).get(k)==v for k,v in desired['metadata']['annotations'].items()),'edge_deployment_owner_mismatch')
  if desired['kind']=='Gateway':require(actual['metadata']['annotations'].get('networking.gke.io/certmap')==name,'gateway_certificate_binding')
  if runtime:
   conditions=actual.get('status',{}).get('conditions',[])
   if desired['kind']=='HTTPRoute':conditions=[c for parent in actual.get('status',{}).get('parents',[]) for c in parent.get('conditions',[])]
   types=['Accepted','Programmed'] if desired['kind']=='Gateway' else ['Accepted','ResolvedRefs'] if desired['kind']=='HTTPRoute' else ['Attached']
   require(all(any(c['type']==kind and c['status']=='True' and (c.get('observedGeneration')==actual['metadata']['generation'] if desired['kind'] in ['Gateway','HTTPRoute'] else c.get('observedGeneration',actual['metadata']['generation'])==actual['metadata']['generation']) for c in conditions) for kind in types),'edge_reconciliation_not_current')
  edge.append({'kind':desired['kind'],'name':desired['metadata']['name'],'uid':actual['metadata']['uid'],'spec_sha256':digest(actual['spec'])})
 checks=live.pages('https://monitoring.googleapis.com/v3/projects/'+project+'/uptimeCheckConfigs','uptimeCheckConfigs');selected=[]
 for prefix in ['online-shop-dev-https-','online-shop-dev-browse-journey-']:
  rows=[x for x in checks if x['name'].split('/')[-1].startswith(prefix)];require(len(rows)==1 and not rows[0].get('disabled',False),'monitoring_check_missing');selected+=rows
 https=next(x for x in selected if x['name'].split('/')[-1].startswith('online-shop-dev-https-'));require(https['httpCheck']['useSsl'] is True and https['httpCheck'].get('validateSsl',False) is True and https['monitoredResource']['labels']['host']==host,'https_monitor_target')
 function=live.get('https://cloudfunctions.googleapis.com/v2/projects/'+project+'/locations/us-central1/functions/shop-dev-browse');require(function['state']=='ACTIVE','synthetic_function_unavailable')
 accepted=r.read(HERE/'updated-dev-acceptance.json')['synthetic_monitor']
 require(function['serviceConfig']['revision'].split('/')[-1]==accepted['function_revision'] and canonical(function['buildConfig']['build'])==canonical(accepted['build']),'synthetic_artifact_changed')
 require({x['name'].split('/')[-1] for x in selected}==set(accepted['observed_checks']),'accepted_monitoring_check_identity_changed')
 policies=live.pages('https://monitoring.googleapis.com/v3/projects/'+project+'/alertPolicies','alertPolicies');policies=sorted([x for x in policies if 'online shop' in x.get('displayName','').lower()],key=lambda x:x['name']);require(len(policies)==3 and all(x.get('enabled') is True for x in policies),'monitoring_alerts_changed')
 for path,expected in [('/_healthz',200),('/__sdp_edge_probe__',403)]:
  try:
   with urllib.request.urlopen('https://'+host+path,timeout=20) as response:status=response.status
  except urllib.error.HTTPError as error:status=error.code
  require(status==expected,'https_or_effective_armor_unhealthy')
 stable={'address':address['address'],'dns':rr,'zone_ns':zone['nameServers'],'certificate':cert['name'],'certificate_map':entry,'ssl':item['ssl_policy'],'armor':{'rules':rules,'fingerprint':armor['fingerprint']},'edge_resources':edge,'uptime_checks':selected,'function':{k:function[k] for k in ['name','buildConfig','serviceConfig','labels'] if k in function},'alert_policies':policies}
 return {'edge':'passed','monitoring_config':'passed','observed_at':item['observed_at'],'fingerprint':digest(stable),'https_check_id':https['name'].split('/')[-1],'snapshot':stable}

def natural(live,record,since,check_id,output):
 since=max(p.utc(since),datetime.now(timezone.utc)-timedelta(minutes=5)).isoformat()
 observations={'since':since,'traces':[]}
 project=p.policy()['project'];filter='resource.type="cloud_run_revision" AND resource.labels.service_name="shop-dev-browse" AND jsonPayload.message="synthetic.journey.passed" AND timestamp>="'+since+'"'
 rows=live.pages('https://logging.googleapis.com/v2/entries:list','entries',{'resourceNames':['projects/'+project],'filter':filter,'pageSize':1000});observations['function_logs']={'entries':rows};Path(output).write_text(json.dumps(observations))
 frontend=next(x for x in record['components'] if x['id']=='frontend');pods=live.kube('/api/v1/namespaces/dev/pods?labelSelector=app%3Dfrontend')['items'];instances={x['metadata']['name'] for x in pods if x['spec']['containers'][0]['image']==frontend['repository']+'@'+frontend['digest']}
 found=False
 for row in rows:
  body=row.get('jsonPayload',{});trace_id=body.get('application_trace_id','')
  if not re.fullmatch('[0-9a-f]{32}',trace_id) or body.get('environment')!='dev' or body.get('monitor')!='shop-dev-browse-v1' or body.get('requests')!=3:continue
  try:trace=live.get('https://cloudtrace.googleapis.com/v1/projects/'+project+'/traces/'+trace_id)
  except urllib.error.HTTPError as error:
   if error.code!=404:raise
   continue
  observations['traces'].append(trace)
  for span in trace.get('spans',[]):
   attrs=span.get('labels',{})
   if attrs.get('service.name')=='frontend' and attrs.get('deployment.environment.name')=='dev' and attrs.get('release_set_id')==record['release_set_id'] and attrs.get('service.version')==r.REVISION and attrs.get('component_digest')==frontend['digest'] and attrs.get('service.instance.id') in instances:found=True
 query=urllib.parse.urlencode({'filter':'metric.type="monitoring.googleapis.com/uptime_check/check_passed" AND metric.labels.check_id="'+check_id+'"','interval.startTime':since,'interval.endTime':datetime.now(timezone.utc).isoformat(),'view':'FULL'})
 series=live.pages('https://monitoring.googleapis.com/v3/projects/'+project+'/timeSeries?'+query,'timeSeries');observations['https_series']=series;Path(output).write_text(json.dumps(observations));require(found and series and all(v['value'].get('boolValue') is True for s in series for v in s.get('points',[])) and any(s.get('points') for s in series),'natural_monitoring_pending')
 return {'natural_monitoring':'passed','successful_synthetic_executions':len(rows),'https_series':len(series),'observed_since':since,'application_trace_attribution':'dev/current release-set'}
