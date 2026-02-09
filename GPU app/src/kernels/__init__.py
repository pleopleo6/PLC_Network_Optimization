import os
import cupy as cp


def load_attenuation_kernel():
    kernel_path = os.path.join(os.path.dirname(__file__), 'attenuation_kernel.cu')
    with open(kernel_path, 'r', encoding='utf-8') as f:
        kernel_code = f.read()
    return cp.RawKernel(kernel_code, 'compute_chain')


__all__ = ['load_attenuation_kernel']
