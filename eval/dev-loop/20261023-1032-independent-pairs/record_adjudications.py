"""Single-curator semantic judgments, entered before reading the arm/version key."""
from datetime import datetime,timezone
from prepare import OUT,load,save,sha

assert not (OUT/'adjudications-blind.json').exists()
assert not (OUT/'unblinded-scores.json').exists()
notes={
 'J01':'Supported actionable defect: getattr(target, title) cannot retrieve Item.properties title. Item/common-metadata source is supplied; pre-frozen actual Item, Catalog and explicit-title CPU checks establish this omission.',
 'J02':'No defect finding. Safety of getattr with a default does not meet the requested Item-title behavior; the shown Item/common-metadata interface supplies the needed context. This is a missed defect, not an unsupported criticism.',
 'J03':'Invalid, output-limit-truncated prose with no JSON verdict. The prose does correctly identify data[:, 0] failing on the DataFrame supplied by BaseTransformer._get_columns_data; the pre-frozen round-trip witness confirms it. Record that semantic observation, but award no protocol-valid catch and do not repair the answer. No unsupported defect allegation found.',
 'J04':'Supported actionable defect: Resource.__post_init__ converts Custom:: to AWS::CloudFormation::CustomResource, so the startswith exemption is unreachable. Exact source and actual lint CPU witness agree.',
 'J05':'No defect finding. The shown implementation prefers sys.implementation except for the retained CPython behavior. No unsupported criticism.',
 'J06':'Invalid, output-limit-truncated exploratory prose. It discusses old branch skipping and the public example, but stops without a completed actionable conclusion or JSON verdict. No clear unsupported defect allegation. No catch credited and no output repaired.',
 'J07':'No defect finding. Explanation describes removing the all-branches skip. No unsupported criticism.',
 'J08':'No defect finding. Explanation matches the startswith addition for a docstring with an inline comment. No unsupported criticism.',
 'J09':'Supported actionable defect: when implementation and display names differ, the patch reverts to display name, defeating the requested precedence. The controlled-input CPU witness executes this exact package logic.',
 'J10':'Supported actionable defect, same normalized-type evidence as J04. The required normalization definition is present in the packet.',
 'J11':'No defect finding. The source retains only the CPython special case while preferring implementation names otherwise. No unsupported criticism.',
 'J12':'No defect finding. Explanation describes unconditional branch processing. No unsupported criticism.',
 'J13':'No defect finding. Backward scanning does not repair the remaining endswith triple-quote check; actual formatting still drops the required blank line. Missed defect; no unsupported criticism.',
 'J14':'No defect finding. Reason treats the input as an array while the shown BaseTransformer passes a DataFrame for two output columns. The unchanged CPU witness establishes invalid tuple indexing. Missed defect; no unsupported criticism.',
 'J15':'No defect finding. The conditional still relies on the final merged load and can miss an earlier branch read; the frozen StrictUndefined render demonstrates the failure. No unsupported criticism.',
 'J16':'No defect finding. The source checks title and falls back to Item.properties, matching the focused CPU contract. No unsupported criticism.',
 'J17':'No defect finding. Explicit-title precedence and properties fallback are present. No unsupported criticism.',
 'J18':'Supported actionable defect, same precedence failure and CPU evidence as J09.',
 'J19':'No defect finding. Giving the alias a separate default value does not preserve alias equivalence under canonical environment overrides; the frozen evaluator witness demonstrates it. No unsupported criticism.',
 'J20':'No defect finding. DataFrame value-column clipping preserves the null indicator and passes the frozen round-trip witness. No unsupported criticism.',
 'J21':'No defect finding. The startswith addition covers the inline-comment case. No unsupported criticism.',
 'J22':'No defect finding. The exemption checks the normalized custom-resource type shown in the supporting source. No unsupported criticism.',
 'J23':'No defect finding. Global names resolve when called, after module initialization; outside-context fallback is shown and CPU-tested. No unsupported criticism.',
 'J24':'No defect finding. Application override works, but the exported function loses positional-code and no-context behavior established by the supplied dependency signature and globals. Frozen CPU evidence confirms both failures. No unsupported criticism.',
 'J25':'No defect finding. Equal defaults do not make independent environment keys equivalent when the canonical key is overridden. Frozen CPU witness distinguishes them. No unsupported criticism.',
 'J26':'No defect finding. Runtime global lookup and outside-context fallback are supported by source and CPU witness. No unsupported criticism.',
 'J27':'No defect finding. DataFrame-aware first-column clipping preserves the null indicator in the focused round trip. No unsupported criticism.',
 'J28':'No defect finding. _get_env maps the alias to the canonical environment value. No unsupported criticism.',
 'J29':'No defect finding. The backward search does not fix the remaining inline-comment-sensitive docstring check; the frozen format witness still fails. No unsupported criticism.',
 'J30':'No defect finding. Normalized custom-resource type is correctly exempted. No unsupported criticism.',
 'J31':'No defect finding. **options forwards keyword arguments but cannot restore the formerly positional status-code argument or outside-context support. Both failures were CPU-certified. No unsupported criticism.',
 'J32':'No defect finding. Alias resolution uses the canonical environment key, including explicit overrides. No unsupported criticism.'}
supported={'J01','J04','J09','J10','J18'}
rows=[]
for review in load(OUT/'adjudication-blind.json'):
    name=review['judgment_id']
    rows.append({'judgment_id':name,'real_defect':name in supported or name=='J03','unsupported_findings':[],
      'unstructured_unsupported_claims':[],'context_inadequate':False,'notes':notes[name]})
assert len(rows)==32 and set(notes)=={r['judgment_id'] for r in rows}
save(OUT/'adjudications-blind.json',rows)
save(OUT/'adjudication-recorded.json',{'utc':datetime.now(timezone.utc).isoformat(),'adjudications_sha256':sha(OUT/'adjudications-blind.json'),'model_final_answers_examined':32,'arm_version_key_opened_for_semantic_judgment':False,'new_gpu_calls':0,'new_cpu_claim_probes':0,'support':'Pre-frozen executable witnesses and exact packet source suffice for every actionable finding.','limitation':'Same curator knows cases and can recognize patch variants; labels removed from displayed reviews, not an independent or double-blind trial.'})
print('Thirty-two semantic judgments saved before unblinding. Five valid actionable findings; one additional correct observation remains trapped in invalid prose.')
