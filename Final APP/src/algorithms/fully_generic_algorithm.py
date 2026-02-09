import json
import csv
import numpy as np
import networkx as nx
from typing import Dict, Tuple, List, Optional
from functools import lru_cache
import re

EPS = 1e-18
Z_OPEN = 1e12
Z_SHORT = 1e-12


class AlgorithmConfig:
    def __init__(self):
        self.cable_correction_base = 0.85
        self.cable_correction_range = 0.15
        self.cable_reference_section = 95  # mm2

        self.short_cable_threshold = 50  # m
        self.short_path_threshold = 150  # m
        self.reference_length = 100  # m

        self.short_cable_correction_min = 0.90
        self.short_cable_correction_max = 1.00
        self.short_path_correction = 0.95

        self.base_load_impedance = 100.0  # ohm
        self.load_length_factor = 0.8
        self.load_section_factor = 0.8

        self.enable_hybrid_model = True
        self.use_sigmoid_transition = True

        self.enable_hops_correction = True
        self.hops_correction_factor = 0.98
        self.enable_mixed_cable_correction = True
        self.mixed_cable_penalty = 0.02  # dB
        self.enable_avg_length_correction = True
        self.avg_length_correction_base = 0.97
        self.avg_length_reference = 120  # m

        self.enable_il_level_correction = True
        self.il_level_correction_factor = 0.995
        self.enable_section_transition_correction = True
        self.section_transition_threshold = 0.3
        self.enable_path_length_nonlinear = True
        self.path_length_nonlinear_factor = 1.002

        self.frequency = 321000  # Hz


CONFIG = AlgorithmConfig()


def load_json_data(json_path: str) -> dict:
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


_PATTERN_MAIN_SECTION = re.compile(r'(\d+)x(\d+)')
_PATTERN_ADD_SECTION = re.compile(r'\+\d+')


def load_gamma_parameters(csv_path: str, config: AlgorithmConfig) -> Dict[str, Dict[str, complex]]:
    params = {}

    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter=';')
        for row in reader:
            if not row.get('KEY') or row['KEY'] == '':
                continue

            key = row['KEY'].strip()
            zc_real = float(row['rZC']) if row.get('rZC') and row['rZC'] != '' else 0.0
            zc_imag = float(row['iZC']) if row.get('iZC') and row['iZC'] != '' else 0.0
            gamma_real = float(row['rGAMMA']) if row.get('rGAMMA') and row['rGAMMA'] != '' else 0.0
            gamma_imag = float(row['iGAMMA']) if row.get('iGAMMA') and row['iGAMMA'] != '' else 0.0

            alpha_db_per_m = gamma_real
            alpha_np_per_m = alpha_db_per_m / 17.372

            section_match = None
            match = _PATTERN_MAIN_SECTION.search(key)
            if match:
                main_section = int(match.group(2))
                add_match = _PATTERN_ADD_SECTION.search(key)
                if add_match:
                    add_section = int(add_match.group(0)[1:])
                    num_conductors = int(match.group(1))
                    section_match = (main_section * num_conductors + add_section) / (num_conductors + 1)
                else:
                    section_match = main_section

            if section_match:
                correction_factor = config.cable_correction_base + \
                                  (section_match / config.cable_reference_section) * config.cable_correction_range
                alpha_np_per_m *= correction_factor

            params[key] = {
                'Zc': complex(zc_real, zc_imag),
                'gamma': complex(alpha_np_per_m, gamma_imag),
                'section': section_match
            }

    return params


def z_parallel(Z_list: List[complex]) -> complex:
    Y = 0+0j
    any_added = False
    for Z in Z_list:
        if Z is None or np.isinf(Z):
            continue
        if abs(Z) < EPS:
            return 0.0 + 0j
        Y += 1.0 / Z
        any_added = True
    if not any_added:
        return np.inf
    if abs(Y) < EPS:
        return np.inf
    return 1.0 / Y


