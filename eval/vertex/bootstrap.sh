# Vertex AI CustomJob entry (embedded verbatim as `bash -c` by submit_job.py; not run locally).
# Base image: nvidia/cuda:12.8.1-devel-ubuntu24.04 (python3.12 is Ubuntu 24.04's own; 22.04 falls back to deadsnakes).
# Vertex expands Kubernetes-style dollar-paren VAR references in command/args, so this script never uses
# command substitution (tests enforce it).
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
echo "VERTEX_BOOT start"
grep PRETTY_NAME /etc/os-release || true
apt-get update -qq > /tmp/apt-boot.log 2>&1
PKGS="build-essential git curl ca-certificates procps unzip pkg-config"
if ! apt-get install -y -qq python3.12 python3.12-venv python3.12-dev $PKGS >> /tmp/apt-boot.log 2>&1; then
  echo "VERTEX_BOOT python3.12 not in base apt; adding deadsnakes"
  apt-get install -y -qq software-properties-common gpg-agent >> /tmp/apt-boot.log 2>&1
  add-apt-repository -y ppa:deadsnakes/ppa >> /tmp/apt-boot.log 2>&1
  apt-get update -qq >> /tmp/apt-boot.log 2>&1
  apt-get install -y -qq python3.12 python3.12-venv python3.12-dev $PKGS >> /tmp/apt-boot.log 2>&1 || { tail -40 /tmp/apt-boot.log; exit 7; }
fi
python3.12 -m venv /opt/boot
printf '%s' "$VERTEX_RUNNER_B64" | base64 -d > /opt/run_bench_vertex.py
echo "$VERTEX_RUNNER_SHA256  /opt/run_bench_vertex.py" | sha256sum -c --quiet || { echo "VERTEX_BOOT runner hash mismatch"; exit 6; }
export PATH="/opt/boot/bin:/usr/local/nvidia/bin:$PATH"
# 2026-10-19 job 2562607638911123456: nvidia-smi exited 12 (NVML library not found). Vertex mounts the host
# driver under /usr/local/nvidia; put its libs (and any libnvidia-ml found elsewhere) on LD_LIBRARY_PATH.
for d in /usr/local/nvidia/lib64 /usr/local/nvidia/lib; do
  if [ -d "$d" ]; then export LD_LIBRARY_PATH="$d${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; fi
done
NVML=`find /usr/local/nvidia /usr/lib/x86_64-linux-gnu /usr/lib64 /usr/lib -name 'libnvidia-ml.so*' 2>/dev/null | head -1 || true`
if [ -n "$NVML" ]; then export LD_LIBRARY_PATH="${NVML%/*}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; fi
echo "VERTEX_BOOT nvml=${NVML:-none} LD_LIBRARY_PATH=$LD_LIBRARY_PATH"
nvidia-smi -L || echo "VERTEX_BOOT nvidia-smi rc=$?"
echo "VERTEX_BOOT handing over to runner"
exec /opt/boot/bin/python -u /opt/run_bench_vertex.py "$@"
