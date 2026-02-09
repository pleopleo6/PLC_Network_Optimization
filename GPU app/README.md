# GPU-Accelerated Attenuation Calculator

GPU-accelerated computation of signal chain transfer functions for PLC networks.

## Project Structure

```
GPU app/
├── main.py
├── requirements.txt
├── README.md
└── src/
    ├── __init__.py
    ├── kernels/
    │   ├── __init__.py
    │   └── attenuation_kernel.cu
    ├── solver/
    │   ├── __init__.py
    │   └── gpu_solver.py
    ├── utils/
    │   ├── __init__.py
    │   ├── data_loader.py
    │   └── comparison.py
    └── config/
        ├── __init__.py
        └── algorithm_config.py
```

## Installation

Prerequisites: Python 3.8+, CUDA-capable GPU, CUDA toolkit, NVIDIA drivers.

```bash
pip install -r requirements.txt
```

The CPU algorithm module (`fully_generic_algorithm.py`) must be accessible (in `Layout graph entreprise/real data/` or in PYTHONPATH).

## Usage

```bash
python3 main.py --json network.json --csv gamma_params.csv
```

### Arguments

- `--json`: Path to network JSON file (required)
- `--csv`: Path to gamma parameters CSV file (default: `zc_gamma_func_cenelec_b.csv`)
- `--abs_tol`: Absolute tolerance in dB (default: 1e-3)
- `--rel_tol`: Relative tolerance (default: 1e-3)
- `--out`: Output CSV file path (default: `gpu_vs_json_check.csv`)

## Architecture

1. Pre-computation (CPU): exact branch impedances
2. Data transfer to GPU memory
3. Path generation (Dijkstra)
4. Kernel execution: parallel transfer function computation
5. Post-processing: corrections and formatting

## Dependencies

- cupy (GPU-accelerated computing)
- numpy
- networkx
