# -*- coding: utf-8 -*-
import cupy as cp
import numpy as np
import networkx as nx
import json
import time
import sys
import os
import argparse
import csv

try:
    import fully_generic_algorithm as cpu_algo
except ImportError:
    sys.path.append(os.getcwd())
    try:
        import fully_generic_algorithm as cpu_algo
    except ImportError:
        raise ImportError("Fichier 'fully_generic_algorithm.py' manquant.")

CUDA_KERNEL = r'''
#include <cupy/complex.cuh>

struct Matrix2x2 { complex<double> a, b, c, d; };
#define EPS 1e-18
#define Z_SHORT 1e-12

__device__ Matrix2x2 mat_mul(Matrix2x2 M1, Matrix2x2 M2) {
    Matrix2x2 Res;
    Res.a = M1.a * M2.a + M1.b * M2.c;
    Res.b = M1.a * M2.b + M1.b * M2.d;
    Res.c = M1.c * M2.a + M1.d * M2.c;
    Res.d = M1.c * M2.b + M1.d * M2.d;
    return Res;
}

__device__ Matrix2x2 Mline(complex<double> gamma, double length, complex<double> Zc) {
    complex<double> gl = gamma * length;
    complex<double> ch = cosh(gl);
    complex<double> sh = sinh(gl);
    Matrix2x2 M;
    M.a = ch; M.b = Zc * sh; M.c = sh / Zc; M.d = ch;
    return M;
}

__device__ Matrix2x2 Mc(complex<double> Y_shunt) {
    Matrix2x2 M = {1.0, 0.0, 0.0, 1.0};
    M.c = Y_shunt;
    return M;
}

__device__ Matrix2x2 Ms(complex<double> Zs) {
    return {1.0, Zs, 0.0, 1.0};
}

extern "C" __global__ void compute_chain(
    const int* paths_indices, const int* flat_paths, const int* paths_lengths, 
    const int num_paths,
    const double* edge_lengths, const complex<double>* edge_gammas, const complex<double>* edge_Zcs,
    const complex<double>* precalc_Z_branch, 
    const int* adj_indices, const int* adj_cols, const int* adj_edge_ids,
    const complex<double> Zs, const complex<double> ZL,
    complex<double>* results_H
) {
    int idx = blockDim.x * blockIdx.x + threadIdx.x;
    if (idx >= num_paths) return;

    Matrix2x2 T = Ms(Zs);
    
    int path_start = paths_indices[idx];
    int len = paths_lengths[idx];

    for (int i = 0; i < len - 1; i++) {
        int u = flat_paths[path_start + i];
        int v = flat_paths[path_start + i + 1];

        int edge_id = -1;
        int start_ptr = adj_indices[u];
        int end_ptr = adj_indices[u+1];
        
        for (int k = start_ptr; k < end_ptr; k++) {
            if (adj_cols[k] == v) { 
                edge_id = adj_edge_ids[k]; 
                break; 
            }
        }

        if (edge_id != -1) {
            T = mat_mul(T, Mline(edge_gammas[edge_id], edge_lengths[edge_id], edge_Zcs[edge_id]));
        }

        // Shunts at node V
        if (i < len - 2) {
            int next_node = flat_paths[path_start + i + 2];
            complex<double> Y_tot = 0.0;
            bool has_shunt = false;

            int v_start = adj_indices[v];
            int v_end = adj_indices[v+1];
            
            for (int k = v_start; k < v_end; k++) {
                int nbr = adj_cols[k];
                
                if (nbr != u && nbr != next_node) {
                    complex<double> Z_b = precalc_Z_branch[adj_edge_ids[k]];
                    
                    if (abs(Z_b) > EPS) {
                        if (abs(Z_b) < 1e11) {
                           Y_tot = Y_tot + (1.0 / Z_b);
                           has_shunt = true;
                        }
                    } else {
                        Y_tot = complex<double>(1.0/Z_SHORT, 0);
                        has_shunt = true;
                        break; 
                    }
                }
            }
            
            if (has_shunt && abs(Y_tot) > EPS) {
                T = mat_mul(T, Mc(Y_tot));
            }
        }
    }

    complex<double> denom = T.a * ZL + T.b + Zs * (T.c * ZL + T.d);
    if (abs(denom) < EPS) denom = complex<double>(EPS, EPS);
    results_H[idx] = ZL / denom;
}
'''


