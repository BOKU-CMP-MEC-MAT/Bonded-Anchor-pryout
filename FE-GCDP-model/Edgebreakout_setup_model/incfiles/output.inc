** Field output: 20 frames over the step (time period 1). The first version wrote 1000 frames of NFORC/S/LE/SDV on
** ~50k elements (ODB of tens of GB). Lower the interval only together with a restricted element set.
*Output, field, time interval=0.05, time marks=NO
*Node Output
CF, RF, TF, U, VF, NT
*Element Output, directions=YES
LE, NFORC, PE, PEEQ, PEMAG, S, SDV
*Contact Output
CDISP, CSTRESS
*Output, history, frequency=0
