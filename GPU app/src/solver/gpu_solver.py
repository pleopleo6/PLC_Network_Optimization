import cupy as cp
import numpy as np
import networkx as nx
from typing import List, Dict, Any, Optional, Tuple

from ..kernels import load_attenuation_kernel
from ..config import AlgorithmConfig
from ..utils import load_cpu_algorithm_module


class GPUSolver:

    def __init__(self, json_data: Dict[str, Any], gamma_params: Dict[str, Any], config: AlgorithmConfig):
        self.config = config
        cpu_algo = load_cpu_algorithm_module()
        self.G = cpu_algo.build_graph(json_data, gamma_params, config)
        self.nodes = list(self.G.nodes())
        self.node_map = {n: i for i, n in enumerate(self.nodes)}
        self.kernel = load_attenuation_kernel()

    def _precompute_exact_branch_impedances(self) -> Dict[Tuple[int, int], complex]:
        cpu_algo = load_cpu_algorithm_module()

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

    def solve(
        self,
        smartnodes: List[int],
        Zs: complex,
        ZL: complex,
        reference_attenuations: Optional[Dict[int, Dict[int, float]]] = None
    ) -> List[Dict[str, Any]]:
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

        cpu_algo = load_cpu_algorithm_module()
        valid_sn = [n for n in smartnodes if n in self.G]
        path_gen = nx.all_pairs_dijkstra_path(self.G, weight='length')

        for src, targets in path_gen:
            if src not in valid_sn:
                continue
            for dst in valid_sn:
                if src == dst or dst not in targets:
                    continue
                p = targets[dst]
                mapped_p = [self.node_map[x] for x in p]
                paths_flat.extend(mapped_p)
                paths_len.append(len(p))
                paths_idx.append(len(paths_flat))
                pair_map.append((src, dst))

                chars = cpu_algo.get_path_characteristics(self.G, p)
                meta_data.append(chars)

        num_paths = len(paths_len)
        if num_paths == 0:
            return []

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
            if mag <= 0:
                mag = 1e-300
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
                'source': s,
                'target': t,
                'IL_calculated': IL_calc,
                'IL_reference': ref_val,
                'difference': diff,
            })

        return results