def calculate_equivalent_impedance(Zc: complex, gamma: complex, length: float,
                                   Zbr: complex, config: AlgorithmConfig,
                                   cable_type: str = '') -> complex:
    if config.enable_hybrid_model and length < config.short_cable_threshold:
        if config.use_sigmoid_transition:
            x = length / config.short_cable_threshold
            k = 6.0
            transition_factor = 1.0 / (1.0 + np.exp(-k * (x - 0.5)))
        else:
            transition_factor = length / config.short_cable_threshold

        tanh_gamma_l = np.tanh(gamma * length)

        if np.isinf(Zbr):
            if abs(tanh_gamma_l) < EPS:
                Z_tline = Z_OPEN + 0j
            else:
                Z_tline = Zc / tanh_gamma_l
        elif abs(Zbr) < EPS:
            Z_tline = Zc * tanh_gamma_l
        else:
            numerator = Zbr + Zc * tanh_gamma_l
            denominator = Zc + Zbr * tanh_gamma_l
            if abs(denominator) < EPS:
                Z_tline = Zc / tanh_gamma_l if abs(tanh_gamma_l) >= EPS else Z_OPEN + 0j
            else:
                Z_tline = Zc * numerator / denominator

        alpha = gamma.real
        beta = gamma.imag
        R_per_m = alpha * abs(Zc)
        L_per_m = beta * abs(Zc) / (2 * np.pi * config.frequency) if config.frequency > 0 else 0

        Z_line = (R_per_m + 1j * 2 * np.pi * config.frequency * L_per_m) * length

        if np.isinf(Zbr):
            Z_lumped = Z_OPEN + 0j
        else:
            Z_lumped = Zbr + Z_line

        Z_result = transition_factor * Z_tline + (1 - transition_factor) * Z_lumped
        return Z_result

    else:
        tanh_gamma_l = np.tanh(gamma * length)

        if np.isinf(Zbr):
            if abs(tanh_gamma_l) < EPS:
                return Z_OPEN + 0j
            return Zc / tanh_gamma_l

        if abs(Zbr) < EPS:
            return Zc * tanh_gamma_l

        numerator = Zbr + Zc * tanh_gamma_l
        denominator = Zc + Zbr * tanh_gamma_l
        if abs(denominator) < EPS:
            return Zc / tanh_gamma_l if abs(tanh_gamma_l) >= EPS else Z_OPEN + 0j
        return Zc * numerator / denominator


def Ms(Zs: complex) -> np.ndarray:
    return np.array([[1+0j, Zs], [0+0j, 1+0j]], dtype=complex)


def Mc(Zeq: complex) -> np.ndarray:
    Zeq_eff = Zeq
    if np.isinf(Zeq_eff):
        return np.eye(2, dtype=complex)
    if abs(Zeq_eff) < Z_SHORT:
        Zeq_eff = Z_SHORT + 0j
    return np.array([[1+0j, 0+0j], [1.0/Zeq_eff, 1+0j]], dtype=complex)


def Mline(gamma: complex, length: float, Zc: complex) -> np.ndarray:
    diag = np.cosh(gamma * length)
    off  = np.sinh(gamma * length)
    return np.array([[diag, Zc*off], [off/Zc, diag]], dtype=complex)


def twoport_H_from_total_T(T: np.ndarray, Zs: complex, ZL: complex) -> complex:
    A, B, C, D = T[0,0], T[0,1], T[1,0], T[1,1]
    denom = A*ZL + B + Zs*(C*ZL + D)
    if abs(denom) < EPS:
        denom += 1j*EPS
    return ZL / denom


def IL_from_H(H: complex) -> float:
    mag = abs(H)
    if mag <= 0:
        mag = 1e-300
    return float(-20.0 * np.log10(mag))


