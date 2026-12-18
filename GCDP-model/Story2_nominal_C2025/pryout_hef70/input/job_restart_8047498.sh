#!/bin/bash
#SBATCH --job-name=AnchorPryOut_hef70_explicit_ringmesh_h4mm_amr_alphaP095_conforming_u6mm_ms100_restart1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=64000mb
#SBATCH --time=1-12:00:00
#SBATCH -p std
#SBATCH -o slurm-%j.out
#SBATCH -e slurm-%j.err
#SBATCH --sockets-per-node=1
#SBATCH --hint=nomultithread
#SBATCH --mail-type=BEGIN,END,FAIL
#SBATCH --mail-user=<your e-mail>

set -o pipefail

module load singularityce/4.3.0-python-3.11.9-gcc-13.3.0-n5qceek
export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK}
export SINGULARITYENV_OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK}
export APPTAINERENV_OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK}
# Do NOT pin threads with OMP_PROC_BIND/OMP_PLACES. EdelweissFE's element loop
# is a Python ThreadPoolExecutor under free threading (PYTHON_GIL=0), not an
# OpenMP team: with OMP_PROC_BIND set, libgomp pins the process's INITIAL
# thread to one core the moment it loads, and every Python worker created
# after that inherits that one-core mask -- the "parallel" element loop then
# runs on a single physical core (live jobs 7804958/59/60, 2026-09-17: 21 of 32
# workers on cpus 3,67; elements 6x slower than unpinned). Socket placement is
# done by the scheduler directives above. Explicitly false, so nothing inherited
# from the login environment or a module can switch it on inside the container.
export OMP_PROC_BIND=false
export SINGULARITYENV_OMP_PROC_BIND=false
export APPTAINERENV_OMP_PROC_BIND=false
unset OMP_PLACES SINGULARITYENV_OMP_PLACES APPTAINERENV_OMP_PLACES
export SINGULARITYENV_PYTHON_GIL=0
export APPTAINERENV_PYTHON_GIL=0
export PYTHONUNBUFFERED=1
export SINGULARITYENV_PYTHONUNBUFFERED=1
export APPTAINERENV_PYTHONUNBUFFERED=1

singularity exec --bind "$(pwd)" /scratch/c8441141/containers/edelweissfe-804d3817-e992a3f4-gcdp-cdp.sif edelweissfe test.inp 2>&1 | tee "AnchorPryOut_hef70_explicit_ringmesh_h4mm_amr_alphaP095_conforming_u6mm_ms100_restart1.log"
