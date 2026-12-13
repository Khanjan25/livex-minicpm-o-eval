# Where a chunk's time goes

GPU busy time is the union of kernel run times from torch.profiler. Profiled wall time includes the profiler's own overhead, so busy share is computed against the unprofiled pass on the same card.

| card | chunk type | unprofiled wall p50_s | profiled gpu_busy p50_s | kernels p50 | busy share | compiled wall p50_s, 2nd pass |
|---|---|---|---|---|---|---|
| NVIDIA H100 80GB HBM3 | listening | 0.181 | 0.112 | 17617 | 0.62 | 0.216 |
| NVIDIA H100 80GB HBM3 | speaking | 0.645 | 0.287 | 68493 | 0.44 | 0.732 |
| NVIDIA H200 | listening |  | 0.098 | 17605 |  |  |
| NVIDIA H200 | speaking |  | 0.253 | 68339 |  |  |

## Top ops in speaking chunks by CPU time, H100

| op | calls | self_cpu_s | self_gpu_s |
|---|---|---|---|
| cudaLaunchKernel | 1655585 | 5.264 | 0.0 |
| aten::mm | 182616 | 2.24 | 2.681 |
| aten::mul | 341620 | 1.489 | 0.651 |
| aten::add | 253025 | 1.059 | 0.39 |
| aten::cat | 139803 | 0.789 | 0.511 |
| aten::copy_ | 264307 | 0.726 | 0.97 |
| cuLaunchKernelEx | 192492 | 0.652 | 0.0 |
| aten::addmm | 48802 | 0.605 | 0.789 |
| aten::empty | 270065 | 0.595 | 0.0 |
| aten::cudnn_convolution | 13452 | 0.535 | 0.325 |
| aten::empty_strided | 204892 | 0.496 | 0.0 |
| aten::mean | 76859 | 0.444 | 0.204 |
