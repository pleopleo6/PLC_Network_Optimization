#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, json
from typing import Dict, List, Any, Tuple

import numpy as np
import networkx as nx

from qiskit import QuantumCircuit, transpile
from qiskit.circuit import ParameterVector
from qiskit.circuit.library import RZZGate

from qiskit_aer import AerSimulator
from qiskit_aer.primitives import SamplerV2 as AerSampler

from qiskit_ibm_runtime import QiskitRuntimeService
from qiskit_ibm_runtime import SamplerV2 as RuntimeSampler

from qiskit_optimization.problems import QuadraticProgram
from qiskit_optimization.converters import QuadraticProgramToQubo

from scipy.optimize import minimize

NUM_STARTS = 8
LAMBDA_PENALTY = 50.0
REPAIR_SOLUTION = True


def build_binary_coverage(att_db: List[List[float]], threshold_db: float) -> List[List[int]]:
    N = len(att_db)
    a = [[1 if att_db[i][j] <= threshold_db else 0 for j in range(N)] for i in range(N)]
    for i in range(N):
        a[i][i] = 1
    return a


def greedy_repair(bit: str, a_bin: List[List[int]], costs: List[float]) -> str:
    N = len(costs)
    y = [1 if b == '1' else 0 for b in bit]

    def covered_set(yv):
        cov = set()
        for j in range(N):
            for i in range(N):
                if yv[i] == 1 and a_bin[i][j] == 1:
                    cov.add(j)
                    break
        for i in range(N):
            if yv[i] == 1:
                cov.add(i)
        return cov

    cov = covered_set(y)
    U = set(range(N)) - cov
    while U:
        best_i, best_ratio, best_gain = None, float('inf'), 0
        for i in range(N):
            if y[i] == 1:
                continue
            gain = len([j for j in U if a_bin[i][j] == 1 or i == j])
            if gain == 0:
                continue
            ratio = costs[i] / gain if costs[i] > 0 else 0.0
            if ratio < best_ratio:
                best_ratio, best_i, best_gain = ratio, i, gain
        if best_i is None:
            best_i = min((i for i in range(N) if y[i] == 0), key=lambda k: costs[k])
        y[best_i] = 1
        cov = covered_set(y)
        U = set(range(N)) - cov
    return ''.join('1' if v == 1 else '0' for v in y)


def solve_mds_exact_pulp(a_bin: List[List[int]], costs: List[float]) -> List[int]:
    try:
        import pulp
    except Exception:
        return []
    N = len(costs)
    prob = pulp.LpProblem("Exact_MDS", pulp.LpMinimize)
    x = [pulp.LpVariable(f"x_{i}", lowBound=0, upBound=1, cat=pulp.LpBinary) for i in range(N)]
    prob += pulp.lpSum(costs[i] * x[i] for i in range(N))
    for j in range(N):
        prob += pulp.lpSum(a_bin[i][j] * x[i] for i in range(N)) >= 1
    prob.solve(pulp.PULP_CBC_CMD(msg=False))
    if pulp.LpStatus[prob.status] != 'Optimal':
        return []
    return [i for i in range(N) if pulp.value(x[i]) > 0.5]


API_KEY = os.getenv("IBM_QUANTUM_API_KEY", "wFQDFPQxe-pBDdWzZgYpkFCj3g6ppVQSMQt8gbOtHPfY")
INSTANCE_CRN = os.getenv("IBM_QUANTUM_INSTANCE", "crn:v1:bluemix:public:quantum-computing:us-east:a/421e7b3b4dac4f359cb1f58bdcfe1563:e0401101-ce3d-4817-b094-525b9b1fe096::")

JSON_PATH = "/Users/pellandini/Documents/Master/Master/Code/MA_Vertex_Cover/Experiments/Quantum/plc_network_100_nodes.json"

THRESHOLD_DB = 30.0
DEFAULT_HUB_COST = 1.0
P = 1
SHOTS = 2048
MAXITER = 30
USE_QPU_IF_POSSIBLE = True


def load_data_schema_like_milp(path: str) -> Dict[str, Any]:
    with open(path, "r") as f:
        data = json.load(f)
    if "nodes" not in data or "attenuations" not in data:
        raise ValueError("JSON must have 'nodes' and 'attenuations'.")
    return data


