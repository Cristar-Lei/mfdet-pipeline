# Offline PyTorch wheels

`scripts/ops/download-wheels.ps1` / `scripts/ops/download-wheels.sh` downloads the Linux x86_64 CPU wheels used by the Docker image:

- `torch-2.6.0+cpu-cp311-cp311-linux_x86_64.whl`
- `torchvision-0.21.0+cpu-cp311-cp311-linux_x86_64.whl`

Docker automatically installs these files when both are present in this directory. Wheel files are ignored by Git.