def build_graph(json_data: dict, gamma_params: Dict[str, Dict[str, complex]],
                config: AlgorithmConfig) -> nx.Graph:
    G = nx.Graph()

    for node_data in json_data['nodes']:
        node_id = node_data['id']
        G.add_node(node_id)

        for key, value in node_data.items():
            if key != 'id':
                G.nodes[node_id][key] = value

    for edge_data in json_data['edges']:
        from_id = edge_data['from']
        to_id = edge_data['to']
        length = edge_data['length']
        cable_type = edge_data['type_cable']

        if cable_type in gamma_params:
            params = gamma_params[cable_type]
            gamma = params['gamma']
            Zc = params['Zc']
            section = params.get('section')
        else:
            print(f"Warning: cable type '{cable_type}' not found")
            gamma = 0.01 + 0.05j
            Zc = 100.0 + 0j
            section = None

        G.add_edge(from_id, to_id,
                  length=length,
                  type_cable=cable_type,
                  gamma=gamma,
                  Zc=Zc,
                  section=section)

    for node_id in G.nodes():
        if 'Zload' not in G.nodes[node_id]:
            node_type = G.nodes[node_id].get('type', '')

            if node_type:
                connected_cables = []
                for neighbor in G.neighbors(node_id):
                    edge = G[node_id][neighbor]
                    connected_cables.append({
                        'length': edge['length'],
                        'section': edge.get('section', config.cable_reference_section),
                        'Zc': edge['Zc']
                    })

                if connected_cables:
                    avg_length = np.mean([c['length'] for c in connected_cables])
                    avg_section = np.mean([c['section'] for c in connected_cables if c['section']])

                    length_factor = min(avg_length / config.reference_length, 1.0)
                    section_factor = (avg_section / config.cable_reference_section) if avg_section else 1.0

                    Z_adapted = config.base_load_impedance * \
                               (config.load_length_factor + (1 - config.load_length_factor) * length_factor) * \
                               (config.load_section_factor + (1 - config.load_section_factor) * section_factor)

                    G.nodes[node_id]['Zload'] = Z_adapted + 0j
                else:
                    G.nodes[node_id]['Zload'] = config.base_load_impedance + 0j
            else:
                G.nodes[node_id]['Zload'] = np.inf

    return G


_impedance_cache = {}


def _clear_impedance_cache():
    global _impedance_cache
    _impedance_cache.clear()


def input_impedance_subtree(G: nx.Graph, node: int, parent: Optional[int],
                           config: AlgorithmConfig, use_cache: bool = True) -> complex:
    if use_cache:
        cache_key = (node, parent)
        if cache_key in _impedance_cache:
            return _impedance_cache[cache_key]

    branches_Zin_at_node = []

    Zloc = G.nodes[node].get('Zload', np.inf)
    if not np.isinf(Zloc):
        branches_Zin_at_node.append(Zloc)

    for nbr in G.neighbors(node):
        if parent is not None and nbr == parent:
            continue

        edge_data = G[node][nbr]
        gamma = edge_data['gamma']
        Zc = edge_data['Zc']
        length = edge_data['length']
        cable_type = edge_data['type_cable']

        Z_down_at_nbr = input_impedance_subtree(G, nbr, node, config, use_cache=use_cache)
        Z_in_at_node = calculate_equivalent_impedance(Zc, gamma, length, Z_down_at_nbr, config, cable_type)
        branches_Zin_at_node.append(Z_in_at_node)

    if not branches_Zin_at_node:
        result = np.inf
    else:
        result = z_parallel(branches_Zin_at_node)

    if use_cache:
        _impedance_cache[(node, parent)] = result

    return result


def shunt_impedance_at_path_node(G: nx.Graph, node: int,
                                 prev_in_path: Optional[int],
                                 next_in_path: Optional[int],
                                 config: AlgorithmConfig) -> complex:
    Zin_list = []
    for nbr in G.neighbors(node):
        if (prev_in_path is not None and nbr == prev_in_path) or \
           (next_in_path is not None and nbr == next_in_path):
            continue

        edge_data = G[node][nbr]
        gamma = edge_data['gamma']
        Zc = edge_data['Zc']
        length = edge_data['length']
        cable_type = edge_data['type_cable']

        Z_down_at_nbr = input_impedance_subtree(G, nbr, node, config)
        Z_in_at_node = calculate_equivalent_impedance(Zc, gamma, length, Z_down_at_nbr, config, cable_type)
        Zin_list.append(Z_in_at_node)

    if not Zin_list:
        return np.inf

    return z_parallel(Zin_list)


def total_transfer_matrix_along_path(G: nx.Graph, path: List[int], Zs: complex,
                                     config: AlgorithmConfig) -> np.ndarray:
    assert len(path) >= 2, "Path too short"
    s, t = path[0], path[-1]

    T = Ms(Zs)

    for i in range(len(path)-1):
        u, v = path[i], path[i+1]

        T = T @ Mline(G[u][v]['gamma'], G[u][v]['length'], G[u][v]['Zc'])

        if v != t:
            next_node = path[i+2] if i+2 < len(path) else None
            Zeq_v = shunt_impedance_at_path_node(G, v, prev_in_path=u, next_in_path=next_node, config=config)

            if not np.isinf(Zeq_v) and abs(Zeq_v) > EPS:
                T = T @ Mc(Zeq_v)

    return T


