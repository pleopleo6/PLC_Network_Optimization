#!/usr/bin/env python3

import json
import os

try:
    from .node_classifier import NodeClassifier, get_default_classifier
except ImportError:
    class NodeClassifier:
        def classify_nodes_by_index(self, nodes): return [0.5] * len(nodes)
    def get_default_classifier(): return NodeClassifier()

try:
    import matplotlib.pyplot as plt
    import networkx as nx
    import numpy as np
    from matplotlib.patches import Patch
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False


def solve_mds_exact(json_file_path, max_attenuation=30.0, prefer_solver="CBC",
                    node_classifier=None, use_priority_constraints=True,
                    priority_weight=1.0, excluded_node_ids=None):
    with open(json_file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    n = len(data["nodes"])

    if node_classifier is None:
        node_classifier = get_default_classifier()

    node_priorities = node_classifier.classify_nodes_by_index(data["nodes"])

    idx_by_id = {node["id"]: k for k, node in enumerate(data["nodes"])}
    a = [[0]*n for _ in range(n)]

    raw_centrality_scores = [0.0] * n

    for i in range(n):
        a[i][i] = 1

    coverage_edges_count = 0
    for i, source_node in enumerate(data["nodes"]):
        sid = source_node["id"]
        if "attenuations" in data and str(sid) in data["attenuations"]:
            att_list = data["attenuations"][str(sid)]
            for target_id, atten_value in att_list:
                j = idx_by_id.get(target_id, None)

                if j is not None and atten_value <= max_attenuation:
                    a[i][j] = 1
                    coverage_edges_count += 1

                    margin = max_attenuation - atten_value
                    if margin > 0:
                        raw_centrality_scores[i] += margin

    max_score = max(raw_centrality_scores) if raw_centrality_scores and max(raw_centrality_scores) > 0 else 1.0
    normalized_centrality = [s / max_score for s in raw_centrality_scores]

    print(f"Graph analysis: {coverage_edges_count} coverage arcs")

    # Symmetrization (physical reciprocity)
    added_symmetry_edges = 0
    for i in range(n):
        for j in range(n):
            if a[i][j] == 1 and a[j][i] == 0:
                a[j][i] = 1
                added_symmetry_edges += 1

    if added_symmetry_edges > 0:
        print(f"Symmetrization: {added_symmetry_edges} arcs added")

    # Isolated nodes
    infeasible_nodes = [j for j in range(n) if sum(a[i][j] for i in range(n)) == 0]
    for j in infeasible_nodes:
        a[j][j] = 1

    try:
        import pulp
    except ImportError as e:
        raise RuntimeError("PuLP required. pip install pulp") from e

    prob = pulp.LpProblem("MDS_Optimal", pulp.LpMinimize)
    x = [pulp.LpVariable(f"x_{i}", cat=pulp.LpBinary) for i in range(n)]

    # Exclusions
    excluded_indices = []
    if excluded_node_ids:
        excluded_set = set()
        for nid in excluded_node_ids:
            excluded_set.add(str(nid))
            if isinstance(nid, int): excluded_set.add(nid)

        for i, node in enumerate(data["nodes"]):
            if str(node.get("id")) in excluded_set or node.get("id") in excluded_set:
                excluded_indices.append(i)

    for i in excluded_indices:
        prob += x[i] == 0, f"exclude_{i}"

    # Objective: minimize concentrators with priority/centrality bonuses
    EPS_PRIORITY = 0.05
    EPS_QUALITY  = 0.01

    objective_terms = []
    for i in range(n):
        if i not in excluded_indices:
            priority_bonus = EPS_PRIORITY * node_priorities[i] if use_priority_constraints else 0
            quality_bonus  = EPS_QUALITY * normalized_centrality[i]
            cost = 1.0 - priority_bonus - quality_bonus
            objective_terms.append(cost * x[i])

    prob += pulp.lpSum(objective_terms)

    # Coverage constraints (set cover)
    uncovered_excluded_nodes = []
    for j in range(n):
        if j in excluded_indices:
            can_cover = any(a[i][j] == 1 for i in range(n) if i != j and i not in excluded_indices)
            if not can_cover:
                uncovered_excluded_nodes.append(j)
                continue

        prob += pulp.lpSum(a[i][j] * x[i] for i in range(n)) >= 1, f"cover_{j}"

    solver = pulp.GLPK_CMD(msg=False) if prefer_solver.upper()=="GLPK" else pulp.PULP_CBC_CMD(msg=False)
    print("Launching solver...")
    prob.solve(solver)

    status_str = pulp.LpStatus[prob.status]
    selected_concentrators = [i for i in range(n) if pulp.value(x[i]) > 0.5]

    final_covered = set()
    for i in selected_concentrators:
        for j in range(n):
            if a[i][j] == 1: final_covered.add(j)

    total_to_cover = n - len(uncovered_excluded_nodes)
    coverage_ratio = len(final_covered) / total_to_cover if total_to_cover > 0 else 1.0

    avg_prio = sum(node_priorities[i] for i in selected_concentrators)/len(selected_concentrators) if selected_concentrators else 0

    redundancy = 0
    if n > 0:
        total_cov_count = sum(sum(a[i][j] for i in selected_concentrators) for j in range(n))
        redundancy = total_cov_count / n

    results = {
        'solution_type': 'exact_milp_optimized',
        'status': status_str,
        'concentrators': selected_concentrators,
        'total_concentrators': len(selected_concentrators),
        'coverage_ratio': coverage_ratio,
        'redundancy': redundancy,
        'average_priority': avg_prio,
        'uncovered_count': n - len(final_covered),
        'num_covered': len(final_covered)
    }

    print(f"\nResult: {len(selected_concentrators)} concentrators (status: {status_str})")
    if use_priority_constraints:
        print(f"Optimization: priority + physical centrality enabled")

    try:
        res_path = os.path.join(os.path.dirname(json_file_path), 'mds_exact_results.json')
        with open(res_path, 'w') as f:
            json.dump(results, f, indent=2)
    except: pass

    return selected_concentrators, results, data, a


def print_network_topology(data):
    print(f"\nNetwork topology: {len(data['nodes'])} nodes, {len(data['edges'])} edges")
    print(f"Smartnodes: {len(data.get('smartnodes', []))}")

    print(f"\nSample nodes:")
    for i, node in enumerate(data['nodes'][:5]):
        print(f"  {i}. {node.get('label', '?'):20s} - Type: {node.get('type', '?')}")
    if len(data['nodes']) > 5: print("  ...")


def print_mds_solution(data, concentrator_indices, coverage_matrix, max_attenuation=30.0):
    print(f"\nMDS solution detail:")
    print(f"Concentrator indices: {concentrator_indices}")

    for i in concentrator_indices:
        node = data['nodes'][i]
        covered = sum(1 for j in range(len(data['nodes'])) if coverage_matrix[i][j] == 1)
        print(f"  C {i:3d} [{node.get('label', 'ID'+str(node['id'])):^15}] covers {covered} nodes")


def create_graph_from_data(data):
    if not MATPLOTLIB_AVAILABLE: return None
    G = nx.Graph()
    for node in data['nodes']:
        G.add_node(node['id'], **node)
    for edge in data['edges']:
        G.add_edge(edge['from'], edge['to'], **edge)
    return G


def visualize_mds_solution(data, concentrator_indices, coverage_matrix, max_attenuation=30.0, figsize=(15, 12)):
    if not MATPLOTLIB_AVAILABLE:
        print("Matplotlib not available.")
        return None

    G = create_graph_from_data(data)
    if G is None: return None

    fig, ax = plt.subplots(figsize=figsize)

    try:
        pos = nx.spring_layout(G, seed=42, k=0.5)
    except:
        pos = nx.random_layout(G)

    node_colors = []
    node_sizes = []
    concentrator_ids = [data['nodes'][i]['id'] for i in concentrator_indices]

    for node in data['nodes']:
        if node['id'] in concentrator_ids:
            node_colors.append('#FF0000')
            node_sizes.append(300)
        else:
            node_colors.append('#AAAAAA')
            node_sizes.append(100)

    nx.draw_networkx_edges(G, pos, alpha=0.3, ax=ax)
    nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=node_sizes, ax=ax)

    labels = {nid: nid for nid in concentrator_ids}
    nx.draw_networkx_labels(G, pos, labels=labels, font_color='white', font_size=8, ax=ax)

    ax.set_title(f"MDS Solution ({len(concentrator_indices)} concentrators)")
    plt.tight_layout()
    return fig
