#!/bin/bash
#$ -N eb_c1_100_s035_epsF0032
#$ -q std.q
#$ -pe openmp 14
#$ -l h_vmem=2500M
#$ -l h_rt=240:00:00
#$ -cwd
#$ -o sge-$JOB_ID.out
#$ -e sge-$JOB_ID.err
#$ -m bea
#$ -M <your e-mail>

set -o pipefail

module load singularity/3.x
export OMP_NUM_THREADS=${NSLOTS}
export SINGULARITYENV_OMP_NUM_THREADS=${NSLOTS}
# Never pin: OMP_PROC_BIND collapses the Python element-loop workers onto one core.
export OMP_PROC_BIND=false SINGULARITYENV_OMP_PROC_BIND=false
unset OMP_PLACES SINGULARITYENV_OMP_PLACES
export SINGULARITYENV_PYTHON_GIL=0
export PYTHONUNBUFFERED=1 SINGULARITYENV_PYTHONUNBUFFERED=1

IMAGE=/scratch/c8441141/containers/edelweissfe-51b34c04-74a65916-gcdp-cdp-leo4.sif
echo "Host $(hostname -s), slots ${NSLOTS}, affinity $(grep Cpus_allowed_list /proc/self/status)"
singularity exec --bind "$(pwd)" "$IMAGE" cat /opt/build_info.txt
singularity exec --bind "$(pwd)" "$IMAGE" edelweissfe test.inp 2>&1 | tee "wanwendner_edge_breakout_c1_100_s035_csection_ms100_epsF0032.log"
