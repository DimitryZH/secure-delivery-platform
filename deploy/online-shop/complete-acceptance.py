#!/usr/bin/env python3
"""Complete-shop acceptance: fresh cloud guard before runtime, signals or traffic."""
import argparse
from datetime import datetime, timedelta, timezone
import http.cookiejar
import html
import importlib.util
import json
from pathlib import Path
import re
import socket
import subprocess
import urllib.parse
import urllib.request
import uuid

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("shop_workflow",HERE/"complete.py")
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
c=w.c;require=c.require
def cleanup_scope(environment):
    """Local approved target only; cleanup never requires renewed cloud proof."""
    project = environment.get("project", "")
    require(type(project) is str and re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", project), "invalid_cleanup_project")
    require(environment.get("cluster") == "secure-delivery-platform"
            and environment.get("location") == "us-central1-a", "unapproved_cleanup_cluster")
    return "projects/" + project + "/locations/" + environment["location"] + "/clusters/" + environment["cluster"] + "/namespaces/dev/services/redis-cart"


CLEANUP_TARGET=cleanup_scope(c.r.read(c.r.ROOT / "deploy/environments.json"))
CLEANUP_ENDPOINT="127.0.0.1:16379"
ACCEPTANCE_SCRIPT = "deploy/online-shop/complete-acceptance.py"
RPC_COMPLETIONS = {
    "cartservice": {"/hipstershop.CartService/" + name for name in ("AddItem","GetCart","EmptyCart")},
    "emailservice": {"hipstershop.EmailService/SendOrderConfirmation"},
    "recommendationservice": {"hipstershop.RecommendationService/ListRecommendations"},
}


def server_completion(identity, body, sid, spans):
    """Pinned AML RPC completion, not a dependency or business-internal event."""
    if identity not in RPC_COMPLETIONS:
        return body.get("event") == "request.completed"
    if (body.get("event") != "operation.completed" or body.get("category") != "application"
            or body.get("operation") not in RPC_COMPLETIONS[identity] or sid not in spans):
        return False
    _, span = spans[sid]
    operation = body["operation"].removeprefix("/")
    if identity == "cartservice":
        # ASP.NET owns SERVER; the interceptor logs while its cart.* child is
        # active. Require that exact child and its same-component SERVER parent.
        if span.get("kind") not in (None,"SPAN_KIND_UNSPECIFIED") or span.get("name") != "cart." + operation.rsplit("/",1)[1]:
            return False
        parent = format(int(span.get("parentSpanId") or 0),"016x")
        if parent not in spans or spans[parent][0] != identity:
            return False
        _, span = spans[parent]
    return span.get("kind") == "RPC_SERVER" and span.get("name") == operation

def review_deployed_configuration(revision):
    """Match deployed trust files while allowing this separately reviewed validator."""
    require(re.fullmatch(c.r.SHA, revision or ""), "deployment_revision_required")
    with c.r.fetched(c.r.SDP, revision) as source:
        source.git("fetch", "--no-tags", c.r.SDP + ".git", "main")
        source.git("merge-base", "--is-ancestor", revision, "FETCH_HEAD")
        for name in c.TRUST_FILES:
            if name != ACCEPTANCE_SCRIPT:
                require((w.ROOT / name).read_bytes().replace(b"\r\n", b"\n") == source.blob(name),
                        "incompatible_deployed_trust_files")


def guard(record, value, refs, cloud):
    proof=c.verify(record,record["configuration_revision"],value,refs,cloud)
    require(proof["status"]=="passed" and len(proof["components"])==11,"incomplete_independent_proof")
    found=c.existing_occurrences(cloud,[x["artifact"] for x in proof["components"]])
    require(all(found[x["artifact"]] for x in proof["components"]),"complete_admission_proof_missing")
    w.legacy.verify_support(cloud,w.legacy.collector_occurrence())

AUTOSCALER_DIAGNOSTICS = (
    "cloud.google.com/cluster_autoscaler_unhelpable_since",
    "cloud.google.com/cluster_autoscaler_unhelpable_until",
)


def runtime_annotations(pod, expected):
    """Closed live-Pod exception; diagnostic metadata never defines release trust."""
    metadata = pod["metadata"]
    observed = metadata.get("annotations")
    require(type(observed) is dict and all(observed.get(k) == v for k, v in expected.items()),
            "runtime_component_metadata_mismatch")
    extra = set(observed) - set(expected)
    if not extra:
        return
    require(extra == set(AUTOSCALER_DIAGNOSTICS), "runtime_unknown_annotations")
    since, until = (observed[k] for k in AUTOSCALER_DIAGNOSTICS)
    require(type(since) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+0000", since)
            and until == "Inf", "runtime_invalid_autoscaler_diagnostics")
    try:
        datetime.strptime(since, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        raise ValueError("runtime_invalid_autoscaler_diagnostics") from None
    # managedFields corroborates the readback's field ownership; it is not an
    # authentication claim. Neither value is used for identity or admission.
    fields = metadata.get("managedFields", [])
    require(type(fields) is list and all(type(entry) is dict for entry in fields), "runtime_autoscaler_ownership_unproven")
    for key in AUTOSCALER_DIAGNOSTICS:
        owners = [entry for entry in fields
                  if "f:" + key in entry.get("fieldsV1", {}).get("f:metadata", {}).get("f:annotations", {})]
        require(len(owners) == 1 and owners[0].get("manager") == "cluster-autoscaler"
                and owners[0].get("operation") == "Update" and owners[0].get("apiVersion") == "v1"
                and owners[0].get("fieldsType") == "FieldsV1" and not owners[0].get("subresource"),
                "runtime_autoscaler_ownership_unproven")


def runtime(snapshot,record,revision,value,refs,cloud):
    guard(record,value,refs,cloud)  # Supplied Pod readbacks never define trusted expected state.
    nodes={n["metadata"]["name"]:n for n in snapshot["nodes"]["items"]}
    rows={x["id"]:x for x in record["components"]}
    counts={identity:0 for identity in (*c.MEMBERS,"collector","redis-metrics-collector")};collector_nodes=set();app_nodes=set()
    for pod in snapshot["pods"]["items"]:
        if pod["metadata"].get("namespace")!="dev":continue
        app=pod["metadata"].get("labels",{}).get("app")
        identity="collector" if app=="catalog-collector" else "redis-metrics-collector" if app=="shop-redis-metrics" else app
        if identity not in counts:
            require(pod["metadata"].get("annotations",{}).get("release.secure-delivery.dev/release-set-id")!=record["release_set_id"],"unexpected_complete_runtime_member")
            continue
        require(not pod["metadata"].get("deletionTimestamp"),"terminating_complete_runtime")
        supporting=identity in ("collector","redis-metrics-collector")
        digest=w.legacy.policy()["collector"]["manifest_digest"] if supporting else rows[identity]["digest"]
        artifact=w.legacy.policy()["collector"]["mirror_image"] if supporting else rows[identity]["repository"]+"@"+digest
        runtime_annotations(pod, w.meta(record,revision,identity,digest))
        spec=pod["spec"];statuses=pod.get("status",{}).get("containerStatuses",[])
        require(not spec.get("initContainers") and not spec.get("ephemeralContainers") and len(spec["containers"])==len(statuses)==1,"unexpected_runtime_container")
        require(spec["containers"][0]["image"]==artifact and statuses[0].get("imageID","").removeprefix("docker-pullable://")==artifact,"running_component_digest_unproven")
        require(statuses[0].get("ready") is True and statuses[0].get("name")==spec["containers"][0]["name"],"complete_runtime_not_ready")
        require(pod.get("status",{}).get("phase")=="Running" and any(x.get("type")=="Ready" and x.get("status")=="True" for x in pod["status"].get("conditions",[])),"complete_pod_not_ready")
        require(spec.get("automountServiceAccountToken") is False and spec.get("serviceAccountName")==("catalog-collector" if supporting else identity),"runtime_identity_mismatch")
        node=spec.get("nodeName");require(bool(node),"runtime_node_unknown")
        require(node in nodes,"runtime_node_unproven")
        if identity!="collector":
            require(all(spec.get("nodeSelector",{}).get(k)==v and nodes[node]["metadata"]["labels"].get(k)==v
                    for k,v in w.APPLICATION_NODE_SELECTOR.items()),"runtime_application_placement_mismatch")
        (collector_nodes if identity=="collector" else app_nodes).add(node)
        counts[identity]+=1
    require(all(counts[x]==1 for x in (*c.MEMBERS,"redis-metrics-collector")) and counts["collector"]==len(collector_nodes)>0 and app_nodes<=collector_nodes,"incomplete_runtime_or_log_coverage")
    eligible={name for name,n in nodes.items() if all(n["metadata"]["labels"].get(k)==v for k,v in
        {"kubernetes.io/os":"linux","kubernetes.io/arch":"amd64","iam.gke.io/gke-metadata-server-enabled":"true"}.items())}
    require(collector_nodes==eligible,"incomplete_per_node_collector_coverage")
    redis=[d for d in snapshot["deployments"]["items"] if d["metadata"].get("namespace")=="dev" and d["metadata"]["name"]=="redis-cart"]
    require(len(redis)==1 and redis[0]["spec"]["replicas"]==1 and redis[0]["spec"]["strategy"]=={"type":"Recreate"},"redis_singleton_violation")
    expected=set(c.MEMBERS)|{"shop-redis-metrics"};available=set()
    for d in snapshot["deployments"]["items"]:
        if d["metadata"].get("namespace")!="dev" or d["metadata"]["name"] not in expected:continue
        status=d.get("status",{})
        require(status.get("observedGeneration")==d["metadata"].get("generation") and status.get("replicas")==status.get("updatedReplicas")==status.get("readyReplicas")==status.get("availableReplicas")==1,"complete_deployment_unavailable")
        available.add(d["metadata"]["name"])
    require(available==expected,"complete_deployment_missing")
    agents=[d for d in snapshot["daemonsets"]["items"] if d["metadata"].get("namespace")=="dev" and d["metadata"]["name"]=="catalog-collector"]
    require(len(agents)==1,"collector_daemonset_missing")
    ds=agents[0];status=ds.get("status",{})
    require(status.get("observedGeneration")==ds["metadata"].get("generation") and status.get("desiredNumberScheduled")==status.get("updatedNumberScheduled")==status.get("numberReady")==status.get("numberAvailable")==len(collector_nodes),"collector_daemonset_unavailable")
    return {"runtime":"passed","members":counts}

CLOCK_SKEW = timedelta(seconds=2)  # Fixed bound; never caller configurable.

def signals(snapshot,record,since,value,refs,cloud):
    guard(record,value,refs,cloud)
    start=w.legacy.sample.utc(since);require(start<=datetime.now(timezone.utc),"future_traffic_window")
    trace=snapshot["trace"];require(re.fullmatch(r"[0-9a-f]{32}",trace.get("traceId","")) and trace.get("spans"),"empty_complete_trace")
    journey=snapshot.get("journey",{})
    require(type(journey.get("version")) is int and journey["version"]==1
        and journey.get("kind")=="issue100-shopping-journey" and journey.get("completed") is True
        and re.fullmatch(r"issue100-[0-9a-f]{32}",journey.get("session", ""))
        and journey.get("trace_id")==trace["traceId"] and journey.get("since")==since,
        "trace_not_bound_to_recorded_journey")
    rows={x["id"]:x for x in record["components"]};spans={};services=set();edges=set()
    for span in trace["spans"]:
        labels=span.get("labels",{});identity=labels.get("service.name")
        require(identity in c.APPS,"unknown_trace_component")
        require(labels.get("service.version")==rows[identity]["source"]["revision"] and labels.get("deployment.environment.name")=="dev"
            and labels.get("release_set_id")==record["release_set_id"] and labels.get("component_digest")==rows[identity]["digest"],"trace_component_attribution")
        require(start-CLOCK_SKEW<=w.legacy.sample.utc(span["startTime"])<=datetime.now(timezone.utc)+CLOCK_SKEW,"trace_outside_traffic_window")
        sid=format(int(span["spanId"]),"016x");require(sid not in spans,"duplicate_trace_span")
        spans[sid]=(identity,span);services.add(identity)
    for identity,span in spans.values():
        parent=span.get("parentSpanId")
        if parent:
            parent=format(int(parent),"016x")
            if parent in spans and spans[parent][0]!=identity:edges.add((spans[parent][0],identity))
    require(services==set(c.APPS) and len(edges)>=len(c.APPS)-1,"shopping_distributed_trace_incomplete")
    connected={c.APPS[0]}
    for _ in c.APPS:
        for parent,child in edges:
            if parent in connected or child in connected:connected.update((parent,child))
    require(connected==set(c.APPS),"shopping_trace_components_disconnected")
    logged=set()
    for entry in snapshot["logs"].get("entries",[]):
        labels=entry.get("labels",{});identity=labels.get("service.name")
        body=entry.get("jsonPayload",{});sid=entry.get("spanId")
        if identity not in c.APPS or not server_completion(identity,body,sid,spans):continue
        require(entry.get("trace")=="projects/"+c.r.policy()["project"]+"/traces/"+trace["traceId"]
            and body.get("trace_id")==trace["traceId"] and body.get("span_id")==sid and sid in spans and spans[sid][0]==identity,"native_component_log_correlation")
        require(labels.get("service.version")==rows[identity]["source"]["revision"] and labels.get("deployment.environment.name")=="dev"
            and labels.get("release_set_id")==record["release_set_id"] and labels.get("component_digest")==rows[identity]["digest"],"log_component_attribution")
        require(entry.get("logName")=="projects/"+c.r.policy()["project"]+"/logs/online-shop%2Fcatalog"
            and entry.get("resource",{}).get("type")=="k8s_container" and entry["resource"]["labels"].get("namespace_name")=="dev"
            and w.legacy.sample.utc(entry["timestamp"])>=start,"wrong_component_log_stream_or_window")
        logged.add(identity)
    require(logged==set(c.APPS),"complete_correlated_logs_missing")
    measured=set();redis_measured=False
    for series in snapshot["metrics"].get("timeSeries",[]):
        metric=series.get("metric",{});labels=metric.get("labels",{});identity=labels.get("service_name")
        if identity not in rows:continue
        require(labels.get("release_set_id")==record["release_set_id"] and labels.get("component_digest")==rows[identity]["digest"]
            and labels.get("deployment_environment_name")=="dev","metric_component_attribution")
        require(labels.get("service_version")== (c.r.REVISION if identity in c.APPS else c.redis_policy()["redis_version"]),"metric_component_version")
        positive=any(w.legacy.sample.utc(p["interval"]["endTime"])>=start and float(p.get("value",{}).get("int64Value",p.get("value",{}).get("doubleValue",0)))>0 for p in series.get("points",[]))
        if identity=="redis-cart":redis_measured=redis_measured or (positive and "redis" in metric.get("type","") and metric["type"].startswith("workload.googleapis.com/"))
        elif positive and labels.get("kind")=="server" and "online_shop" in metric.get("type","") and "requests" in metric["type"]:measured.add(identity)
    require(measured==set(c.APPS) and redis_measured,"complete_application_or_redis_metrics_missing")
    require(snapshot.get("original_stdout_duplicate_entries")==0 and snapshot.get("sink_review_no_duplicates") is True,"duplicate_ingestion_unproven")
    return {"signals":"passed","application_components":sorted(services),"cross_service_edges":len(edges),"native_component_logs":sorted(logged),"redis_native_metrics":True}

def journey(base, output, *, endpoint=False):
    require(not endpoint or w.endpoint_enabled(),"endpoint_disabled")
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
    session="issue100-"+uuid.uuid4().hex;trace=uuid.uuid4().hex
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
        (output/"session.private.json").write_text(json.dumps({"version":1,"kind":"issue100-shopping-journey",
            "session":session,"completed":completed,"trace_id":trace,"since":since,
            "cleanup_target":CLEANUP_TARGET,"cleanup_endpoint":CLEANUP_ENDPOINT}),encoding="utf-8")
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
        result={"journey":"passed","browse_details_currency_cart_checkout_confirmation":True,"trace_id":trace,"since":since,
            "synthetic_session":session,"cleanup":"Cart cleared; exact Redis session key still requires scoped DEL per documented AML semantics."}
    finally:
        # Clear only the isolated session. AML ClearCart writes an empty protobuf
        # value, so a separately recorded exact-key DEL is still required.
        try:request("/cart/empty",{})
        finally:
            save_session()
    return {**result,"requests":count}

def cleanup_redis(session, endpoint):
    require(re.fullmatch(r"issue100-[0-9a-f]{32}",session or "") and endpoint==CLEANUP_ENDPOINT,"scoped_synthetic_redis_key_required")
    def command(name):
        parts=[name.encode(),session.encode()]
        wire=b"*2\r\n"+b"".join(b"$"+str(len(x)).encode()+b"\r\n"+x+b"\r\n" for x in parts)
        with socket.create_connection(("127.0.0.1",16379),timeout=5) as connection:
            connection.sendall(wire);response=connection.makefile("rb").readline(64)
        require(response in (b":0\r\n",b":1\r\n"),"unexpected_redis_cleanup_response")
        return response
    command("DEL")
    require(command("EXISTS")==b":0\r\n","synthetic_cart_key_still_present")
    return {"cleanup":"passed","exact_synthetic_key_removed":True,"other_keys_modified":False}

def cleanup_from_record(path, session, endpoint, target):
    # Local ownership/scope proof is deliberately independent of release trust.
    # An expired/unavailable cloud proof must not prevent removal of test data.
    record=c.r.read(path)
    require(type(record) is dict and type(record.get("version")) is int and record["version"]==1
        and record.get("kind")=="issue100-shopping-journey" and record.get("session")==session,
        "cleanup_session_not_owned_by_journey")
    require(target==record.get("cleanup_target")==CLEANUP_TARGET
        and endpoint==record.get("cleanup_endpoint")==CLEANUP_ENDPOINT,"cleanup_target_scope_mismatch")
    return cleanup_redis(session,endpoint)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("capacity","runtime","signals","verify-release","journey","endpoint-journey","cleanup"))
    for name in ("candidate","configuration-revision","deployment-revision","validator-revision","snapshot","since","frontend","output-dir","session","session-record","redis","redis-target"):parser.add_argument("--"+name)
    args=parser.parse_args()
    try:
        if args.action=="cleanup":
            result=cleanup_from_record(args.session_record,args.session,args.redis,args.redis_target)
            print(json.dumps(result,sort_keys=True));return 0
        record=c.r.read(args.candidate)
        revision=args.deployment_revision or args.configuration_revision
        w.reviewed(record,args.validator_revision or revision)
        if args.validator_revision and args.validator_revision != revision:
            review_deployed_configuration(args.deployment_revision)
        with c.r.fetched(c.r.AML,c.r.REVISION) as source:value=c.plans(source);refs=c.references(source,value)
        c.validate_candidate(record,args.configuration_revision,refs)
        cloud=c.r.Cloud()
        if args.action=="capacity":result=w.capacity(c.r.read(args.snapshot),w.render(record,revision,refs))
        elif args.action=="runtime":result=runtime(c.r.read(args.snapshot),record,revision,value,refs,cloud)
        elif args.action=="signals":result=signals(c.r.read(args.snapshot),record,args.since,value,refs,cloud)
        else:
            guard(record,value,refs,cloud)
            if args.action=="verify-release":
                result={"release_verification":"passed","release_set_id":record["release_set_id"],
                        "catalog_readback_generation":w.legacy.accepted_catalog().get("readback_generation") or w.legacy.accepted_catalog()["candidate_generation"]}
            else:
                result=journey(args.frontend,args.output_dir,endpoint=args.action=="endpoint-journey")
        print(json.dumps(result,sort_keys=True));return 3 if result.get("capacity_ready") is False else 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError):
        print(json.dumps({"status":"failed","reason":"complete_acceptance_evidence_missing_or_inconsistent"}));return 3

if __name__=="__main__":raise SystemExit(main())
