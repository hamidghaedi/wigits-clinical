"""Display laboratory report dates consistently; never alter source metadata."""
from datetime import datetime
import copy
import json
from pathlib import Path


def report_date(value):
    if value is None:
        return ''
    text = str(value).strip()
    # Laboratory manifests use month/day/year. Do not reinterpret ambiguous
    # values as day/month/year or infer dates from file timestamps.
    dates = []
    for part in text.split(';'):
        part = part.strip()
        formatted = part
        for pattern in ('%Y-%m-%d', '%m/%d/%Y', '%Y/%m/%d'):
            try:
                formatted = datetime.strptime(part, pattern).date().isoformat()
                break
            except ValueError:
                pass
        else:
            if 'T' in part or ' ' in part:
                try:
                    formatted = datetime.fromisoformat(part.replace('Z', '+00:00')).date().isoformat()
                except ValueError:
                    pass  # Keep unavailable/unrecognised source values visible.
        if formatted not in dates:
            dates.append(formatted)
    return '; '.join(dates)


def report_metadata(metadata):
    return {**metadata, **{key: report_date(metadata[key])
                           for key in ('run_date', 'report_date') if key in metadata}}


def refresh_manifest(manifest, metrics):
    """Reuse completed laboratory metrics through the existing LAB_RUN_QC entry."""
    result = copy.deepcopy(manifest)
    result['source_run_metadata'] = copy.deepcopy(manifest.get('run_metadata', {}))
    result['run_metadata'] = {run: report_metadata(value)
                              for run, value in manifest.get('run_metadata', {}).items()}
    root = Path(metrics).resolve()
    for sample in result['samples']:
        sid = sample['sample_id']
        names = {
            'fastp': [sid + '_' + q['label'] + suffix for q in sample['fastqs']
                      for suffix in ('.fastp.json', '.fastp.html', '.fastp.version.txt')],
            'insert': [sid + suffix for suffix in ('.insert_size_metrics.txt',
                       '.insert_size_histogram.pdf', '.picard.version.txt')],
            'coverage': [sid + suffix for suffix in ('.wgs_metrics.txt',
                         '.bammetrics.version.txt', '.coverage.bed')],
        }
        reuse = {}
        for kind, files in names.items():
            for name in files:
                if Path(name).name != name or not (root / name).is_file() or not (root / name).stat().st_size:
                    raise ValueError('Missing or invalid retained QC metric: ' + name)
            reuse[kind] = dict(files={name: str(root / name) for name in files})
            if kind == 'coverage':
                reuse[kind]['producer'] = 'parabricks.bammetrics'
        sample['reuse'] = reuse
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Prepare a date-normalized report-only manifest using retained QC metrics')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--metrics', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = refresh_manifest(json.loads(args.manifest.read_text()), args.metrics)
    with args.output.open('x') as stream:
        stream.write(json.dumps(output, indent=2) + '\n')
