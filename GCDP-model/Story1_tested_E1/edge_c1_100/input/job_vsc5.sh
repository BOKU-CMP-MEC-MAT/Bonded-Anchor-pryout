#!/bin/bash
#SBATCH --job-name=wanwendner_edge_breakout_c1_100_s035_csection_ms100_epsF0032
#SBATCH -A p73347
#SBATCH --partition=zen3_0512
#SBATCH --qos=zen3_0512
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=32G
#SBATCH --time=3-00:00:00
#SBATCH --sockets-per-node=1
#SBATCH --hint=nomultithread
#SBATCH -o slurm-%j.out
#SBATCH -e slurm-%j.err
#SBATCH --mail-type=BEGIN,END,FAIL
#SBATCH --mail-user=<your e-mail>

set -o pipefail

module load apptainer/1.1.9-gcc-12.2.0-ab3ze5o
export APPTAINERENV_OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK}
# Never pin: OMP_PROC_BIND collapses the Python element-loop workers onto one core.
export OMP_PROC_BIND=false APPTAINERENV_OMP_PROC_BIND=false
unset OMP_PLACES APPTAINERENV_OMP_PLACES
export APPTAINERENV_PYTHON_GIL=0
export PYTHONUNBUFFERED=1 APPTAINERENV_PYTHONUNBUFFERED=1

IMAGE=/gpfs/data/fs73347/neuner/containers/edelweissfe-51b34c04-74a65916-gcdp-cdp-vsc5.sif
echo "Host $(hostname -s), CPUs ${SLURM_CPUS_PER_TASK}, affinity $(grep Cpus_allowed_list /proc/self/status)"
apptainer exec --bind "$(pwd)" "$IMAGE" cat /opt/build_info.txt
apptainer exec --bind "$(pwd)" "$IMAGE" edelweissfe test.inp 2>&1 | tee "wanwendner_edge_breakout_c1_100_s035_csection_ms100_epsF0032.log"
