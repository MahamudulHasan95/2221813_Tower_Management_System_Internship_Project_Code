"""Separate local terminal utility; never exposed in the website."""
import argparse
from . import core,telemetry

def main():
 p=argparse.ArgumentParser(description='Local virtual equipment scenario control');p.add_argument('site',nargs='?');p.add_argument('scenario',nargs='?',choices=telemetry.SCENARIOS);a=p.parse_args();core.init()
 with core.connection() as c:
  d=core.load(c)
  if not a.site:
   states=dict(c.execute('SELECT site,scenario FROM simulator_scenarios'))
   for s in d['sites']:print(s['id'],s['name'],states.get(s['id'],'normal'))
   print('\nAvailable scenarios:',', '.join(telemetry.SCENARIOS));return
  if not a.scenario or not core.find(d,'sites',a.site):p.error('Provide a valid site ID and scenario.')
  c.execute('INSERT INTO simulator_scenarios VALUES (?,?) ON CONFLICT(site) DO UPDATE SET scenario=excluded.scenario',(a.site,a.scenario));c.execute('DELETE FROM controller_settings WHERE site=?',(a.site,))
 print(a.site,':',a.scenario,'— applied on the next controller cycle.')
if __name__=='__main__':main()
