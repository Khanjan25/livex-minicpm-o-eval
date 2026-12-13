# Where a chunk's time goes, torch.profiler

GPU: NVIDIA H200. Clip: q2_turns_1. Every chunk profiled, chunk 0 left out. Wall time includes the profiler's own overhead, so compare GPU busy time with the unprofiled compute in summary.md.

| chunk type | chunks | profiled wall p50_s | gpu_busy p50_s | kernels p50 | busy share of profiled wall |
|---|---|---|---|---|---|
| listening | 18 | 0.40 | 0.10 | 17605 | 0.24 |
| speaking | 26 | 1.40 | 0.25 | 68339 | 0.18 |

## Top ops in speaking chunks by CPU time

| op | calls | self_cpu_s | self_gpu_s |
|---|---|---|---|
| cudaLaunchKernel | 1555770 | 8.095 | 0.0 |
| aten::mm | 175204 | 2.689 | 2.023 |
| aten::mul | 322564 | 1.739 | 0.536 |
| aten::add | 237533 | 1.232 | 0.314 |
| cuLaunchKernelEx | 184676 | 1.037 | 0.0 |
| aten::cat | 131467 | 0.932 | 0.457 |
| aten::copy_ | 247052 | 0.866 | 0.83 |
| aten::addmm | 43326 | 0.713 | 0.729 |
| aten::cudnn_convolution | 11826 | 0.669 | 0.285 |
| aten::empty | 242042 | 0.66 | 0.0 |
| aten::empty_strided | 194401 | 0.576 | 0.0 |
| aten::matmul | 205787 | 0.523 | 0.0 |
