#!/usr/bin/env python3
import json
import os
import time
import argparse
from pathlib import Path

from src.solver import GPUSolver
from src.config import AlgorithmConfig
from src.utils import load_gamma_params, compare_gpu_to_reference, attenuations_json_to_dict


def main():
    parser = argparse.ArgumentParser(
        description="Test GPU sur un fichier JSON et comparaison aux attenuations de reference",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --json network.json --csv gamma_params.csv
  python main.py --json network.json --csv gamma_params.csv --abs_tol 0.01 --rel_tol 0.001
        """
    )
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
    if 'config' in json_data and 'freq' in json_data['config']:
        config.frequency = json_data['config']['freq']
        print(f"Frequence: {config.frequency} Hz")

    gamma_params = load_gamma_params(args.csv, config)

    print("Initialisation du solveur GPU...")
    solver = GPUSolver(json_data, gamma_params, config)

    Zs = complex(json_data['config']['src_impedance'], 0)
    ZL = complex(json_data['config']['dst_impedance'], 0)
    smartnodes = json_data.get('smartnodes', [])

    ref_att = attenuations_json_to_dict(json_data.get('attenuations', {}))

    print(f"Lancement GPU sur {len(smartnodes)} smartnodes")
    t0 = time.time()
    gpu_results = solver.solve(smartnodes, Zs, ZL)
    t1 = time.time()
    print(f"GPU termine en {t1-t0:.4f}s, {len(gpu_results)} paires calculees")

    report = compare_gpu_to_reference(
        gpu_results,
        ref_att,
        abs_tol_db=args.abs_tol,
        rel_tol=args.rel_tol,
        max_print=10,
        save_csv_path=args.out
    )

    print(
        f"\nResume: "
        f"MAE={report['mae']:.6f} dB | "
        f"RMSE={report['rmse']:.6f} dB | "
        f"Bias={report['bias']:+.6f} dB | "
        f"Max|err|={report['max_abs_err']:.6f} dB | "
        f"Pass={report['pass_rate']*100:.2f}%"
    )


if __name__ == "__main__":
    main()