def build_att_matrix_from_schema(data: Dict[str, Any]) -> Tuple[List[str], List[List[float]], List[float]]:
    node_ids = [str(n["id"]) for n in data["nodes"]]
    idx = {node_ids[i]: i for i in range(len(node_ids))}
    N = len(node_ids)

    att_db = [[float("inf")] * N for _ in range(N)]
    for i in range(N):
        att_db[i][i] = 0.0

    att = data.get("attenuations", {})
    for src_str, lst in att.items():
        if src_str not in idx:
            continue
        i = idx[src_str]
        for pair in lst:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                continue
            tgt_id, val = pair
            tgt_str = str(tgt_id)
            if tgt_str in idx:
                j = idx[tgt_str]
                try:
                    att_db[i][j] = float(val)
                except:
                    pass

    hub_costs = []
    for n in data["nodes"]:
        w = n.get("weight", None)
        try:
            hub_costs.append(float(w) if w is not None else DEFAULT_HUB_COST)
        except:
            hub_costs.append(DEFAULT_HUB_COST)

    return node_ids, att_db, hub_costs


def build_qp_qubo_mds(nodes: List[str], att_db: List[List[float]], hub_costs: List[float], threshold_db: float, penalty: float) -> QuadraticProgram:
    N = len(nodes)
    a = [[1 if att_db[i][j] <= threshold_db else 0 for j in range(N)] for i in range(N)]

    L = [float(hub_costs[i]) for i in range(N)]
    Q = {}
    const = 0.0

    for j in range(N):
        const += penalty
        for i in range(N):
            if a[i][j]:
                L[i] += -penalty
        covered_idx = [i for i in range(N) if a[i][j]]
        for ii in range(len(covered_idx)):
            i = covered_idx[ii]
            for kk in range(ii + 1, len(covered_idx)):
                k = covered_idx[kk]
                key = (i, k) if i < k else (k, i)
                Q[key] = Q.get(key, 0.0) + 2.0 * penalty

    qp = QuadraticProgram()
    for i in range(N):
        qp.binary_var(name=f"y{i}")

    linear = {f"y{i}": L[i] for i in range(N)}
    quadratic = {(f"y{i}", f"y{k}"): coeff for (i, k), coeff in Q.items()}
    qp.minimize(constant=const, linear=linear, quadratic=quadratic)
    return qp


def ising_from_qubo(qp: QuadraticProgram, penalty: float) -> Tuple[Any, float]:
    conv = QuadraticProgramToQubo(penalty=penalty)
    qp_qubo = conv.convert(qp)
    return qp_qubo.to_ising()


def extract_h_J(ising_op):
    N = len(ising_op.paulis[0].to_label())
    h = {i: 0.0 for i in range(N)}
    J = {}
    for pauli, coeff in zip(ising_op.paulis, ising_op.coeffs):
        label = pauli.to_label()[::-1]
        z_idx = [i for i, p in enumerate(label) if p == 'Z']
        c = float(np.real(coeff))
        if len(z_idx) == 1:
            h[z_idx[0]] += c
        elif len(z_idx) == 2:
            i, j = sorted(z_idx)
            J[(i, j)] = J.get((i, j), 0.0) + c
        elif len(z_idx) == 0:
            pass
        else:
            raise ValueError("Only Z and ZZ terms supported.")
    return h, J


def build_qaoa_circuit(N: int, h: Dict[int, float], J: Dict[Tuple[int, int], float], p: int) -> Tuple[QuantumCircuit, ParameterVector, ParameterVector]:
    gammas = ParameterVector('gamma', p)
    betas = ParameterVector('beta', p)
    qc = QuantumCircuit(N, N)
    for q in range(N):
        qc.h(q)
    for layer in range(p):
        for (i, j), Jij in J.items():
            if abs(Jij) > 1e-12:
                qc.append(RZZGate(2 * gammas[layer] * Jij), [i, j])
        for i, hi in h.items():
            if abs(hi) > 1e-12:
                qc.rz(2 * gammas[layer] * hi, i)
        for q in range(N):
            qc.rx(2 * betas[layer], q)
    qc.measure(range(N), range(N))
    return qc, gammas, betas


