"""Small synthetic high-depth CH case; no BAMs, references or caller containers."""
import csv
import gzip
import json
from pathlib import Path


def fixture(root):
    root=Path(root);run=root/'run';case='SYNTHETIC_CH';results=run/'results'/case
    source=run/'extensions/work/source/blood_ch';source.mkdir(parents=True)
    purity=results/'purple'/'T.purple.purity.tsv';purity.parent.mkdir(parents=True)
    purity.write_text('purity\tploidy\n0.8\t2.0\n')
    record=dict(case_id=case,normal_sample='N',tumour_sample='T',rna_sample='RNA',
        results_case_dir=str(results),native_genome='GRCh38_hmf',
        laboratory=dict(source='synthetic-laboratory',normal_specimen_type='Blood',tumour_rna_available=True),
        options=dict(blood_ch=True,rna_neoantigens=True),blood_ch=dict(status='READY'),rna_neoantigens=dict(status='READY'))
    plan=dict(schema_version='wigits.optional-extensions.v1',resources={},cases=[record])
    for name,value in [('source_plan.json',plan),('commands.json',[['synthetic-completed-SAGE-PAVE-curation']]),
                       ('status.json',dict(status='FAILED',case_id=case,reason='synthetic review overflow')),
                       (case+'.chip_summary.json',dict(variants_reported=1))]:
        (source/name).write_text(json.dumps(value)+'\n')
    variant=dict(case=case,gene='TP53',chrom='chr1',pos='10',ref='A',alt='T',classification='constitutional',
                 confidence_band='confident',whitelist_rule='',in_curated_definition='no',curated_gene_status='retained')
    with (source/(case+'.chip_variants.tsv')).open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(variant),delimiter='\t');writer.writeheader();writer.writerow(variant)
    pave=source/'pave';pave.mkdir()
    with gzip.open(pave/(case+'.chip.annotated.vcf.gz'),'wt') as stream:
        stream.write('##fileformat=VCFv4.2\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tN\tT\n')
        stream.write('chr1\t10\t.\tA\tT\t100\tPASS\t.\tDP:AD:AF\t54:27,27:0.5\t2000:1000,1000:0.5\n')
    package=run/'package';package.mkdir();(package/'optional_extensions.json').write_text(json.dumps(plan)+'\n')
    state=run/'state';state.mkdir();(state/'native_workflow_completed.json').write_text('{"status":"COMPLETED","synthetic":true}\n')
    extstate=run/'extensions/state';extstate.mkdir();(extstate/'status.json').write_text('{"old_failure":"preserve"}\n')
    rna=run/'extensions/results'/case/'rna_neoantigens';rna.mkdir(parents=True)
    (rna/'status.json').write_text(json.dumps(dict(status='COMPLETED',case_id=case,feature='rna_neoantigens',synthetic=True))+'\n')
    recovery=run/'extensions/recovery/test/ch-review';recovery.mkdir(parents=True)
    return dict(run=run,source=source,purity=purity,plan=plan,recovery=recovery,case=case)
