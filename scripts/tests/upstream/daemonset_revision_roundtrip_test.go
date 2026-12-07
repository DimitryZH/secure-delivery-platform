// Upstream Kubernetes v1.36.4 test overlay, not a test of a live cluster.
// Place this file in pkg/controller/daemon of that pinned source tree and run:
// go test -mod=vendor -run '^TestNativeRevisionRoundTripPreservesRetainedAgents$' ./pkg/controller/daemon
// Uses upstream fake-client helpers and actual API strategy/controller functions.
// Native histories, labels and updated counters are never assigned by the fixture.
package daemon

import (
	"context"
	"encoding/json"
	"fmt"
	apps "k8s.io/api/apps/v1"
	v1 "k8s.io/api/core/v1"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime"
	"k8s.io/apimachinery/pkg/types"
	"k8s.io/apimachinery/pkg/util/intstr"
	"k8s.io/apimachinery/pkg/util/uuid"
	"k8s.io/client-go/kubernetes/fake"
	"k8s.io/klog/v2"
	"k8s.io/klog/v2/ktesting"
	"k8s.io/kubernetes/pkg/api/legacyscheme"
	internalapps "k8s.io/kubernetes/pkg/apis/apps"
	_ "k8s.io/kubernetes/pkg/apis/apps/install"
	"k8s.io/kubernetes/pkg/controller"
	"k8s.io/kubernetes/pkg/controller/daemon/util"
	registry "k8s.io/kubernetes/pkg/registry/apps/daemonset"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"sync"
	"testing"
	"time"
)

// This adapter supplies API-assigned identity, scheduler binding and kubelet
// readiness. Templates, revision labels, history selection, membership decisions
// and all DaemonSet counters are produced by the unmodified upstream controller.
type revisionProbePods struct {
	mu               sync.Mutex
	manager          *daemonSetsController
	client           *fake.Clientset
	creates, deletes int
}

func (p *revisionProbePods) CreatePods(ctx context.Context, ns string, template *v1.PodTemplateSpec, object runtime.Object, ref *metav1.OwnerReference) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	ds := object.(*apps.DaemonSet)
	pod, err := controller.GetPodFromTemplate(template, ds, ref)
	if err != nil {
		return err
	}
	pod.Namespace = ns
	pod.Name = fmt.Sprintf("agent-%s", uuid.NewUUID())
	pod.UID = uuid.NewUUID()
	node, err := util.GetTargetNodeName(pod)
	if err != nil {
		return err
	}
	pod.Spec.NodeName = node
	pod.Status.Phase = v1.PodRunning
	pod.Status.Conditions = []v1.PodCondition{{Type: v1.PodReady, Status: v1.ConditionTrue}}
	started := true
	for _, c := range pod.Spec.Containers {
		pod.Status.ContainerStatuses = append(pod.Status.ContainerStatuses, v1.ContainerStatus{Name: c.Name, Image: c.Image, ImageID: c.Image, Ready: true, Started: &started, State: v1.ContainerState{Running: &v1.ContainerStateRunning{StartedAt: metav1.NewTime(time.Now())}}})
	}
	if _, err = p.client.CoreV1().Pods(ns).Create(ctx, pod, metav1.CreateOptions{}); err != nil {
		return err
	}
	p.manager.podStore.Add(pod)
	key, _ := controller.KeyFunc(ds)
	p.manager.expectations.CreationObserved(klog.FromContext(ctx), key)
	p.creates++
	return nil
}
func (p *revisionProbePods) CreatePodsWithGenerateName(ctx context.Context, ns string, template *v1.PodTemplateSpec, object runtime.Object, ref *metav1.OwnerReference, generateName string) error {
	return p.CreatePods(ctx, ns, template, object, ref)
}
func (p *revisionProbePods) DeletePod(ctx context.Context, ns, name string, object runtime.Object) error {
	pod, err := p.client.CoreV1().Pods(ns).Get(ctx, name, metav1.GetOptions{})
	if err != nil {
		return err
	}
	if err = p.client.CoreV1().Pods(ns).Delete(ctx, name, metav1.DeleteOptions{}); err != nil {
		return err
	}
	p.manager.podStore.Delete(pod)
	key, _ := controller.KeyFunc(object.(*apps.DaemonSet))
	p.manager.expectations.DeletionObserved(klog.FromContext(ctx), key)
	p.deletes++
	return nil
}
func (p *revisionProbePods) PatchPod(ctx context.Context, ns, name string, data []byte) error {
	pod, err := p.client.CoreV1().Pods(ns).Patch(ctx, name, types.StrategicMergePatchType, data, metav1.PatchOptions{})
	if err == nil {
		p.manager.podStore.Update(pod)
	}
	return err
}

