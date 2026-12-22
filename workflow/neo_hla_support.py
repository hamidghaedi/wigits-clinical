#!/usr/bin/env python3
"""Record per-allele support in the installed pVACtools prediction classes.

Run inside the already selected pVACtools image. No allele substitution,
prediction, model download or source-data modification is performed.
"""
import argparse
import json
from pathlib import Path

ALGORITHMS = ('MHCflurry', 'MHCflurryEL', 'MHCnuggetsI')


def support(alleles, classes):
    if not alleles or len(set(alleles)) != len(alleles):
        raise ValueError('A nonempty unique canonical allele list is required')
    models = {name: set(classes[name]().valid_allele_names()) for name in ALGORITHMS}
    rows = {a: {name: a in values for name, values in models.items()} for a in alleles}
    absent = [a for a, values in rows.items() if not any(values.values())]
    return dict(status='BLOCKED' if absent else 'COMPLETE' if all(all(v.values()) for v in rows.values()) else 'LIMITED',
                algorithms=list(ALGORITHMS), allele_support=rows, unsupported_by_all=absent,
                allele_substitution=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    from pvactools.lib import prediction_class
    result = support(json.loads(a.manifest.read_text())['hla']['alleles'],
                     {name: getattr(prediction_class, name) for name in ALGORITHMS})
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    if result['unsupported_by_all']:
        raise SystemExit('No selected predictor supports: ' + ', '.join(result['unsupported_by_all']))


if __name__ == '__main__':
    main()
