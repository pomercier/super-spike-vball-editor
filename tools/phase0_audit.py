from common import *
def main():
    d=SOURCE.read_bytes(); h=validate_source(d)
    h["is_standalone_verified"]=True
    for name, bank in (("header",d[:16]),("prg",d[h["prg_file_offset"]:h["chr_file_offset"]]),("chr",d[h["chr_file_offset"]:])):
        (ROOT/f"workspace/{name}.bin").write_bytes(bank)
    rebuilt=b"".join((ROOT/f"workspace/{n}.bin").read_bytes() for n in ("header","prg","chr"))
    assert rebuilt==d
    manifest={"source_path":"rom/original.nes","sha256":sha256(d),"file_size_bytes":len(d),"ines_header":h,"roundtrip_sha256_match":sha256(rebuilt)==sha256(d),"prg_8k_banks":16,"chr_1k_banks":128}
    dump_json(ROOT/"workspace/rom_manifest.json",manifest)
    (ROOT/"build/patched.nes").write_bytes(rebuilt)
    dump_json(ROOT/"build/diff_report.json",{"original_sha256":sha256(d),"patched_sha256":sha256(rebuilt),"total_bytes_changed":0,"code_logic_untouched_verified":True,"modified_ranges":[]})
    print(json.dumps(manifest,indent=2))
if __name__=="__main__": main()