func revisionAPI(t *testing.T, ctx context.Context, next, old *apps.DaemonSet) *apps.DaemonSet {
	t.Helper()
	var n, o internalapps.DaemonSet
	if err := legacyscheme.Scheme.Convert(next, &n, nil); err != nil {
		t.Fatal(err)
	}
	if old == nil {
		registry.Strategy.PrepareForCreate(ctx, &n)
	} else {
		if err := legacyscheme.Scheme.Convert(old, &o, nil); err != nil {
			t.Fatal(err)
		}
		registry.Strategy.PrepareForUpdate(ctx, &n, &o)
	}
	var result apps.DaemonSet
	if err := legacyscheme.Scheme.Convert(&n, &result, nil); err != nil {
		t.Fatal(err)
	}
	result.ResourceVersion = fmt.Sprint(result.Generation)
	return &result
}

func TestNativeRevisionRoundTripPreservesRetainedAgents(t *testing.T) {
	for _, historyLimit := range []int32{0, 2} {
		t.Run(fmt.Sprint(historyLimit), func(t *testing.T) {
			_, ctx := ktesting.NewTestContext(t)
			ds := newDaemonSet("revision-probe")
			ds.Spec.RevisionHistoryLimit = &historyLimit
			zero, one := intstr.FromInt32(0), intstr.FromInt32(1)
			ds.Spec.UpdateStrategy = apps.DaemonSetUpdateStrategy{Type: apps.RollingUpdateDaemonSetStrategyType, RollingUpdate: &apps.RollingUpdateDaemonSet{MaxSurge: &zero, MaxUnavailable: &one}}
			ds.Spec.Template.Spec.Containers[0].Name = "agent"
			ds.Spec.Template.Spec.Containers[0].Image = "registry/agent@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
			ds = revisionAPI(t, ctx, ds, nil)
			// Start with a native legacy generation of3, like an already updated object.
			warm := ds.DeepCopy()
			warm.Spec.Template.Annotations = map[string]string{"warmup": "1"}
			warm = revisionAPI(t, ctx, warm, ds)
			restored := warm.DeepCopy()
			restored.Spec.Template.Annotations = ds.Spec.Template.Annotations
			ds = revisionAPI(t, ctx, restored, warm)
			manager, _, client, err := newTestController(ctx, ds)
			if err != nil {
				t.Fatal(err)
			}
			pods := &revisionProbePods{manager: manager, client: client}
			manager.podControl = pods
			addNodes(manager.nodeStore, 0, 3, nil)
			sync := func() {
				t.Helper()
				latest, e := client.AppsV1().DaemonSets(ds.Namespace).Get(ctx, ds.Name, metav1.GetOptions{})
				if e != nil {
					t.Fatal(e)
				}
				manager.dsStore.Update(latest)
				history, e := client.AppsV1().ControllerRevisions(ds.Namespace).List(ctx, metav1.ListOptions{})
				if e != nil {
					t.Fatal(e)
				}
				for _, h := range manager.historyStore.List() {
					manager.historyStore.Delete(h)
				}
				for i := range history.Items {
					manager.historyStore.Add(history.Items[i].DeepCopy())
				}
				key, _ := controller.KeyFunc(latest)
				if e = manager.syncDaemonSet(ctx, key); e != nil {
					t.Fatal(e)
				}
				ds, e = client.AppsV1().DaemonSets(ds.Namespace).Get(ctx, ds.Name, metav1.GetOptions{})
				if e != nil {
					t.Fatal(e)
				}
			}
			update := func(next *apps.DaemonSet) {
				t.Helper()
				next = revisionAPI(t, ctx, next, ds)
				_, e := client.AppsV1().DaemonSets(next.Namespace).Update(ctx, next, metav1.UpdateOptions{})
				if e != nil {
					t.Fatal(e)
				}
				ds = next
			}
			inventory := func() []v1.Pod {
				rows, e := client.CoreV1().Pods(ds.Namespace).List(ctx, metav1.ListOptions{})
				if e != nil {
					t.Fatal(e)
				}
				sort.Slice(rows.Items, func(i, j int) bool { return rows.Items[i].Spec.NodeName < rows.Items[j].Spec.NodeName })
				return rows.Items
			}
			history := func() []apps.ControllerRevision {
				rows, e := client.AppsV1().ControllerRevisions(ds.Namespace).List(ctx, metav1.ListOptions{})
				if e != nil {
					t.Fatal(e)
				}
				return rows.Items
			}
			sync()
			sync()
			if ds.Status.UpdatedNumberScheduled != 3 || ds.Status.NumberReady != 3 {
				t.Fatalf("initial counters: %+v", ds.Status)
			}
			initialDS := ds.DeepCopy()
			initialPods := inventory()
			initialHistory := history()
			oldHash := initialPods[0].Labels[apps.DefaultDaemonSetUniqueLabelKey]
			next := ds.DeepCopy()
			next.Spec.UpdateStrategy = apps.DaemonSetUpdateStrategy{Type: apps.OnDeleteDaemonSetStrategyType}
			next.Spec.Template.Spec.Affinity = &v1.Affinity{NodeAffinity: &v1.NodeAffinity{RequiredDuringSchedulingIgnoredDuringExecution: &v1.NodeSelector{NodeSelectorTerms: []v1.NodeSelectorTerm{{MatchFields: []v1.NodeSelectorRequirement{{Key: "metadata.name", Operator: v1.NodeSelectorOpNotIn, Values: []string{"node-2"}}}}}}}}
			update(next)
			sync()
			sync()
			if pods.deletes != 1 || pods.creates != 3 || ds.Status.NumberReady != 2 {
				t.Fatalf("membership creates%d deletes%d status%+v", pods.creates, pods.deletes, ds.Status)
			}
			windowDS := ds.DeepCopy()
			windowPods := inventory()
			windowHistory := history()
			next = ds.DeepCopy()
			next.Spec.Template = initialDS.Spec.Template
			update(next)
			sync()
			sync()
			recoveredDS := ds.DeepCopy()
			recoveredPods := inventory()
			recoveredHistory := history()
			if ds.Status.UpdatedNumberScheduled != 3 || ds.Status.NumberReady != 3 {
				t.Fatalf("restored counters: %+v", ds.Status)
			}
			if pods.creates != 4 || pods.deletes != 1 {
				t.Fatalf("unexpected replacement count: creates%d deletes%d", pods.creates, pods.deletes)
			}
			for i, pod := range recoveredPods {
				if pod.Labels[apps.DefaultDaemonSetUniqueLabelKey] != oldHash {
					t.Fatalf("hash not reused on %s", pod.Spec.NodeName)
				}
				if i < 2 && (!reflect.DeepEqual(pod, initialPods[i])) {
					t.Fatalf("retained pod changed on %s", pod.Spec.NodeName)
				}
				if i == 2 && (pod.UID == initialPods[i].UID || pod.Labels["pod-template-generation"] != "5") {
					t.Fatalf("replacement native metadata: %+v", pod.ObjectMeta)
				}
			}
			foundReuse := false
			for _, h := range recoveredHistory {
				if h.Name == initialHistory[0].Name && h.Labels[apps.DefaultDaemonSetUniqueLabelKey] == oldHash && h.Revision > initialHistory[0].Revision {
					foundReuse = true
				}
			}
			if !foundReuse {
				t.Fatal("original ControllerRevision not reused and advanced")
			}
			historyCreates := 0
			for _, action := range client.Actions() {
				if action.GetVerb() == "create" && action.GetResource().Resource == "controllerrevisions" {
					historyCreates++
				}
				if action.GetVerb() == "patch" && action.GetResource().Resource == "pods" {
					t.Fatal("unexpected Pod relabel patch")
				}
			}
			if historyCreates != 2 {
				t.Fatalf("expected exactly original and temporary histories, got%d", historyCreates)
			}
			next = ds.DeepCopy()
			next.Spec.UpdateStrategy = initialDS.Spec.UpdateStrategy
			update(next)
			sync()
			sync()
			if !reflect.DeepEqual(ds.Spec, initialDS.Spec) || ds.Status.UpdatedNumberScheduled != 3 || pods.creates != 4 || pods.deletes != 1 {
				t.Fatal("final strategy restore did not converge without extra replacements")
			}
			if !reflect.DeepEqual(inventory(), recoveredPods) {
				t.Fatal("rolling strategy changed native pods after recovery")
			}
			evidence := map[string]interface{}{"upstream": "v1.36.4", "history_limit": historyLimit, "initial_ds": initialDS, "initial_pods": initialPods, "initial_history": initialHistory, "window_ds": windowDS, "window_pods": windowPods, "window_history": windowHistory, "recovered_ds": recoveredDS, "recovered_pods": recoveredPods, "recovered_history": recoveredHistory, "final_ds": ds, "final_pods": inventory(), "creates": pods.creates, "deletes": pods.deletes}
			if dir := os.Getenv("REVISION_PROBE_OUTPUT"); dir != "" {
				raw, e := json.MarshalIndent(evidence, "", "  ")
				if e != nil {
					t.Fatal(e)
				}
				if e = os.WriteFile(filepath.Join(dir, fmt.Sprintf("native-history-%d.json", historyLimit)), raw, 0600); e != nil {
					t.Fatal(e)
				}
			}
			t.Logf("PASS: history limit%d; original hash%s reused; native generations3/3/5; updated%d; only excluded Pod replaced", historyLimit, oldHash, ds.Status.UpdatedNumberScheduled)
		})
	}
}
