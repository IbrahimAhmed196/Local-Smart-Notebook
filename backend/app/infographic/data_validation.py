"""Topic-independent source-grounding checks for generated infographic plans."""
import re
from app.infographic.schema import InfographicPlan
_NUM=re.compile(r"(?<![\w])[-+]?\d[\d,]*(?:\.\d+)?%?")
def _norm(s:str)->str: return re.sub(r"\s+"," ",s).strip().casefold()
def _nums(s:str)->set[str]: return {x.replace(',','').rstrip('%') for x in _NUM.findall(s)}
def validate_infographic_data(plan:InfographicPlan, original_report:str)->list[str]:
    errors=[]; report_norm=_norm(original_report); report_nums=_nums(original_report)
    source_map={s.id:s for s in plan.sources}
    for source in plan.sources:
        if _norm(source.excerpt) not in report_norm: errors.append(f"Source {source.id}: excerpt does not match the original text.")
    for item in plan.items:
        sources=[source_map[r] for r in item.source_refs if r in source_map]
        if not sources: errors.append(f"Item {item.id}: no valid source evidence."); continue
        evidence=' '.join(s.excerpt for s in sources); evidence_nums=_nums(evidence)
        # Numeric values must be supported by the item's cited evidence, not merely elsewhere in the report.
        for metric in item.metrics:
            if isinstance(metric.value,bool) or metric.value is None: continue
            nums=_nums(str(metric.value))
            if nums and not nums.issubset(evidence_nums): errors.append(f"Item {item.id}, metric '{metric.name}': value is not present in its cited evidence.")
        for field_name, text in [('description',item.description)]:
            unsupported=_nums(text)-report_nums
            if unsupported: errors.append(f"Item {item.id}: {field_name} contains unsupported numeric claim(s): {', '.join(sorted(unsupported))}.")
    for field_name,text in [('summary',plan.summary),('subtitle',plan.subtitle)]:
        unsupported=_nums(text)-report_nums
        if unsupported: errors.append(f"{field_name.capitalize()} contains unsupported numeric claim(s): {', '.join(sorted(unsupported))}.")
    return errors