def energy_from_counts(counts: Dict[str, int], h: Dict[int, float], J: Dict[Tuple[int, int], float], offset: float) -> float:
    shots = sum(counts.values())
    if shots == 0:
        return float("inf")
    e = 0.0
    for bitstr, c in counts.items():
        bits = bitstr[::-1]
        z = [1.0 if b == '0' else -1.0 for b in bits]
        term = 0.0
        for i, hi in h.items():
            if abs(hi) > 1e-12:
                term += hi * z[i]
        for (i, j), Jij in J.items():
            if abs(Jij) > 1e-12:
                term += Jij * z[i] * z[j]
        e += term * (c / shots)
    return e + float(np.real(offset))


def qubo_objective_mds(bitstr: str, hub_costs: List[float], att_db: List[List[float]], threshold_db: float, penalty: float) -> Tuple[float, float, float, int]:
    N = len(hub_costs)
    y = [1 if b == '1' else 0 for b in bitstr]
    cost = sum(hub_costs[i] * y[i] for i in range(N))

    num_uncovered = 0
    for j in range(N):
        covered = any(att_db[i][j] <= threshold_db and y[i] == 1 for i in range(N))
        if not covered:
            num_uncovered += 1
    pen = penalty * num_uncovered
    return cost + pen, cost, pen, num_uncovered


