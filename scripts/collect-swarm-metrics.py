#!/usr/bin/env python3
"""Collect bounded metrics; no daemon is started by this command."""
import argparse, json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from orchestration.metrics import sample
from orchestration.swarm_manager import SwarmManager
parser=argparse.ArgumentParser()
parser.add_argument('--count',type=int,default=1)
parser.add_argument('--interval',type=float,default=5)
parser.add_argument('--output',required=True)
args=parser.parse_args()
if args.count<1 or args.interval<2:parser.error('count must be positive and interval at least 2 seconds')
host=os.environ.get('RIC_HOST_IP') or subprocess.check_output(['ip','-4','route','get','1.1.1.1'],text=True).split('src ')[1].split()[0]
manager=SwarmManager()
with open(args.output,'a',encoding='utf-8') as output:
 for i in range(args.count):
  output.write(json.dumps(sample(manager,host))+'\n');output.flush()
  if i+1<args.count:time.sleep(args.interval)
