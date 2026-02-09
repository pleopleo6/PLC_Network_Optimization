import sys
import os
from pathlib import Path

cpu_algo = None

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
            if hasattr(cpu_algo, 'AlgorithmConfig'):
                break
        except ImportError:
            continue

if cpu_algo is None or not hasattr(cpu_algo, 'AlgorithmConfig'):
    class AlgorithmConfig:
        def __init__(self):
            self.short_cable_threshold = 50
            self.short_path_threshold = 150
            self.reference_length = 100
            self.short_cable_correction_min = 0.90
            self.short_cable_correction_max = 1.00
            self.short_path_correction = 0.95
            self.enable_hops_correction = True
            self.hops_correction_factor = 0.98
            self.enable_mixed_cable_correction = True
            self.mixed_cable_penalty = 0.02
            self.enable_avg_length_correction = True
            self.avg_length_correction_base = 0.97
            self.avg_length_reference = 120
            self.enable_il_level_correction = True
            self.il_level_correction_factor = 0.995
            self.enable_section_transition_correction = True
            self.section_transition_threshold = 0.3
            self.enable_path_length_nonlinear = True
            self.path_length_nonlinear_factor = 1.002
            self.frequency = 321000
else:
    AlgorithmConfig = cpu_algo.AlgorithmConfig

__all__ = ['AlgorithmConfig']
