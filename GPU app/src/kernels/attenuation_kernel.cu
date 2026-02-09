#include <cupy/complex.cuh>

#define EPS 1e-18
#define Z_SHORT 1e-12

struct Matrix2x2 { 
    complex<double> a, b, c, d; 
};

__device__ Matrix2x2 mat_mul(Matrix2x2 M1, Matrix2x2 M2) {
    Matrix2x2 Res;
    Res.a = M1.a * M2.a + M1.b * M2.c;
    Res.b = M1.a * M2.b + M1.b * M2.d;
    Res.c = M1.c * M2.a + M1.d * M2.c;
    Res.d = M1.c * M2.b + M1.d * M2.d;
    return Res;
}

__device__ Matrix2x2 Mline(complex<double> gamma, double length, complex<double> Zc) {
    complex<double> gl = gamma * length;
    complex<double> ch = cosh(gl);
    complex<double> sh = sinh(gl);
    Matrix2x2 M;
    M.a = ch; 
    M.b = Zc * sh; 
    M.c = sh / Zc; 
    M.d = ch;
    return M;
}

__device__ Matrix2x2 Mc(complex<double> Y_shunt) {
    Matrix2x2 M = {1.0, 0.0, 0.0, 1.0};
    M.c = Y_shunt;
    return M;
}

__device__ Matrix2x2 Ms(complex<double> Zs) {
    return {1.0, Zs, 0.0, 1.0};
}

extern "C" __global__ void compute_chain(
    const int* paths_indices, 
    const int* flat_paths, 
    const int* paths_lengths, 
    const int num_paths,
    const double* edge_lengths, 
    const complex<double>* edge_gammas, 
    const complex<double>* edge_Zcs,
    const complex<double>* precalc_Z_branch, 
    const int* adj_indices, 
    const int* adj_cols, 
    const int* adj_edge_ids,
    const complex<double> Zs, 
    const complex<double> ZL,
    complex<double>* results_H
) {
    int idx = blockDim.x * blockIdx.x + threadIdx.x;
    if (idx >= num_paths) return;

    Matrix2x2 T = Ms(Zs);
    
    int path_start = paths_indices[idx];
    int len = paths_lengths[idx];

    for (int i = 0; i < len - 1; i++) {
        int u = flat_paths[path_start + i];
        int v = flat_paths[path_start + i + 1];

        int edge_id = -1;
        int start_ptr = adj_indices[u];
        int end_ptr = adj_indices[u+1];
        
        for (int k = start_ptr; k < end_ptr; k++) {
            if (adj_cols[k] == v) { 
                edge_id = adj_edge_ids[k]; 
                break; 
            }
        }

        if (edge_id != -1) {
            T = mat_mul(T, Mline(edge_gammas[edge_id], edge_lengths[edge_id], edge_Zcs[edge_id]));
        }

        if (i < len - 2) {
            int next_node = flat_paths[path_start + i + 2];
            complex<double> Y_tot = 0.0;
            bool has_shunt = false;

            int v_start = adj_indices[v];
            int v_end = adj_indices[v+1];
            
            for (int k = v_start; k < v_end; k++) {
                int nbr = adj_cols[k];
                
                if (nbr != u && nbr != next_node) {
                    complex<double> Z_b = precalc_Z_branch[adj_edge_ids[k]];
                    
                    if (abs(Z_b) > EPS) {
                        if (abs(Z_b) < 1e11) {
                           Y_tot = Y_tot + (1.0 / Z_b);
                           has_shunt = true;
                        }
                    } else {
                        Y_tot = complex<double>(1.0/Z_SHORT, 0);
                        has_shunt = true;
                        break; 
                    }
                }
            }
            
            if (has_shunt && abs(Y_tot) > EPS) {
                T = mat_mul(T, Mc(Y_tot));
            }
        }
    }

    complex<double> denom = T.a * ZL + T.b + Zs * (T.c * ZL + T.d);
    if (abs(denom) < EPS) denom = complex<double>(EPS, EPS);
    results_H[idx] = ZL / denom;
}
