#!/bin/bash
#SBATCH --job-name=uc_cylinder_s002_epsF0032_rf_sSEED
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64000mb
#SBATCH --time=3-00:00:00
#SBATCH -p std
#SBATCH -o slurm-%j.out
#SBATCH -e slurm-%j.err
#SBATCH --sockets-per-node=1
#SBATCH --hint=nomultithread
#SBATCH --mail-type=BEGIN,END,FAIL
#SBATCH --mail-user=<your e-mail>

set -o pipefail

module load singularityce/4.3.0-python-3.11.9-gcc-13.3.0-n5qceek
export SINGULARITYENV_OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK}
# Never pin: OMP_PROC_BIND collapses the Python element-loop workers onto one core.
export OMP_PROC_BIND=false SINGULARITYENV_OMP_PROC_BIND=false
unset OMP_PLACES SINGULARITYENV_OMP_PLACES
export SINGULARITYENV_PYTHON_GIL=0
export PYTHONUNBUFFERED=1 SINGULARITYENV_PYTHONUNBUFFERED=1

# Pinned image; contains the AMR field-material fix (EdelweissFE PR #182), so no hot-patch binds.
IMAGE=/scratch/c8441141/containers/edelweissfe-804d3817-e992a3f4-gcdp-cdp.sif
echo "Host $(hostname -s), CPUs ${SLURM_CPUS_PER_TASK}, affinity $(grep Cpus_allowed_list /proc/self/status)"
singularity exec --bind "$(pwd)" "$IMAGE" cat /opt/build_info.txt
singularity exec --bind "$(pwd)" "$IMAGE" edelweissfe test.inp 2>&1 | tee "uc_cylinder_s002_epsF0032_rf_sSEED.log"