def main():
    service = QiskitRuntimeService(channel="ibm_cloud", token=API_KEY, instance=INSTANCE_CRN)
    print("Connected to IBM Quantum (IBM Cloud).")

    data = load_data_schema_like_milp(JSON_PATH)
    node_names, att_db, hub_costs = build_att_matrix_from_schema(data)
    N = len(node_names)

    if len(hub_costs) != N:
        print(f"WARNING: Cost vector length {len(hub_costs)} != N={N}.")
    if hub_costs and min(hub_costs) < 0:
        shift = -min(hub_costs) + 1e-9
        print(f"WARNING: Negative hub costs detected. Shifting by +{shift:.6g}.")
        hub_costs = [c + shift for c in hub_costs]

    print(f"\nLoaded attenuation model for MDS")
    print(f"Nodes: {N}, threshold = {THRESHOLD_DB} dB. Example costs: {hub_costs[:5]}")

    A = LAMBDA_PENALTY * (sum(hub_costs) + 1.0)
    a_bin = build_binary_coverage(att_db, THRESHOLD_DB)
    qp_qubo = build_qp_qubo_mds(node_names, att_db, hub_costs, THRESHOLD_DB, penalty=A)

    ising_op, offset = qp_qubo.to_ising()
    h, J = extract_h_J(ising_op)

    Nq = getattr(ising_op, "num_qubits", len(ising_op.paulis[0].to_label()))
    if Nq != N:
        print(f"WARNING: Qubit mismatch: N={N}, Ising.num_qubits={Nq}. Proceeding with Nq.")
        N = Nq

    print(f"Built QUBO/Ising for {N} qubits (p={P}).")

    backend = AerSimulator()
    if USE_QPU_IF_POSSIBLE:
        try:
            cands = service.backends(min_num_qubits=N, simulator=False, operational=True)
            if cands:
                cands.sort(key=lambda b: b.status().pending_jobs)
                backend = cands[0]
                print(f"Real QPU selected: {backend.name}")
            else:
                print(f"No real QPU available, using simulator: {backend.name}")
        except Exception as e:
            print(f"Backend query error ({e}), using simulator: {backend.name}")
    else:
        print(f"Using simulator: {backend.name}")

    qc, gammas, betas = build_qaoa_circuit(N, h, J, P)
    qc_trans = transpile(qc, backend=backend, optimization_level=1)

    sampler = RuntimeSampler(mode=backend) if hasattr(backend, "name") and backend.name != "aer_simulator" else AerSampler(backend)

    def sampler_run_with_retry(_sampler, _circ, _shots, tries=3):
        last_exc = None
        for _ in range(tries):
            try:
                job = _sampler.run([_circ], shots=_shots)
                return job.result()
            except Exception as ex:
                last_exc = ex
        raise last_exc

    def objective(theta: np.ndarray) -> float:
        gam = list(theta[:P]); bet = list(theta[P:])
        bound = {gammas[i]: gam[i] for i in range(P)} | {betas[i]: bet[i] for i in range(P)}
        qc_bound = qc_trans.assign_parameters(bound, inplace=False)
        res = sampler_run_with_retry(sampler, qc_bound, SHOTS)
        try:
            counts = res[0].join_data().get_counts()
        except Exception:
            counts = res[0].data.meas.get_counts()
        return energy_from_counts(counts, h, J, offset)

    rng = np.random.default_rng(42)
    best_pack = None
    for s in range(NUM_STARTS):
        init = np.concatenate([
            rng.uniform(0, 0.2, size=P),
            rng.uniform(0, 0.5, size=P)
        ])
        opt = minimize(objective, x0=init, method="COBYLA", options={"maxiter": MAXITER})
        bound = {gammas[i]: opt.x[i] for i in range(P)} | {betas[i]: opt.x[P + i] for i in range(P)}
        qc_best = qc_trans.assign_parameters(bound, inplace=False)
        res_best = sampler_run_with_retry(sampler, qc_best, SHOTS)
        try:
            counts_best = res_best[0].join_data().get_counts()
        except Exception:
            counts_best = res_best[0].data.meas.get_counts()
        bit = max(counts_best, key=counts_best.get)[::-1]
        qubo_total, qubo_cost, qubo_pen, num_uncovered = qubo_objective_mds(bit, hub_costs, att_db, THRESHOLD_DB, penalty=A)
        pack = (qubo_total, bit, opt.x, counts_best, qubo_cost, qubo_pen, num_uncovered)
        if best_pack is None or pack[0] < best_pack[0]:
            best_pack = pack
    qubo_total, bit, xbest, counts_best, qubo_cost, qubo_pen, num_uncovered = best_pack
    best_e = objective(xbest)
    sel = [i for i, b in enumerate(bit) if b == '1']

    repaired = None
    if REPAIR_SOLUTION and num_uncovered > 0:
        repaired = greedy_repair(bit, a_bin, hub_costs)
        r_total, r_cost, r_pen, r_un = qubo_objective_mds(repaired, hub_costs, att_db, THRESHOLD_DB, penalty=A)

    print("\n--- Quantum MDS (QAOA) Result ---")
    print(f"Backend: {backend.name if hasattr(backend, 'name') else 'aer_simulator'}")
    print(f"Selected bitstring: {bit}")
    print(f"Hubs selected: {[(i, hub_costs[i]) for i in sel]}")
    print(f"Ising energy: {best_e:.4f}")
    print(f"QUBO objective = cost + penalty: {qubo_total:.4f} = {qubo_cost:.4f} + {qubo_pen:.4f}")
    print(f"Uncovered nodes (<= {THRESHOLD_DB} dB): {num_uncovered}")

    if repaired is not None:
        r_sel = [i for i, b in enumerate(repaired) if b == '1']
        print("Greedy-repaired bitstring:", repaired)
        print(f"Repaired hubs: {[(i, hub_costs[i]) for i in r_sel]}")
        print(f"Repaired QUBO = {r_total:.4f} = {r_cost:.4f} + {r_pen:.4f}")
        print(f"Repaired uncovered nodes: {r_un}")

    exact_sel = solve_mds_exact_pulp(a_bin, hub_costs)
    if exact_sel:
        exact_cost = sum(hub_costs[i] for i in exact_sel)
        exact_bit = ''.join('1' if i in exact_sel else '0' for i in range(N))
        print("Exact MILP bitstring:", exact_bit)
        print(f"Exact hubs: {[(i, hub_costs[i]) for i in exact_sel]}")
        print(f"Exact cost: {exact_cost:.4f}")
    else:
        print("(Exact MILP not available -- install PuLP for an optimal baseline)")

    is_covered = (num_uncovered == 0) if repaired is None else (r_un == 0)
    print(f"Valid domination (all nodes within range): {'Yes' if is_covered else 'No'}")


if __name__ == "__main__":
    main()