class GPUSolver:
    def __init__(self, json_data, gamma_params, config):
        self.config = config
        self.G = cpu_algo.build_graph(json_data, gamma_params, config)
        self.nodes = list(self.G.nodes())
        self.node_map = {n: i for i, n in enumerate(self.nodes)}
        self.kernel = cp.RawKernel(CUDA_KERNEL, 'compute_chain')
        
    def _precompute_exact_branch_impedances(self):
        if hasattr(cpu_algo, '_clear_impedance_cache'):
            cpu_algo._clear_impedance_cache()
            
        branch_impedances = {}
        
        for u, v in self.G.edges():
            edge = self.G[u][v]
            
            Z_down_at_v = cpu_algo.input_impedance_subtree(self.G, v, u, self.config)
            Z_seen_from_u = cpu_algo.calculate_equivalent_impedance(
                edge['Zc'], edge['gamma'], edge['length'], 
                Z_down_at_v, self.config, edge['type_cable']
            )
            branch_impedances[(u, v)] = Z_seen_from_u
            
            Z_down_at_u = cpu_algo.input_impedance_subtree(self.G, u, v, self.config)
            Z_seen_from_v = cpu_algo.calculate_equivalent_impedance(
                edge['Zc'], edge['gamma'], edge['length'], 
                Z_down_at_u, self.config, edge['type_cable']
            )
            branch_impedances[(v, u)] = Z_seen_from_v
            
        return branch_impedances

    def solve(self, smartnodes, Zs, ZL, reference_attenuations=None):
        precalc_branches = self._precompute_exact_branch_impedances()
        
        adj_idx, adj_col, adj_eid = [0], [], []
        edge_params_len, edge_params_gam, edge_params_zc, edge_params_Zbranch = [], [], [], []
        
        edge_counter = 0
        for u in self.nodes:
            for v in self.G.neighbors(u):
                adj_col.append(self.node_map[v])
                adj_eid.append(edge_counter)
                
                d = self.G[u][v]
                edge_params_len.append(d['length'])
                edge_params_gam.append(d['gamma'])
                edge_params_zc.append(d['Zc'])
                
                z_val = precalc_branches.get((u, v), complex(1e12, 0))
                edge_params_Zbranch.append(z_val)
                
                edge_counter += 1
            adj_idx.append(len(adj_col))
            
        d_elen = cp.array(edge_params_len, dtype=cp.float64)
        d_egam = cp.array(edge_params_gam, dtype=cp.complex128)
        d_ezc = cp.array(edge_params_zc, dtype=cp.complex128)
        d_zbranch = cp.array(edge_params_Zbranch, dtype=cp.complex128)
        d_aidx = cp.array(adj_idx, dtype=cp.int32)
        d_acol = cp.array(adj_col, dtype=cp.int32)
        d_aeid = cp.array(adj_eid, dtype=cp.int32)
        
        paths_flat, paths_idx, paths_len = [], [0], []
        meta_data = [] 
        pair_map = []
        
        valid_sn = [n for n in smartnodes if n in self.G]
        path_gen = nx.all_pairs_dijkstra_path(self.G, weight='length')
        
        for src, targets in path_gen:
            if src not in valid_sn: continue
            for dst in valid_sn:
                if src == dst or dst not in targets: continue
                p = targets[dst]
                mapped_p = [self.node_map[x] for x in p]
                paths_flat.extend(mapped_p)
                paths_len.append(len(p))
                paths_idx.append(len(paths_flat))
                pair_map.append((src, dst))
                
                chars = cpu_algo.get_path_characteristics(self.G, p)
                meta_data.append(chars)

        num_paths = len(paths_len)
        if num_paths == 0: return []

        d_pidx = cp.array(paths_idx[:-1], dtype=cp.int32)
        d_pflat = cp.array(paths_flat, dtype=cp.int32)
        d_plen = cp.array(paths_len, dtype=cp.int32)
        d_res_H = cp.zeros(num_paths, dtype=cp.complex128)
        
        blocks = (num_paths + 255) // 256
        self.kernel((blocks,), (256,), (
            d_pidx, d_pflat, d_plen, num_paths,
            d_elen, d_egam, d_ezc, d_zbranch,
            d_aidx, d_acol, d_aeid,
            complex(Zs), complex(ZL),
            d_res_H
        ))
        
        raw_H = d_res_H.get()
        
        results = []
        
        for i, (s, t) in enumerate(pair_map):
            H_val = raw_H[i]
            mag = abs(H_val)
            if mag <= 0: mag = 1e-300
            IL_calc = float(-20.0 * np.log10(mag))
            
            chars = meta_data[i]
            
            if chars['min_length'] < self.config.short_cable_threshold:
                ratio = chars['min_length'] / self.config.reference_length
                f = self.config.short_cable_correction_min + \
                     (self.config.short_cable_correction_max - self.config.short_cable_correction_min) * ratio
                IL_calc *= f
            
            if chars['total_length'] < self.config.short_path_threshold:
                IL_calc *= self.config.short_path_correction
                
            if self.config.enable_hops_correction and chars['num_hops'] > 2:
                f = self.config.hops_correction_factor ** (chars['num_hops'] - 2)
                IL_calc *= f
                
            if self.config.enable_mixed_cable_correction and len(chars['cable_types']) > 1:
                uniques = set(chars['cable_types'])
                if len(uniques) > 1:
                    IL_calc += self.config.mixed_cable_penalty * (len(uniques) - 1)
            
            if self.config.enable_avg_length_correction:
                avg = chars['avg_length']
                if avg > 0:
                    r = min(avg / self.config.avg_length_reference, 2.0)
                    f = self.config.avg_length_correction_base + \
                        (1.0 - self.config.avg_length_correction_base) * min(r/2.0, 1.0)
                    IL_calc *= f
            
            if self.config.enable_il_level_correction and IL_calc > 0:
                f = self.config.il_level_correction_factor ** (IL_calc / 20.0)
                IL_calc *= f
                
            if self.config.enable_section_transition_correction and chars['section_transitions']:
                avg_t = float(np.mean(chars['section_transitions']))
                if avg_t < self.config.section_transition_threshold:
                    IL_calc += (self.config.section_transition_threshold - avg_t) * 0.05
            
            if self.config.enable_path_length_nonlinear and chars['total_length'] > 200:
                blks = (chars['total_length'] - 200) / 100.0
                IL_calc *= (self.config.path_length_nonlinear_factor ** blks)

            diff = None
            ref_val = None
            if reference_attenuations and s in reference_attenuations:
                if t in reference_attenuations[s]:
                    ref_val = reference_attenuations[s][t]
                    diff = IL_calc - ref_val

            results.append({
                'source': s, 'target': t,
                'IL_calculated': IL_calc,
                'IL_reference': ref_val,
                'difference': diff,
            })
            
        return results


