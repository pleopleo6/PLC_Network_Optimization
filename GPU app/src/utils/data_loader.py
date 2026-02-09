import sys
import os
from pathlib import Path
from typing import Dict, Any


def load_cpu_algorithm_module():
    import_paths = [
        Path(__file__).parent.parent.parent.parent / "Layout graph entreprise" / "real data",
        Path.cwd(),
        Path(__file__).parent.parent.parent.parent,
    ]

    for import_path in import_paths:
        if import_path.exists():
            sys.path.insert(0, str(import_path))
            try:
                import fully_generic_algorithm as cpu_algo
                return cpu_algo
            except ImportError:
                continue

    try:
        import fully_generic_algorithm as cpu_algo
        return cpu_algo
    except ImportError:
        raise ImportError(
            "Fichier 'fully_generic_algorithm.py' manquant. "
            "Assurez-vous que le module est accessible dans le PYTHONPATH."
        )


def load_gamma_params(csv_path: str, config=None):
    cpu_algo = load_cpu_algorithm_module()

    if config is None:
        from ..config import AlgorithmConfig
        config = AlgorithmConfig()

    return cpu_algo.load_gamma_parameters(csv_path, config)
