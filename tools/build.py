from common import *
from apply_teams import apply
from apply_stages import apply as apply_stages
from apply_map import apply as apply_map,merge_rules
from patch_gen import diff,ips,apply_ips
import argparse
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--teams",type=Path,default=ROOT/"data/teams.json");ap.add_argument("--stages",type=Path,default=ROOT/"data/stages.json");ap.add_argument("--map",type=Path,default=ROOT/"data/map_screen.json");ap.add_argument("--out",type=Path,default=ROOT/"build");a=ap.parse_args()
    original=SOURCE.read_bytes()
    patched,rules=apply(original,a.teams)
    if a.stages.exists():
        patched,stage_rules=apply_stages(original,patched,a.stages);rules.extend(stage_rules)
    if a.map.exists():
        patched,map_rules=apply_map(original,patched,a.map);rules=merge_rules(rules,map_rules)
    report=diff(original,patched,rules)
    patch=ips(original,patched,report);assert apply_ips(original,patch)==patched
    out=a.out.resolve()
    if not out.is_relative_to(ROOT/"build"):raise ValueError("Sortie autorisée uniquement dans build/")
    out.mkdir(parents=True,exist_ok=True)
    (out/"patched.nes").write_bytes(patched);(out/"patch.ips").write_bytes(patch)
    dump_json(out/"diff_report.json",report)
    print(f"{report['total_bytes_changed']} octets changés, IPS round-trip PASS")
if __name__=="__main__":main()
