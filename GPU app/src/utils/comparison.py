import numpy as np
import csv
from typing import Dict, List, Optional, Any


def attenuations_json_to_dict(att_json: dict) -> dict:
    ref = {}
    if not att_json:
        return ref

    for src_str, arr in att_json.items():
        try:
            src = int(src_str)
        except (ValueError, TypeError):
            src = src_str

        ref[src] = {}
        for item in arr:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                continue

            dst, val = item
            try:
                dst_i = int(dst)
            except (ValueError, TypeError):
                dst_i = dst

            ref[src][dst_i] = float(val)

    return ref


def compare_gpu_to_reference(
    gpu_results: List[Dict[str, Any]],
    reference: Dict[int, Dict[int, float]],
    abs_tol_db: float = 1e-3,
    rel_tol: float = 1e-3,
    max_print: int = 10,
    save_csv_path: Optional[str] = None
) -> Dict[str, Any]:
    diffs = []
    mismatches = []

    for r in gpu_results:
        s = r.get('source')
        t = r.get('target')
        il_gpu = r.get('IL_calculated')

        if s not in reference or t not in reference[s]:
            mismatches.append({
                'source': s, 'target': t,
                'gpu_IL': il_gpu, 'ref_IL': None,
                'diff_db': None, 'abs_diff_db': None,
                'rel_err': None, 'reason': 'missing_reference'
            })
            continue

        il_ref = reference[s][t]
        if not np.isfinite(il_gpu) or not np.isfinite(il_ref):
            mismatches.append({
                'source': s, 'target': t,
                'gpu_IL': il_gpu, 'ref_IL': il_ref,
                'diff_db': np.nan, 'abs_diff_db': np.nan,
                'rel_err': np.nan, 'reason': 'non-finite'
            })
            continue

        diff = float(il_gpu - il_ref)
        abs_diff = abs(diff)
        denom = max(abs(il_ref), 1e-12)
        rel_err = abs_diff / denom

        diffs.append(diff)

        if (abs_diff > abs_tol_db) and (rel_err > rel_tol):
            mismatches.append({
                'source': s, 'target': t,
                'gpu_IL': il_gpu, 'ref_IL': il_ref,
                'diff_db': diff, 'abs_diff_db': abs_diff,
                'rel_err': rel_err, 'reason': 'tolerance_exceeded'
            })

    diffs_arr = np.array([d for d in diffs if np.isfinite(d)])
    abs_diffs_arr = np.abs(diffs_arr)

    mae = float(np.mean(abs_diffs_arr)) if len(abs_diffs_arr) else np.nan
    rmse = float(np.sqrt(np.mean(diffs_arr**2))) if len(diffs_arr) else np.nan
    bias = float(np.mean(diffs_arr)) if len(diffs_arr) else np.nan
    max_abs_err = float(np.max(abs_diffs_arr)) if len(abs_diffs_arr) else np.nan
    pass_rate = (
        1.0 - (len([m for m in mismatches if m['reason'] != 'missing_reference']) / len(gpu_results))
        if gpu_results else 0.0
    )

    if mismatches:
        print(f"Mismatches GPU vs JSON: {len(mismatches)}/{len(gpu_results)}")
        mismatches_sorted = sorted(
            mismatches,
            key=lambda x: (x['abs_diff_db'] if isinstance(x['abs_diff_db'], (float, int)) else -1),
            reverse=True
        )
        for m in mismatches_sorted[:max_print]:
            if m['ref_IL'] is None:
                print(f"   ({m['source']}->{m['target']}): pas de valeur de reference dans le JSON")
            else:
                print(
                    f"   ({m['source']}->{m['target']}): GPU={m['gpu_IL']:.6f} dB, REF={m['ref_IL']:.6f} dB, "
                    f"D={m['diff_db']:+.6f} dB (|D|={m['abs_diff_db']:.6f}, rel={m['rel_err']*100:.4f}%)"
                )
        if len(mismatches_sorted) > max_print:
            print(f"   ... {len(mismatches_sorted)-max_print} autres mismatches non affiches")
    else:
        print("Toutes les attenuations GPU correspondent au JSON dans la tolerance.")

    if save_csv_path is not None:
        with open(save_csv_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                'source', 'target', 'gpu_IL_db', 'ref_IL_db',
                'diff_db', 'abs_diff_db', 'rel_err', 'status'
            ])
            for r in gpu_results:
                s = r.get('source')
                t = r.get('target')
                il_gpu = r.get('IL_calculated')
                il_ref = reference.get(s, {}).get(t)

                if il_ref is None or not np.isfinite(il_gpu) or not np.isfinite(il_ref):
                    writer.writerow([s, t, il_gpu, il_ref, '', '', '', 'MISSING_OR_NON_FINITE'])
                    continue

                diff = float(il_gpu - il_ref)
                abs_diff = abs(diff)
                denom = max(abs(il_ref), 1e-12)
                rel_err = abs_diff / denom
                status = 'FAIL' if ((abs_diff > abs_tol_db) and (rel_err > rel_tol)) else 'OK'
                writer.writerow([s, t, il_gpu, il_ref, diff, abs_diff, rel_err, status])

        print(f"Detail comparaison ecrit dans: {save_csv_path}")

    return {
        'mae': mae,
        'rmse': rmse,
        'bias': bias,
        'max_abs_err': max_abs_err,
        'pass_rate': pass_rate,
        'mismatches': mismatches
    }
