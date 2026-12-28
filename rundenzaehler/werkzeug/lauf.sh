#!/bin/zsh
# lauf.sh NAME VON BIS [RENNEN_S] [CODEORDNER]: Fälle VON..BIS-1 simulieren (KERNE=4). Ergebnis: ablage/NAME.jsonl, dann rennbilanz.py oder bilanz.py darauf
W=${0:A:h}; L=${W:h}; O=${5:-$L}; K=$W/ablage/code_$1; rm -rf $K; mkdir -p $K; cp $O/*.py $K/; rm -f $W/ablage/$1.jsonl; export VECLIB_MAXIMUM_THREADS=1
$L/.venv/bin/python $L/testdaten/viele.py $2 $3 --code $K --rennen ${4:-20} --aus $W/ablage/$1.jsonl --kerne ${KERNE:-4} -v > $W/ablage/$1.txt 2>&1
