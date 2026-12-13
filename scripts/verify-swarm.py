#!/usr/bin/env python3
"""Capture live Swarm service/task state; this is not functional acceptance."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from orchestration.swarm_manager import SwarmManager
manager=SwarmManager()
print(json.dumps([{'name':s.name,'id':s.id,'tasks':s.tasks()} for s in manager.list_services()],indent=2))