def get_path_characteristics(G: nx.Graph, path: List[int]) -> dict:
    total_length = 0
    cable_types = []
    cable_sections = []
    min_length = float('inf')
    max_length = 0

    for i in range(len(path)-1):
        u, v = path[i], path[i+1]
        edge = G[u][v]
        length = edge['length']
        total_length += length
        cable_types.append(edge['type_cable'])
        cable_sections.append(edge.get('section'))
        min_length = min(min_length, length)
        max_length = max(max_length, length)

    section_transitions = []
    for i in range(len(cable_sections)-1):
        if cable_sections[i] is not None and cable_sections[i+1] is not None:
            ratio = min(cable_sections[i], cable_sections[i+1]) / max(cable_sections[i], cable_sections[i+1])
            section_transitions.append(ratio)

    return {
        'num_hops': len(path) - 1,
        'total_length': total_length,
        'min_length': min_length,
        'max_length': max_length,
        'cable_types': cable_types,
        'cable_sections': cable_sections,
        'section_transitions': section_transitions,
        'avg_length': total_length / (len(path) - 1)
    }


def H_and_IL_between(G: nx.Graph, s: int, t: int, Zs: complex, ZL: complex,
                    config: AlgorithmConfig, path: List[int] = None) -> Tuple[complex, float, List[int], dict]:
    if path is None:
        path = nx.shortest_path(G, source=s, target=t, weight="length")
    characteristics = get_path_characteristics(G, path)

    T_total = total_transfer_matrix_along_path(G, path, Zs, config)
    H = twoport_H_from_total_T(T_total, Zs=Zs, ZL=ZL)
    IL_raw = IL_from_H(H)

    IL_corrected = IL_raw

    # Short cable correction
    if characteristics['min_length'] < config.short_cable_threshold:
        short_ratio = characteristics['min_length'] / config.reference_length
        correction_factor = config.short_cable_correction_min + \
                          (config.short_cable_correction_max - config.short_cable_correction_min) * short_ratio
        IL_corrected *= correction_factor

    # Short path correction
    if characteristics['total_length'] < config.short_path_threshold:
        IL_corrected *= config.short_path_correction

    # Hops correction
    if config.enable_hops_correction and characteristics['num_hops'] > 2:
        extra_hops = characteristics['num_hops'] - 2
        correction_factor = config.hops_correction_factor ** extra_hops
        IL_corrected *= correction_factor

    # Mixed cable types penalty
    if config.enable_mixed_cable_correction and len(characteristics['cable_types']) > 1:
        unique_types = set(characteristics['cable_types'])
        if len(unique_types) > 1:
            num_different_types = len(unique_types) - 1
            penalty_db = config.mixed_cable_penalty * num_different_types
            IL_corrected += penalty_db

    # Average segment length correction
    if config.enable_avg_length_correction:
        avg_length = characteristics['avg_length']
        if avg_length > 0:
            length_ratio = min(avg_length / config.avg_length_reference, 2.0)
            correction_factor = config.avg_length_correction_base + \
                              (1.0 - config.avg_length_correction_base) * min(length_ratio / 2.0, 1.0)
            IL_corrected *= correction_factor

    # IL level correction
    if config.enable_il_level_correction and IL_corrected > 0:
        il_level_normalized = IL_corrected / 20.0
        correction_factor = config.il_level_correction_factor ** il_level_normalized
        IL_corrected *= correction_factor

    # Section transition correction
    if config.enable_section_transition_correction and len(characteristics['section_transitions']) > 0:
        avg_transition_ratio = float(np.mean(characteristics['section_transitions']))
        if avg_transition_ratio < config.section_transition_threshold:
            transition_penalty = (config.section_transition_threshold - avg_transition_ratio) * 0.05
            IL_corrected += transition_penalty

    # Nonlinear path length correction (>200m)
    if config.enable_path_length_nonlinear and characteristics['total_length'] > 200:
        extra_length = characteristics['total_length'] - 200
        num_100m_blocks = extra_length / 100.0
        correction_factor = config.path_length_nonlinear_factor ** num_100m_blocks
        IL_corrected *= correction_factor

    return H, IL_corrected, path, characteristics