AlgorithmConfig = cpu_algo.AlgorithmConfig

def load_gamma_params(path):
    config = AlgorithmConfig()
    return cpu_algo.load_gamma_parameters(path, config)


def _attenuations_json_to_dict(att_json: dict) -> dict:
    ref = {}
    if not att_json:
        return ref
    for src_str, arr in att_json.items():
        try:
            src = int(src_str)
        except Exception:
            src = src_str
        ref[src] = {}
        for item in arr:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                continue
            dst, val = item
            try:
                dst_i = int(dst)
            except Exception:
                dst_i = dst
            ref[src][dst_i] = float(val)
    return ref


def compare_gpu_to_reference(
    gpu_results: list,
    reference: dict,
    abs_tol_db: float = 1e-3,
    rel_tol: float = 1e-3,
    max_print: int = 10,
    save_csv_path: str = None
) -> dict:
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
    pass_rate = 1.0 - (len([m for m in mismatches if m['reason'] != 'missing_reference']) / len(gpu_results)) if gpu_results else 0.0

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
            writer.writerow(['source', 'target', 'gpu_IL_db', 'ref_IL_db', 'diff_db', 'abs_diff_db', 'rel_err', 'status'])
            for r in gpu_results:
                s = r.get('source'); t = r.get('target')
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


def main():
    parser = argparse.ArgumentParser(description="Test GPU sur un fichier JSON et comparaison aux attenuations de reference")
    parser.add_argument('--json', type=str, required=True, help='Chemin vers le fichier JSON reseau')
    parser.add_argument('--csv', type=str, default='zc_gamma_func_cenelec_b.csv', help='Chemin vers le CSV gamma')
    parser.add_argument('--abs_tol', type=float, default=1e-3, help='Tolerance absolue en dB')
    parser.add_argument('--rel_tol', type=float, default=1e-3, help='Tolerance relative')
    parser.add_argument('--out', type=str, default='gpu_vs_json_check.csv', help='CSV de sortie')
    args = parser.parse_args()

    if not os.path.exists(args.json):
        raise FileNotFoundError(f"JSON introuvable: {args.json}")
    if not os.path.exists(args.csv):
        csv_try = os.path.join(os.path.dirname(__file__), args.csv)
        if os.path.exists(csv_try):
            args.csv = csv_try
        else:
            raise FileNotFoundError(f"CSV gamma introuvable: {args.csv}")

    with open(args.json, 'r', encoding='utf-8') as f:
        json_data = json.load(f)

    config = AlgorithmConfig()
    config.frequency = json_data['config']['freq']

    gamma_params = load_gamma_params(args.csv)

    solver = GPUSolver(json_data, gamma_params, config)

    Zs = complex(json_data['config']['src_impedance'], 0)
    ZL = complex(json_data['config']['dst_impedance'], 0)
    smartnodes = json_data.get('smartnodes', [])

    ref_att = _attenuations_json_to_dict(json_data.get('attenuations', {}))

    print(f"Lancement GPU sur {len(smartnodes)} smartnodes")
    t0 = time.time()
    gpu_results = solver.solve(smartnodes, Zs, ZL)
    t1 = time.time()
    print(f"GPU termine en {t1-t0:.4f}s, {len(gpu_results)} paires calculees")

    report = compare_gpu_to_reference(
        gpu_results, ref_att,
        abs_tol_db=args.abs_tol,
        rel_tol=args.rel_tol,
        max_print=10,
        save_csv_path=args.out
    )

    print(
        f"Resume: MAE={report['mae']:.6f} dB | RMSE={report['rmse']:.6f} dB | "
        f"Bias={report['bias']:+.6f} dB | Max|err|={report['max_abs_err']:.6f} dB | "
        f"Pass={report['pass_rate']*100:.2f}%"
    )

if __name__ == "__main__":
    main()
