# ⚡ OptiCon — PLC Network Concentrator Placement Optimization

Optimal placement of data concentrators in Power Line Communication (PLC) networks using graph-based attenuation modeling and combinatorial optimization.

---

## Overview

OptiCon solves the **Minimum Dominating Set (MDS)** problem on PLC network graphs to determine the minimum number of concentrators needed to cover all nodes under a given signal attenuation threshold. The project provides three complementary approaches:

| Module | Description | Stack |
|---|---|---|
| **Final APP** | Desktop application with interactive graph visualization and full solver pipeline | PySide6, PuLP, NetworkX |
| **GPU App** | GPU-accelerated attenuation computation using custom CUDA kernels | CuPy, CUDA |
| **Quantum** | Quantum-approximate optimization (QAOA) formulation of the MDS problem | Qiskit, Qiskit Runtime |

## Architecture

```
PLC_Network_Optimization/
├── Final APP/          # Main desktop application
│   ├── run.py          # Entry point
│   └── src/
│       ├── algorithms/ # Attenuation engine, MDS solver, node classifier
│       └── ui/         # Qt graph viewer & controls
├── GPU app/            # CUDA-accelerated solver
│   └── src/
│       ├── kernels/    # ABCD matrix CUDA kernel (.cu)
│       ├── solver/     # GPU solver orchestration
│       └── utils/      # Data loading & CPU/GPU comparison
└── Quantum/            # QAOA-based quantum solver
    └── quantum_msc_final.py
```

## Quick Start

```bash
# Main application
cd "Final APP"
pip install -r requirements.txt
python run.py
```

### GPU Module

```bash
cd "GPU app"
pip install -r requirements.txt   # requires CUDA toolkit
python main.py
```

### Quantum Module

```bash
cd Quantum
pip install qiskit qiskit-aer qiskit-optimization qiskit-ibm-runtime scipy numpy networkx
python quantum_msc_final.py
```

## Key Features

- **Attenuation Modeling** — Transmission-line theory (ABCD matrices) with configurable cable corrections, hybrid model, and multi-hop path analysis.
- **ILP-based MDS Solver** — Exact solution via CBC/GLPK with priority-aware objective, node exclusion, and coverage constraints.
- **Node Priority System** — Configurable per-type priorities (buildings, substations, junction points…) to bias concentrator selection.
- **Interactive Visualization** — Zoomable graph viewer with node selection, concentrator highlighting, and real-time statistics.
- **Export** — Results exportable as CSV or JSON.
- **GPU Acceleration** — Custom CUDA kernel for massively parallel attenuation computation across all source-target pairs.
- **Quantum Formulation** — QAOA circuit with greedy repair heuristic, runnable on Aer simulator or IBM Quantum hardware.

## License

Master Thesis project.

